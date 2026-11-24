"""``ipc-dlt check-heldout <dir>``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..cli.registry import UsageError, command
from ..heldout import check_heldout as _check_heldout


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("dir", type=Path, help="the held-out problem directory")


@command(
    "check-heldout",
    help="check a held-out problem directory (domain.pddl and problems/)",
    arguments=_arguments,
)
def check_heldout(args: argparse.Namespace):
    if not args.dir.is_dir():
        raise UsageError(f"{args.dir} is not a directory")
    return _check_heldout(args.dir)
