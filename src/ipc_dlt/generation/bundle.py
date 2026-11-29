"""``generate(domain_dir, seed_file, out_dir)``: a domain directory to a bundle.

The fixed-trace sub-tracks (Partial, Noisy, Action-only), ``heldout/`` and
``generation.json``. Generation never consults the global random generator:
every draw comes from a generator derived from the seed.

The steps are small functions that ``generate`` calls in order, so that later
features slot in without restructuring:

- ``_walk``: one set of walks per dataset problem (shared by every sub-track);
- ``OBSERVERS``: one entry per fixed-trace sub-track, giving its observation
  (add a sub-track or change a rate here);
- ``_assign``: the shuffle and the opaque ids, per sub-track;
- ``_write_bundle``: the files, then ``_metadata`` for ``generation.json``
  (its dict is built in the spec's key order; new keys go in their place);
- ``_verify``: the checks on the written bundle.

Failures that aren't violations (a refused output directory, an unsupported
option) raise ``GenerationRefused``; violations are returned.
"""

from __future__ import annotations

import hashlib
import json
import random
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, replace
from importlib import metadata
from os import PathLike
from pathlib import Path
from typing import Any

from macq.generate.pddl import UniformWalkSampling
from macq.observation import (
    ActionObservation,
    NoisyObservation,
    PartialObservation,
)
# macq 0.4.0 (pinned in pyproject.toml) writes a trace file as exactly this text.
# Building it here lets a trace's size be checked before the file is written; the
# bytes are those write_trace would write (regenerate --check compares them).
from macq.io.trace_file import _dumps as _trace_text

from .. import canonical_json
from ..atoms import atom_set
from ..dataset import check_dataset
from ..dataset_json import keys_for
from ..heldout import check_heldout
from ..pddl_parse import read_domain, read_problem
from ..shell import shell
from ..subtracks import ACTION_ONLY, FIXED_TRACE_SUB_TRACKS, NOISY, ONLINE, PARTIAL
from ..violations import Violation
from . import defaults
from .domain_dir import DomainDir, read_domain_dir
from .plan import plan_checked
from .recipe import AUTO
from .seed import read_seed

FORMAT_VERSION = 1
GENERATION_JSON = "generation.json"
VERSION_PACKAGES = ("ipc-domain-learning-toolkit", "macq", "pddl", "pddl-utils")


CODES = {
    "flip-rate-unreachable": (
        "the auto flip rate can't give exactly its target number of flipped"
        " atoms per state: the pool is too small for (k + 0.5) / |pool| to be"
        " below 1 (use a larger domain or an explicit flip_rate)"
    ),
}


class GenerationRefused(Exception):
    """Generation stopped for a reason that isn't a violation (exit code 1)."""


@dataclass
class Walk:
    """One walk: its problem stem, index and macq trace."""

    stem: str
    index: int
    trace: Any
    rng: Callable[[str], random.Random]
    """The walk's generator for a stream (``trace_rng`` of this walk)."""


@dataclass
class Walks:
    domain_name: str
    problem_names: dict[str, str]  # stem -> declared name
    walks: list[Walk]  # problem order, then walk index


# Observation ---------------------------------------------------------------


def _observe_partial(domain_dir: DomainDir, walk: Walk):
    return walk.trace.tokenize(
        PartialObservation,
        percent_missing=domain_dir.recipe.hide_rate,
        rng=walk.rng("partial"),
    )


def _observe_noisy(domain_dir: DomainDir, walk: Walk):
    return walk.trace.tokenize(
        NoisyObservation,
        percent_noisy=domain_dir.recipe.flip_rate,
        replace=False,
        rng=walk.rng("noisy"),
    )


def _observe_action_only(domain_dir: DomainDir, walk: Walk):
    return walk.trace.tokenize(ActionObservation)


