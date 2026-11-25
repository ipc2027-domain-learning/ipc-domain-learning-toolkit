"""``ipc-dlt check-host [--limits <file>]``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..cli.registry import Outcome, UsageError, command
from ..host import probe_host
from ..limits import check_limits, load_limits


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--limits", type=Path, help="a limits.json whose quotas to check space against")


def render(report: dict) -> str:
    lines = []
    for c in report["checks"]:
        lines.append(f"{'ok  ' if c['ok'] else 'FAIL'} {c['name']}: {c['message']}")
        if not c["ok"] and c["fix"]:
            lines.append(f"     fix: {c['fix']}")
    lines.append("host ok" if report["valid"] else "host can't run the harness")
    return "\n".join(lines)


@command(
    "check-host",
    help="check that this machine can run the harness (Apptainer 1.x, user namespaces, loopback, space)",
    arguments=_arguments,
)
def check_host(args: argparse.Namespace):
    if args.limits is not None:
        if not args.limits.is_file():
            raise UsageError(f"{args.limits} is not a file")
        if check_limits(args.limits):
            raise UsageError(f"{args.limits} is not a valid limits file")
    report = probe_host(load_limits(args.limits))
    return Outcome(0 if report["valid"] else 1, render(report), report)
