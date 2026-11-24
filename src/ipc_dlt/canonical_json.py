"""The canonical JSON serialization shared by the toolkit's JSON formats.

``dataset.json``, ``run.json`` and the initial-state file are written the same
way as macq's trace files: ``json.dumps(data, indent=2)`` plus one newline,
UTF-8, with ``\\n`` line endings. That fixes the bytes of a file once its keys
and values (and their order) are fixed. Key order and sorting are each
format's own rule; this module only checks that the text is what writing the
parsed value back would produce.
"""

from __future__ import annotations

import json
from os import PathLike
from pathlib import Path
from typing import Any

from .violations import Location, Violation

CODES = {
    "invalid-json": "the file can't be read, isn't UTF-8 or isn't JSON",
    "not-canonical": "the file isn't written as json.dumps(data, indent=2) plus a newline",
}


def dumps(data: Any) -> str:
    """The canonical text of ``data``."""
    return json.dumps(data, indent=2) + "\n"


def write(path: str | PathLike, data: Any) -> None:
    """Write ``data`` to ``path`` canonically."""
    Path(path).write_text(dumps(data), encoding="utf-8", newline="\n")


def read(path: str | PathLike) -> tuple[Any, list[Violation]]:
    """Read a JSON file and check its serialization.

    Returns the parsed value (``None`` if it couldn't be parsed) and the
    violations: ``invalid-json`` or ``not-canonical``.
    """
    where = Location(file=str(path))
    try:
        text = Path(path).read_bytes().decode("utf-8")
        data = json.loads(text)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        return None, [Violation("invalid-json", f"can't be read as JSON: {e}", where)]
    if text != dumps(data):
        return data, [
            Violation(
                "not-canonical",
                "isn't written as json.dumps(data, indent=2) plus a newline",
                where,
            )
        ]
    return data, []
