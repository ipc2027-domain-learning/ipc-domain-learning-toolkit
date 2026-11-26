"""The Online explorer in ``examples/online-explorer/``: its recipe, its copy of the
simulator client, and a real run on the practice bundle."""

import json
import shutil
from pathlib import Path

import pytest

import ipc_dlt.simulator_client as client
from ipc_dlt.apptainer_build import build as build_image
from ipc_dlt.apptainer_recipe import check_recipe_text
from test_cli import ipc_dlt
from test_run import PRACTICE

EXPLORER = Path(__file__).resolve().parent.parent / "examples" / "online-explorer"
RECIPE = EXPLORER / "Apptainer.explorer.online"


def test_its_copy_of_the_client_is_identical_to_the_toolkits():
    assert (EXPLORER / "simulator_client.py").read_bytes() == Path(client.__file__).read_bytes()


def test_its_recipe_passes_check_recipe():
    r = ipc_dlt("check-recipe", RECIPE, "--json")
    assert r.returncode == 0, r.stdout + r.stderr


def test_explorer_leaves_a_model_if_grounding_is_interrupted(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXPLORER))
    import explorer

    inputs, output = tmp_path / "input", tmp_path / "output"
    shutil.copytree(PRACTICE / "online", inputs)
    (inputs / "run.json").write_text(json.dumps({"wall_clock_seconds": 60}))
    output.mkdir()

    def interrupted(*args):
        raise RuntimeError("grounding interrupted")

    monkeypatch.setattr(explorer, "ground_actions", interrupted)
    with pytest.raises(RuntimeError, match="grounding interrupted"):
        explorer.main(inputs, output)
    assert (output / "domain.pddl").read_bytes() == (inputs / "domain.pddl").read_bytes()


@pytest.mark.apptainer
@pytest.mark.skipif(shutil.which("apptainer") is None, reason="needs Apptainer")
def test_the_explorer_runs_in_online_on_the_practice_bundle(tmp_path):
    work = tmp_path / "entry"
    shutil.copytree(EXPLORER, work)
    image = build_image(work / RECIPE.name)
    d = tmp_path / "r"
    limits = tmp_path / "limits.json"
    limits.write_text(json.dumps({"wall_clock_seconds": 60, "action_budget": 200}, indent=2) + "\n")
    r = ipc_dlt("run", image, PRACTICE, "online", d, "--limits", limits, "--json")
    assert r.returncode == 0, r.stderr + r.stdout
    record = json.loads(r.stdout)
    assert record["ended_by"] == "none"
    assert record["model_present"] is True and record["violations"] == []
    assert record["attempts_used"] > 0
    assert (d / "simulator.jsonl").stat().st_size > 0
