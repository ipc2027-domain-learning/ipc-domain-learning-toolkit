"""``ipc-dlt new-seed <path>``."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..cli.registry import UsageError, command
from ..generation import new_seed as _new_seed


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("path", type=Path, help="the seed file to create")


@command(
    "new-seed",
    help="write a new seed file with a 128-bit seed (refuses an existing file)",
    arguments=_arguments,
)
def new_seed(args: argparse.Namespace):
    try:
        _new_seed(args.path)
    except FileExistsError:
        raise UsageError(f"{args.path} already exists") from None
    except OSError as e:
        raise UsageError(f"can't write {args.path}: {e.strerror}") from None
    # The seed is secret: never print it.
    if args.json:
        print(json.dumps({"written": str(args.path)}, indent=2))
    else:
        print(f"wrote {args.path}")
    return None
