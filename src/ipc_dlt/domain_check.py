"""The learned domain model syntax check: ``check_domain(domain, shell)``.

A model is valid only if every rule holds; each failure is its own violation
with a stable code (see :data:`CODES`).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from pddl.core import Domain

from . import sexpr
from .names import ascii_fold, case_clashes, same_ignoring_case
from .pddl_parse import parse_domain
from .pddl_text import non_ascii_names, replace_non_ascii, typed_list_names
from .sexpr import Atom, List
from .violations import Location, Violation

CODES = {
    "parse-error": "the pinned pddl library cannot parse the domain",
    "shell-parse-error": "the pinned pddl library cannot parse the domain shell",
    "non-ascii-name": "a name contains a character that is not ASCII",
    "case-clash": "two names of the same kind differ only by case",
    "undeclared-requirement": "a feature is used but its requirement is not declared",
    "requirement-outside-fragment": (
        "a requirement other than :strips or :typing is declared"
    ),
    "negative-precondition": "a precondition uses `not`",
    "equality": "a precondition or effect uses `=`",
    "conditional-effect": "an effect uses `when`",
    "disjunction": "a precondition uses `or` or `imply`",
    "existential-quantifier": "a precondition uses `exists`",
    "universal-quantifier": "a precondition or effect uses `forall`",
    "derived-predicate": "the domain has a `:derived` section",
    "either-type": "a type is written as `(either ...)`",
    "outside-fragment": (
        "another construct outside the fragment, such as functions, numeric"
        " effects, durative actions or a negated compound effect"
    ),
    "domain-name-mismatch": "the domain name is not the shell's",
    "wrong-case": "a name is the shell's, but spelled with different case",
    "type-hierarchy-mismatch": (
        "a type is missing or extra, or has a different parent from the shell's"
    ),
    "missing-action": "a shell action is missing",
    "duplicate-action": "an action is declared more than once",
    "extra-action": "an action is not in the shell",
    "action-signature-mismatch": (
        "an action's parameters differ from the shell's in number, order or type"
    ),
    "duplicate-predicate": "a predicate is declared more than once",
    "extra-predicate": "a predicate is not in the shell (outside Action-only)",
    "predicate-signature-mismatch": (
        "a predicate's arguments differ from the shell's in number, order or type"
    ),
    "undeclared-predicate": "an action uses a predicate the domain does not declare",
    "predicate-use-mismatch": (
        "an action uses a predicate with the wrong number or types of arguments"
    ),
    "unknown-variable": "an action uses a variable that is not one of its parameters",
    "constant-in-action": "an action's precondition or effect names a constant",
    "constants-mismatch": (
        "the domain has a :constants section that is not an exact copy of the shell's"
    ),
    "predicate-name-clash": (
        "(Action-only, provisional) a predicate's name is an action, type or"
        " constant name of the shell, ignoring case"
    ),
}

STRIPS = ":strips"
TYPING = ":typing"
FRAGMENT_REQUIREMENTS = (STRIPS, TYPING)
"""The only requirements a learned domain model may declare, in the shell's order."""

_IMPLIED = {":adl": FRAGMENT_REQUIREMENTS}
"""Fragment requirements that a declared requirement implies."""


@dataclass(frozen=True)
class ParsedDomain:
    """A domain read for checking.

    ``domain`` is the ``pddl`` parse, or ``None`` if it failed. ``pddl``
    rejects some undeclared requirements (such as ``:equality``) and accepts
    others; the toolkit checks requirements itself. So when the domain only
    parses once every requirement is declared, ``domain`` is that parse, and
    its ``requirements`` are not the declared ones.
    """

    text: str
    file: str | None
    domain: Domain | None
    parse_error: str | None
    sections: list[List] | None
    """The ``(:...)`` sections inside ``(define ...)``, or ``None`` if the text
    is not shaped like a domain. Non-ASCII names in them (and in ``domain``)
    are replaced by ASCII placeholders, so the other checks still run."""
    non_ascii: list[Atom]
    """The first occurrence of each distinct non-ASCII name."""
    name: Atom | None = None
    """The domain's name, as written in ``(domain ...)``."""

    def location(self, line: int | None = None) -> Location | None:
        if self.file is None and line is None:
            return None
        return Location(file=self.file, line=line)

    def display(self, name: str) -> str:
        """``name`` as written, undoing the non-ASCII placeholders."""
        for i, a in enumerate(self.non_ascii, 1):
            if name.lstrip("?") == f"ipc-dlt-non-ascii-name-{i}":
                return a.text
        return name

    def sections_named(self, name: str) -> list[List]:
        return [s for s in self.sections or () if s.head == name]


