"""The ``ipc-dlt`` command.

Exit codes: 0 valid, 1 violations, 2 usage error.
"""

from __future__ import annotations

import argparse
import importlib
import json
import pkgutil
import sys
from collections.abc import Sequence

from .. import commands as _commands_package
from ..violations import Violation
from .registry import COMMANDS, Command, Outcome, UsageError, command

__all__ = ["Command", "UsageError", "command", "main"]

EXIT_VALID = 0
EXIT_VIOLATIONS = 1
EXIT_USAGE = 2


def _load_commands() -> None:
    for module in pkgutil.iter_modules(_commands_package.__path__):
        importlib.import_module(f"{_commands_package.__name__}.{module.name}")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ipc-dlt",
        description="IPC 2027 Domain Learning Track toolkit.",
        epilog="Exit codes: 0 valid, 1 violations, 2 usage error.",
    )
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")
    for cmd in sorted(COMMANDS.values(), key=lambda c: c.name):
        sub = subparsers.add_parser(cmd.name, help=cmd.help, description=cmd.help)
        sub.add_argument(
            "--json", action="store_true", help="write the report as JSON"
        )
        if cmd.add_arguments is not None:
            cmd.add_arguments(sub)
        sub.set_defaults(_command=cmd, _parser=sub)
    return parser


def _no_arguments(parser: argparse.ArgumentParser) -> int:
    parser.print_help(sys.stderr)
    parser.exit(EXIT_USAGE, "ipc-dlt: error: a command is required\n")


def _report(violations: list[Violation], as_json: bool) -> None:
    if as_json:
        report = {
            "valid": not violations,
            "violations": [v.to_dict() for v in violations],
        }
        print(json.dumps(report, indent=2))
        return
    if not violations:
        print("valid: no violations")
        return
    for v in violations:
        where = ""
        if v.location is not None:
            loc = v.location
            where = ":".join(
                str(p) for p in (loc.file, loc.line, loc.json_path) if p is not None
            )
            where += ": " if where else ""
        print(f"{where}{v.code}: {v.message}")


def main(argv: Sequence[str] | None = None) -> int:
    _load_commands()
    parser = _parser()
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv:
        return _no_arguments(parser)
    args = parser.parse_args(argv)
    if args.command is None:
        parser.error("a command is required")
    try:
        result = args._command.run(args)
    except UsageError as e:
        args._parser.error(str(e))
    if result is None:
        return EXIT_VALID
    if isinstance(result, Outcome):
        print(json.dumps(result.payload, indent=2) if args.json else result.text)
        return result.exit_code
    _report(result, args.json)
    return EXIT_VIOLATIONS if result else EXIT_VALID
