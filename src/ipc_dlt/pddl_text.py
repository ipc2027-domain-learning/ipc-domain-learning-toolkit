"""PDDL text helpers shared by the checks, on top of :mod:`ipc_dlt.sexpr`."""

from __future__ import annotations

from . import sexpr
from .sexpr import Atom, List


def non_ascii_names(text: str) -> list[Atom]:
    """The first occurrence of each distinct non-ASCII token in ``text``."""
    first: dict[str, Atom] = {}
    for tok in sexpr.tokens(text):
        if not tok.text.isascii():
            first.setdefault(tok.text, tok)
    return list(first.values())


def replace_non_ascii(text: str, names: list[str]) -> str:
    """``text`` with each of ``names`` replaced by an ASCII placeholder.

    The ``i``-th name (from 1) becomes ``ipc-dlt-non-ascii-name-i``, keeping a
    leading ``?``.
    """
    placeholders = {
        name: ("?" if name.startswith("?") else "") + f"ipc-dlt-non-ascii-name-{i}"
        for i, name in enumerate(names, 1)
    }
    return sexpr.replace_tokens(text, lambda tok: placeholders.get(tok, tok))


def typed_list_names(typed: List, start: int = 0) -> list[Atom]:
    """The names a typed list declares: not ``-`` and not the type after it."""
    names = []
    after_dash = False
    for item in typed.items[start:]:
        if isinstance(item, Atom):
            if item.text == "-":
                after_dash = True
                continue
            if not after_dash:
                names.append(item)
        after_dash = False
    return names
