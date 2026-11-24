"""The dataset directory: ``check_dataset(dir)``.

A dataset directory holds exactly:

- the domain shell as ``domain.pddl``, which must pass the syntax check
  against itself, and be a shell for the dataset's sub-track: ``:requirements``
  exactly the fragment, no action with a precondition or an effect, and no
  ``:predicates`` section in Action-only, one in every other sub-track;
- ``dataset.json``;
- in the fixed-trace sub-tracks (Partial, Noisy and Action-only) only,
  ``traces/``, holding only ``NNNN.json`` files: exactly four digits, numbered
  from ``0000`` without gaps. Each is checked by ``check_trace`` against the
  shell and the ``dataset.json`` facts.

Across files, ``dataset.json`` must list at least one problem id and, in the
fixed-trace sub-tracks, every listed id must be used by at least one trace.

A ``run.json`` belongs to a run, not to a dataset: it is ignored if present
(``check_input_dir`` checks it).

The checks that need the sub-track (the layout of ``traces/``,
the shell's form) run only once ``dataset.json`` names a known one; the
trace checks also need its ``problems`` and ``max_trace_length`` to be usable.
"""

from __future__ import annotations

import re
from os import PathLike
from pathlib import Path

from . import dataset_json, domain_check, traces
from .dataset_json import check_dataset_json
from .domain_check import (
    action_part,
    check_domain,
    declared_requirements,
    is_action_only_shell,
)
from .json_schema import is_int, load_object
from .pddl_parse import parse_domain
from .shell import FRAGMENT_REQUIREMENTS
from .subtracks import ACTION_ONLY, FIXED_TRACE_SUB_TRACKS, ONLINE, SUB_TRACKS
from .traces import check_trace
from .violations import Location, Violation

SHELL = "domain.pddl"
DATASET_JSON = "dataset.json"
RUN_JSON = "run.json"
TRACES = "traces"
FILES = (SHELL, DATASET_JSON)
TRACE_NAME = re.compile(r"[0-9]{4}\.json")

_OWN_CODES = {
    "not-a-directory": "the dataset path isn't a directory",
    "missing-file": "a required file is missing or isn't a regular file",
    "missing-traces": "a Partial, Noisy or Action-only dataset has no traces/ directory",
    "unexpected-traces": "an Online dataset has a traces/ entry",
    "unexpected-entry": "the directory holds something other than the dataset's files",
    "invalid-trace-name": "an entry in traces/ isn't a file named NNNN.json (four digits)",
    "trace-numbering-gap": "a trace number is missing: traces are numbered from 0000 without gaps",
    "shell-wrong-sub-track": (
        "the shell has a :predicates section in Action-only, or none in another sub-track"
    ),
    "shell-wrong-requirements": (
        "the shell's :requirements aren't exactly :strips :typing"
    ),
    "shell-action-has-body": "an action in the shell has a precondition or an effect",
    "no-problems": "dataset.json lists no problem ids",
    "unused-problem": "(fixed-trace sub-tracks) a listed problem id is used by no trace",
}

CODES: dict[str, str] = {
    **{k: v for k, v in domain_check.CODES.items() if k != "shell-parse-error"},
    **dataset_json.CODES,
    **traces.CODES,
    **_OWN_CODES,
}
"""Every violation code ``check_dataset`` can emit."""


def check_dataset(directory: str | PathLike) -> list[Violation]:
    """Check a dataset directory: every file, and their consistency.

    Every violation is returned at once; invalid input never raises.
    """
    root = Path(directory)
    if not root.is_dir():
        return [_at(root, "not-a-directory", "isn't a directory")]
    violations = [
        _at(root / name, "missing-file", f"the dataset has no {name} file")
        for name in FILES
        if not (root / name).is_file()
    ]
    has = {name: (root / name).is_file() for name in FILES}
    if has[SHELL]:
        violations += _shell_violations(root / SHELL)

    facts: dict = {}
    if has[DATASET_JSON]:
        violations += check_dataset_json(root / DATASET_JSON)
        facts = load_object(root / DATASET_JSON) or {}
    sub_track = facts.get("sub_track")
    known = isinstance(sub_track, str) and sub_track in SUB_TRACKS
    problems = facts.get("problems")
    if not isinstance(problems, list) or not all(isinstance(p, str) for p in problems):
        problems = None

    violations += _layout_violations(root, sub_track if known else None)
    if not known:
        return violations
    if has[SHELL]:
        violations += _shell_form_violations(root / SHELL, sub_track)
    if problems == []:
        violations.append(
            _at(root / DATASET_JSON, "no-problems", "lists no problem ids", "/problems")
        )
    if sub_track in FIXED_TRACE_SUB_TRACKS:
        violations += _trace_violations(root, sub_track, problems, facts, has[SHELL])
    return violations


