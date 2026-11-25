"""``ipc-dlt check-recipe <file>``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..cli.registry import UsageError, command
from ..apptainer_recipe import check_recipe_name, check_recipe_text
from ..violations import Location, Violation


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("file", type=Path, help="the recipe file")


@command(
    "check-recipe",
    help="check a recipe's filename (Apptainer.<shortname>.<subtrack>), labels and %runscript",
    arguments=_arguments,
)
def check_recipe(args: argparse.Namespace):
    path: Path = args.file
    if not path.is_file():
        raise UsageError(f"{path} is not a file")
    return [
        Violation(v.code, v.message, v.location or Location(file=str(path)))
        for v in (
            *check_recipe_name(path.name),
            *check_recipe_text(path.read_text(errors="replace")),
        )
    ]
