"""The held-out problem directory check: ``check_heldout(dir)``.

A held-out directory holds ``domain.pddl`` (the reference domain; the shell is
derived from it) and ``problems/<name>.pddl``, with ``<name>`` matching
``[a-z0-9-]+``. Solvability and difficulty are not checked here; they belong
to the dataset recipe.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from pddl.core import Domain, Problem
from pddl.logic.base import And
from pddl.logic.predicates import Predicate

from . import domain_check, sexpr
from .domain_check import check_domain
from .names import ascii_fold
from .pddl_parse import parse_domain, parse_problem
from .pddl_text import non_ascii_names, replace_non_ascii, typed_list_names
from .shell import ShellError, shell
from .subtracks import NOISY
from .violations import Location, Violation

PROBLEM_FILE_NAME = re.compile(r"[a-z0-9-]+\.pddl")
"""A problem file's name: ``<name>.pddl``, with ``<name>`` matching ``[a-z0-9-]+``."""

CODES = {
    # The reference's failures of the syntax check against its own shell keep
    # check_domain's codes, located in the reference domain.pddl.
    **{k: v for k, v in domain_check.CODES.items() if k != "shell-parse-error"},
    "missing-domain": "the directory has no domain.pddl",
    "missing-problems": "the directory has no problems/ directory, or it holds no problems",
    "problem-file-name": (
        "an entry of problems/ is not a file named <name>.pddl, with <name>"
        " matching [a-z0-9-]+"
    ),
    "reference-parse-error": "the pinned pddl library cannot parse the reference domain",
    "problem-parse-error": (
        "the pinned pddl library cannot parse a problem, or it does not fit the"
        " reference domain (such as an object of an unknown type)"
    ),
    "problem-domain-mismatch": (
        "a problem's :domain is not the reference domain's name, case included"
    ),
    "redeclared-constant": "a problem's :objects declares a shell constant again",
    "object-name-clash": (
        "a problem's object name is a shell name (the domain, a type, constant,"
        " predicate or action), ignoring case"
    ),
    "non-ascii-name": (
        "a name in the reference domain or a problem contains a character that is not ASCII"
    ),
    "problem-unknown-object": (
        "a problem's :init or :goal names an object that is neither a constant of the"
        " shell nor declared in its :objects, ignoring case"
    ),
    "missing-goal": "a problem has no goal, or an empty one such as (:goal (and))",
    "goal-outside-fragment": (
        "a problem's goal is not an atom or a conjunction of atoms (no `not`, `=`"
        " or other connectives)"
    ),
}


def check_heldout(directory: str | os.PathLike) -> list[Violation]:
    """Check a held-out problem directory; every violation is returned at once.

    Invalid input never raises.
    """
    root = Path(directory)
    domain_path = root / "domain.pddl"
    problems_dir = root / "problems"
    violations: list[Violation] = []
    if not domain_path.is_file():
        violations.append(
            Violation("missing-domain", "there is no domain.pddl", Location(file=str(domain_path)))
        )
    reference = None
    if domain_path.is_file():
        violations += reference_violations(domain_path)
        reference = parse_reference(domain_path)
    entries = sorted(problems_dir.iterdir()) if problems_dir.is_dir() else []
    if not entries:
        violations.append(
            Violation(
                "missing-problems",
                "there is no problems/ directory, or it is empty",
                Location(file=str(problems_dir)),
            )
        )
    for entry in entries:
        if not (entry.is_file() and PROBLEM_FILE_NAME.fullmatch(entry.name)):
            violations.append(
                Violation(
                    "problem-file-name",
                    f"{entry.name!r} is not a problem file named <name>.pddl,"
                    " with <name> matching [a-z0-9-]+",
                    Location(file=str(entry)),
                )
            )
        if entry.is_file() and entry.suffix == ".pddl":
            violations += check_problem(entry, reference)[1]
    return violations


