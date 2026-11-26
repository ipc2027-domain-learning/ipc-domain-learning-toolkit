"""The limits config (``limits.json``), its defaults and the ``run.json`` writer.

``limits.json`` (format 1) is a closed schema in which every key is optional:
``format_version``, the limits in ``DEFAULTS`` and ``action_budget``. The
loader merges a file over ``DEFAULTS``; the writer builds a run's ``run.json``
from the merged limits and the sub-track. A value changed after the dry runs is
a one-line edit of the constants below.
"""

from __future__ import annotations

from os import PathLike

from . import canonical_json, json_schema
from .json_schema import is_int
from .run_json import FORMAT_VERSIONS, LIMIT_KEYS
from .subtracks import ONLINE, SUB_TRACKS
from .violations import Location, Violation

DEFAULT_WALL_CLOCK_SECONDS = 86_400
DEFAULT_MEMORY_MIB = 16_384
DEFAULT_CORES = 1
DEFAULT_SIGTERM_GRACE_SECONDS = 60
DEFAULT_OUTPUT_QUOTA_MIB = 64
DEFAULT_TMP_QUOTA_MIB = 8_192
DEFAULT_LOG_CAP_MIB = 50
SIMULATOR_PORT = 8765

DEFAULTS: dict[str, int] = {
    "wall_clock_seconds": DEFAULT_WALL_CLOCK_SECONDS,
    "memory_mib": DEFAULT_MEMORY_MIB,
    "cores": DEFAULT_CORES,
    "sigterm_grace_seconds": DEFAULT_SIGTERM_GRACE_SECONDS,
    "output_quota_mib": DEFAULT_OUTPUT_QUOTA_MIB,
    "tmp_quota_mib": DEFAULT_TMP_QUOTA_MIB,
    "log_cap_mib": DEFAULT_LOG_CAP_MIB,
}
assert tuple(DEFAULTS) == LIMIT_KEYS

SIMULATOR_URL = f"http://127.0.0.1:{SIMULATOR_PORT}/"
KEYS = ("format_version", *LIMIT_KEYS, "action_budget")

CODES: dict[str, str] = {
    **canonical_json.CODES,
    **json_schema.CODES,
    "invalid-limit": "a limit or the action budget isn't a positive integer",
}


def check_limits(path: str | PathLike) -> list[Violation]:
    """Check a ``limits.json`` file; every key is optional."""
    file = str(path)
    data, violations = json_schema.read_object(path)
    if data is None:
        return violations
    violations += json_schema.check_keys(data, (), file, allowed=KEYS)
    violations += json_schema.check_format_version(data, FORMAT_VERSIONS, file)
    for key in KEYS[1:]:
        if key in data and not (is_int(data[key]) and data[key] > 0):
            violations.append(
                Violation(
                    "invalid-limit",
                    f"has {key} {data[key]!r}, not a positive integer",
                    Location(file, json_path=f"/{key}"),
                )
            )
    return violations


def load_limits(path: str | PathLike | None = None) -> dict[str, int]:
    """The defaults with the keys of ``path`` (if given) laid over them.

    Includes ``action_budget`` only if the file gives it. Raises ``ValueError``
    if the file has violations.
    """
    limits = dict(DEFAULTS)
    if path is None:
        return limits
    violations = check_limits(path)
    if violations:
        raise ValueError(f"invalid limits file {path}: {violations[0].message}")
    data = canonical_json.read(path)[0]
    limits.update({k: v for k, v in data.items() if k != "format_version"})
    return limits


def generation_action_budget(generation_file: str | PathLike | None) -> int:
    """Read the positive Online action budget from a bundle's generation record."""
    generation = json_schema.load_object(generation_file) if generation_file is not None else None
    recipe = (generation or {}).get("recipe")
    budget = recipe.get("action_budget") if isinstance(recipe, dict) else None
    if not is_int(budget) or budget < 1:
        raise ValueError("expected a positive integer action_budget in generation.json or the limits file")
    return budget


def write_run_json(
    path: str | PathLike,
    sub_track: str,
    *,
    limits_file: str | PathLike | None = None,
    generation_file: str | PathLike | None = None,
) -> None:
    """Write the ``run.json`` for ``sub_track`` from the merged limits.

    In Online, ``action_budget`` comes from the limits file if it gives one,
    else from ``recipe.action_budget`` in ``generation_file``; neither is a
    ``ValueError``. Outside Online a budget in the limits file is ignored.
    """
    if sub_track not in SUB_TRACKS:
        raise ValueError(f"unknown sub-track {sub_track!r}")
    limits = load_limits(limits_file)
    budget = limits.pop("action_budget", None)
    run = {"format_version": 1, **limits}
    if sub_track == ONLINE:
        run["action_budget"] = generation_action_budget(generation_file) if budget is None else budget
        run["simulator_url"] = SIMULATOR_URL
    canonical_json.write(path, run)