def parse(source: str | os.PathLike) -> ParsedDomain:
    """Read and parse a domain without raising on invalid input.

    A path is read as UTF-8; a ``str`` is the PDDL text itself.
    """
    if isinstance(source, os.PathLike):
        file = os.fspath(source)
        try:
            original = Path(source).read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            error = f"cannot read {file}: {e.strerror}"
            return ParsedDomain("", file, None, error, None, [])
    else:
        original, file = source, None
    non_ascii = non_ascii_names(original)
    text = replace_non_ascii(original, [a.text for a in non_ascii])
    sections, name = _sections(text)
    found = dict(
        text=original, file=file, sections=sections, non_ascii=non_ascii, name=name
    )
    try:
        return ParsedDomain(domain=parse_domain(text), parse_error=None, **found)
    except Exception as e:  # pddl raises many kinds of errors
        error = _first_line(e)
    try:
        domain = parse_domain(_declare_everything(text))
    except Exception:
        return ParsedDomain(domain=None, parse_error=error, **found)
    return ParsedDomain(domain=domain, parse_error=None, **found)


# Every requirement the pinned pddl's grammar accepts.
_EVERY_REQUIREMENT = (
    "(:requirements :strips :typing :negative-preconditions"
    " :disjunctive-preconditions :universal-preconditions"
    " :existential-preconditions :quantified-preconditions :equality"
    " :conditional-effects :adl :derived-predicates :non-deterministic"
    " :fluents :numeric-fluents :action-costs :durative-actions"
    " :duration-inequalities :timed-initial-literals)"
)
_REQUIREMENTS_SECTION = re.compile(r"\(\s*:requirements\b[^()]*\)", re.IGNORECASE)
_DOMAIN_NAME = re.compile(r"\(\s*domain\s+[^\s()]+\s*\)", re.IGNORECASE)


def _declare_everything(text: str) -> str:
    """``text`` with its requirements replaced by every requirement pddl knows."""
    if _REQUIREMENTS_SECTION.search(text):
        return _REQUIREMENTS_SECTION.sub(lambda _: _EVERY_REQUIREMENT, text, count=1)
    return _DOMAIN_NAME.sub(lambda m: m.group() + " " + _EVERY_REQUIREMENT, text, count=1)


def _sections(text: str) -> tuple[list[List] | None, Atom | None]:
    """The ``(:...)`` sections of a domain, and its name."""
    try:
        top = sexpr.read(text)
    except sexpr.Unbalanced:
        return None, None
    if len(top) != 1 or not isinstance(top[0], List) or top[0].head != "define":
        return None, None
    sections = [
        item
        for item in top[0].items[1:]
        if isinstance(item, List) and (item.head or "").startswith(":")
    ]
    name = None
    header = top[0].items[1] if len(top[0].items) > 1 else None
    if (
        isinstance(header, List)
        and header.head == "domain"
        and len(header.items) == 2
        and isinstance(header.items[1], Atom)
    ):
        name = header.items[1]
    return sections, name


def _first_line(e: Exception) -> str:
    lines = str(e).strip().splitlines()
    return lines[0] if lines else type(e).__name__


def check_domain(domain: str | os.PathLike, shell: str | os.PathLike) -> list[Violation]:
    """Check a learned domain model against its domain shell.

    ``domain`` and ``shell`` are PDDL text, or a path to read. Every
    violation is returned at once; invalid input never raises.

    A shell with no ``:predicates`` section is an Action-only (provisional)
    shell: the model's predicates are then free, but must not clash with the
    shell's action, type or constant names. The vocabulary rules are skipped
    when the shell itself doesn't parse.
    """
    model = parse(domain)
    shell_model = parse(shell)
    violations: list[Violation] = []
    if shell_model.domain is None:
        violations.append(
            Violation(
                "shell-parse-error",
                f"pddl cannot parse the domain shell: {shell_model.parse_error}",
                shell_model.location(),
            )
        )
    violations += [
        Violation(
            "non-ascii-name",
            f"{a.text!r} is not an ASCII name",
            model.location(a.line),
        )
        for a in model.non_ascii
    ]
    if model.domain is None:
        violations.append(
            Violation(
                "parse-error",
                f"pddl cannot parse the domain: {model.parse_error}",
                model.location(),
            )
        )
    violations += _case_clash_violations(model)
    violations += _requirement_violations(model)
    violations += _fragment_violations(model)
    if shell_model.domain is not None and model.sections is not None:
        violations += _vocabulary_violations(model, shell_model)
    return violations


