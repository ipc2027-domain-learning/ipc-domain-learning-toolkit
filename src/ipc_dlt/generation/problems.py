"""The domain directory's third stage: the listed problems and the reference.

``check(reference, moving, heldout, sub_tracks)`` checks

- the reference domain against its own shell, for each chosen sub-track, with
  ``check_domain``'s codes;
- each dataset and Online problem (``moving``, the problems the walks start
  from): it parses against the reference and its ``:domain`` matches (the
  held-out check's codes), it declares no ``:objects``, no two declare the same
  name (ignoring case, like every PDDL name), and some action applies in its
  initial state;
- the held-out problems, with ``check_heldout`` on the held-out directory that
  generation would build (the reference as ``domain.pddl``, the listed
  problems in ``problems/``), with its codes.

Only the listed files are read, and every violation points into the domain
directory, never into the held-out directory built for the check.
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import replace
from pathlib import Path

from pddl.core import Domain
from pddlutils import Task

from .. import heldout as heldout_module
from ..heldout import check_heldout, check_problem, declared_objects, parse_error
from ..names import ascii_fold
from ..subtracks import ACTION_ONLY, NOISY
from ..violations import Location, Violation

CODES: dict[str, str] = {
    **{
        k: v
        for k, v in heldout_module.CODES.items()
        # The held-out directory built for the check always has these right.
        if k not in ("missing-domain", "missing-problems", "problem-file-name")
    },
    "problem-has-objects": "a dataset or Online problem declares :objects (every object is a constant)",
    "duplicate-problem-name": "two dataset or Online problems declare the same name, ignoring case",
    "problem-cannot-move": "no action applies in a dataset or Online problem's initial state",
}
"""Every violation code ``check`` can give."""


def check(
    reference: Path | None,
    moving: Sequence[Path],
    heldout: Sequence[Path],
    sub_tracks: Iterable[str],
) -> list[Violation]:
    """Every violation of the reference and the listed problem files.

    ``reference`` is ``None`` when there is no reference domain (the layout
    reports it); the problems are then checked on their own.
    """
    violations: list[Violation] = []
    domain = None
    if reference is not None:
        # Every sub-track but Action-only has the same shell as Noisy.
        shells = dict.fromkeys(ACTION_ONLY if t == ACTION_ONLY else NOISY for t in sub_tracks)
        for sub_track in shells:
            violations += heldout_module.reference_violations(reference, sub_track)
        domain = heldout_module.parse_reference(reference)
    violations += _moving_violations(moving, domain, reference_ok=not violations)
    violations += _heldout_violations(reference, heldout)
    return list(dict.fromkeys(violations))


def _moving_violations(
    paths: Sequence[Path], reference: Domain | None, reference_ok: bool
) -> list[Violation]:
    violations: list[Violation] = []
    names: dict[str, Path] = {}
    for path in paths:
        where = Location(file=str(path))
        problem, found = check_problem(path, reference, objects=False)
        violations += found
        objects = declared_objects(path.read_text(encoding="utf-8", errors="replace"))
        if objects:
            violations.append(
                Violation(
                    "problem-has-objects",
                    f"declares the object {objects[0].text!r}; a dataset or Online"
                    " problem must use only the reference's constants",
                    Location(file=str(path), line=objects[0].line),
                )
            )
        if problem is None:
            continue
        name = ascii_fold(str(problem.name))
        if name in names:
            violations.append(
                Violation(
                    "duplicate-problem-name",
                    f"declares the name {str(problem.name)!r}, as {names[name].name} does",
                    where,
                )
            )
        else:
            names[name] = path
        if reference is not None and not found and not objects:
            violations += _move_violations(reference, problem, where, reference_ok)
    return violations


def _move_violations(reference, problem, where, reference_ok) -> list[Violation]:
    """Whether some action applies in the problem's initial state."""
    try:
        task = Task(reference, problem)
        applicable = task.applicable_actions(task.initial_state)
    except Exception as e:  # pddl-utils refuses what the fragment doesn't cover
        # A reference outside the fragment is reported already.
        return [parse_error(e, where)] if reference_ok else []
    if applicable:
        return []
    return [Violation("problem-cannot-move", "no action applies in the initial state", where)]


def _heldout_violations(reference: Path | None, paths: Sequence[Path]) -> list[Violation]:
    """``check_heldout`` on the held-out directory generation would build."""
    if not paths:
        return []  # the minimums report it
    if reference is None:
        return [v for path in paths for v in check_problem(path, None)[1]]
    with tempfile.TemporaryDirectory() as tmp:
        built = Path(tmp)
        (built / "problems").mkdir()
        shutil.copyfile(reference, built / "domain.pddl")
        origin = {str(built / "domain.pddl"): str(reference)}
        for path in paths:
            copy = built / "problems" / path.name
            shutil.copyfile(path, copy)
            origin[str(copy)] = str(path)
        return [_relocated(v, origin) for v in check_heldout(built)]


def _relocated(violation: Violation, origin: dict[str, str]) -> Violation:
    location = violation.location
    if location is None or location.file not in origin:
        return violation
    return replace(violation, location=replace(location, file=origin[location.file]))
