import os
import subprocess
import sys
from importlib.metadata import requires

from packaging.requirements import Requirement


def _requirements():
    return [Requirement(r) for r in requires("ipc-domain-learning-toolkit")]


def test_core_dependencies_are_exactly_the_locked_pins():
    core = {str(r) for r in _requirements() if r.marker is None}
    assert core == {"macq==0.4.1", "pddl==0.6.1", "pddl-utils==0.2.1"}


def test_console_script_is_installed():
    script = os.path.join(os.path.dirname(sys.executable), "ipc-dlt")
    result = subprocess.run([script], stdin=subprocess.DEVNULL, capture_output=True)
    assert result.returncode == 2


def test_the_harness_checks_are_re_exported():
    import ipc_dlt

    for name in ("check_limits", "probe_host", "run"):
        assert name in ipc_dlt.__all__ and callable(getattr(ipc_dlt, name)), name