# Names --------------------------------------------------------------------


def _name_groups(model: ParsedDomain):
    """Each kind of name, with the names of that kind as written."""
    # Supertypes count as declared types too.
    types = [
        item
        for s in model.sections_named(":types")
        for item in s.items[1:]
        if isinstance(item, Atom) and item.text != "-"
    ]
    yield "type", types
    yield "constant", [
        n for s in model.sections_named(":constants") for n in typed_list_names(s, 1)
    ]
    predicates = [
        p
        for s in model.sections_named(":predicates")
        for p in s.items[1:]
        if isinstance(p, List) and p.items and isinstance(p.items[0], Atom)
    ]
    yield "predicate", [p.items[0] for p in predicates]
    for p in predicates:
        yield f"parameter of predicate {p.items[0].text}", typed_list_names(p, 1)
    actions = [
        a
        for a in model.sections_named(":action")
        if len(a.items) > 1 and isinstance(a.items[1], Atom)
    ]
    yield "action", [a.items[1] for a in actions]
    for a in actions:
        parameters = action_part(a, ":parameters")
        if isinstance(parameters, List):
            yield f"parameter of action {a.items[1].text}", typed_list_names(parameters)


def _case_clash_violations(model: ParsedDomain) -> list[Violation]:
    violations = []
    for kind, atoms in _name_groups(model):
        first_line = {}
        for a in atoms:
            first_line.setdefault(a.text, a.line)
        for spellings in case_clashes(a.text for a in atoms):
            violations.append(
                Violation(
                    "case-clash",
                    f"{kind} names {', '.join(spellings)} differ only by case",
                    model.location(first_line[spellings[1]]),
                )
            )
    return violations


# Fragment -----------------------------------------------------------------

_FORBIDDEN_HEADS = {
    "when": ("conditional-effect", "a conditional effect (`when`)"),
    "or": ("disjunction", "a disjunction (`or`)"),
    "imply": ("disjunction", "an implication (`imply`)"),
    "exists": ("existential-quantifier", "an existential quantifier (`exists`)"),
    "forall": ("universal-quantifier", "a universal quantifier (`forall`)"),
}
"""Expression heads outside the fragment: code and what to call them."""

_OTHER_FORBIDDEN_HEADS = frozenset(
    "increase decrease assign scale-up scale-down < > <= >= + * / oneof".split()
)
"""Other expression heads outside the fragment (numeric and non-deterministic)."""

_FRAGMENT_SECTIONS = frozenset(
    ":requirements :types :constants :predicates :action :derived".split()
)
"""Sections with no ``outside-fragment`` violation of their own."""


def _fragment_atom_violation(
    model: ParsedDomain, expr: List, in_effect: bool
) -> Violation | None:
    """The ``outside-fragment`` violation of one expression, if any."""
    head = expr.head
    what = None
    if head in _OTHER_FORBIDDEN_HEADS:
        what = f"`{head}`"
    elif head == "not" and in_effect:
        inner = expr.items[1] if len(expr.items) == 2 else None
        if not isinstance(inner, List) or inner.head in ("and", "not", "="):
            what = "negation of anything but an atom"
    if what is None:
        return None
    return Violation(
        "outside-fragment", f"{what} is outside the fragment", model.location(expr.line)
    )


def _bodies(model: ParsedDomain):
    """Every precondition, effect and derived-predicate body in the domain, each
    with whether it is an effect."""
    for derived in model.sections_named(":derived"):
        for body in derived.items[2:]:
            yield body, False
    for action in model.sections_named(":action"):
        for key in (":precondition", ":effect"):
            body = action_part(action, key)
            if body is not None:
                yield body, key == ":effect"


