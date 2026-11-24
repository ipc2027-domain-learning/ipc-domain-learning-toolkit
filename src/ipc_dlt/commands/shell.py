"""``ipc-dlt shell <reference> <sub-track>``: print a reference domain's shell."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..cli.registry import UsageError, command
from ..shell import ShellError, shell
from ..subtracks import SUB_TRACKS
from ..violations import Location, Violation


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("reference", type=Path, help="the reference domain file")
    parser.add_argument("sub_track", metavar="sub-track", choices=SUB_TRACKS,
                        help=f"one of {', '.join(SUB_TRACKS)}")


@command(
    "shell",
    help="print the domain shell of a reference domain for a sub-track",
    arguments=_arguments,
)
def shell_command(args: argparse.Namespace):
    path: Path = args.reference
    if not path.is_file():
        raise UsageError(f"{path} is not a file")
    try:
        text = shell(path.read_text(), args.sub_track)
    except ShellError as e:
        return [
            Violation(v.code, v.message, v.location or Location(file=str(path)))
            for v in e.violations
        ]
    if args.json:
        print(json.dumps({"valid": True, "violations": [], "shell": text}, indent=2))
    else:
        sys.stdout.write(text)
    return None