OBSERVERS: dict[str, Callable[[DomainDir, Walk], Any]] = {
    PARTIAL: _observe_partial,
    NOISY: _observe_noisy,
    ACTION_ONLY: _observe_action_only,
}
"""Each fixed-trace sub-track's observation of a walk (a list of tokens)."""


def _rate(domain_dir: DomainDir, sub_track: str) -> float | None:
    recipe = domain_dir.recipe
    return {PARTIAL: recipe.hide_rate, NOISY: recipe.flip_rate}.get(sub_track)


# The pool and the auto flip rate --------------------------------------------


def _true_atoms(walks: Walks) -> list[int]:
    """The number of true atoms in every state of every walk."""
    return [
        sum(1 for value in step.state.values() if value)
        for walk in walks.walks
        for step in walk.trace
    ]


def _resolve_flip_rate(
    domain_dir: DomainDir, walks: Walks, pool_size: int
) -> tuple[DomainDir, int | None, list[Violation]]:
    """``domain_dir`` with ``flip_rate`` resolved, the target ``k`` (``None``
    for an explicit rate), and ``flip-rate-unreachable`` if it can't be met."""
    if NOISY not in domain_dir.recipe.sub_tracks or domain_dir.recipe.flip_rate != AUTO:
        return domain_dir, None, []
    true_atoms = _true_atoms(walks)
    mean = sum(true_atoms) / len(true_atoms)
    k = max(1, round(defaults.AUTO_FLIP_TARGET_FRACTION * mean))
    rate = (k + 0.5) / pool_size
    if rate >= 1 or int(rate * pool_size) != k:
        return domain_dir, k, [
            Violation(
                "flip-rate-unreachable",
                f"auto needs {k} flipped atoms per state but the pool has"
                f" {pool_size} atoms, so (k + 0.5) / |pool| = {rate:g} is not"
                " below 1; set an explicit flip_rate",
            )
        ]
    resolved = replace(domain_dir.recipe, flip_rate=rate)
    return replace(domain_dir, recipe=resolved), k, []


def _stats(domain_dir: DomainDir, walks: Walks, sub_track: str, pool: int):
    """The tuning statistics of a fixed-trace sub-track (shared walks)."""
    lengths = [len(w.trace) - 1 for w in walks.walks]
    true_atoms = _true_atoms(walks)
    rate = _rate(domain_dir, sub_track)
    return {
        "trace_length_min": min(lengths),
        "trace_length_mean": sum(lengths) / len(lengths),
        "trace_length_max": max(lengths),
        "dead_ends": sum(n < domain_dir.recipe.max_trace_length for n in lengths),
        "true_atoms_mean": sum(true_atoms) / len(true_atoms),
        "hidden_or_flipped": None if rate is None else int(rate * pool),
    }


# Walking and shuffling -----------------------------------------------------


def _walk(domain_dir: DomainDir, seed: int) -> Walks:
    recipe = domain_dir.recipe
    walks: list[Walk] = []
    names: dict[str, str] = {}
    domain_name = ""
    domain = read_domain(domain_dir.domain_file)
    for stem in recipe.problems:
        sampler = UniformWalkSampling(
            domain,
            read_problem(domain_dir.problem_file(stem)),
            seed,
            recipe.max_trace_length,
        )
        domain_name = str(sampler.domain.name)
        names[stem] = str(sampler.problem.name)
        for index in range(recipe.traces_per_problem):
            walks.append(
                Walk(
                    stem,
                    index,
                    sampler.generate_trace(index),
                    lambda stream, s=sampler, i=index: s.trace_rng(i, stream),
                )
            )
    return Walks(domain_name, names, walks)


def _shuffle_rng(seed: int, domain: str, sub_track: str) -> random.Random:
    """Derived exactly like macq's ``trace_rng``, with the stream ``shuffle``."""
    # A hash input (must match macq's trace_rng), not a file format.
    identity = json.dumps(
        ["ipc-dlt", seed, domain, "shuffle", sub_track], separators=(",", ":")
    )
    digest = hashlib.sha256(identity.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest, "big"))