def _fragment_violations(model: ParsedDomain) -> list[Violation]:
    violations = [
        Violation(
            "derived-predicate",
            "derived predicates (`:derived`) are outside the fragment",
            model.location(derived.line),
        )
        for derived in model.sections_named(":derived")
    ]
    for section in model.sections or ():
        for expr in sexpr.walk(section):
            if isinstance(expr, List) and expr.head == "either":
                violations.append(
                    Violation(
                        "either-type",
                        "`either` types are outside the fragment",
                        model.location(expr.line),
                    )
                )
    for section in model.sections or ():
        if section.head not in _FRAGMENT_SECTIONS:
            violations.append(
                Violation(
                    "outside-fragment",
                    f"the {section.head} section is outside the fragment",
                    model.location(section.line),
                )
            )
    for body, in_effect in _bodies(model):
        for expr in sexpr.walk(body):
            if not isinstance(expr, List):
                continue
            other = _fragment_atom_violation(model, expr, in_effect)
            if other is not None:
                violations.append(other)
            if expr.head == "not" and not in_effect:
                violations.append(
                    Violation(
                        "negative-precondition",
                        "a negative precondition (`not`) is outside the fragment",
                        model.location(expr.line),
                    )
                )
            elif expr.head == "=":
                violations.append(
                    Violation(
                        "equality",
                        "equality (`=`) is outside the fragment",
                        model.location(expr.line),
                    )
                )
            if expr.head in _FORBIDDEN_HEADS:
                code, what = _FORBIDDEN_HEADS[expr.head]
                violations.append(
                    Violation(
                        code,
                        f"{what} is outside the fragment",
                        model.location(expr.line),
                    )
                )
    return violations


# Requirements -------------------------------------------------------------


def declared_requirements(model: ParsedDomain) -> list[Atom]:
    return [
        item
        for s in model.sections_named(":requirements")
        for item in s.items[1:]
        if isinstance(item, Atom)
    ]


def action_part(action: List, key: str):
    """The expression after ``key`` (such as ``:precondition``) in an action."""
    items = action.items
    for i, item in enumerate(items[:-1]):
        if isinstance(item, Atom) and item.text.lower() == key:
            return items[i + 1]
    return None


def _used_features(model: ParsedDomain) -> dict[str, int]:
    """Each fragment requirement the domain uses, with the line of its first use."""
    used: dict[str, int] = {}
    for types in model.sections_named(":types"):
        if len(types.items) > 1:
            # pddl accepts typed lists only when types are declared.
            used.setdefault(TYPING, types.line)
    return used


def _requirement_violations(model: ParsedDomain) -> list[Violation]:
    declared_atoms = declared_requirements(model)
    violations = [
        Violation(
            "requirement-outside-fragment",
            f"{a.text} is declared, but only {' '.join(FRAGMENT_REQUIREMENTS)}"
            " are allowed",
            model.location(a.line),
        )
        for a in declared_atoms
        if a.text not in FRAGMENT_REQUIREMENTS
    ]
    declared = {a.text for a in declared_atoms}
    for a in declared_atoms:
        declared.update(_IMPLIED.get(a.text, ()))
    return violations + [
        Violation(
            "undeclared-requirement",
            f"the domain uses {requirement} but does not declare it",
            model.location(line),
        )
        for requirement, line in _used_features(model).items()
        if requirement not in declared
    ]


# Vocabulary ---------------------------------------------------------------


def _vocabulary_violations(model: ParsedDomain, shell: ParsedDomain) -> list[Violation]:
    violations = []
    if model.name is not None and shell.name is not None:
        violations += _match(
            model, "domain-name-mismatch", "the domain name", model.name, shell.name
        )
    violations += _type_violations(model, shell)
    violations += _action_violations(model, shell)
    violations += _predicate_violations(model, shell)
    violations += _use_violations(model)
    violations += _constants_violations(model, shell)
    if is_action_only_shell(shell):
        violations += _clash_violations(model, shell)
    return violations


def _constants(domain: ParsedDomain) -> set[tuple[str, str | None]]:
    return {
        (name.text, _type_name(kind))
        for s in domain.sections_named(":constants")
        for name, kind in _typed_list(s.items[1:])
    }


def _constants_violations(model: ParsedDomain, shell: ParsedDomain) -> list[Violation]:
    if not model.sections_named(":constants"):
        return []
    found, expected = _constants(model), _constants(shell)
    if found == expected:
        return []
    differences = [
        f"{model.display(n)} - {model.display(t or '(either ...)')} is not in the shell"
        for n, t in sorted(found - expected, key=str)
    ] + [
        f"the shell's {n} - {t} is missing" for n, t in sorted(expected - found, key=str)
    ]
    return [
        Violation(
            "constants-mismatch",
            "the :constants section must be left out or copied exactly from the"
            f" shell: {'; '.join(differences)}",
            model.location(_section_line(model, ":constants")),
        )
    ]


