"""``ipc-dlt generate <domain-dir> <seed.json> <out-dir>``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..cli.registry import Outcome, UsageError, command
from ..generation import GenerationRefused, generate as _generate, plan as _plan


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("domain_dir", type=Path, help="the domain directory")
    parser.add_argument("seed", type=Path, help="the seed file, seed.json")
    parser.add_argument(
        "out_dir", type=Path, nargs="?", help="the bundle directory to create"
    )
    parser.add_argument(
        "--plan", action="store_true", help="print the analysis and write nothing"
    )
    parser.add_argument(
        "--continue-over-cap",
        action="store_true",
        help="suppress the size estimate warning (the written size limit still applies)",
    )


@command(
    "generate",
    help="generate a domain bundle from a domain directory and a seed",
    arguments=_arguments,
)
def generate(args: argparse.Namespace):
    if not args.domain_dir.is_dir():
        raise UsageError(f"{args.domain_dir} is not a directory")
    if args.plan:
        report = _plan(args.domain_dir, args.seed)
        if report.violations:
            return report.violations
        return Outcome.valid(
            report.text() + ("\n" + report.warning() if report.over_cap else ""),
            report.to_dict(),
            1 if report.over_cap else 0,
        )
    if args.out_dir is None:
        raise UsageError("out_dir is required unless --plan is given")
    try:
        violations = _generate(
            args.domain_dir, args.seed, args.out_dir, args.continue_over_cap
        )
    except GenerationRefused as e:
        return Outcome.refused(e)
    if violations:
        return violations
    return Outcome.valid(f"wrote {args.out_dir}", {"bundle": str(args.out_dir)})
