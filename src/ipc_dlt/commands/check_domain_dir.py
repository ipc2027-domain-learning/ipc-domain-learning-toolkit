"""``ipc-dlt check-domain-dir <dir>``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..cli.registry import UsageError, command
from ..generation import check_domain_dir as _check_domain_dir


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("dir", type=Path, help="the domain directory")


@command(
    "check-domain-dir",
    help="check a domain directory: its recipe, layout and problems",
    arguments=_arguments,
)
def check_domain_dir(args: argparse.Namespace):
    if not args.dir.is_dir():
        raise UsageError(f"{args.dir} is not a directory")
    return _check_domain_dir(args.dir)
