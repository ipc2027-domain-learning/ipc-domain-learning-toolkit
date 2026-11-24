"""Parsing PDDL with the ``pddl`` library, building each grammar only once.

``pddl``'s ``DomainParser()`` and ``ProblemParser()`` compile the grammar and
build the LALR tables every time they are constructed, which takes about 0.1 s.
Here each grammar is built once and kept. ``pddl``'s transformers keep state
from one parse to the next, so every parse gets a fresh one, run over the parse
tree. Use these functions for every parse in the toolkit, and pass the parsed
objects (never file names) to macq and pddl-utils so they don't parse again.
"""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path

from lark import Lark
from lark.exceptions import VisitError
from pddl.core import Domain, Problem
from pddl.parser import GRAMMAR_FILE, PARSERS_DIRECTORY
from pddl.parser.domain import DomainTransformer
from pddl.parser.problem import ProblemTransformer


@cache
def _lark(start: str) -> Lark:
    return Lark(
        GRAMMAR_FILE.read_text(),
        parser="lalr",
        import_paths=[PARSERS_DIRECTORY],
        start=start,
    )


def _parse(start: str, transformer, text: str):
    tree = _lark(start).parse(text)
    try:
        return transformer.transform(tree)
    except VisitError as e:  # raise what pddl's own parser would have raised
        raise e.orig_exc from None


def parse_domain(text: str) -> Domain:
    """The domain in ``text``. Raises whatever ``pddl`` raises for bad input."""
    return _parse("domain", DomainTransformer(), text)


def parse_problem(text: str) -> Problem:
    """The problem in ``text``. Raises whatever ``pddl`` raises for bad input."""
    return _parse("problem", ProblemTransformer(), text)


def read_domain(path: str | os.PathLike) -> Domain:
    """The domain in the file at ``path``."""
    return parse_domain(Path(path).read_text())


def read_problem(path: str | os.PathLike) -> Problem:
    """The problem in the file at ``path``."""
    return parse_problem(Path(path).read_text())
