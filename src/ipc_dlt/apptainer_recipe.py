"""Apptainer recipe names: ``Apptainer.<shortname>.<subtrack>``.

Not to be confused with the dataset recipe (``recipe.json``) of the dataset
layer, which is a different thing.
"""

from __future__ import annotations

import re

from .subtracks import SUB_TRACKS
from .violations import Violation

PREFIX = "Apptainer"
SHORTNAME_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
SHORTNAME_MAX_LENGTH = 32

CODES = {
    "recipe-name-pattern": "the name isn't of the form Apptainer.<shortname>.<subtrack>",
    "invalid-shortname": "the shortname doesn't match [a-z0-9]+(-[a-z0-9]+)*",
    "shortname-too-long": "the shortname has more than 32 characters",
    "unknown-sub-track": "the sub-track isn't online, partial, noisy or action-only",
}
"""Every violation code ``check_recipe_name`` can emit."""


def check_recipe_name(name: str) -> list[Violation]:
    """Check a recipe filename against the naming rule.

    Only the pattern is checked. Shortname uniqueness is an organizer check, and
    the build labels are checked by the harness.
    """
    parts = name.split(".")
    if len(parts) != 3 or parts[0] != PREFIX:
        return [
            Violation(
                "recipe-name-pattern",
                f"recipe name {name!r} is not of the form "
                f"{PREFIX}.<shortname>.<subtrack>",
            )
        ]
    _, shortname, sub_track = parts
    violations = []
    if not SHORTNAME_PATTERN.fullmatch(shortname):
        violations.append(
            Violation(
                "invalid-shortname",
                f"shortname {shortname!r} does not match "
                f"{SHORTNAME_PATTERN.pattern}",
            )
        )
    if len(shortname) > SHORTNAME_MAX_LENGTH:
        violations.append(
            Violation(
                "shortname-too-long",
                f"shortname has {len(shortname)} characters; "
                f"at most {SHORTNAME_MAX_LENGTH} are allowed",
            )
        )
    if sub_track not in SUB_TRACKS:
        violations.append(
            Violation(
                "unknown-sub-track",
                f"sub-track {sub_track!r} is not one of {', '.join(SUB_TRACKS)}",
            )
        )
    return violations
