"""``ipc-dlt check-dataset <dir>``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..cli.registry import UsageError, command
from ..dataset import check_dataset as _check_dataset


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("dir", type=Path, help="the dataset directory")


@command(
    "check-dataset",
    help="check a dataset directory: every file and their consistency",
    arguments=_arguments,
)
def check_dataset(args: argparse.Namespace):
    if not args.dir.is_dir():
        raise UsageError(f"{args.dir} is not a directory")
    return _check_dataset(args.dir)
