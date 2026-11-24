"""The dataset recipe, ``recipe.json`` (format 1), and its rules.

Written and read like ``dataset.json``: canonical serialization, keys in the
order of ``KEYS``. The schema is closed, and every key but ``format_version``
is optional:

- ``problems``, ``online_problems``, ``heldout``: lists of stems, without
  repeats. ``problems`` defaults to every stem in ``problems/``, sorted;
  ``online_problems`` to ``problems``; ``heldout`` to every stem in
  ``heldout/``, sorted;
- ``traces_per_problem``, ``max_trace_length``, ``action_budget``: positive
  integers. The first two default to the defaults module's values, the budget
  to its rule;
- ``hide_rate``: a number in [0, 1); ``flip_rate``: one, or ``"auto"``;
- ``sub_tracks``: a non-empty list of sub-track tokens, without repeats.

Keys that don't apply to the chosen ``sub_tracks`` are allowed and ignored,
but their values are still checked. The rules against the directory (every
listed file exists, every file is listed, no held-out stem is a dataset or
Online stem), the caps and the minimum counts are checked here too, because
they need the resolved lists. Every number comes from ``defaults``.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import canonical_json, json_schema
from ..json_schema import is_int, is_number, pointer
from ..subtracks import SUB_TRACKS
from ..violations import Location, Violation
from . import defaults

FORMAT_VERSIONS = (1,)
KEYS = (
    "format_version",
    "problems",
    "online_problems",
    "heldout",
    "traces_per_problem",
    "max_trace_length",
    "hide_rate",
    "flip_rate",
    "action_budget",
    "sub_tracks",
)
"""Every key of ``recipe.json``, in the required order."""

STEM_PATTERN = re.compile(r"[a-z0-9-]+")
"""A problem file's stem: its name without ``.pddl``."""

AUTO = "auto"
"""The ``flip_rate`` that generation resolves from the walks."""

CODES: dict[str, str] = {
    "invalid-json": canonical_json.CODES["invalid-json"],
    "not-canonical": canonical_json.CODES["not-canonical"],
    "not-an-object": json_schema.CODES["not-an-object"],
    "missing-key": json_schema.CODES["missing-key"],
    "key-order": json_schema.CODES["key-order"],
    "unsupported-format-version": json_schema.CODES["unsupported-format-version"],
    "recipe-unknown-key": "recipe.json has a key the recipe format doesn't define",
    "recipe-bad-value": "a recipe value has the wrong type or range, or a list repeats an entry",
    "recipe-over-cap": (
        "max_trace_length, or traces_per_problem × |problems| × max_trace_length,"
        " is over its published cap"
    ),
    "bad-problem-stem": "a problem stem (a file name without .pddl, or a listed stem) doesn't match [a-z0-9-]+",
    "missing-problem-file": "a listed stem has no file in problems/ or heldout/",
    "unlisted-problem-file": (
        "a file in problems/ is named by neither problems nor online_problems,"
        " or a file in heldout/ isn't named by heldout"
    ),
    "heldout-stem-clash": "a held-out stem is also a dataset or Online problem stem",
    "too-few-problems": "fewer dataset problems are listed than the minimum",
    "too-few-heldout": "fewer held-out problems are listed than the minimum",
}
"""Every violation code ``read_recipe`` can give."""


@dataclass(frozen=True)
class Recipe:
    """A checked recipe with every default filled in.

    ``flip_rate`` may still be ``"auto"``; generation resolves it.
    """

    problems: tuple[str, ...]
    online_problems: tuple[str, ...]
    heldout: tuple[str, ...]
    traces_per_problem: int
    max_trace_length: int
    hide_rate: float
    flip_rate: float | str
    action_budget: int
    sub_tracks: tuple[str, ...]


def read_recipe(
    path: Path,
    problem_files: Mapping[str, Path],
    heldout_files: Mapping[str, Path],
) -> tuple[Recipe | None, list[Violation]]:
    """Read and resolve ``recipe.json`` against the files on disk.

    ``problem_files`` and ``heldout_files`` map each well-formed stem in
    ``problems/`` and ``heldout/`` to its file. Returns the recipe (``None``
    unless there are no violations) and every violation found.
    """
    values, violations = resolve_recipe(path, problem_files, heldout_files)
    if violations:
        return None, violations
    return Recipe(**values), []


