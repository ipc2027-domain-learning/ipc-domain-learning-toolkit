"""The domain directory: ``check_domain_dir(dir)`` and ``read_domain_dir(dir)``.

A domain directory holds ``domain.pddl`` (the reference domain),
``problems/<stem>.pddl`` (dataset and Online problems), ``heldout/<stem>.pddl``
(held-out problems) and ``recipe.json`` (the dataset recipe). Nothing else is
read, and other files at the top (such as ``SOURCE.md``) are ignored. Every
entry of ``problems/`` and ``heldout/`` must be a problem file whose stem
matches ``[a-z0-9-]+``.

``read_domain_dir`` is the entry point for everything after the check (the
plan and generation): it gives a ``DomainDir`` only when there is no
violation, so its users never re-check anything.

The check runs in stages, each reporting every violation it finds:

1. the layout: the directory, ``domain.pddl``, ``recipe.json`` and the problem
   file stems (here);
2. the recipe, its rules against the files, the caps and the minimums
   (``recipe.resolve_recipe``);
3. the problems and the reference domain themselves, on the files the
   recipe lists (``problems.check``). It runs even when the recipe has other
   faults, on the lists the recipe does give.
"""

from __future__ import annotations

from dataclasses import dataclass
from os import PathLike
from pathlib import Path

from ..subtracks import SUB_TRACKS
from ..violations import Location, Violation
from . import problems as problems_module
from . import recipe as recipe_module
from .recipe import STEM_PATTERN, Recipe, resolve_recipe

DOMAIN = "domain.pddl"
RECIPE = "recipe.json"
PROBLEMS = "problems"
HELDOUT = "heldout"
SUFFIX = ".pddl"

CODES: dict[str, str] = {
    "not-a-directory": "the domain directory path isn't a directory",
    "missing-file": "domain.pddl or recipe.json is missing or isn't a regular file",
    **recipe_module.CODES,
    **problems_module.CODES,
}
"""Every violation code ``check_domain_dir`` can give."""


@dataclass(frozen=True)
class DomainDir:
    """A checked domain directory and its resolved recipe."""

    root: Path
    recipe: Recipe

    @property
    def domain_file(self) -> Path:
        return self.root / DOMAIN

    def problem_file(self, stem: str) -> Path:
        """The file of a dataset or Online problem."""
        return self.root / PROBLEMS / f"{stem}{SUFFIX}"

    def heldout_file(self, stem: str) -> Path:
        """The file of a held-out problem."""
        return self.root / HELDOUT / f"{stem}{SUFFIX}"


def check_domain_dir(directory: str | PathLike) -> list[Violation]:
    """Every violation in the domain directory, each with a code and location."""
    return read_domain_dir(directory)[1]


def read_domain_dir(
    directory: str | PathLike,
) -> tuple[DomainDir | None, list[Violation]]:
    """The checked domain directory, or ``None`` and every violation."""
    root = Path(directory)
    if not root.is_dir():
        return None, [
            Violation(
                "not-a-directory", "is not a directory", Location(file=str(root))
            )
        ]
    violations = [
        Violation("missing-file", f"the domain directory has no {name}", Location(file=str(root / name)))
        for name in (DOMAIN, RECIPE)
        if not (root / name).is_file()
    ]
    problem_files, found = _problem_files(root / PROBLEMS)
    violations += found
    heldout_files, found = _problem_files(root / HELDOUT)
    violations += found
    if not (root / RECIPE).is_file():
        return None, violations
    values, found = resolve_recipe(root / RECIPE, problem_files, heldout_files)
    violations += found
    reference = root / DOMAIN
    violations += problems_module.check(
        reference if reference.is_file() else None,
        [problem_files[s] for s in _listed(values, "problems", "online_problems", files=problem_files)],
        [heldout_files[s] for s in _listed(values, "heldout", files=heldout_files)],
        values.get("sub_tracks", SUB_TRACKS),
    )
    if violations:
        return None, violations
    return DomainDir(root, Recipe(**values)), []


def _listed(values, *keys: str, files: dict[str, Path]) -> list[str]:
    """The stems the lists ``keys`` name, once each in order, that have a file."""
    stems = [stem for key in keys for stem in values.get(key, ())]
    return [stem for stem in dict.fromkeys(stems) if stem in files]


def _problem_files(directory: Path) -> tuple[dict[str, Path], list[Violation]]:
    """Each well-formed stem in ``directory`` and its file, and the faults.

    A missing directory holds no problems (the minimums report it).
    """
    if not directory.is_dir():
        return {}, []
    files: dict[str, Path] = {}
    violations = []
    for path in sorted(directory.iterdir()):
        where = Location(file=str(path))
        if not (path.is_file() and path.name.endswith(SUFFIX)):
            violations.append(
                Violation(
                    "unlisted-problem-file",
                    f"is not a problem file (<stem>{SUFFIX}), so no list can name it",
                    where,
                )
            )
            continue
        stem = path.name[: -len(SUFFIX)]
        if not STEM_PATTERN.fullmatch(stem):
            violations.append(
                Violation(
                    "bad-problem-stem",
                    f"stem {stem!r} doesn't match {STEM_PATTERN.pattern}",
                    where,
                )
            )
            continue
        files[stem] = path
    return files, violations