def _clash_violations(model: ParsedDomain, shell: ParsedDomain) -> list[Violation]:
    """Action-only (provisional): invented predicates must not clash, ignoring
    case, with the shell's action, type or constant names."""
    names: dict[str, tuple[str, str]] = {}
    for name, _ in _named(shell, ":action", 1):
        names.setdefault(ascii_fold(name.text), ("action", name.text))
    for name, _ in _types(shell).values():
        names.setdefault(ascii_fold(name.text), ("type", name.text))
    for name, _ in _constants(shell):
        names.setdefault(ascii_fold(name), ("constant", name))
    violations = []
    for name, _ in _named(model, ":predicates", 0):
        clash = names.get(ascii_fold(name.text))
        if clash is not None:
            kind, spelled = clash
            violations.append(
                Violation(
                    "predicate-name-clash",
                    f"predicate {model.display(name.text)} clashes with the shell's"
                    f" {kind} {spelled}",
                    model.location(name.line),
                )
            )
    return violations


def _formula_atoms(expr, scope: dict[str, str | None]):
    """Each atom and equality in a precondition or effect, with the variables
    in scope there (folded name to type). Constructs outside the fragment are
    looked into where they hold formulas, and are reported elsewhere."""
    if not isinstance(expr, List) or expr.head is None:
        return
    head = expr.head
    if head in ("and", "or", "not", "imply", "when"):
        for item in expr.items[1:]:
            yield from _formula_atoms(item, scope)
    elif head in ("forall", "exists"):
        inner = dict(scope)
        if len(expr.items) > 1 and isinstance(expr.items[1], List):
            inner.update(_variables(expr.items[1].items))
        for item in expr.items[2:]:
            yield from _formula_atoms(item, inner)
    elif head not in _OTHER_FORBIDDEN_HEADS:
        yield expr, scope


def _variables(items: list) -> dict[str, str | None]:
    return {
        ascii_fold(name.text): _type_name(kind) for name, kind in _typed_list(items)
    }


def _is_subtype(kind: str, of: str, types: dict[str, tuple[Atom, str]]) -> bool:
    """Whether type ``kind`` is ``of`` or below it in the hierarchy ``types``."""
    target, seen = ascii_fold(of), set()
    current = ascii_fold(kind)
    while current not in seen:
        if current == target or target == "object":
            return True
        seen.add(current)
        if current not in types:
            return False
        current = ascii_fold(types[current][1])
    return False


def _use_violations(model: ParsedDomain) -> list[Violation]:
    """Each action's atoms: declared predicates, used with the right
    arguments and spelling, and only the action's own parameters."""
    declared, _ = _first_of_each(model, _named(model, ":predicates", 0), "", "")
    types = _types(model)
    violations = []
    for name, action in _named(model, ":action", 1):
        parameters = action_part(action, ":parameters")
        scope = _variables(parameters.items) if isinstance(parameters, List) else {}
        for key in (":precondition", ":effect"):
            for atom, in_scope in _formula_atoms(action_part(action, key), scope):
                violations += _atom_violations(
                    model, name.text, atom, in_scope, declared, types
                )
    return violations


def _atom_violations(model, action, atom, scope, declared, types) -> list[Violation]:
    violations = []
    where = model.location(atom.line)
    arguments = atom.items[1:]
    for argument in arguments:
        if not isinstance(argument, Atom):
            continue
        shown = model.display(argument.text)
        if not argument.text.startswith("?"):
            violations.append(
                Violation(
                    "constant-in-action",
                    f"action {action} names the constant {shown}; actions may"
                    " mention only their own parameters",
                    where,
                )
            )
        elif ascii_fold(argument.text) not in scope:
            violations.append(
                Violation(
                    "unknown-variable",
                    f"action {action} uses {shown}, which is not one of its parameters",
                    where,
                )
            )
    if atom.head == "=":
        return violations
    predicate = atom.items[0]
    key = ascii_fold(predicate.text)
    if key not in declared:
        return violations + [
            Violation(
                "undeclared-predicate",
                f"action {action} uses the predicate {model.display(predicate.text)},"
                " which the domain does not declare",
                where,
            )
        ]
    declared_name, declaration = declared[key]
    violations += _match(
        model, "undeclared-predicate", "a predicate use", predicate, declared_name
    )
    expected = _signature(declaration, 1)
    if len(arguments) != len(expected):
        return violations + [
            Violation(
                "predicate-use-mismatch",
                f"action {action} gives {declared_name.text} {len(arguments)}"
                f" arguments, but it takes {len(expected)}",
                where,
            )
        ]
    for argument, wanted in zip(arguments, expected):
        kind = scope.get(ascii_fold(argument.text)) if isinstance(argument, Atom) else None
        if kind is None or wanted is None:
            continue
        if not _is_subtype(kind, wanted, types):
            violations.append(
                Violation(
                    "predicate-use-mismatch",
                    f"action {action} gives {declared_name.text} {argument.text} of"
                    f" type {model.display(kind)}, but it takes {wanted}",
                    where,
                )
            )
    return violations


