"""``ipc-dlt simulator <bundle>``: serve the Online simulator."""

from __future__ import annotations

import argparse

from .. import simulator
from ..cli.registry import UsageError, command


def _arguments(parser: argparse.ArgumentParser) -> None:
    simulator.add_arguments(parser)


@command(
    "simulator",
    help="serve a bundle's Online problems over HTTP on 127.0.0.1",
    arguments=_arguments,
)
def simulator_command(args: argparse.Namespace):
    if not (args.bundle / "online-problems").is_dir():
        raise UsageError(f"{args.bundle} has no online-problems directory")
    try:
        simulator.run(args)
    except ValueError as e:
        raise UsageError(str(e)) from None
    return None
