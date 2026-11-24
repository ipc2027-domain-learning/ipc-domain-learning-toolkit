"""A small, forgiving reader for PDDL's s-expressions, with line numbers.

The checks use it to find constructs and their lines in the text itself, so
they don't depend on how leniently or strictly ``pddl`` parses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_TOKEN = re.compile(r";[^\n]*|\(|\)|[^\s()]+")


@dataclass(frozen=True)
class Atom:
    """A token: ``text`` as written, on line ``line`` (1-based)."""

    text: str
    line: int


@dataclass
class List:
    """A parenthesised list, opened on line ``line``."""

    line: int
    items: list = field(default_factory=list)

    @property
    def head(self) -> str | None:
        """The first item's text, lowercased, if it is a token."""
        if self.items and isinstance(self.items[0], Atom):
            return self.items[0].text.lower()
        return None


class Unbalanced(ValueError):
    """The parentheses don't balance."""


def tokens(text: str) -> list[Atom]:
    """Every token outside comments, parentheses included."""
    out = []
    line = 1
    pos = 0
    for m in _TOKEN.finditer(text):
        line += text.count("\n", pos, m.start())
        pos = m.start()
        if not m.group().startswith(";"):
            out.append(Atom(m.group(), line))
    return out


def read(text: str) -> list[List | Atom]:
    """The top-level expressions of ``text``. Raises :class:`Unbalanced`."""
    stack: list[List] = [List(0)]
    for tok in tokens(text):
        if tok.text == "(":
            stack.append(List(tok.line))
        elif tok.text == ")":
            if len(stack) == 1:
                raise Unbalanced(f"unexpected ')' on line {tok.line}")
            done = stack.pop()
            stack[-1].items.append(done)
        else:
            stack[-1].items.append(tok)
    if len(stack) != 1:
        raise Unbalanced(f"'(' on line {stack[-1].line} is never closed")
    return stack[0].items


def walk(expr):
    """``expr`` and every list nested in it, depth first."""
    yield expr
    if isinstance(expr, List):
        for item in expr.items:
            yield from walk(item)


def replace_tokens(text: str, replace) -> str:
    """``text`` with each token (outside comments) replaced by ``replace(token)``."""

    def sub(m: re.Match) -> str:
        tok = m.group()
        return tok if tok.startswith(";") or tok in "()" else replace(tok)

    return _TOKEN.sub(sub, text)
