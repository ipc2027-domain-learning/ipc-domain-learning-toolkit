"""The dataset layer: from a domain directory and a seed file to a bundle.

It builds on the contracts layer (the rest of ``ipc_dlt``) and never the other
way round. Its modules:

- ``defaults``: every default, cap and guidance number, as named constants.
  Everything here reads them as ``defaults.NAME`` at call time, so that a test
  can override one with ``monkeypatch.setattr``.
- ``seed``: the seed file (``new_seed``, ``read_seed``).
- ``recipe``: the dataset recipe (``recipe.json``) and its resolution into a
  ``Recipe`` with every default filled in.
- ``problems``: the domain directory's checks of the listed problems and the
  reference domain.
- ``bundle``: ``generate(domain_dir, seed_file, out_dir)``, the bundle.
- ``plan``: ``plan(domain_dir, seed_file)``, the pre-generation analysis (no walks)
  and the size estimates that ``generate`` can warn about.
- ``regenerate``: ``regenerate_check(bundle, domain_dir, seed_file)``.
- ``domain_dir``: the domain directory (``check_domain_dir``), and
  ``read_domain_dir``, the one entry point that later steps (the plan and
  generation) use to get a checked ``DomainDir``.
"""

from . import defaults
from .domain_dir import DomainDir, check_domain_dir, read_domain_dir
from .bundle import GenerationRefused, generate
from .plan import Plan, plan
from .recipe import Recipe
from .regenerate import RegenerateReport, regenerate_check
from .seed import new_seed, read_seed

__all__ = [
    "DomainDir",
    "GenerationRefused",
    "Plan",
    "Recipe",
    "RegenerateReport",
    "check_domain_dir",
    "defaults",
    "generate",
    "new_seed",
    "plan",
    "read_domain_dir",
    "read_seed",
    "regenerate_check",
]
