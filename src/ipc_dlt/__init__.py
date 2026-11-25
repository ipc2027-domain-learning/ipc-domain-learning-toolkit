"""IPC 2027 Domain Learning Toolkit."""

from .atoms import atom_set
from .dataset import check_dataset
from .dataset_json import check_dataset_json
from .domain_check import check_domain
from .generation import (
    check_domain_dir,
    generate,
    new_seed,
    plan,
    read_seed,
    regenerate_check,
)
from .heldout import check_heldout
from .host import probe_host
from .initial_states import check_initial_states
from .input_dir import check_input_dir
from .limits import check_limits
from .apptainer_build import build
from .apptainer_recipe import check_recipe_name, check_recipe_text
from .run import run
from .run_json import check_run_json
from .shell import ShellError, shell
from .traces import check_trace
from .violations import Location, Violation

__all__ = [
    "Location",
    "ShellError",
    "Violation",
    "atom_set",
    "check_dataset",
    "check_dataset_json",
    "check_domain",
    "check_domain_dir",
    "check_heldout",
    "check_initial_states",
    "check_input_dir",
    "check_limits",
    "build",
    "check_recipe_name",
    "check_recipe_text",
    "check_run_json",
    "check_trace",
    "generate",
    "new_seed",
    "plan",
    "probe_host",
    "read_seed",
    "regenerate_check",
    "run",
    "shell",
]
