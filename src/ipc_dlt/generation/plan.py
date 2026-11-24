"""``plan(domain_dir, seed_file)``: the pre-generation analysis, and the caps.

Takes no walks. For each chosen fixed-trace sub-track it estimates the atom
pool, the traces and states, the hidden or flipped atoms per state, the true
atoms per state (mean over the dataset problems' initial states), the mean
atom length and the bytes of the dataset directory. The time estimate is
informational only and never reaches the bundle.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from os import PathLike
from typing import Any

from pddlutils.task import Task

from ..atoms import atom_set
from ..pddl_parse import read_domain, read_problem
from ..subtracks import ACTION_ONLY, FIXED_TRACE_SUB_TRACKS, NOISY, PARTIAL
from ..violations import Violation
from . import defaults
from .domain_dir import DomainDir, read_domain_dir
from .recipe import AUTO
from .seed import read_seed

LINE_OVERHEAD = 13
"""Bytes around an atom in a pretty-printed trace file (indent, quotes, comma)."""
STATE_OVERHEAD = 64
"""Bytes of a state's own braces and keys, rounded up."""
FILE_OVERHEAD = 1024
"""Bytes of a dataset's fixed files (``dataset.json`` and the like), rounded up."""


@dataclass
class SubTrackPlan:
    sub_track: str
    pool_size: int
    traces: int
    max_states: int
    changed_atoms_per_state: int | None  # hidden (Partial) or flipped (Noisy)
    changed_atoms_estimated: bool  # an ``auto`` flip rate
    true_atoms_per_state: float
    mean_atom_length: float
    estimated_bytes: int
    byte_cap: int
    over_cap: bool

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class Plan:
    sub_tracks: list[SubTrackPlan] = field(default_factory=list)
    estimated_seconds: float = 0.0
    violations: list[Violation] = field(default_factory=list)

    @property
    def over_cap(self) -> bool:
        return any(s.over_cap for s in self.sub_tracks)

    def warning(self) -> str:
        """The over-cap warning: the cap, the estimate and what to lower."""
        lines = [
            f"{s.sub_track}: estimated {s.estimated_bytes} bytes exceeds the "
            f"cap of {s.byte_cap} bytes per dataset"
            for s in self.sub_tracks
            if s.over_cap
        ]
        lines.append(
            "lower traces_per_problem, max_trace_length or hide_rate, "
            "or use fewer constants"
        )
        return "\n".join(lines)

    def text(self) -> str:
        lines = []
        for s in self.sub_tracks:
            estimate = " (estimate)" if s.changed_atoms_estimated else ""
            lines += [
                f"{s.sub_track}:",
                f"  pool size: {s.pool_size}",
                f"  traces: {s.traces}, maximum states: {s.max_states}",
                f"  hidden or flipped atoms per state: "
                f"{s.changed_atoms_per_state}{estimate}",
                f"  true atoms per state: {s.true_atoms_per_state:.1f}",
                f"  mean atom length: {s.mean_atom_length:.1f}",
                f"  estimated bytes: {s.estimated_bytes} "
                f"(cap {s.byte_cap}{', OVER THE CAP' if s.over_cap else ''})",
            ]
        lines.append(f"estimated generation time: {self.estimated_seconds:.1f} s")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sub_tracks": {s.sub_track: s.to_dict() for s in self.sub_tracks},
            "estimated_seconds": self.estimated_seconds,
            "over_cap": self.over_cap,
        }


def _initial_atoms(domain_dir: DomainDir, stem: str) -> tuple[int, float]:
    """The true atoms of a problem's initial state, and the seconds one
    applicable-action listing from it takes."""
    task = Task(read_domain(domain_dir.domain_file), read_problem(domain_dir.problem_file(stem)))
    state = task.initial_state
    start = time.perf_counter()
    task.applicable_actions(state)
    return len(state), time.perf_counter() - start


def _estimate(domain_dir: DomainDir, pool: list[str]) -> Plan:
    recipe = domain_dir.recipe
    counts, seconds = [], 0.0
    for stem in recipe.problems:
        count, one = _initial_atoms(domain_dir, stem)
        counts.append(count)
        seconds += one * recipe.traces_per_problem * recipe.max_trace_length
    mean_true = sum(counts) / len(counts)
    mean_length = sum(map(len, pool)) / len(pool) if pool else 0.0
    traces = recipe.traces_per_problem * len(recipe.problems)
    steps = traces * recipe.max_trace_length
    fixed = FILE_OVERHEAD + domain_dir.domain_file.stat().st_size
    plan = Plan(estimated_seconds=seconds)
    for sub_track in FIXED_TRACE_SUB_TRACKS:
        if sub_track not in recipe.sub_tracks:
            continue
        estimated = False
        changed: int | None = None
        listed = 0.0  # atoms written per state
        if sub_track == PARTIAL:
            changed = int(recipe.hide_rate * len(pool))
            listed = len(pool)  # visible (true or not) plus unknown
        elif sub_track == NOISY:
            if recipe.flip_rate == AUTO:
                estimated = True
                changed = max(1, round(defaults.AUTO_FLIP_TARGET_FRACTION * mean_true))
            else:
                changed = int(recipe.flip_rate * len(pool))
            listed = min(len(pool), mean_true + changed)
        # Every walk reaches full length: that is the upper-leaning part.
        states = traces * (recipe.max_trace_length + 1)
        per_state = STATE_OVERHEAD + listed * (mean_length + LINE_OVERHEAD)
        per_action = mean_length + LINE_OVERHEAD
        size = int(fixed + states * per_state * (sub_track != ACTION_ONLY)
                   + steps * per_action + traces * 128)
        plan.sub_tracks.append(
            SubTrackPlan(
                sub_track, len(pool), traces, states, changed, estimated,
                mean_true, mean_length, size, defaults.CAP_DATASET_BYTES,
                size > defaults.CAP_DATASET_BYTES,
            )
        )
    return plan


def plan_checked(domain_dir: DomainDir) -> Plan:
    """The plan for an already checked domain directory."""
    return _estimate(domain_dir, atom_set(read_domain(domain_dir.domain_file)))


def plan(domain_dir: str | PathLike, seed_file: str | PathLike) -> Plan:
    """The analysis of a domain directory; nothing is written, no walk is taken.

    If the domain directory or seed file has violations, they are in
    ``violations`` and there are no sub-track estimates.
    """
    checked, violations = read_domain_dir(domain_dir)
    seed, seed_violations = read_seed(seed_file)
    violations += seed_violations
    if violations or checked is None or seed is None:
        return Plan(violations=violations)
    return plan_checked(checked)