def resolve_recipe(
    path: Path,
    problem_files: Mapping[str, Path],
    heldout_files: Mapping[str, Path],
) -> tuple[dict[str, Any], list[Violation]]:
    """Like ``read_recipe``, but resolve as much as the recipe allows.

    Gives every ``Recipe`` field whose value is known to be valid (defaults
    filled in), even when other fields are faulty, and every violation. A
    field is missing when its value is faulty, or depends on one that is.
    Later checks use this to go on with the lists the recipe does give.
    """
    reader = _Reader(path, problem_files, heldout_files)
    reader.run()
    return reader.values, reader.violations


class _Reader:
    """One reading of a recipe. ``values`` holds every value known to be valid."""

    def __init__(self, path, problem_files, heldout_files):
        self.path = path
        self.file = str(path)
        self.problem_files = problem_files
        self.heldout_files = heldout_files
        self.data: dict[str, Any] = {}
        self.values: dict[str, Any] = {}
        self.violations: list[Violation] = []

    def report(self, code: str, message: str, *parts: object, file: str | None = None):
        location = (
            Location(file=file) if file is not None
            else Location(self.file, json_path=pointer(*parts))
        )
        self.violations.append(Violation(code, message, location))

    def run(self) -> None:
        data, self.violations = canonical_json.read(self.path)
        if data is None:
            return
        if not isinstance(data, dict):
            self.report("not-an-object", "must hold a JSON object")
            return
        self.data = data
        self._check_keys()
        self._read_lists()
        self._read_numbers()
        self._read_sub_tracks()
        self._check_files()
        self._check_caps()
        self._check_minimums()
        self._resolve_budget()

    # Schema ----------------------------------------------------------------

    def _check_keys(self) -> None:
        if "format_version" not in self.data:
            self.report("missing-key", "is missing the key 'format_version'")
        self.violations += json_schema.check_format_version(
            self.data, FORMAT_VERSIONS, self.file
        )
        for key in self.data:
            if key not in KEYS:
                self.report("recipe-unknown-key", f"has the unknown key {key!r}", key)
        present = [key for key in self.data if key in KEYS]
        if present != sorted(present, key=KEYS.index):
            self.report("key-order", f"must give its keys in the order {', '.join(KEYS)}")

    def _read_lists(self) -> None:
        defaults_ = {
            "problems": sorted(self.problem_files),
            "heldout": sorted(self.heldout_files),
        }
        for key in ("problems", "online_problems", "heldout"):
            if key not in self.data:
                if key in defaults_:
                    self.values[key] = tuple(defaults_[key])
                elif "problems" in self.values:
                    self.values[key] = self.values["problems"]
                continue
            stems = self.data[key]
            if not (isinstance(stems, list) and all(isinstance(s, str) for s in stems)):
                self.report("recipe-bad-value", f"{key} must be a list of stems", key)
                continue
            known = True
            for i, stem in enumerate(stems):
                if stem in stems[:i]:
                    self.report("recipe-bad-value", f"{key} lists {stem!r} more than once", key, i)
                    known = False
                if not STEM_PATTERN.fullmatch(stem):
                    self.report(
                        "bad-problem-stem",
                        f"{key} lists {stem!r}, which doesn't match {STEM_PATTERN.pattern}",
                        key, i,
                    )
            if known:
                self.values[key] = tuple(stems)

    def _read_numbers(self) -> None:
        for key, default in (
            ("traces_per_problem", defaults.TRACES_PER_PROBLEM),
            ("max_trace_length", defaults.MAX_TRACE_LENGTH),
        ):
            self._read(key, default, _is_positive_int, "a positive integer")
        self._read("hide_rate", defaults.HIDE_RATE, _is_rate, "a number in [0, 1)")
        self._read(
            "flip_rate", defaults.FLIP_RATE,
            lambda v: v == AUTO or _is_rate(v), f'a number in [0, 1) or "{AUTO}"',
        )
        if "action_budget" in self.data:
            self._read("action_budget", None, _is_positive_int, "a positive integer")

    def _read(self, key, default, valid, what) -> None:
        if key not in self.data:
            self.values[key] = default
        elif valid(self.data[key]):
            self.values[key] = self.data[key]
        else:
            self.report("recipe-bad-value", f"{key} must be {what}, not {self.data[key]!r}", key)

    def _read_sub_tracks(self) -> None:
        if "sub_tracks" not in self.data:
            self.values["sub_tracks"] = tuple(defaults.SUB_TRACKS)
            return
        tokens = self.data["sub_tracks"]
        if not (isinstance(tokens, list) and tokens):
            self.report("recipe-bad-value", "sub_tracks must be a non-empty list", "sub_tracks")
            return
        known = True
        for i, token in enumerate(tokens):
            if not (isinstance(token, str) and token in SUB_TRACKS):
                self.report(
                    "recipe-bad-value",
                    f"sub_tracks lists {token!r}, not one of {', '.join(SUB_TRACKS)}",
                    "sub_tracks", i,
                )
                known = False
            elif token in tokens[:i]:
                self.report(
                    "recipe-bad-value", f"sub_tracks lists {token!r} more than once",
                    "sub_tracks", i,
                )
                known = False
        if known:
            self.values["sub_tracks"] = tuple(tokens)

    # Rules -----------------------------------------------------------------

    def _check_files(self) -> None:
        for key, files in (
            ("problems", self.problem_files),
            ("online_problems", self.problem_files),
            ("heldout", self.heldout_files),
        ):
            if key in self.data and key in self.values:
                for i, stem in enumerate(self.values[key]):
                    if STEM_PATTERN.fullmatch(stem) and stem not in files:
                        directory = "heldout/" if key == "heldout" else "problems/"
                        self.report(
                            "missing-problem-file",
                            f"{key} lists {stem!r}, but {directory} has no {stem}.pddl",
                            key, i,
                        )
        moving = None
        if "problems" in self.values and "online_problems" in self.values:
            moving = {*self.values["problems"], *self.values["online_problems"]}
            for stem, path in self.problem_files.items():
                if stem not in moving:
                    self.report(
                        "unlisted-problem-file",
                        "is named by neither problems nor online_problems",
                        file=str(path),
                    )
        if "heldout" in self.values:
            heldout = self.values["heldout"]
            for stem, path in self.heldout_files.items():
                if stem not in heldout:
                    self.report("unlisted-problem-file", "is not named by heldout", file=str(path))
            if moving is not None:
                for i, stem in enumerate(heldout):
                    if stem in moving:
                        message = f"held-out stem {stem!r} is also a dataset or Online problem stem"
                        if stem in self.heldout_files:
                            self.report(
                                "heldout-stem-clash", message,
                                file=str(self.heldout_files[stem]),
                            )
                        else:
                            self.report("heldout-stem-clash", message, "heldout", i)

    def _check_caps(self) -> None:
        length = self.values.get("max_trace_length")
        if length is not None and length > defaults.CAP_MAX_TRACE_LENGTH:
            self.report(
                "recipe-over-cap",
                f"max_trace_length {length} is over the cap of "
                f"{defaults.CAP_MAX_TRACE_LENGTH}",
                "max_trace_length",
            )
        actions = self._actions_per_dataset()
        if actions is not None and actions > defaults.CAP_ACTIONS_PER_DATASET:
            self.report(
                "recipe-over-cap",
                f"traces_per_problem × |problems| × max_trace_length is {actions}, "
                f"over the cap of {defaults.CAP_ACTIONS_PER_DATASET} actions per dataset",
            )

    def _actions_per_dataset(self) -> int | None:
        try:
            return (
                self.values["traces_per_problem"]
                * len(self.values["problems"])
                * self.values["max_trace_length"]
            )
        except KeyError:
            return None

    def _check_minimums(self) -> None:
        for key, minimum, code, what in (
            ("problems", defaults.MIN_DATASET_PROBLEMS, "too-few-problems", "dataset"),
            ("heldout", defaults.MIN_HELDOUT_PROBLEMS, "too-few-heldout", "held-out"),
        ):
            if key in self.values and len(self.values[key]) < minimum:
                parts = (key,) if key in self.data else ()
                self.report(
                    code,
                    f"lists {len(self.values[key])} {what} problems; "
                    f"at least {minimum} are required",
                    *parts,
                )

    def _resolve_budget(self) -> None:
        if "action_budget" in self.data:
            return
        if all(k in self.values for k in ("traces_per_problem", "problems", "max_trace_length")):
            self.values["action_budget"] = defaults.action_budget(
                self.values["traces_per_problem"],
                len(self.values["problems"]),
                self.values["max_trace_length"],
            )


def _is_positive_int(value: object) -> bool:
    return is_int(value) and value > 0


def _is_rate(value: object) -> bool:
    return is_number(value) and math.isfinite(value) and 0 <= value < 1
