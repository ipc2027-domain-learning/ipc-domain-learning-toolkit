"""``ipc-dlt regenerate --check <bundle> <domain-dir> <seed.json>``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..cli.registry import Outcome, UsageError, command
from ..generation import GenerationRefused, regenerate_check


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--check",
        action="store_true",
        required=True,
        help="rebuild the bundle and compare it with the given one",
    )
    parser.add_argument("bundle", type=Path, help="the bundle directory to check")
    parser.add_argument("domain_dir", type=Path, help="the domain directory")
    parser.add_argument("seed", type=Path, help="the seed file, seed.json")


@command(
    "regenerate",
    help="check that a bundle matches its domain directory and seed",
    arguments=_arguments,
)
def regenerate(args: argparse.Namespace):
    if not args.domain_dir.is_dir():
        raise UsageError(f"{args.domain_dir} is not a directory")
    try:
        report = regenerate_check(args.bundle, args.domain_dir, args.seed)
    except GenerationRefused as e:
        return Outcome.refused(e)
    if report.violations:
        return report.violations
    return Outcome(
        0 if report.ok else 1, "\n".join(report.lines()), report.to_json()
    )
