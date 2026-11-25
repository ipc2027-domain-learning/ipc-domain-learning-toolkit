"""``ipc-dlt run <image> <bundle> <sub-track> <run-dir> [--limits <file>]``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..cli.registry import Outcome, UsageError, command
from ..run import RunRefused, run as _run


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("image", type=Path, help="the entry image (.sif)")
    parser.add_argument("bundle", type=Path, help="a bundle written by ipc-dlt generate")
    parser.add_argument("sub_track", metavar="sub-track", help="noisy, partial or action-only")
    parser.add_argument("run_dir", metavar="run-dir", type=Path, help="an empty (or new) run directory")
    parser.add_argument("--limits", type=Path, help="a limits.json overriding the defaults")


def summary(record: dict) -> str:
    how = record["ended_by"] if record["ended_by"] != "none" else "ended on its own"
    if record["ended_by"] == "none":
        how += (
            f" (exit code {record['exit_code']})"
            if record["exit_code"] is not None
            else f" (signal {record['signal']})"
        )
    model = "a model was left" if record["model_present"] else "no model was left"
    lines = [
        f"ended by: {how}",
        f"wall time: {record['wall_seconds']:.1f} s",
        f"peak memory: {record['peak_rss_bytes'] / 2**20:.0f} MiB",
        model,
    ]
    lines += [f"violation: {code}" for code in record["violations"]]
    return "\n".join(lines)


@command(
    "run",
    help="run an entry image on a bundle's fixed-trace sub-track exactly as the competition will",
    arguments=_arguments,
)
def run(args: argparse.Namespace):
    if args.limits is not None and not args.limits.is_file():
        raise UsageError(f"{args.limits} is not a file")
    try:
        record = _run(args.image, args.bundle, args.sub_track, args.run_dir, args.limits)
    except RunRefused as e:
        return Outcome.refused(e)
    return Outcome(0, summary(record), record)
