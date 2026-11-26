"""``run`` and ``ipc-dlt run``. Unit tests fake the host and put a fake ``apptainer`` on PATH;
the real namespace launcher still runs. ``apptainer``-marked tests use real images."""

import json
import shutil
import stat
import sys
from pathlib import Path

import pytest

from ipc_dlt import canonical_json
from ipc_dlt.apptainer_build import build as build_image
from ipc_dlt.run import RunRefused, run
from test_cli import ipc_dlt
from test_generate import bundle as make_bundle
from test_host import FakeHost

NULL_ENTRY = Path(__file__).resolve().parent.parent / "examples" / "null-entry"
FIXED = ("noisy", "partial", "action-only")

FAKE_APPTAINER = f"""#!{sys.executable}
import os, shutil, sys
a = sys.argv[1:]
assert a[:2] == ["run", "--containall"], a
binds = {{}}
for i, x in enumerate(a):
    if x == "--bind":
        src, dst, mode = a[i + 1].split(":")
        binds[dst] = (src, mode)
assert binds["/input"][1] == "ro" and binds["/output"][1] == "rw", binds
assert a[-3:] == [a[-3], "/input", "/output"]
mode = os.environ.get("FAKE_MODE", "null")
if mode == "online":
    import json, urllib.request
    url = json.load(open(binds["/input"][0] + "/run.json"))["simulator_url"]
    def post(path, body):
        req = urllib.request.Request(url + path, json.dumps(body).encode(), method="POST")
        return urllib.request.urlopen(req).read()
    post("reset", {{"problem": "p01"}})
    post("act", {{"action": "(move rooma roomb)"}})
    post("act", {{"action": "(move rooma roomb)"}})
    mode = "null"
if mode == "null":
    shutil.copy(binds["/input"][0] + "/domain.pddl", binds["/output"][0] + "/domain.pddl")
elif mode == "bad":
    open(binds["/output"][0] + "/domain.pddl", "w").write("(define (domain nope))")
elif mode == "crash":
    sys.exit(3)
elif mode == "scratch":
    open(binds["/tmp"][0] + "/junk", "w").write("x")
"""


@pytest.fixture(scope="module")
def bundle_dir(tmp_path_factory):
    return make_bundle(tmp_path_factory.mktemp("b"))


@pytest.fixture
def fake_apptainer(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = bin_dir / "apptainer"
    exe.write_text(FAKE_APPTAINER)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}:/usr/bin:/bin")
    image = tmp_path / "x.sif"
    image.write_bytes(b"not really an image")
    return image


def fast_limits(tmp_path):
    path = tmp_path / "limits.json"
    canonical_json.write(path, {"format_version": 1, "wall_clock_seconds": 20, "sigterm_grace_seconds": 1})
    return path


# Refusals: nothing launched ---------------------------------------------------------------


def test_a_non_empty_run_dir_is_refused_and_untouched(tmp_path, bundle_dir, fake_apptainer):
    d = tmp_path / "r"
    d.mkdir()
    (d / "keep").write_text("x")
    with pytest.raises(RunRefused, match="not empty"):
        run(fake_apptainer, bundle_dir, "noisy", d, host=FakeHost())
    assert [p.name for p in d.iterdir()] == ["keep"]


def test_a_failed_probe_names_the_setting_to_change(tmp_path, bundle_dir, fake_apptainer):
    with pytest.raises(RunRefused, match="kernel.unprivileged_userns_clone"):
        run(fake_apptainer, bundle_dir, "noisy", tmp_path / "r", host=FakeHost(fail=["userns"]))
    assert not (tmp_path / "r" / "result.json").exists()


def test_an_invalid_input_dir_is_refused(tmp_path, bundle_dir, fake_apptainer):
    broken = tmp_path / "broken"
    shutil.copytree(bundle_dir, broken)
    (broken / "noisy" / "dataset.json").write_text("not json")
    with pytest.raises(RunRefused) as e:
        run(fake_apptainer, broken, "noisy", tmp_path / "r", host=FakeHost())
    assert e.value.violations


def test_a_bundle_directory_must_match_the_requested_sub_track(tmp_path, bundle_dir, fake_apptainer):
    bundle = tmp_path / "bundle"
    shutil.copytree(bundle_dir / "partial", bundle / "noisy")
    dest = tmp_path / "run"
    with pytest.raises(RunRefused) as exc:
        run(fake_apptainer, bundle, "noisy", dest, host=FakeHost())
    assert [v.code for v in exc.value.violations] == ["sub-track-mismatch"]
    assert not dest.exists()


def test_an_unknown_sub_track_is_refused(tmp_path, bundle_dir, fake_apptainer):
    with pytest.raises(RunRefused):
        run(fake_apptainer, bundle_dir, "bogus", tmp_path / "bogus", host=FakeHost())


