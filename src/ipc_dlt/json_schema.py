"""Schema rules shared by the toolkit's JSON formats.

Each format has exact keys in a fixed order and an integer ``format_version``
that readers accept only if they know it. JSON paths in locations are JSON
Pointers (RFC 6901), such as ``/problems/2``; ``""`` is the whole document.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from os import PathLike
from pathlib import Path

from . import canonical_json
from .violations import Location, Violation

CODES = {
    "not-an-object": "the file doesn't hold a JSON object",
    "missing-key": "a required key is missing",
    "unknown-key": "a key the format doesn't define is present",
    "key-order": "the keys aren't in the format's order",
    "unsupported-format-version": "format_version isn't a version this toolkit reads",
}


def pointer(*parts: object) -> str:
    """A JSON Pointer (RFC 6901) to ``parts``; ``pointer()`` is ``""``."""
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def load_object(path: str | PathLike) -> dict | None:
    """The file's JSON object, or None if it holds none (its checker says why)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def read_object(path: str | PathLike) -> tuple[dict | None, list[Violation]]:
    """Read a canonical JSON object and report both serialization and shape errors."""
    data, violations = canonical_json.read(path)
    if isinstance(data, dict):
        return data, violations
    if not any(v.code == "invalid-json" for v in violations):
        violations += check_keys(data, (), str(path))
    return None, violations


def is_int(value: object) -> bool:
    """Whether ``value`` is a JSON integer (``true`` and ``1.0`` are not)."""
    return type(value) is int


def is_number(value: object) -> bool:
    """Whether ``value`` is a JSON number (``true`` is not)."""
    return type(value) in (int, float)


def check_format_version(
    data: dict, supported: Sequence[int], file: str
) -> list[Violation]:
    """Check ``data["format_version"]``, if present, against ``supported``."""
    if "format_version" not in data:
        return []
    version = data["format_version"]
    if is_int(version) and version in supported:
        return []
    return [
        Violation(
            "unsupported-format-version",
            f"has format_version {version!r}; supported: "
            f"{', '.join(map(str, supported))}",
            Location(file, json_path="/format_version"),
        )
    ]


def check_keys(
    data: object,
    expected: Sequence[str],
    file: str,
    allowed: Sequence[str] | None = None,
) -> list[Violation]:
    """Check that ``data`` is an object with exactly ``expected``, in order.

    ``allowed`` widens the keys that aren't reported as unknown, for when the
    exact set can't be known (it is ``expected`` by default). Order is checked
    among the expected keys that are present.
    """
    if not isinstance(data, dict):
        return [Violation("not-an-object", "must hold a JSON object", Location(file=file))]
    allowed = expected if allowed is None else allowed
    violations = [
        Violation("missing-key", f"is missing the key {key!r}", Location(file, json_path=""))
        for key in expected
        if key not in data
    ]
    violations += [
        Violation("unknown-key", f"has the unknown key {key!r}", Location(file, json_path=f"/{key}"))
        for key in data
        if key not in allowed
    ]
    present = [key for key in data if key in expected]
    if present != [key for key in expected if key in data]:
        violations.append(
            Violation(
                "key-order",
                f"must give its keys in the order {', '.join(expected)}",
                Location(file, json_path=""),
            )
        )
    return violations
