"""``run.json``: the limits an entry runs under.

The keys, in this order and no others: ``format_version`` (1),
``wall_clock_seconds``, ``memory_mib``, ``cores``, ``sigterm_grace_seconds``,
``output_quota_mib``, ``tmp_quota_mib`` and ``log_cap_mib``; Online adds ``action_budget`` and
``simulator_url``. Every limit is a positive integer, and ``simulator_url`` is
a plain ``http`` URL on the loopback interface. The file is written
canonically (see ``canonical_json``). ``run.json`` doesn't name its
sub-track, so the caller passes the one from ``dataset.json``.
"""

from __future__ import annotations

import ipaddress
from os import PathLike
from urllib.parse import urlsplit

from . import canonical_json, json_schema
from .json_schema import is_int
from .subtracks import ONLINE, SUB_TRACKS
from .violations import Location, Violation

FORMAT_VERSIONS = (1,)
LIMIT_KEYS = (
    "wall_clock_seconds",
    "memory_mib",
    "cores",
    "sigterm_grace_seconds",
    "output_quota_mib",
    "tmp_quota_mib",
    "log_cap_mib",
)
ONLINE_KEYS = ("action_budget", "simulator_url")

CODES: dict[str, str] = {
    **canonical_json.CODES,
    **json_schema.CODES,
    "invalid-limit": "a limit or the action budget isn't a positive integer",
    "invalid-simulator-url": "simulator_url isn't an http URL on the loopback interface",
}


def keys_for(sub_track: str) -> tuple[str, ...]:
    """The keys of ``run.json`` in ``sub_track``, in order."""
    keys = ("format_version", *LIMIT_KEYS)
    return (*keys, *ONLINE_KEYS) if sub_track == ONLINE else keys


def check_run_json(path: str | PathLike, sub_track: str) -> list[Violation]:
    """Check a ``run.json`` file for ``sub_track``.

    Raises ``ValueError`` if ``sub_track`` isn't a sub-track token; that is a
    caller error, not a fault in the file.
    """
    if sub_track not in SUB_TRACKS:
        raise ValueError(f"unknown sub-track {sub_track!r}")
    file = str(path)
    data, violations = canonical_json.read(path)
    if data is None:
        return violations
    violations += json_schema.check_keys(data, keys_for(sub_track), file)
    if not isinstance(data, dict):
        return violations

    violations += json_schema.check_format_version(data, FORMAT_VERSIONS, file)
    for key in (*LIMIT_KEYS, "action_budget"):
        if key in data and not (is_int(data[key]) and data[key] > 0):
            violations.append(
                Violation(
                    "invalid-limit",
                    f"has {key} {data[key]!r}, not a positive integer",
                    Location(file, json_path=f"/{key}"),
                )
            )
    if "simulator_url" in data and not _is_loopback_http(data["simulator_url"]):
        violations.append(
            Violation(
                "invalid-simulator-url",
                f"has simulator_url {data['simulator_url']!r}, not an http URL "
                "on the loopback interface",
                Location(file, json_path="/simulator_url"),
            )
        )
    return violations


def _is_loopback_http(url: object) -> bool:
    if not isinstance(url, str):
        return False
    try:
        parts = urlsplit(url)
        parts.port  # raises ValueError on a bad port
    except ValueError:
        return False
    if parts.scheme != "http" or parts.username is not None or parts.password is not None:
        return False
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        return False
    host = parts.hostname
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