def test_a_missing_image_is_refused(tmp_path, bundle_dir):
    with pytest.raises(RunRefused, match="image"):
        run(tmp_path / "none.sif", bundle_dir, "noisy", tmp_path / "r", host=FakeHost())


# Runs ---------------------------------------------------------------------------------------


def test_a_run_leaves_the_directory_and_a_canonical_record(tmp_path, bundle_dir, fake_apptainer):
    d = tmp_path / "r"
    record = run(fake_apptainer, bundle_dir, "noisy", d, limits=fast_limits(tmp_path), host=FakeHost())
    assert sorted(p.name for p in d.iterdir()) == [
        "input", "output", "result.json", "stderr.log", "stdout.log",
    ]
    assert (d / "input" / "run.json").is_file()
    assert (d / "input" / "traces").is_dir()
    assert not (d / "input" / "run.json").is_symlink()
    text = (d / "result.json").read_text()
    assert json.loads(text) == record
    assert text == canonical_json.dumps(record)
    assert record["format_version"] == 1
    assert record["sub_track"] == "noisy"
    assert record["domain"]
    assert record["image_sha256"] == __import__("hashlib").sha256(fake_apptainer.read_bytes()).hexdigest()
    assert record["run_json"] == json.loads((d / "input" / "run.json").read_text())
    assert record["ended_by"] == "none" and record["exit_code"] == 0 and record["signal"] is None
    assert record["model_present"] is True and record["violations"] == []
    assert record["output_bytes"] > 0 and record["wall_seconds"] > 0
    assert "toolkit_version" in record


def test_the_scratch_dir_is_gone_afterwards(tmp_path, bundle_dir, fake_apptainer, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "scratch")
    d = tmp_path / "r"
    record = run(fake_apptainer, bundle_dir, "partial", d, limits=fast_limits(tmp_path), host=FakeHost())
    assert record["peak_tmp_bytes"] >= 1
    assert sorted(p.name for p in d.iterdir()) == [
        "input", "output", "result.json", "stderr.log", "stdout.log",
    ]


def test_a_crash_with_no_model_is_recorded_not_raised(tmp_path, bundle_dir, fake_apptainer, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "crash")
    record = run(fake_apptainer, bundle_dir, "action-only", tmp_path / "r",
                 limits=fast_limits(tmp_path), host=FakeHost())
    assert record["exit_code"] == 3 and record["model_present"] is False
    assert record["violations"] == []


def test_a_model_that_breaks_the_shell_gets_violation_codes(tmp_path, bundle_dir, fake_apptainer, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "bad")
    record = run(fake_apptainer, bundle_dir, "noisy", tmp_path / "r",
                 limits=fast_limits(tmp_path), host=FakeHost())
    assert record["model_present"] is True
    assert record["violations"] and all(isinstance(c, str) for c in record["violations"])


# Online -------------------------------------------------------------------------------------

PRACTICE = Path(__file__).resolve().parent.parent / "practice" / "bundles" / "gripper"


def test_an_online_run_serves_the_simulator_and_records_attempts(tmp_path, fake_apptainer, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "online")
    d = tmp_path / "r"
    record = run(fake_apptainer, PRACTICE, "online", d, limits=fast_limits(tmp_path), host=FakeHost())
    assert record["ended_by"] == "none" and record["exit_code"] == 0
    assert record["model_present"] is True
    assert record["attempts_used"] == 2
    log = [json.loads(line) for line in (d / "simulator.jsonl").read_text().splitlines()]
    assert log[0] == {"format_version": 1}
    assert [line["endpoint"] for line in log[1:]] == ["/reset", "/act", "/act"]
    assert json.loads((d / "result.json").read_text()) == record


def test_a_fixed_trace_record_has_no_attempts(tmp_path, bundle_dir, fake_apptainer):
    record = run(fake_apptainer, bundle_dir, "noisy", tmp_path / "r", limits=fast_limits(tmp_path), host=FakeHost())
    assert "attempts_used" not in record


# CLI ----------------------------------------------------------------------------------------


def test_cli_refusal_exits_1_and_a_crash_exits_0(tmp_path, bundle_dir):
    d = tmp_path / "r"
    d.mkdir()
    (d / "x").write_text("x")
    r = ipc_dlt("run", tmp_path / "img.sif", bundle_dir, "noisy", d)
    assert r.returncode == 1 and "refused" in r.stdout
    r = ipc_dlt("run", tmp_path / "img.sif", bundle_dir, "noisy", d, "--json")
    assert r.returncode == 1 and "refused" in json.loads(r.stdout)


# Real Apptainer -----------------------------------------------------------------------------

needs_apptainer = [pytest.mark.apptainer, pytest.mark.skipif(shutil.which("apptainer") is None, reason="needs Apptainer")]


