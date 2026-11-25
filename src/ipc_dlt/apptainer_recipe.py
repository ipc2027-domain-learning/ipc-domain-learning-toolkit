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
    "missing-label": "a required label (Name, Authors, Description, License) isn't set",
    "empty-label": "a required label is set to nothing",
    "missing-runscript": "the recipe has no %runscript section",
}
"""Every violation code ``check_recipe_name`` and ``check_recipe_text`` can emit."""

REQUIRED_LABELS = ("Name", "Authors", "Description", "License")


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


def _sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("%"):
            current = line[1:].split()[0] if line[1:].split() else ""
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    return sections


def check_recipe_text(text: str) -> list[Violation]:
    """Check a recipe's ``%labels`` and ``%runscript``.

    ``Name``, ``Authors``, ``Description`` and ``License`` must each be set to
    something, and the recipe needs a ``%runscript`` section.
    """
    sections = _sections(text)
    labels: dict[str, str] = {}
    for line in sections.get("labels", []):
        key, _, value = line.strip().partition(" ")
        if key:
            labels.setdefault(key, value.strip())
    violations = []
    for label in REQUIRED_LABELS:
        if label not in labels:
            violations.append(
                Violation("missing-label", f"the recipe does not set the label {label}")
            )
        elif not labels[label]:
            violations.append(
                Violation("empty-label", f"the label {label} is empty")
            )
    if "runscript" not in sections:
        violations.append(
            Violation("missing-runscript", "the recipe has no %runscript section")
        )
    return violations