@dataclass
class Assignment:
    """A sub-track's opaque ids: ``ids`` stem -> ``pNN``, ``order`` the walks
    in trace-number order (trace ``NNNN`` is ``order[NNNN]``)."""

    ids: dict[str, str]
    order: list[Walk]


def _assign(seed: int, walks: Walks, stems, sub_track: str) -> Assignment:
    rng = _shuffle_rng(seed, walks.domain_name, sub_track)
    shuffled = list(stems)
    rng.shuffle(shuffled)
    width = max(2, len(str(len(shuffled))))
    ids = {stem: f"p{n:0{width}d}" for n, stem in enumerate(shuffled, start=1)}
    order = list(walks.walks)
    rng.shuffle(order)
    return Assignment(ids, order)


def _assign_online(seed: int, walks: Walks, stems) -> dict[str, str]:
    """Online's opaque ids (stem -> ``pNN``): only its problems are shuffled."""
    shuffled = list(stems)
    _shuffle_rng(seed, walks.domain_name, ONLINE).shuffle(shuffled)
    width = max(2, len(str(len(shuffled))))
    return {stem: f"p{n:0{width}d}" for n, stem in enumerate(shuffled, start=1)}


# Writing -------------------------------------------------------------------


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _hashes(root: Path, files: list[Path]) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): _sha256(p) for p in sorted(files)}


def _write_within_cap(
    directory: Path, name: str, text: str, written: int, sub_track: str
) -> int:
    """Write ``text`` to ``directory / name`` unless it would take the dataset past
    the size cap; return the dataset's new total.

    Each file is measured before it is written, so no dataset ever has more than
    ``defaults.CAP_DATASET_BYTES`` written. A file that would pass the cap is not
    written: ``GenerationRefused`` stops generation, and ``generate()`` removes the
    temporary output.
    """
    data = text.encode("utf-8")
    total = written + len(data)
    if total > defaults.CAP_DATASET_BYTES:
        raise GenerationRefused(
            f"the {sub_track} dataset would be over the cap of "
            f"{defaults.CAP_DATASET_BYTES} bytes with {name} ({total} bytes); "
            "generation stopped and kept nothing"
        )
    (directory / name).write_bytes(data)
    return total


def _write_dataset(
    domain_dir: DomainDir, walks: Walks, assignment: Assignment, sub_track: str,
    directory: Path, flip_target: int | None,
) -> None:
    recipe = domain_dir.recipe
    (directory / "traces").mkdir(parents=True)
    written = _write_within_cap(
        directory, "domain.pddl", shell(domain_dir.domain_file, sub_track), 0, sub_track
    )
    values: dict[str, Any] = {
        "format_version": 1,
        "sub_track": sub_track,
        "problems": sorted(assignment.ids.values()),
        "hide_rate": _rate(domain_dir, PARTIAL),
        "flip_rate": _rate(domain_dir, NOISY),
        "flip_mode": "fixed" if flip_target is None else "auto",
        "flip_target": flip_target,
        "max_trace_length": recipe.max_trace_length,
    }
    written = _write_within_cap(
        directory, "dataset.json",
        canonical_json.dumps({k: values[k] for k in keys_for(sub_track)}),
        written, sub_track,
    )
    observe = OBSERVERS[sub_track]
    for number, walk in enumerate(assignment.order):
        written = _write_within_cap(
            directory, f"traces/{number:04d}.json",
            _trace_text(observe(domain_dir, walk), assignment.ids[walk.stem]),
            written, sub_track,
        )