def is_action_only_shell(shell: ParsedDomain) -> bool:
    """Whether ``shell`` is an Action-only (provisional) shell: one with no
    ``:predicates`` section."""
    return not shell.sections_named(":predicates")


def _predicate_violations(model: ParsedDomain, shell: ParsedDomain) -> list[Violation]:
    found, violations = _first_of_each(
        model, _named(model, ":predicates", 0), "duplicate-predicate", "predicate"
    )
    if is_action_only_shell(shell):
        return violations
    expected = {ascii_fold(n.text): (n, p) for n, p in _named(shell, ":predicates", 0)}
    for key, (name, predicate) in found.items():
        if key not in expected:
            violations.append(
                Violation(
                    "extra-predicate",
                    f"predicate {model.display(name.text)} is not in the shell",
                    model.location(name.line),
                )
            )
            continue
        shell_name, shell_predicate = expected[key]
        violations += _match(model, "extra-predicate", "a predicate", name, shell_name)
        violations += _signature_violation(
            model,
            "predicate-signature-mismatch",
            f"predicate {shell_name.text}",
            name.line,
            _signature(predicate, 1),
            _signature(shell_predicate, 1),
        )
    return violations


def _typed_list(items: list) -> list[tuple[Atom, Atom | List | None]]:
    """The names a typed list declares, each with its type (``None`` if untyped)."""
    out: list[tuple[Atom, Atom | List | None]] = []
    pending: list[Atom] = []
    i = 0
    while i < len(items):
        item = items[i]
        if isinstance(item, Atom) and item.text == "-":
            kind = items[i + 1] if i + 1 < len(items) else None
            out += [(n, kind) for n in pending]
            pending = []
            i += 2
            continue
        if isinstance(item, Atom):
            pending.append(item)
        i += 1
    return out + [(n, None) for n in pending]


def _type_name(kind: Atom | List | None) -> str | None:
    """A type's spelling, ``object`` for an untyped name, or ``None`` for
    ``either`` (reported by the fragment check)."""
    if kind is None:
        return "object"
    return kind.text if isinstance(kind, Atom) else None


def _types(domain: ParsedDomain) -> dict[str, tuple[Atom, str]]:
    """Each declared type, by its folded name: as written, and its parent."""
    types: dict[str, tuple[Atom, str]] = {}
    parents = []
    for section in domain.sections_named(":types"):
        for child, parent in _typed_list(section.items[1:]):
            types.setdefault(ascii_fold(child.text), (child, _type_name(parent) or "object"))
            if isinstance(parent, Atom):
                parents.append(parent)
    for parent in parents:
        if ascii_fold(parent.text) != "object":
            types.setdefault(ascii_fold(parent.text), (parent, "object"))
    return types


def _signature(typed: List | None, start: int = 0) -> list[str | None]:
    """The type of each name a typed list declares, in order."""
    if not isinstance(typed, List):
        return []
    return [_type_name(kind) for _, kind in _typed_list(typed.items[start:])]


def _signature_violation(
    model: ParsedDomain,
    code: str,
    what: str,
    line: int,
    found: list[str | None],
    expected: list[str | None],
) -> list[Violation]:
    """``code`` if the parameter types ``found`` are not ``expected``, or
    ``wrong-case`` if they are, spelled with different case."""
    if None in found or found == expected:  # either-types are reported already
        return []
    shown = " ".join(model.display(t) for t in found) or "none"
    if len(found) == len(expected) and all(
        same_ignoring_case(f, e) for f, e in zip(found, expected)
    ):
        return [
            Violation(
                "wrong-case",
                f"the parameter types of {what} are spelled {shown}, but the shell"
                f" spells them {' '.join(expected)}",
                model.location(line),
            )
        ]
    return [
        Violation(
            code,
            f"the parameter types of {what} are {shown}, but the shell's are"
            f" {' '.join(expected) or 'none'}",
            model.location(line),
        )
    ]


