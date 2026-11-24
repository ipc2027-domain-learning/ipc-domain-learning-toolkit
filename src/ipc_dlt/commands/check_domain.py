"""``ipc-dlt check-domain <domain> <shell>``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..cli.registry import UsageError, command
from ..domain_check import check_domain as _check_domain


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("domain", type=Path, help="the learned domain model")
    parser.add_argument("shell", type=Path, help="the domain shell")


@command(
    "check-domain",
    help="check a learned domain model against its domain shell",
    arguments=_arguments,
)
def check_domain(args: argparse.Namespace):
    for path in (args.domain, args.shell):
        if not path.is_file():
            raise UsageError(f"{path} is not a file")
    return _check_domain(args.domain, args.shell)
