"""``ipc-dlt check-input <dir>``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..cli.registry import UsageError, command
from ..input_dir import check_input_dir


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("dir", type=Path, help="the learner's input directory")


@command(
    "check-input",
    help="check a learner's input directory: the dataset plus run.json",
    arguments=_arguments,
)
def check_input(args: argparse.Namespace):
    if not args.dir.is_dir():
        raise UsageError(f"{args.dir} is not a directory")
    return check_input_dir(args.dir)