def _write_online(domain_dir: DomainDir, ids: dict[str, str], directory: Path,
                  problems: Path) -> None:
    """``online/`` (shell and ``dataset.json``) and ``online-problems/``."""
    directory.mkdir(parents=True)
    problems.mkdir(parents=True)
    written = _write_within_cap(
        directory, "domain.pddl", shell(domain_dir.domain_file, ONLINE), 0, ONLINE
    )
    values: dict[str, Any] = {
        "format_version": 1,
        "sub_track": ONLINE,
        "problems": sorted(ids.values()),
    }
    _write_within_cap(
        directory, "dataset.json",
        canonical_json.dumps({k: values[k] for k in keys_for(ONLINE)}),
        written, ONLINE,
    )
    for stem, pid in ids.items():
        shutil.copyfile(domain_dir.problem_file(stem), problems / f"{pid}.pddl")


def _write_heldout(domain_dir: DomainDir, directory: Path) -> None:
    (directory / "problems").mkdir(parents=True)
    shutil.copyfile(domain_dir.domain_file, directory / "domain.pddl")
    for stem in domain_dir.recipe.heldout:
        shutil.copyfile(
            domain_dir.heldout_file(stem), directory / "problems" / f"{stem}.pddl"
        )


def _input_files(domain_dir: DomainDir) -> list[Path]:
    recipe = domain_dir.recipe
    files = [domain_dir.domain_file, domain_dir.root / "recipe.json"]
    for stem in dict.fromkeys((*recipe.problems, *recipe.online_problems)):
        files.append(domain_dir.problem_file(stem))
    files.extend(domain_dir.heldout_file(stem) for stem in recipe.heldout)
    return files


def versions() -> dict[str, str]:
    return {name: metadata.version(name) for name in VERSION_PACKAGES}


def _problem_name(domain_dir: DomainDir, walks: Walks, stem: str) -> str:
    if stem in walks.problem_names:
        return walks.problem_names[stem]
    return str(read_problem(domain_dir.problem_file(stem)).name)


def _metadata(
    domain_dir: DomainDir, seed: int, walks: Walks,
    assignments: dict[str, Assignment], pool_size: int, flip_target: int | None,
    online_ids: dict[str, str] | None = None,
) -> dict[str, Any]:
    """``generation.json`` without ``outputs`` (added once the files exist).

    Keys follow the spec's order.
    """
    recipe = domain_dir.recipe
    sub_tracks: dict[str, Any] = {}
    for sub_track, a in assignments.items():
        entry: dict[str, Any] = {
            "problems": {
                a.ids[stem]: {"stem": stem, "name": walks.problem_names[stem]}
                for stem in sorted(a.ids, key=a.ids.get)
            },
            "traces": {
                f"{n:04d}": [w.stem, w.index] for n, w in enumerate(a.order)
            },
            "stats": _stats(domain_dir, walks, sub_track, pool_size),
        }
        sub_tracks[sub_track] = entry
    if online_ids is not None:
        sub_tracks[ONLINE] = {
            "problems": {
                pid: {"stem": stem, "name": _problem_name(domain_dir, walks, stem)}
                for stem, pid in sorted(online_ids.items(), key=lambda i: i[1])
            }
        }
    return {
        "format_version": FORMAT_VERSION,
        "versions": versions(),
        "domain": walks.domain_name,
        "seed": seed,
        "recipe": {
            "problems": list(recipe.problems),
            "online_problems": list(recipe.online_problems),
            "heldout": list(recipe.heldout),
            "traces_per_problem": recipe.traces_per_problem,
            "max_trace_length": recipe.max_trace_length,
            "hide_rate": recipe.hide_rate,
            "flip_rate": recipe.flip_rate,
            "action_budget": recipe.action_budget,
            "sub_tracks": list(recipe.sub_tracks),
            "flip_target": flip_target,
        },
        "inputs": _hashes(domain_dir.root, _input_files(domain_dir)),
        "pool_size": pool_size,
        "sub_tracks": sub_tracks,
    }


