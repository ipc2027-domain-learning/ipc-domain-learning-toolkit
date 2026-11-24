"""The subcommand registry.

A command module in :mod:`ipc_dlt.commands` registers itself with
:func:`command`. Every module in that package is imported when the CLI starts,
so adding a command never touches a shared list.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from dataclasses import dataclass

from ..violations import Violation


@dataclass(frozen=True)
class Outcome:
    """A command's own result, for an exit code that isn't about violations.

    ``text`` is printed as is; with ``--json`` the ``payload`` is printed
    instead. ``exit_code`` is 0 or 1.
    """

    exit_code: int
    text: str
    payload: dict

    @classmethod
    def refused(cls, exc: Exception) -> Outcome:
        """A refusal (exit code 1) carrying the exception's message."""
        return cls(
            1, f"refused: {exc}", {"valid": False, "violations": [], "refused": str(exc)}
        )

    @classmethod
    def valid(cls, text: str, extra: dict, exit_code: int = 0) -> Outcome:
        """A result with no violations; ``extra`` is added to the JSON payload."""
        return cls(exit_code, text, {"valid": True, "violations": [], **extra})


Run = Callable[[argparse.Namespace], "list[Violation] | Outcome | None"]
AddArguments = Callable[[argparse.ArgumentParser], None]


class UsageError(Exception):
    """Raised by a command for a usage error (exit code 2), such as a missing file."""


@dataclass(frozen=True)
class Command:
    name: str
    help: str
    run: Run
    add_arguments: AddArguments | None = None


COMMANDS: dict[str, Command] = {}


def command(name: str, *, help: str, arguments: AddArguments | None = None):
    """Register the decorated function as the subcommand ``name``.

    The function takes the parsed arguments and returns the violations found
    (exit code 0 if none, 1 otherwise), an ``Outcome``, or ``None`` if it wrote its own output
    and succeeded. ``--json`` is added to every command; it is ``args.json``.
    """

    def register(run: Run) -> Run:
        if name in COMMANDS:
            raise ValueError(f"command {name!r} is registered twice")
        COMMANDS[name] = Command(name, help, run, arguments)
        return run

    return register