def _named(domain: ParsedDomain, section: str, offset: int) -> list[tuple[Atom, List]]:
    """The sections (or entries) with a name at ``offset``: actions with
    ``offset`` 1, predicates with 0."""
    if section == ":action":
        entries = domain.sections_named(":action")
    else:
        entries = [
            p
            for s in domain.sections_named(section)
            for p in s.items[1:]
            if isinstance(p, List)
        ]
    return [
        (e.items[offset], e)
        for e in entries
        if len(e.items) > offset and isinstance(e.items[offset], Atom)
    ]


def _first_of_each(
    model: ParsedDomain, named: list[tuple[Atom, List]], code: str, kind: str
) -> tuple[dict[str, tuple[Atom, List]], list[Violation]]:
    """The first entry of each name (folded), and a violation for each exact
    repeat. Repeats that differ by case are ``case-clash`` violations."""
    first: dict[str, tuple[Atom, List]] = {}
    violations = []
    for name, entry in named:
        key = ascii_fold(name.text)
        if key not in first:
            first[key] = (name, entry)
        elif first[key][0].text == name.text:
            violations.append(
                Violation(
                    code,
                    f"{kind} {model.display(name.text)} is declared more than once",
                    model.location(name.line),
                )
            )
    return first, violations


def _action_violations(model: ParsedDomain, shell: ParsedDomain) -> list[Violation]:
    found, violations = _first_of_each(
        model, _named(model, ":action", 1), "duplicate-action", "action"
    )
    expected = {ascii_fold(n.text): (n, a) for n, a in _named(shell, ":action", 1)}
    for key, (name, action) in expected.items():
        if key not in found:
            violations.append(
                Violation(
                    "missing-action",
                    f"the shell's action {name.text} is missing",
                    model.location(),
                )
            )
            continue
        model_name, model_action = found[key]
        violations += _match(model, "missing-action", "an action", model_name, name)
        violations += _signature_violation(
            model,
            "action-signature-mismatch",
            f"action {name.text}",
            model_action.line,
            _signature(action_part(model_action, ":parameters")),
            _signature(action_part(action, ":parameters")),
        )
    violations += [
        Violation(
            "extra-action",
            f"action {model.display(name.text)} is not in the shell",
            model.location(name.line),
        )
        for key, (name, _) in found.items()
        if key not in expected
    ]
    return violations


def _section_line(domain: ParsedDomain, name: str) -> int | None:
    sections = domain.sections_named(name)
    return sections[0].line if sections else None


def _type_violations(model: ParsedDomain, shell: ParsedDomain) -> list[Violation]:
    violations = []
    found, expected = _types(model), _types(shell)
    for key, (name, parent) in expected.items():
        if key not in found:
            violations.append(
                Violation(
                    "type-hierarchy-mismatch",
                    f"the shell's type {name.text} is missing",
                    model.location(_section_line(model, ":types")),
                )
            )
            continue
        model_name, model_parent = found[key]
        violations += _match(model, "type-hierarchy-mismatch", "a type", model_name, name)
        violations += _match(
            model,
            "type-hierarchy-mismatch",
            f"the parent of type {name.text}",
            Atom(model_parent, model_name.line),
            parent,
        )
    violations += [
        Violation(
            "type-hierarchy-mismatch",
            f"type {model.display(name.text)} is not in the shell",
            model.location(name.line),
        )
        for key, (name, _) in found.items()
        if key not in expected
    ]
    return violations


def _match(
    model: ParsedDomain, code: str, what: str, found: Atom, expected: Atom | str
) -> list[Violation]:
    """``code`` if ``found`` is not ``expected``, or ``wrong-case`` if it is
    ``expected`` spelled with different case."""
    expected = expected.text if isinstance(expected, Atom) else expected
    if found.text == expected:
        return []
    if same_ignoring_case(found.text, expected):
        return [
            Violation(
                "wrong-case",
                f"{what} is spelled {model.display(found.text)}, but the shell"
                f" spells it {expected}",
                model.location(found.line),
            )
        ]
    return [
        Violation(
            code,
            f"{what} is {model.display(found.text)}, but the shell's is {expected}",
            model.location(found.line),
        )
    ]
