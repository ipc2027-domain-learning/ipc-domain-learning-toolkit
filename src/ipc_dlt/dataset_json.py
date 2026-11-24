"""``dataset.json``: the sub-track, the problem ids and the conditions.

The keys, in this order and no others:

- every sub-track: ``format_version`` (1), ``sub_track``, ``problems``;
- Partial adds ``hide_rate`` and Noisy adds ``flip_rate``, each a number in
  [0, 1);
- Noisy then adds ``flip_mode`` (``"auto"`` or ``"fixed"``: whether the
  organizers' recipe let the toolkit choose the rate) and ``flip_target`` (with
  ``auto``, the number of atoms flipped per state, a positive integer; with
  ``fixed``, null);
- Partial, Noisy and Action-only add ``max_trace_length``, a non-negative
  integer.

``problems`` is sorted by code point without repeats, and each id matches
``p[0-9]{2,}``. The file is written canonically (see ``canonical_json``). The
checks across files (such as every listed id being used) are the dataset
directory's.
"""

from __future__ import annotations

import math
import re
from os import PathLike

from . import canonical_json, json_schema
from .json_schema import is_int, is_number
from .subtracks import FIXED_TRACE_SUB_TRACKS, NOISY, PARTIAL, SUB_TRACKS
from .violations import Location, Violation

FORMAT_VERSIONS = (1,)
COMMON_KEYS = ("format_version", "sub_track", "problems")
RATE_KEYS = {PARTIAL: "hide_rate", NOISY: "flip_rate"}
FLIP_KEYS = ("flip_mode", "flip_target")
FLIP_MODES = ("auto", "fixed")
ALL_KEYS = (*COMMON_KEYS, *RATE_KEYS.values(), *FLIP_KEYS, "max_trace_length")
PROBLEM_ID_PATTERN = re.compile(r"p[0-9]{2,}")

CODES: dict[str, str] = {
    **canonical_json.CODES,
    **json_schema.CODES,
    "unknown-sub-track": "sub_track isn't online, partial, noisy or action-only",
    "invalid-problems": "problems isn't a list of strings",
    "invalid-problem-id": "a problem id doesn't match p[0-9]{2,}",
    "problems-not-sorted": "problems isn't sorted by code point",
    "duplicate-problem-id": "a problem id is listed more than once",
    "invalid-rate": "hide_rate or flip_rate isn't a number in [0, 1)",
    "invalid-flip-mode": "flip_mode isn't auto or fixed",
    "invalid-flip-target": (
        "flip_target isn't a positive integer (with flip_mode auto) or null (with"
        " flip_mode fixed)"
    ),
    "invalid-max-trace-length": "max_trace_length isn't a non-negative integer",
}


def keys_for(sub_track: str) -> tuple[str, ...]:
    """The keys of ``dataset.json`` in ``sub_track``, in order."""
    keys = list(COMMON_KEYS)
    if sub_track in RATE_KEYS:
        keys.append(RATE_KEYS[sub_track])
    if sub_track == NOISY:
        keys += FLIP_KEYS
    if sub_track in FIXED_TRACE_SUB_TRACKS:
        keys.append("max_trace_length")
    return tuple(keys)


def check_dataset_json(path: str | PathLike) -> list[Violation]:
    """Check a ``dataset.json`` file against its schema and serialization."""
    file = str(path)
    data, violations = canonical_json.read(path)
    if data is None:
        return violations
    sub_track = data.get("sub_track") if isinstance(data, dict) else None
    known = isinstance(sub_track, str) and sub_track in SUB_TRACKS
    if known:
        violations += json_schema.check_keys(data, keys_for(sub_track), file)
    else:
        violations += json_schema.check_keys(data, COMMON_KEYS, file, allowed=ALL_KEYS)
    if not isinstance(data, dict):
        return violations

    violations += json_schema.check_format_version(data, FORMAT_VERSIONS, file)
    if "sub_track" in data and not known:
        violations.append(
            Violation(
                "unknown-sub-track",
                f"has sub_track {sub_track!r}, not one of {', '.join(SUB_TRACKS)}",
                Location(file, json_path="/sub_track"),
            )
        )
    if "problems" in data:
        violations += _check_problems(data["problems"], file)
    for key in RATE_KEYS.values():
        if key in data and not _is_rate(data[key]):
            violations.append(
                Violation(
                    "invalid-rate",
                    f"has {key} {data[key]!r}, not a number in [0, 1)",
                    Location(file, json_path=f"/{key}"),
                )
            )
    violations += _check_flip(data, file)
    if "max_trace_length" in data:
        value = data["max_trace_length"]
        if not (is_int(value) and value >= 0):
            violations.append(
                Violation(
                    "invalid-max-trace-length",
                    f"has max_trace_length {value!r}, not a non-negative integer",
                    Location(file, json_path="/max_trace_length"),
                )
            )
    return violations


def _check_flip(data: dict, file: str) -> list[Violation]:
    mode = data.get("flip_mode")
    if "flip_mode" in data and mode not in FLIP_MODES:
        return [
            Violation(
                "invalid-flip-mode",
                f"has flip_mode {mode!r}, not auto or fixed",
                Location(file, json_path="/flip_mode"),
            )
        ]
    if "flip_target" not in data or mode not in FLIP_MODES:
        return []
    target = data["flip_target"]
    if mode == "auto" and not (is_int(target) and target >= 1):
        expected = "a positive integer"
    elif mode == "fixed" and target is not None:
        expected = "null"
    else:
        return []
    return [
        Violation(
            "invalid-flip-target",
            f"has flip_target {target!r} with flip_mode {mode}, not {expected}",
            Location(file, json_path="/flip_target"),
        )
    ]


def _is_rate(value: object) -> bool:
    return is_number(value) and math.isfinite(value) and 0 <= value < 1


def _check_problems(problems: object, file: str) -> list[Violation]:
    if not isinstance(problems, list) or not all(isinstance(p, str) for p in problems):
        return [
            Violation(
                "invalid-problems",
                "must give problems as a list of strings",
                Location(file, json_path="/problems"),
            )
        ]
    violations = [
        Violation(
            "invalid-problem-id",
            f"has problem id {problem!r}, which doesn't match "
            f"{PROBLEM_ID_PATTERN.pattern}",
            Location(file, json_path=f"/problems/{i}"),
        )
        for i, problem in enumerate(problems)
        if not PROBLEM_ID_PATTERN.fullmatch(problem)
    ]
    seen: set[str] = set()
    for i, problem in enumerate(problems):
        if problem in seen:
            violations.append(
                Violation(
                    "duplicate-problem-id",
                    f"lists the problem id {problem!r} more than once",
                    Location(file, json_path=f"/problems/{i}"),
                )
            )
        seen.add(problem)
    if any(a > b for a, b in zip(problems, problems[1:])):
        violations.append(
            Violation(
                "problems-not-sorted",
                "must list problems sorted by code point",
                Location(file, json_path="/problems"),
            )
        )
    return violations