def reference_violations(path: Path, sub_track: str = NOISY) -> list[Violation]:
    """The reference checked against its own shell for ``sub_track``.

    The held-out check uses the Noisy shell: any sub-track but Action-only
    has the same shell, and Action-only drops the predicates.
    """
    text = _read(path)
    try:
        reference_shell = shell(text, sub_track)
    except ShellError as e:
        return [
            Violation("reference-parse-error", v.message, Location(file=str(path)))
            for v in e.violations
        ]
    return [
        Violation(v.code, v.message, Location(file=str(path), line=v.location and v.location.line))
        for v in check_domain(text, reference_shell)
    ]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _first_line(e: Exception) -> str:
    lines = str(e).strip().splitlines()
    return lines[0] if lines else type(e).__name__


def parse_reference(path: Path) -> Domain | None:
    """The parsed reference domain, or ``None`` if pddl can't parse it."""
    try:
        return parse_domain(_read(path))
    except Exception:  # pddl raises many kinds of errors; reported already
        return None


def check_problem(
    path: Path, reference: Domain | None, objects: bool = True
) -> tuple[Problem | None, list[Violation]]:
    """The checks of one problem file. ``reference`` is ``None`` if it didn't parse.

    Gives the parsed problem (``None`` if pddl can't parse it) and the
    violations. ``objects=False`` skips the checks of the declared objects,
    for a caller that allows none at all.
    """
    where = Location(file=str(path))
    text = _read(path)
    non_ascii = non_ascii_names(text)
    violations = [
        Violation(
            "non-ascii-name",
            f"{a.text!r} is not an ASCII name",
            Location(file=str(path), line=a.line),
        )
        for a in non_ascii
    ]
    if reference is not None and objects:
        violations += _object_violations(declared_objects(text), reference, str(path))
    if reference is not None:
        violations += _unknown_object_violations(
            text, reference, str(path), declared_objects(text) if objects else []
        )
    parsable = replace_non_ascii(text, [a.text for a in non_ascii])
    if _has_no_goal(text):
        violations.append(Violation("missing-goal", "the problem has no goal", where))
        parsable = _with_empty_goal(parsable)
    try:
        # pddl rejects non-ASCII names and a missing goal outright; they are
        # reported above, so parse a repaired copy to check everything else.
        problem = parse_problem(parsable)
    except Exception as e:  # pddl raises many kinds of errors
        return None, violations + [parse_error(e, where)]
    violations += _goal_violations(problem, where)
    if reference is None:
        return problem, violations
    if str(problem.domain_name) != str(reference.name):
        violations.append(
            Violation(
                "problem-domain-mismatch",
                f"the problem's :domain is {str(problem.domain_name)!r},"
                f" not {str(reference.name)!r}",
                where,
            )
        )
    # pddl's own check also compares the domain names (ignoring case); that
    # is reported above, so check a copy that names the reference.
    renamed = Problem(
        problem.name,
        domain_name=reference.name,
        requirements=problem.requirements,
        objects=problem.objects,
        init=problem.init,
        goal=problem.goal,
    )
    try:
        renamed.check(reference)
    except Exception as e:  # pddl raises many kinds of errors
        violations.append(parse_error(e, where))
    return problem, violations


def _goal_violations(problem: Problem, where: Location) -> list[Violation]:
    goal = problem.goal
    atoms = goal.operands if isinstance(goal, And) else (goal,)
    if all(isinstance(a, Predicate) for a in atoms):
        return []
    return [
        Violation(
            "goal-outside-fragment",
            "the goal is not an atom or a conjunction of atoms",
            where,
        )
    ]


def parse_error(e: Exception, where: Location) -> Violation:
    """A ``problem-parse-error`` for the pddl error ``e``."""
    return Violation(
        "problem-parse-error",
        f"pddl cannot parse the problem against the reference: {_first_line(e)}",
        where,
    )


