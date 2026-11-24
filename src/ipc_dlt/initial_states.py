"""The Action-only initial-state file, ``initial_states.json`` (provisional).

PROVISIONAL: everything here is specific to the Action-only sub-track and may be
removed if that sub-track is dropped.

An Action-only entry's output directory may also hold ``initial_states.json``::

    {"format_version": 1, "states": {"p01": ["(at t1 L1)", ...], ...}}

It gives one full state (its true atoms) per problem id in ``dataset.json``, in
the learned model's predicates over the shell's constants. The keys are exactly
``format_version`` then ``states``; problem ids and each state's atoms are
sorted by code point, and the file is written canonically (see
``canonical_json``), like ``dataset.json``. The null entry writes an empty list
for each problem id.
"""

from __future__ import annotations

from collections.abc import Iterable
from os import PathLike
from typing import Union

from pddl.core import Domain
from pddlutils.grounding import has_type

from . import canonical_json, json_schema
from .json_schema import pointer
from .pddl_parse import read_domain
from .violations import Location, Violation

FORMAT_VERSIONS = (1,)
KEYS = ("format_version", "states")

CODES: dict[str, str] = {
    **canonical_json.CODES,
    **json_schema.CODES,
    "invalid-states": "states isn't a JSON object",
    "missing-initial-state": "a problem id listed in dataset.json has no state",
    "extra-initial-state": "a state is given for an id that dataset.json doesn't list",
    "initial-states-not-sorted": "the problem ids in states aren't sorted by code point",
    "invalid-initial-state": "a state isn't a list of atom strings",
    "atom-not-canonical": "an atom isn't a canonical string such as (at t1 L1)",
    "atom-unknown-predicate": "an atom's predicate isn't one of the learned model's",
    "atom-wrong-arity": "an atom has the wrong number of arguments for its predicate",
    "atom-unknown-object": "an atom's argument isn't a constant of the shell",
    "atom-wrong-type": "an atom's argument doesn't fit the predicate's parameter type",
    "duplicate-atom": "a state lists an atom more than once",
    "atoms-not-sorted": "a state's atoms aren't sorted by code point",
}
"""Every violation code this check can emit, with a one-line description."""

DomainLike = Union[Domain, str, PathLike]


def check_initial_states(
    path: str | PathLike,
    problems: Iterable[str],
    model: DomainLike,
    shell: DomainLike,
) -> list[Violation]:
    """Check an ``initial_states.json`` file.

    ``problems`` are the problem ids listed in ``dataset.json``. ``model`` is the
    entry's learned domain model and ``shell`` the dataset's domain shell, each a
    parsed ``pddl`` domain or a path to one. They are context, not the subject of
    the check: both are expected to parse (the model should already have passed
    the syntax check), and a path that doesn't parse raises.

    Names are compared exactly, in the model's and shell's spelling. Every
    violation is returned; invalid file content never raises.
    """
    return _Checker(str(path), _domain(model), _domain(shell)).check(path, list(problems))


def _domain(domain: DomainLike) -> Domain:
    return domain if isinstance(domain, Domain) else read_domain(domain)


class _Checker:
    def __init__(self, file: str, model: Domain, shell: Domain):
        self.file = file
        self.shell = shell
        self.predicates = {str(p.name): p for p in model.predicates}
        self.constants = {str(c.name): c for c in shell.constants}
        self.violations: list[Violation] = []

    def report(self, code, message, *parts):
        self.violations.append(Violation(code, message, Location(self.file, json_path=pointer(*parts))))

    def check(self, path, problems) -> list[Violation]:
        data, self.violations = canonical_json.read(path)
        if data is None:
            return self.violations
        self.violations += json_schema.check_keys(data, KEYS, self.file)
        if not isinstance(data, dict):
            return self.violations
        self.violations += json_schema.check_format_version(data, FORMAT_VERSIONS, self.file)
        if "states" in data:
            self.states(data["states"], problems)
        return self.violations

    def states(self, states, problems):
        if not isinstance(states, dict):
            self.report("invalid-states", "must give states as a JSON object", "states")
            return
        for problem in problems:
            if problem not in states:
                self.report("missing-initial-state", f"has no state for the problem {problem}", "states")
        for problem, state in states.items():
            if problem not in problems:
                self.report(
                    "extra-initial-state",
                    f"has a state for {problem}, which dataset.json doesn't list",
                    "states",
                    problem,
                )
            self.state(state, problem)
        if list(states) != sorted(states):
            self.report("initial-states-not-sorted", "must list problem ids sorted by code point", "states")

    def state(self, state, problem):
        if not isinstance(state, list) or not all(isinstance(a, str) for a in state):
            self.report("invalid-initial-state", "must give a state as a list of atom strings", "states", problem)
            return
        seen = set()
        for i, text in enumerate(state):
            self.atom(text, problem, i)
            if text in seen:
                self.report("duplicate-atom", f"lists {text} twice", "states", problem, i)
            seen.add(text)
        if state != sorted(state):
            self.report("atoms-not-sorted", "must list atoms sorted by code point", "states", problem)

    def atom(self, text, problem, i):
        where = ("states", problem, i)
        parsed = _parse(text)
        if parsed is None:
            self.report(
                "atom-not-canonical", f"has {text!r}, which isn't a canonical atom such as (at t1 L1)", *where
            )
            return
        name, arguments = parsed
        predicate = self.predicates.get(name)
        if predicate is None:
            self.report("atom-unknown-predicate", f"has {text}, but the learned model has no predicate {name}", *where)
            return
        terms = predicate.terms
        if len(arguments) != len(terms):
            self.report("atom-wrong-arity", f"has {text}, but {name} takes {len(terms)} arguments", *where)
            return
        for term, argument in zip(terms, arguments):
            constant = self.constants.get(argument)
            if constant is None:
                self.report("atom-unknown-object", f"has {text}, but {argument} isn't a constant of the shell", *where)
            elif not has_type(constant, term, self.shell):
                self.report(
                    "atom-wrong-type",
                    f"has {text}, but {argument} of type {constant.type_tag} can't fill "
                    f"a parameter of type {sorted(term.type_tags)}",
                    *where,
                )


def _parse(text: str):
    """The name and arguments of a canonical atom, or None if it isn't one."""
    if not (text.startswith("(") and text.endswith(")")):
        return None
    parts = text[1:-1].split(" ")
    if not all(p and not any(c.isspace() or c in "()" for c in p) for p in parts):
        return None
    return parts[0], parts[1:]
