"""Domain shell derivation: ``shell(reference, sub_track)``.

The shell of a reference domain has the same domain name, types, constants
and actions, each action with its parameters (names and types) and without a
precondition or effect. ``:requirements`` is exactly the fragment, so the shell
gives no hint about which features the reference uses. Predicates are kept,
except in Action-only (provisional), where they are removed. Functions and
derived predicates are dropped.

The text is written with ``pddl``'s formatter, which orders sections' entries
canonically rather than as the reference lists them, so the output is
byte-reproducible: the same reference always gives the same bytes.
"""

from __future__ import annotations

import os
from pathlib import Path

from pddl.action import Action
from pddl.core import Domain
from pddl.requirements import Requirements

from .pddl_parse import parse_domain
from .subtracks import ACTION_ONLY, SUB_TRACKS
from .violations import Violation

FRAGMENT_REQUIREMENTS = (
    Requirements.STRIPS,
    Requirements.TYPING,
)
"""The requirements every shell declares, and the only ones a model may."""

CODES = {
    "reference-parse-error": "the reference domain does not parse with the pinned pddl",
}


class ShellError(ValueError):
    """The reference domain can't be turned into a shell; see ``violations``."""

    def __init__(self, violations: list[Violation]):
        super().__init__("; ".join(f"{v.code}: {v.message}" for v in violations))
        self.violations = violations


def _reference_domain(reference: Domain | str | os.PathLike) -> Domain:
    if isinstance(reference, Domain):
        return reference
    text = Path(reference).read_text() if isinstance(reference, os.PathLike) else reference
    try:
        return parse_domain(text)
    except Exception as e:  # pddl raises many unrelated types for bad input
        raise ShellError(
            [Violation("reference-parse-error", f"the reference domain does not parse: {e}")]
        ) from e


def shell(reference: Domain | str | os.PathLike, sub_track: str) -> str:
    """The domain shell of ``reference`` for ``sub_track``, as PDDL text.

    ``reference`` is PDDL text, a path to a PDDL file, or a parsed
    ``pddl.core.Domain``. Raises :class:`ShellError` if the reference doesn't
    parse, and ``ValueError`` for an unknown sub-track.
    """
    if sub_track not in SUB_TRACKS:
        raise ValueError(f"sub-track {sub_track!r} is not one of {', '.join(SUB_TRACKS)}")
    domain = _reference_domain(reference)
    derived = Domain(
        domain.name,
        requirements=FRAGMENT_REQUIREMENTS,
        types=domain.types,
        constants=domain.constants,
        predicates=None if sub_track == ACTION_ONLY else domain.predicates,
        actions=[Action(a.name, a.parameters) for a in domain.actions],
    )
    return str(derived) + "\n"
