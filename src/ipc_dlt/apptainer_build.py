"""Build an entry recipe into an image the way the organizers do.

Apptainer runs with the recipe's own directory as the working directory, so
``%files`` paths are relative to the team repo's root. Its output goes straight
to the terminal as it happens.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from .apptainer_recipe import check_recipe_name, check_recipe_text
from .violations import Violation


class RecipeRefused(Exception):
    """The recipe failed the recipe check; Apptainer was not called."""

    def __init__(self, violations: list[Violation]):
        self.violations = violations
        super().__init__("; ".join(f"{v.code}: {v.message}" for v in violations))


class BuildFailed(Exception):
    """Apptainer exited non-zero."""

    def __init__(self, returncode: int):
        self.returncode = returncode
        super().__init__(f"apptainer build failed with exit code {returncode}")


def default_image(recipe: Path) -> Path:
    """``<shortname>.<subtrack>.sif`` beside the recipe."""
    return recipe.parent / (recipe.name.removeprefix("Apptainer.") + ".sif")


def build(recipe: Path, image: Path | None = None) -> Path:
    """Check ``recipe`` and build it; return the image path.

    Raises ``RecipeRefused`` (nothing is run) or ``BuildFailed``.
    """
    recipe = Path(recipe).resolve()
    violations = [
        *check_recipe_name(recipe.name),
        *check_recipe_text(recipe.read_text(errors="replace")),
    ]
    if violations:
        raise RecipeRefused(violations)
    image = Path(image).resolve() if image is not None else default_image(recipe)
    result = subprocess.run(
        ["apptainer", "build", str(image), str(recipe)], cwd=recipe.parent
    )
    if result.returncode != 0:
        raise BuildFailed(result.returncode)
    return image
