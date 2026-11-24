"""regenerate_check: through the public API and the CLI."""

import json

import pytest

from ipc_dlt import regenerate_check
from ipc_dlt.generation import GenerationRefused
from test_cli import ipc_dlt
from test_generate import RECIPE, bundle, seed_file


@pytest.fixture
def setup(tmp_path):
    out = bundle(tmp_path)
    return out, tmp_path / "dout" / "domain", seed_file(tmp_path)


def test_untouched_bundle_passes_and_leaves_nothing(setup, tmp_path):
    out, dom, seed = setup
    before = set(tmp_path.parent.glob(".regenerate.*"))
    r = regenerate_check(out, dom, seed)
    assert r.ok and r.lines() == ["bundle matches"]
    assert set(tmp_path.parent.glob(".regenerate.*")) == before


def test_modified_missing_and_extra_files_are_reported(setup):
    out, dom, seed = setup
    victim = sorted(p for p in (out / "partial" / "traces").glob("*.json"))[0]
    victim.write_text("{}")
    gone = sorted(p for p in (out / "noisy" / "traces").glob("*.json"))[0]
    gone_rel = gone.relative_to(out).as_posix()
    gone.unlink()
    (out / "extra.txt").write_text("x")
    r = regenerate_check(out, dom, seed)
    assert not r.ok
    assert victim.relative_to(out).as_posix() in r.differing
    assert r.missing == [gone_rel]
    assert r.extra == ["extra.txt"]


def test_versions_mismatch_is_reported_first(setup):
    out, dom, seed = setup
    g = json.loads((out / "generation.json").read_text())
    g["versions"]["macq"] = "0.0.0"
    (out / "generation.json").write_text(json.dumps(g))
    r = regenerate_check(out, dom, seed)
    assert r.versions["macq"][0] == "0.0.0"
    assert r.differing == ["generation.json"]
    lines = r.lines()
    assert lines[0].startswith("version differs: macq") and lines[-1] == "differs: generation.json"


def test_input_violations_are_returned_and_non_directory_is_refused(setup, tmp_path):
    out, dom, seed = setup
    bad = tmp_path / "bad.json"
    bad.write_text("nope")
    assert regenerate_check(out, dom, bad).violations
    with pytest.raises(GenerationRefused):
        regenerate_check(tmp_path / "nothing", dom, seed)


def test_command_exit_codes_and_json(setup, tmp_path):
    out, dom, seed = setup
    ok = ipc_dlt("regenerate", "--check", str(out), str(dom), str(seed), "--json")
    assert ok.returncode == 0 and json.loads(ok.stdout)["valid"] is True
    (out / "extra.txt").write_text("x")
    bad = ipc_dlt("regenerate", "--check", str(out), str(dom), str(seed), "--json")
    assert bad.returncode == 1 and json.loads(bad.stdout)["extra"] == ["extra.txt"]
    usage = ipc_dlt("regenerate", "--check", str(out), str(tmp_path / "nodir"), str(seed))
    assert usage.returncode == 2
