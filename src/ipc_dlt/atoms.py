"""The atom set: every type-consistent ground atom over a shell's constants.

Atoms are canonical strings, ``(name arg1 arg2)``, with names in the shell's
case. Every state in a trace is read against this one set, so an atom a state
does not list is false.
"""

from __future__ import annotations

from itertools import product

from pddl.core import Domain
from pddlutils.grounding import has_type


def canonical(name: str, arguments: list[str] | tuple[str, ...] = ()) -> str:
    """The canonical text of an atom or action, such as ``(at truck1 L1)``."""
    return "(" + " ".join([name, *arguments]) + ")"


def atom_set(shell: Domain) -> list[str]:
    """Every type-consistent ground atom over the shell's constants, sorted.

    An argument fits a parameter when its type is the parameter's type or a
    subtype of it. The list is sorted by code point, as trace files are.
    """
    constants = sorted(shell.constants, key=lambda c: str(c.name))
    atoms = []
    for predicate in shell.predicates:
        choices = [
            [str(c.name) for c in constants if has_type(c, term, shell)]
            for term in predicate.terms
        ]
        atoms.extend(
            canonical(str(predicate.name), arguments) for arguments in product(*choices)
        )
    return sorted(atoms)
