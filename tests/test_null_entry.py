"""The null entry in ``examples/null-entry/``: recipe names and labels.

Building and running the images needs Apptainer, so CI checks only the recipes.
"""

import re
from pathlib import Path

from ipc_dlt import check_recipe_name
from ipc_dlt.apptainer_recipe import check_recipe_text

NULL_ENTRY = Path(__file__).resolve().parent.parent / "examples" / "null-entry"
SUB_TRACKS = ("online", "partial", "noisy", "action-only")
REQUIRED_LABELS = {"Name", "Authors", "Description", "License"}


def recipes():
    return sorted(NULL_ENTRY.glob("Apptainer.*"))


def labels(recipe: Path) -> set[str]:
    section = re.search(r"^%labels\n(.*?)(?=^%|\Z)", recipe.read_text(), re.M | re.S)
    assert section, f"{recipe.name} has no %labels section"
    return {line.split()[0] for line in section.group(1).splitlines() if line.strip()}


def test_there_is_one_recipe_per_sub_track():
    assert sorted(r.name for r in recipes()) == sorted(
        f"Apptainer.null.{s}" for s in SUB_TRACKS
    )


def test_recipe_names_pass_check_recipe_name():
    for recipe in recipes():
        assert check_recipe_name(recipe.name) == [], recipe.name


def test_each_recipe_declares_the_four_labels():
    for recipe in recipes():
        assert REQUIRED_LABELS <= labels(recipe), recipe.name


def test_recipes_pass_check_recipe_text():
    for recipe in recipes():
        assert check_recipe_text(recipe.read_text()) == [], recipe.name
