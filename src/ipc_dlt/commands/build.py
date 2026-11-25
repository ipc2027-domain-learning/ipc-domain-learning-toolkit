"""``ipc-dlt build <recipe> [-o <image>]``."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..apptainer_build import BuildFailed, RecipeRefused, build as _build
from ..cli.registry import Outcome, UsageError, command


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("recipe", type=Path, help="the entry recipe, Apptainer.<shortname>.<subtrack>")
    parser.add_argument("-o", "--output", type=Path, help="the image to write (default <shortname>.<subtrack>.sif beside the recipe)")


@command(
    "build",
    help="check an entry recipe and build it with Apptainer from the recipe's directory",
    arguments=_arguments,
)
def build(args: argparse.Namespace):
    if not args.recipe.is_file():
        raise UsageError(f"{args.recipe} is not a file")
    try:
        image = _build(args.recipe, args.output)
    except RecipeRefused as e:
        return e.violations
    except BuildFailed as e:
        return Outcome.refused(e)
    except FileNotFoundError:
        raise UsageError("apptainer is not installed") from None
    return Outcome.valid(f"built {image}", {"image": str(image)})
