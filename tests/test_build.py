"""``ipc_dlt.apptainer_build`` and ``ipc-dlt build``. Apptainer is faked at the subprocess seam."""

import shutil
import subprocess
from pathlib import Path

import pytest

from ipc_dlt import apptainer_build as build_module
from ipc_dlt.apptainer_build import BuildFailed, RecipeRefused, build

NULL_ENTRY = Path(__file__).resolve().parent.parent / "examples" / "null-entry"
GOOD = (
    "Bootstrap: docker\nFrom: debian:bookworm-slim\n\n"
    "%labels\n    Name x\n    Authors a\n    Description d\n    License MIT\n\n"
    "%runscript\n    exec /opt/entry/run.sh\n"
)


@pytest.fixture
def calls(monkeypatch):
    class Calls(list):
        pass

    seen = Calls()

    def fake_run(cmd, **kwargs):
        seen.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, fake_run.returncode)

    fake_run.returncode = 0
    monkeypatch.setattr(build_module.subprocess, "run", fake_run)
    seen.fake = fake_run
    return seen


def recipe(tmp_path, name="Apptainer.mine.partial", text=GOOD):
    path = tmp_path / name
    path.write_text(text)
    return path


def test_builds_from_the_recipes_directory_into_the_default_image(tmp_path, calls):
    r = recipe(tmp_path)
    image = build(r)
    assert image == tmp_path / "mine.partial.sif"
    (cmd, kwargs), = calls
    assert cmd[:2] == ["apptainer", "build"]
    assert cmd[-2:] == [str(image), str(r)]
    assert Path(kwargs["cwd"]) == tmp_path


def test_output_option_overrides_the_image(tmp_path, calls):
    out = tmp_path / "elsewhere.sif"
    assert build(recipe(tmp_path), out) == out
    assert str(out) in calls[0][0]


def test_a_recipe_failing_the_check_is_refused_without_calling_apptainer(tmp_path, calls):
    with pytest.raises(RecipeRefused) as e:
        build(recipe(tmp_path, text="Bootstrap: docker\n"))
    assert "missing-runscript" in [v.code for v in e.value.violations]
    assert calls == []


def test_a_badly_named_recipe_is_refused(tmp_path, calls):
    with pytest.raises(RecipeRefused):
        build(recipe(tmp_path, name="Apptainer.Mine.partial"))
    assert calls == []


def test_apptainer_failure_raises(tmp_path, calls):
    calls.fake.returncode = 255
    with pytest.raises(BuildFailed) as e:
        build(recipe(tmp_path))
    assert e.value.returncode == 255


def test_cli_exits_nonzero_on_refusal_and_failure(tmp_path, calls, monkeypatch):
    from ipc_dlt.cli import main

    assert main(["build", str(recipe(tmp_path))]) == 0
    assert main(["build", str(recipe(tmp_path, "Apptainer.bad.partial", "x"))]) == 1
    calls.fake.returncode = 1
    assert main(["build", str(recipe(tmp_path))]) == 1
    with pytest.raises(SystemExit) as e:
        main(["build", str(tmp_path / "nope")])
    assert e.value.code == 2


@pytest.mark.apptainer
@pytest.mark.skipif(shutil.which("apptainer") is None, reason="needs Apptainer")
def test_null_entry_recipes_build_from_their_own_directory(tmp_path):
    work = tmp_path / "entry"
    shutil.copytree(NULL_ENTRY, work)
    for r in sorted(work.glob("Apptainer.*")):
        image = build(r)
        assert image == work / (r.name.removeprefix("Apptainer.") + ".sif")
        assert image.is_file()


def test_relative_recipe_and_image_paths_are_made_absolute(tmp_path, calls, monkeypatch):
    recipe(tmp_path)
    monkeypatch.chdir(tmp_path)
    image = build(Path("Apptainer.mine.partial"), Path("out.sif"))
    (cmd, kwargs), = calls
    assert cmd[-2:] == [str(tmp_path / "out.sif"), str(tmp_path / "Apptainer.mine.partial")]
    assert image == tmp_path / "out.sif"