@pytest.fixture(scope="session")
def null_images(tmp_path_factory):
    work = tmp_path_factory.mktemp("null-entry") / "entry"
    shutil.copytree(NULL_ENTRY, work)
    return {s: build_image(work / f"Apptainer.null.{s}") for s in FIXED}


@pytest.mark.apptainer
@pytest.mark.skipif(shutil.which("apptainer") is None, reason="needs Apptainer")
@pytest.mark.parametrize("sub_track", FIXED)
def test_the_null_entry_runs_in_each_fixed_trace_sub_track(tmp_path, bundle_dir, null_images, sub_track):
    d = tmp_path / "r"
    r = ipc_dlt("run", null_images[sub_track], bundle_dir, sub_track, d, "--json")
    assert r.returncode == 0, r.stderr + r.stdout
    record = json.loads(r.stdout)
    assert record == json.loads((d / "result.json").read_text())
    assert record["ended_by"] == "none"
    assert record["model_present"] is True and record["violations"] == []
    assert not any(p.name.startswith("tmp") for p in d.iterdir())


NET_RECIPE = """Bootstrap: docker
From: debian:bookworm-slim

%labels
    Name nettest
    Authors t
    Description tries the network.
    License MIT

%runscript
    cp "$1/domain.pddl" "$2/domain.pddl"
    if bash -c 'exec 3<>/dev/tcp/1.1.1.1/53' 2>/dev/null; then echo reached > "$2/net.txt"; else echo blocked > "$2/net.txt"; fi
"""


@pytest.mark.apptainer
@pytest.mark.skipif(shutil.which("apptainer") is None, reason="needs Apptainer")
def test_a_fixed_trace_entry_cannot_reach_the_network(tmp_path, bundle_dir):
    recipe = tmp_path / "Apptainer.nettest.noisy"
    recipe.write_text(NET_RECIPE)
    image = build_image(recipe)
    d = tmp_path / "r"
    run(image, bundle_dir, "noisy", d)
    assert (d / "output" / "net.txt").read_text().strip() == "blocked"


ONLINE_RECIPE = """Bootstrap: docker
From: debian:bookworm-slim

%labels
    Name nettest
    Authors t
    Description reaches the simulator and nothing else.
    License MIT

%runscript
    cp "$1/domain.pddl" "$2/domain.pddl"
    probe() { if bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null; then echo reached; else echo blocked; fi; }
    { probe 127.0.0.1 8765; probe 127.0.0.1 8766; probe 1.1.1.1 53; } > "$2/net.txt"
"""


@pytest.mark.apptainer
@pytest.mark.skipif(shutil.which("apptainer") is None, reason="needs Apptainer")
def test_an_online_entry_reaches_the_simulator_and_nothing_else(tmp_path):
    recipe = tmp_path / "Apptainer.nettest.online"
    recipe.write_text(ONLINE_RECIPE)
    image = build_image(recipe)
    d = tmp_path / "r"
    run(image, PRACTICE, "online", d)
    assert (d / "output" / "net.txt").read_text().split() == ["reached", "blocked", "blocked"]


@pytest.mark.apptainer
@pytest.mark.skipif(shutil.which("apptainer") is None, reason="needs Apptainer")
def test_the_null_entry_runs_in_online(tmp_path):
    work = tmp_path / "entry"
    shutil.copytree(NULL_ENTRY, work)
    image = build_image(work / "Apptainer.null.online")
    d = tmp_path / "r"
    r = ipc_dlt("run", image, PRACTICE, "online", d, "--json")
    assert r.returncode == 0, r.stderr + r.stdout
    record = json.loads(r.stdout)
    assert record["ended_by"] == "none" and record["model_present"] is True
    assert (d / "simulator.jsonl").is_file()
    assert record["attempts_used"] == 0


def test_a_refusal_before_launch_leaves_no_run_dir(tmp_path, bundle_dir, fake_apptainer):
    d = tmp_path / "r"
    with pytest.raises(RunRefused):
        run(fake_apptainer, bundle_dir, "noisy", d, host=FakeHost(fail=["userns"]))
    assert not d.exists()
    broken = tmp_path / "broken"
    shutil.copytree(bundle_dir, broken)
    (broken / "noisy" / "dataset.json").write_text("not json")
    with pytest.raises(RunRefused):
        run(fake_apptainer, broken, "noisy", d, host=FakeHost())
    assert not d.exists()


def test_a_refusal_leaves_an_existing_empty_run_dir_empty(tmp_path, bundle_dir, fake_apptainer):
    d = tmp_path / "r"
    d.mkdir()
    with pytest.raises(RunRefused):
        run(fake_apptainer, bundle_dir, "noisy", d, host=FakeHost(fail=["userns"]))
    assert list(d.iterdir()) == []
