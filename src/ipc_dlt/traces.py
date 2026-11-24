"""Trace files: macq's trace file format plus the competition rules.

The format is macq 0.4.0's (``format_version`` 1), read by
``macq.io.read_trace`` against the shell; macq's own errors become
``trace-format`` violations. On top of it, the competition requires:

- ``problem``, naming an id listed in ``dataset.json``;
- full states in Noisy, partial states (``unknown`` always present) in
  Partial, and no ``states`` in Action-only;
- at most ``max_trace_length`` actions.
"""

from __future__ import annotations

from collections.abc import Iterable
from os import PathLike

from macq.io import InvalidTraceFile, read_trace
from pddl.core import Domain

from .json_schema import load_object, pointer
from .subtracks import ACTION_ONLY, FIXED_TRACE_SUB_TRACKS, PARTIAL
from .violations import Location, Violation

CODES = {
    "trace-format": "macq's reader rejects the file (its message says why)",
    "trace-missing-problem": "the trace does not name its problem id",
    "trace-unknown-problem": "the trace's problem id is not listed in dataset.json",
    "trace-missing-states": "a Partial or Noisy trace has no states",
    "trace-unexpected-states": "an Action-only trace has states",
    "trace-wrong-state-form": "Noisy states are not full, or Partial states are not partial",
    "trace-too-long": "the trace has more than max_trace_length actions",
}
"""Every violation code ``check_trace`` can emit."""


def check_trace(
    path: str | PathLike,
    shell: Domain,
    sub_track: str,
    problems: Iterable[str],
    max_trace_length: int,
) -> list[Violation]:
    """Check one trace file against the shell and the dataset's facts.

    ``shell`` is the parsed domain shell. ``sub_track``, ``problems`` and
    ``max_trace_length`` are the ``dataset.json`` facts; ``sub_track`` must be
    a fixed-trace sub-track. Every violation is reported: the competition rules
    are checked even when macq rejects the file, as long as it holds a JSON
    object.
    """
    if sub_track not in FIXED_TRACE_SUB_TRACKS:
        raise ValueError(f"{sub_track!r} is not a fixed-trace sub-track")
    file = str(path)
    violations = []
    try:
        read_trace(path, shell)
    except InvalidTraceFile as e:
        violations.append(Violation("trace-format", str(e), Location(file=file)))

    data = load_object(path)
    if data is not None:
        violations += _problem_rules(data, set(problems), file)
        violations += _state_rules(data, sub_track, file)
        violations += _length_rule(data, max_trace_length, file)
    return violations


def _problem_rules(data: dict, problems: set[str], file: str) -> list[Violation]:
    if "problem" not in data:
        return [
            Violation(
                "trace-missing-problem",
                "the trace does not name its problem id",
                Location(file=file, json_path=pointer()),
            )
        ]
    problem = data["problem"]
    if isinstance(problem, str) and problem not in problems:
        return [
            Violation(
                "trace-unknown-problem",
                f"problem id {problem!r} is not listed in dataset.json",
                Location(file=file, json_path=pointer("problem")),
            )
        ]
    return []


def _state_rules(data: dict, sub_track: str, file: str) -> list[Violation]:
    if sub_track == ACTION_ONLY:
        if "states" in data:
            return [
                Violation(
                    "trace-unexpected-states",
                    "an Action-only trace has no states",
                    Location(file=file, json_path=pointer("states")),
                )
            ]
        return []
    if "states" not in data:
        return [
            Violation(
                "trace-missing-states",
                f"a {sub_track} trace must have states",
                Location(file=file, json_path=pointer()),
            )
        ]
    states = data["states"]
    if not isinstance(states, list):
        return []  # macq reports it
    want_unknown = sub_track == PARTIAL
    for i, state in enumerate(states):
        if isinstance(state, dict) and ("unknown" in state) != want_unknown:
            form = "partial" if want_unknown else "full"
            return [
                Violation(
                    "trace-wrong-state-form",
                    f"{sub_track} states must be {form}"
                    + ("; list unknown even when empty" if want_unknown else ""),
                    Location(file=file, json_path=pointer("states", i)),
                )
            ]
    return []


def _length_rule(data: dict, max_trace_length: int, file: str) -> list[Violation]:
    actions = data.get("actions")
    if isinstance(actions, list) and len(actions) > max_trace_length:
        return [
            Violation(
                "trace-too-long",
                f"the trace has {len(actions)} actions; "
                f"at most {max_trace_length} are allowed",
                Location(file=file, json_path=pointer("actions")),
            )
        ]
    return []