def _sections(text: str) -> list[sexpr.List]:
    """The ``(:...)`` sections of a problem, or none if it isn't shaped like one."""
    try:
        top = sexpr.read(text)
    except sexpr.Unbalanced:
        return []
    if len(top) != 1 or not isinstance(top[0], sexpr.List) or top[0].head != "define":
        return []
    return [
        item
        for item in top[0].items[1:]
        if isinstance(item, sexpr.List) and (item.head or "").startswith(":")
    ]


def declared_objects(text: str) -> list[sexpr.Atom]:
    """The object names a problem declares, as written."""
    return [
        name
        for s in _sections(text)
        if s.head == ":objects"
        for name in typed_list_names(s, 1)
    ]


def _object_violations(
    objects: list[sexpr.Atom], reference: Domain, file: str
) -> list[Violation]:
    constants = {str(c.name) for c in reference.constants}
    shell_names = {ascii_fold(n): n for n in _shell_names(reference)}
    violations = []
    for obj in objects:
        where = Location(file=file, line=obj.line)
        if obj.text in constants:
            violations.append(
                Violation(
                    "redeclared-constant",
                    f"{obj.text!r} is a shell constant and must not be declared again",
                    where,
                )
            )
        elif ascii_fold(obj.text) in shell_names:
            violations.append(
                Violation(
                    "object-name-clash",
                    f"object {obj.text!r} is the shell name"
                    f" {shell_names[ascii_fold(obj.text)]!r}, ignoring case",
                    where,
                )
            )
    return violations


def _unknown_object_violations(
    text: str, reference: Domain, file: str, declared: list[sexpr.Atom]
) -> list[Violation]:
    """One violation per name of :init and :goal that nothing declares, at its first use."""
    known = {str(c.name).lower() for c in reference.constants}
    known |= {a.text.lower() for a in declared}
    violations = []
    for section in _sections(text):
        if section.head not in (":init", ":goal"):
            continue
        for expr in sexpr.walk(section):
            if not isinstance(expr, sexpr.List) or expr is section or expr.head is None:
                continue
            for arg in expr.items[1:]:
                if not isinstance(arg, sexpr.Atom) or arg.text.startswith("?"):
                    continue
                if arg.text.lower() in known or _is_number(arg.text):
                    continue
                known.add(arg.text.lower())
                violations.append(
                    Violation(
                        "problem-unknown-object",
                        f"{arg.text!r} is neither a constant of the shell nor a declared object",
                        Location(file=file, line=arg.line),
                    )
                )
    return violations


def _is_number(token: str) -> bool:
    try:
        float(token)
    except ValueError:
        return False
    return True


def _shell_names(reference: Domain) -> list[str]:
    """Every name the shell declares: the domain, types, constants, predicates
    and actions (the shell has the reference's names)."""
    types = [str(t) for pair in reference.types.items() for t in pair if t is not None]
    return [
        str(reference.name),
        *types,
        *(str(c.name) for c in reference.constants),
        *(str(p.name) for p in reference.predicates),
        *(str(a.name) for a in reference.actions),
    ]


def _has_no_goal(text: str) -> bool:
    """Whether a problem-shaped ``text`` has no goal, or only empty ones."""
    sections = _sections(text)
    if not sections:
        return False  # not shaped like a problem: the parse reports it
    return all(
        len(goal.items) == 1
        or (
            len(goal.items) == 2
            and isinstance(goal.items[1], sexpr.List)
            and goal.items[1].head in (None, "and")
            and len(goal.items[1].items) <= 1
        )
        for goal in sections
        if goal.head == ":goal"
    )


_EMPTY_GOAL = re.compile(r"\(\s*:goal\s*(\(\s*(and\s*)?\)\s*)?\)", re.IGNORECASE)


def _with_empty_goal(text: str) -> str:
    """``text`` with its empty goals, if any, replaced by one ``(:goal (and))``
    at the end, which pddl accepts."""
    text = _EMPTY_GOAL.sub("", text).rstrip()
    if text.endswith(")"):
        text = text[:-1] + " (:goal (and)))"
    return text