def _write_bundle(
    domain_dir: DomainDir, seed: int, walks: Walks, tmp: Path,
    pool_size: int, flip_target: int | None,
) -> None:
    chosen = [s for s in FIXED_TRACE_SUB_TRACKS if s in domain_dir.recipe.sub_tracks]
    assignments = {
        s: _assign(seed, walks, domain_dir.recipe.problems, s) for s in chosen
    }
    for sub_track, assignment in assignments.items():
        _write_dataset(
            domain_dir, walks, assignment, sub_track, tmp / sub_track, flip_target
        )
    online_ids = None
    if ONLINE in domain_dir.recipe.sub_tracks:
        online_ids = _assign_online(seed, walks, domain_dir.recipe.online_problems)
        _write_online(domain_dir, online_ids, tmp / "online", tmp / "online-problems")
    _write_heldout(domain_dir, tmp / "heldout")
    meta = _metadata(
        domain_dir, seed, walks, assignments, pool_size, flip_target, online_ids
    )
    meta["outputs"] = _hashes(tmp, [p for p in tmp.rglob("*") if p.is_file()])
    canonical_json.write(tmp / GENERATION_JSON, meta)


def _verify(domain_dir: DomainDir, tmp: Path) -> list[Violation]:
    violations: list[Violation] = []
    for sub_track in FIXED_TRACE_SUB_TRACKS:
        if sub_track in domain_dir.recipe.sub_tracks:
            violations += check_dataset(tmp / sub_track)
    if ONLINE in domain_dir.recipe.sub_tracks:
        violations += check_dataset(tmp / "online")
    violations += check_heldout(tmp / "heldout")
    if not violations:
        _check_byte_cap(domain_dir, tmp)
    return violations


def _check_byte_cap(domain_dir: DomainDir, tmp: Path) -> None:
    """The hard cap on each dataset directory (whatever the estimate said).

    Each file was already measured before it was written (``_write_within_cap``);
    this checks every dataset once more as written.
    """
    for sub_track in domain_dir.recipe.sub_tracks:
        size = sum(p.stat().st_size for p in (tmp / sub_track).rglob("*") if p.is_file())
        if size > defaults.CAP_DATASET_BYTES:
            raise GenerationRefused(
                f"the {sub_track} dataset is {size} bytes, over the cap of "
                f"{defaults.CAP_DATASET_BYTES}"
            )


# Entry point ---------------------------------------------------------------


def _refuse_if_occupied(out_dir: Path) -> None:
    if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
        raise GenerationRefused(f"{out_dir} exists and is not an empty directory")


def generate(
    domain_dir: str | PathLike,
    seed_file: str | PathLike,
    out_dir: str | PathLike,
    continue_over_cap: bool = False,
) -> list[Violation]:
    """Write the bundle to ``out_dir``; return the violations (none on success).

    An over-cap estimate prints a warning to stderr; ``continue_over_cap``
    silences it. Each dataset is held to the cap as it is written: a file that
    would take it past the cap is not written, and generation stops. That and an
    occupied output directory raise ``GenerationRefused``. Only a verified bundle
    is moved to ``out_dir``.
    """
    out = Path(out_dir)
    checked, violations = read_domain_dir(domain_dir)
    seed, seed_violations = read_seed(seed_file)
    violations += seed_violations
    if violations or checked is None or seed is None:
        return violations
    _refuse_if_occupied(out)
    if not continue_over_cap:
        estimate = plan_checked(checked)
        if estimate.over_cap:
            print(estimate.warning(), file=sys.stderr)
    walks = _walk(checked, seed)
    pool_size = len(atom_set(read_domain(checked.domain_file)))
    checked, flip_target, violations = _resolve_flip_rate(checked, walks, pool_size)
    if violations:
        return violations
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{out.name}.", dir=out.parent))
    try:
        _write_bundle(checked, seed, walks, tmp, pool_size, flip_target)
        violations = _verify(checked, tmp)
        if violations:
            return violations
        _refuse_if_occupied(out)
        if out.is_dir():
            out.rmdir()
        tmp.rename(out)
        return []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
