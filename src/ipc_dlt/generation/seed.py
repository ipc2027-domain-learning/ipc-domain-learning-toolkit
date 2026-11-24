"""The seed file, ``seed.json`` (format 1): ``new_seed`` and ``read_seed``.

``{"format_version": 1, "seed": <non-negative integer>}``, those two keys in
that order, written canonically like ``dataset.json``. One seed serves every
domain of a competition run and is kept apart from every domain directory.

The seed is secret: no message here ever quotes it.
"""

from __future__ import annotations

import secrets
from os import PathLike
from pathlib import Path

from .. import canonical_json
from ..json_schema import is_int
from ..violations import Location, Violation

FORMAT_VERSION = 1
KEYS = ("format_version", "seed")
SEED_BITS = 128

CODES = {
    "seed-file-invalid": (
        "the seed file can't be read, isn't written canonically, or isn't"
        ' {"format_version": 1, "seed": <non-negative integer>}'
    ),
}


def new_seed(path: str | PathLike) -> int:
    """Write a new seed file at ``path`` with a 128-bit seed from ``secrets``.

    Returns the seed. Raises ``FileExistsError`` if ``path`` exists, without
    touching it.
    """
    seed = secrets.randbits(SEED_BITS)
    text = canonical_json.dumps({"format_version": FORMAT_VERSION, "seed": seed})
    with open(path, "x", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return seed


def read_seed(path: str | PathLike) -> tuple[int | None, list[Violation]]:
    """The seed in the seed file at ``path``, or ``None`` and why not.

    Every fault is ``seed-file-invalid``.
    """
    problem = _problem(path)
    if isinstance(problem, str):
        return None, [
            Violation("seed-file-invalid", problem, Location(file=str(path)))
        ]
    return problem, []


def _problem(path: str | PathLike) -> int | str:
    """The seed, or a message saying what is wrong."""
    if not Path(path).is_file():
        return "the seed file doesn't exist or isn't a regular file"
    data, violations = canonical_json.read(path)
    if violations:
        return violations[0].message
    if not isinstance(data, dict):
        return "must hold a JSON object"
    if tuple(data) != KEYS:
        return f"must have exactly the keys {', '.join(KEYS)}, in that order"
    version = data["format_version"]
    if not (is_int(version) and version == FORMAT_VERSION):
        return f"has format_version {version!r}; supported: {FORMAT_VERSION}"
    seed = data["seed"]
    if not (is_int(seed) and seed >= 0):
        return "seed must be a non-negative integer"
    return seed
