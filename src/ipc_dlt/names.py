"""Names: the ASCII PDDL-symbol rule and ASCII case folding.

Every name in shells, learned domain models, held-out problems and trace files
must be an ASCII PDDL symbol. "Differ only by case" and "ignoring case" always
mean ASCII lowercasing, never Unicode case rules.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

SYMBOL_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
"""The ``pddl`` 0.6.1 ``NAME`` token, which is ASCII-only."""

_UPPER_TO_LOWER = str.maketrans(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"
)


def is_symbol(name: str) -> bool:
    """Whether ``name`` is an ASCII PDDL symbol."""
    return SYMBOL_PATTERN.fullmatch(name) is not None


def ascii_fold(name: str) -> str:
    """Lowercase the ASCII letters of ``name`` and leave everything else alone."""
    return name.translate(_UPPER_TO_LOWER)


def same_ignoring_case(a: str, b: str) -> bool:
    """Whether ``a`` and ``b`` are equal after ASCII folding."""
    return ascii_fold(a) == ascii_fold(b)


def case_clashes(names: Iterable[str]) -> list[list[str]]:
    """Groups of distinct spellings that differ only by case.

    Exact repeats are not clashes. Groups and the spellings within them are in
    first-seen order.
    """
    groups: dict[str, list[str]] = {}
    for name in names:
        spellings = groups.setdefault(ascii_fold(name), [])
        if name not in spellings:
            spellings.append(name)
    return [spellings for spellings in groups.values() if len(spellings) > 1]