def _at(path: Path, code: str, message: str, json_path: str | None = None) -> Violation:
    return Violation(code, message, Location(file=str(path), json_path=json_path))


def _shell_violations(path: Path) -> list[Violation]:
    """A shell is valid if it passes the syntax check against itself."""
    return [v for v in check_domain(path, path) if v.code != "shell-parse-error"]


_PART = {":precondition": "a precondition", ":effect": "an effect"}


def _shell_form_violations(path: Path, sub_track: str) -> list[Violation]:
    """The shell's own form: what a shell has beyond being a valid domain."""
    parsed = domain_check.parse(path)
    if parsed.sections is None:
        return []  # check_domain reports why
    violations = []
    if is_action_only_shell(parsed) != (sub_track == ACTION_ONLY):
        has = "has a" if sub_track == ACTION_ONLY else "has no"
        violations.append(
            _at(path, "shell-wrong-sub-track",
                f"{has} :predicates section, which is wrong for {sub_track}")
        )
    declared = [a.text.lower() for a in declared_requirements(parsed)]
    fragment = [str(r) for r in FRAGMENT_REQUIREMENTS]
    if sorted(declared) != sorted(fragment):
        violations.append(
            _at(path, "shell-wrong-requirements",
                f"declares {' '.join(declared) or 'no requirements'}; "
                f"a shell declares exactly {' '.join(fragment)}")
        )
    for action in parsed.sections_named(":action"):
        for key in (":precondition", ":effect"):
            if action_part(action, key) is not None:
                name = action.items[1].text if len(action.items) > 1 else "?"
                violations.append(Violation(
                    "shell-action-has-body",
                    f"action {parsed.display(name)} has {_PART[key]}; a shell's actions have none",
                    Location(file=str(path), line=action.line),
                ))
                break
    return violations


def _layout_violations(root: Path, sub_track: str | None) -> list[Violation]:
    """Entries other than the dataset's files, and ``traces/`` for the sub-track.

    With no known sub-track, ``traces/`` is neither required nor rejected.
    """
    violations = [
        _at(entry, "unexpected-entry", f"{entry.name} isn't part of a dataset")
        for entry in sorted(root.iterdir())
        if entry.name not in (*FILES, RUN_JSON, TRACES)
    ]
    traces_path = root / TRACES
    if sub_track == ONLINE and (traces_path.exists() or traces_path.is_symlink()):
        violations.append(
            _at(traces_path, "unexpected-traces", "an Online dataset has no traces/")
        )
    elif sub_track in FIXED_TRACE_SUB_TRACKS:
        if not traces_path.is_dir():
            violations.append(
                _at(traces_path, "missing-traces",
                    f"a {sub_track} dataset has a traces/ directory")
            )
        else:
            violations += _trace_name_violations(traces_path)
    return violations


def _trace_files(traces_path: Path) -> list[Path]:
    """The well-named trace files in ``traces/``, in order."""
    if not traces_path.is_dir():
        return []
    return sorted(
        p for p in traces_path.iterdir() if TRACE_NAME.fullmatch(p.name) and p.is_file()
    )


def _trace_name_violations(traces_path: Path) -> list[Violation]:
    violations = [
        _at(entry, "invalid-trace-name",
            f"{entry.name} isn't a trace file named NNNN.json (four digits)")
        for entry in sorted(traces_path.iterdir())
        if not (TRACE_NAME.fullmatch(entry.name) and entry.is_file())
    ]
    numbers = {int(p.name[:4]) for p in _trace_files(traces_path)}
    violations += [
        _at(traces_path / f"{n:04d}.json", "trace-numbering-gap",
            f"{n:04d}.json is missing; traces are numbered from 0000 without gaps")
        for n in range(max(numbers, default=-1) + 1)
        if n not in numbers
    ]
    return violations


def _trace_violations(
    root: Path, sub_track: str, problems: list[str] | None, facts: dict, has_shell: bool
) -> list[Violation]:
    max_length = facts.get("max_trace_length")
    shell = _parse_shell(root / SHELL) if has_shell else None
    if shell is None or problems is None or not (is_int(max_length) and max_length >= 0):
        return []  # the shell's or dataset.json's own violations say why
    violations = []
    used = set()
    for path in _trace_files(root / TRACES):
        violations += check_trace(path, shell, sub_track, problems, max_length)
        data = load_object(path)
        if data is not None and isinstance(data.get("problem"), str):
            used.add(data["problem"])
    seen = set()
    for i, problem in enumerate(problems):
        if problem not in used and problem not in seen:
            violations.append(
                _at(root / DATASET_JSON, "unused-problem",
                    f"problem id {problem!r} is used by no trace", f"/problems/{i}")
            )
        seen.add(problem)
    return violations


def _parse_shell(path: Path):
    try:
        return parse_domain(path.read_text(encoding="utf-8"))
    except Exception:  # pddl raises many kinds of errors; check_domain reports them
        return None

