"""generate: the fixed-trace bundle, through the public API and the CLI."""

import hashlib
import json
import socket

import pytest

from ipc_dlt import check_dataset, check_heldout, generate, new_seed
from ipc_dlt.generation import GenerationRefused
from test_cli import ipc_dlt
from test_domain_dir import build, recipe

RECIPE = recipe(traces_per_problem=4, hide_rate=0.5, flip_rate=0.5)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


def seed_file(tmp_path, seed=7, name="seed.json"):
    path = tmp_path / name
    path.write_text(json.dumps({"format_version": 1, "seed": seed}, indent=2) + "\n")
    return path


def bundle(tmp_path, seed=7, out="out", rec=RECIPE, **kw):
    root = build(tmp_path / f"d{out}", rec, **kw)
    out_dir = tmp_path / out
    assert generate(root, seed_file(tmp_path, seed), out_dir) == []
    return out_dir


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def traces(root, sub):
    return {
        p.name: json.loads(p.read_text()) for p in sorted((root / sub / "traces").glob("*.json"))
    }


def test_every_dataset_and_heldout_pass_their_checks(tmp_path):
    out = bundle(tmp_path)
    for sub in ("partial", "noisy", "action-only"):
        assert check_dataset(out / sub) == []
    assert check_heldout(out / "heldout") == []
    assert check_dataset(out / "online") == []


def test_same_inputs_and_seed_give_identical_bytes_and_other_seed_differs(tmp_path):
    a, b = bundle(tmp_path, out="a"), bundle(tmp_path, out="b")
    assert files(a) == files(b)
    c = bundle(tmp_path, seed=8, out="c")
    assert files(a)["partial/traces/0000.json"] != files(c)["partial/traces/0000.json"] or (
        files(a)["generation.json"] != files(c)["generation.json"]
    )
    assert traces(a, "noisy") != traces(c, "noisy")


def test_dataset_json_holds_resolved_values_and_counts(tmp_path):
    out = bundle(tmp_path)
    data = json.loads((out / "partial" / "dataset.json").read_text())
    assert data["hide_rate"] == 0.5 and data["max_trace_length"] == 50
    assert data["problems"] == ["p01", "p02", "p03"]
    assert len(traces(out, "partial")) == 12
    assert json.loads((out / "noisy" / "dataset.json").read_text())["flip_rate"] == 0.5


def test_generation_json_maps_back_and_hashes_match(tmp_path):
    out = bundle(tmp_path)
    meta = json.loads((out / "generation.json").read_text())
    assert list(meta)[:5] == ["format_version", "versions", "domain", "seed", "recipe"]
    assert meta["seed"] == 7 and meta["domain"] == "switches"
    for sub in ("partial", "noisy", "action-only"):
        entry = meta["sub_tracks"][sub]
        for number, (stem, index) in entry["traces"].items():
            trace = json.loads((out / sub / "traces" / f"{number}.json").read_text())
            pid = trace["problem"]
            assert entry["problems"][pid]["stem"] == stem
            assert 0 <= index < 4
    assert set(meta["outputs"]) == set(files(out)) - {"generation.json"}
    for rel, digest in meta["outputs"].items():
        assert hashlib.sha256((out / rel).read_bytes()).hexdigest() == digest
    assert "problems/p-a.pddl" in meta["inputs"] and "recipe.json" in meta["inputs"]


def test_same_walks_across_sub_tracks_with_different_ids_and_order(tmp_path):
    out = bundle(tmp_path, rec=recipe(traces_per_problem=6, hide_rate=0.5, flip_rate=0.5))
    meta = json.loads((out / "generation.json").read_text())["sub_tracks"]
    maps = [meta[s]["traces"] for s in ("partial", "noisy", "action-only")]
    assert maps[0] != maps[1] or maps[1] != maps[2]
    def actions(sub, number):
        return json.loads((out / sub / "traces" / f"{number}.json").read_text())["actions"]
    by_walk = {}
    for sub in ("partial", "noisy", "action-only"):
        for number, key in meta[sub]["traces"].items():
            by_walk.setdefault(tuple(key), []).append(actions(sub, number))
    assert all(a == b == c for a, b, c in by_walk.values())
    ids = [sorted(meta[s]["problems"].items()) for s in ("partial", "noisy", "action-only")]
    assert len({json.dumps(i) for i in ids}) > 1


def test_the_seed_is_in_no_dataset(tmp_path):
    out = bundle(tmp_path, seed=123456789012345)
    for sub in ("partial", "noisy", "action-only"):
        for path in (out / sub).rglob("*"):
            if path.is_file():
                assert b"123456789012345" not in path.read_bytes()


def test_left_out_sub_tracks_have_no_directory(tmp_path):
    out = bundle(tmp_path, rec=recipe(traces_per_problem=2, sub_tracks=["action-only"]))
    assert sorted(p.name for p in out.iterdir()) == ["action-only", "generation.json", "heldout"]


def test_a_non_empty_out_dir_is_refused_and_untouched(tmp_path):
    root = build(tmp_path / "d", RECIPE)
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep").write_text("x")
    with pytest.raises(GenerationRefused):
        generate(root, seed_file(tmp_path), out)
    assert [p.name for p in out.iterdir()] == ["keep"]


def test_an_empty_out_dir_is_filled(tmp_path):
    root = build(tmp_path / "d", RECIPE)
    (tmp_path / "out").mkdir()
    assert generate(root, seed_file(tmp_path), tmp_path / "out") == []
    assert (tmp_path / "out" / "generation.json").is_file()


def test_violations_stop_generation_and_leave_nothing(tmp_path):
    root = build(tmp_path / "d", RECIPE, problems=("p-a",))
    vs = generate(root, seed_file(tmp_path), tmp_path / "out")
    assert vs and not (tmp_path / "out").exists()
    bad = tmp_path / "bad.json"
    bad.write_text("nope")
    vs = generate(build(tmp_path / "e", RECIPE), bad, tmp_path / "out2")
    assert [v.code for v in vs] == ["seed-file-invalid"]
    assert list(tmp_path.glob(".out*")) == []


def test_a_failed_verification_leaves_nothing(tmp_path, monkeypatch):
    import ipc_dlt.generation.bundle as g
    from ipc_dlt.violations import Violation

    monkeypatch.setattr(g, "check_heldout", lambda d: [Violation("x", "y")])
    root = build(tmp_path / "d", RECIPE)
    assert [v.code for v in generate(root, seed_file(tmp_path), tmp_path / "out")] == ["x"]
    assert sorted(p.name for p in tmp_path.iterdir() if "out" in p.name) == []


AUTO = recipe(traces_per_problem=4, flip_rate="auto")


def _states(path):
    return [set(st["true"]) for st in json.loads(path.read_text())["states"]]


def test_auto_flip_rate_resolves_and_flips_exactly_k_atoms(tmp_path):
    out = bundle(tmp_path, out="auto", rec=AUTO)
    truth = bundle(tmp_path, out="truth", rec=recipe(traces_per_problem=4, flip_rate=0))
    meta = json.loads((out / "generation.json").read_text())
    k, pool = meta["recipe"]["flip_target"], meta["pool_size"]
    rate = json.loads((out / "noisy" / "dataset.json").read_text())["flip_rate"]
    assert (k, pool) == (1, 2) and rate == 0.75 == meta["recipe"]["flip_rate"]
    data = json.loads((out / "noisy" / "dataset.json").read_text())
    assert (data["flip_mode"], data["flip_target"]) == ("auto", k)
    assert int(rate * pool) == k
    for name in sorted(p.name for p in (out / "noisy" / "traces").iterdir()):
        for noisy, true in zip(
            _states(out / "noisy" / "traces" / name),
            _states(truth / "noisy" / "traces" / name),
        ):
            assert len(noisy ^ true) == k


def test_an_explicit_flip_rate_is_used_as_given(tmp_path):
    out = bundle(tmp_path)
    meta = json.loads((out / "generation.json").read_text())
    assert meta["recipe"]["flip_target"] is None and meta["recipe"]["flip_rate"] == 0.5
    data = json.loads((out / "noisy" / "dataset.json").read_text())
    assert (data["flip_rate"], data["flip_mode"], data["flip_target"]) == (0.5, "fixed", None)


def test_unreachable_auto_flip_rate_is_reported(tmp_path, monkeypatch):
    from ipc_dlt.generation import defaults

    monkeypatch.setattr(defaults, "AUTO_FLIP_TARGET_FRACTION", 5.0)
    root = build(tmp_path / "d", AUTO)
    vs = generate(root, seed_file(tmp_path), tmp_path / "out")
    assert [v.code for v in vs] == ["flip-rate-unreachable"]
    assert not (tmp_path / "out").exists()


def test_pool_size_and_stats_agree_with_the_traces(tmp_path):
    out = bundle(tmp_path, rec=recipe(traces_per_problem=4, max_trace_length=3,
                                      hide_rate=0.5, flip_rate=0.5))
    meta = json.loads((out / "generation.json").read_text())
    assert list(meta).index("pool_size") == list(meta).index("inputs") + 1
    assert meta["pool_size"] == 2
    for sub, hidden in (("partial", 1), ("noisy", 1), ("action-only", None)):
        stats = meta["sub_tracks"][sub]["stats"]
        lengths = [
            len(json.loads(p.read_text())["actions"])
            for p in (out / sub / "traces").iterdir()
        ]
        assert stats["trace_length_min"] == min(lengths)
        assert stats["trace_length_max"] == max(lengths)
        assert stats["trace_length_mean"] == sum(lengths) / len(lengths)
        assert stats["dead_ends"] == sum(n < 3 for n in lengths)
        assert stats["hidden_or_flipped"] == hidden
    true_counts = [
        len(s) for p in (out / "noisy" / "traces").iterdir() for s in _states(p)
    ]
    assert meta["sub_tracks"]["noisy"]["stats"]["true_atoms_mean"] > 0
    assert true_counts


def test_the_global_random_generator_is_not_used(tmp_path, monkeypatch):
    import random

    def boom(*a, **k):
        raise AssertionError("global random used")

    for name in ("random", "shuffle", "choice", "randint", "seed", "sample"):
        monkeypatch.setattr(random, name, boom)
    bundle(tmp_path)


# CLI -----------------------------------------------------------------------


def test_cli_exit_codes(tmp_path):
    root = build(tmp_path / "d", RECIPE)
    seed = seed_file(tmp_path)
    out = tmp_path / "out"
    ok = ipc_dlt("generate", str(root), str(seed), str(out), "--json")
    assert ok.returncode == 0 and json.loads(ok.stdout)["valid"] is True
    again = ipc_dlt("generate", str(root), str(seed), str(out), "--json")
    assert again.returncode == 1 and "refused" in json.loads(again.stdout)
    bad = build(tmp_path / "e", RECIPE, problems=("p-a",))
    assert ipc_dlt("generate", str(bad), str(seed), str(tmp_path / "o2")).returncode == 1
    assert ipc_dlt("generate", str(tmp_path / "nope"), str(seed), str(tmp_path / "o3")).returncode == 2


# Plan and caps ---------------------------------------------------------------

from ipc_dlt import plan
from ipc_dlt.generation import defaults


def test_plan_reports_each_sub_track_and_writes_nothing(tmp_path):
    root = build(tmp_path / "d", RECIPE)
    before = files(root)
    report = plan(root, seed_file(tmp_path))
    assert report.violations == [] and not report.over_cap
    by = {s.sub_track: s for s in report.sub_tracks}
    assert set(by) == {"partial", "noisy", "action-only"}
    p = by["partial"]
    assert (p.pool_size, p.traces, p.max_states) == (2, 12, 12 * 51)
    assert p.changed_atoms_per_state == 1 and not p.changed_atoms_estimated
    assert p.mean_atom_length == len("(on s1)")
    assert files(root) == before
    assert sorted(tmp_path.glob("*")) == sorted([root.parent, tmp_path / "seed.json"])


def test_plan_labels_auto_as_an_estimate(tmp_path):
    root = build(tmp_path / "d", recipe(traces_per_problem=2))
    noisy = {s.sub_track: s for s in plan(root, seed_file(tmp_path)).sub_tracks}["noisy"]
    assert noisy.changed_atoms_estimated and noisy.changed_atoms_per_state == 1


def test_plan_estimate_bounds_the_real_dataset_size(tmp_path):
    out = bundle(tmp_path)
    report = plan(tmp_path / "dout", seed_file(tmp_path))
    for s in report.sub_tracks:
        real = sum(p.stat().st_size for p in (out / s.sub_track).rglob("*") if p.is_file())
        assert s.estimated_bytes >= real


def test_plan_reports_violations_instead_of_estimates(tmp_path):
    report = plan(tmp_path / "missing", seed_file(tmp_path))
    assert report.violations and report.sub_tracks == []


def test_over_cap_plan_flags_it(tmp_path, monkeypatch):
    monkeypatch.setattr(defaults, "CAP_DATASET_BYTES", 100)
    report = plan(build(tmp_path / "d", RECIPE), seed_file(tmp_path))
    assert report.over_cap and "traces_per_problem" in report.warning()


def test_overestimated_size_warns_and_writes_the_bundle(tmp_path, capsys, monkeypatch):
    from ipc_dlt.generation import bundle as bundle_module

    monkeypatch.setattr("builtins.input", lambda prompt: pytest.fail("asked for confirmation"))
    root = build(tmp_path / "d", RECIPE)
    seed = seed_file(tmp_path)
    report = plan(root, seed)
    estimate = report.sub_tracks[0]
    estimate.estimated_bytes = estimate.byte_cap + 1
    estimate.over_cap = True
    monkeypatch.setattr(bundle_module, "plan_checked", lambda domain: report)

    out = tmp_path / "out"
    assert generate(root, seed, out) == []
    captured = capsys.readouterr()
    assert "estimated" in captured.err and "hide_rate" not in captured.err
    assert captured.out == "" and (out / "generation.json").is_file()

    assert generate(root, seed, tmp_path / "again", continue_over_cap=True) == []
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("suppress_warning", [False, True])
def test_written_size_limit_still_refuses_the_bundle(tmp_path, monkeypatch, suppress_warning):
    monkeypatch.setattr(defaults, "CAP_DATASET_BYTES", 100)
    root = build(tmp_path / "d", RECIPE)
    out = tmp_path / "out"
    with pytest.raises(GenerationRefused, match="over the cap"):
        generate(root, seed_file(tmp_path), out, continue_over_cap=suppress_warning)
    assert not out.exists() and not list(tmp_path.glob(".out.*"))


def test_written_size_limit_applies_even_when_the_estimate_fits(tmp_path, monkeypatch):
    from ipc_dlt.generation import bundle as bundle_module

    root = build(tmp_path / "d", RECIPE)
    seed = seed_file(tmp_path)
    report = plan(root, seed)
    assert not report.over_cap
    monkeypatch.setattr(bundle_module, "plan_checked", lambda domain: report)
    monkeypatch.setattr(defaults, "CAP_DATASET_BYTES", 100)

    out = tmp_path / "out"
    with pytest.raises(GenerationRefused, match="over the cap"):
        generate(root, seed, out)
    assert not out.exists() and not list(tmp_path.glob(".out.*"))


def _written_at_cleanup(monkeypatch):
    """What generate() had written when it removed its temporary output: name -> size."""
    from pathlib import Path

    from ipc_dlt.generation import bundle as bundle_module

    seen = {}
    real_rmtree = bundle_module.shutil.rmtree

    def inspect_then_remove(path, *args, **kwargs):
        root = Path(path)
        if root.is_dir():
            seen.update({p.relative_to(root).as_posix(): p.stat().st_size
                         for p in root.rglob("*") if p.is_file()})
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(bundle_module.shutil, "rmtree", inspect_then_remove)
    return seen


@pytest.mark.parametrize("slack, refused", [(-1, "traces/0001.json"), (0, "traces/0002.json")])
def test_a_dataset_never_has_more_than_the_cap_written(tmp_path, monkeypatch, slack, refused):
    """Each file is measured before it is written: the one that would take its
    dataset past the cap is not written, and a dataset exactly at the cap is kept going."""
    root = build(tmp_path / "d", RECIPE)
    full = tmp_path / "full"  # the same domain and seed, under the real cap
    assert generate(root, seed_file(tmp_path), full) == []
    partial = full / "partial"
    head = sum(p.stat().st_size for p in partial.iterdir() if p.is_file())
    sizes = [p.stat().st_size for p in sorted((partial / "traces").glob("*.json"))]
    assert len(sizes) > 3
    cap = head + sizes[0] + sizes[1] + slack  # Partial is written first
    monkeypatch.setattr(defaults, "CAP_DATASET_BYTES", cap)
    seen = _written_at_cleanup(monkeypatch)

    out = tmp_path / "out"
    with pytest.raises(GenerationRefused,
                       match=f"partial dataset would be over the cap of {cap} bytes with {refused}"):
        generate(root, seed_file(tmp_path), out, continue_over_cap=True)
    partial_written = {n: size for n, size in seen.items() if n.startswith("partial/")}
    assert sum(partial_written.values()) <= cap
    assert f"partial/{refused}" not in partial_written
    assert not [n for n in seen if n.startswith(("noisy/", "action-only/", "online/"))]
    assert not out.exists() and not list(tmp_path.glob(".out.*"))


def test_a_shell_over_the_cap_is_not_written(tmp_path, monkeypatch):
    monkeypatch.setattr(defaults, "CAP_DATASET_BYTES", 10)
    seen = _written_at_cleanup(monkeypatch)
    with pytest.raises(GenerationRefused,
                       match="partial dataset would be over the cap of 10 bytes with domain.pddl"):
        generate(build(tmp_path / "d", RECIPE), seed_file(tmp_path), tmp_path / "out",
                 continue_over_cap=True)
    assert not [n for n in seen if n.startswith("partial/")]


def test_a_dataset_json_over_the_cap_is_not_written(tmp_path, monkeypatch):
    root = build(tmp_path / "d", RECIPE)
    full = tmp_path / "full"
    assert generate(root, seed_file(tmp_path), full) == []
    shell_size = (full / "partial" / "domain.pddl").stat().st_size
    monkeypatch.setattr(defaults, "CAP_DATASET_BYTES", shell_size)  # the shell fits exactly
    seen = _written_at_cleanup(monkeypatch)
    with pytest.raises(GenerationRefused, match=f"partial dataset would be over the cap of "
                                                f"{shell_size} bytes with dataset.json"):
        generate(root, seed_file(tmp_path), tmp_path / "out", continue_over_cap=True)
    assert [n for n in seen if n.startswith("partial/")] == ["partial/domain.pddl"]


def test_an_online_dataset_over_the_cap_is_not_written(tmp_path, monkeypatch):
    root = build(tmp_path / "d", recipe(online_problems=["p-a", "p-b"], sub_tracks=["online"]))
    monkeypatch.setattr(defaults, "CAP_DATASET_BYTES", 10)
    seen = _written_at_cleanup(monkeypatch)
    with pytest.raises(GenerationRefused,
                       match="online dataset would be over the cap of 10 bytes with domain.pddl"):
        generate(root, seed_file(tmp_path), tmp_path / "out", continue_over_cap=True)
    assert not [n for n in seen if n.startswith("online/")]


def test_cli_over_cap_estimate_is_advisory(tmp_path, monkeypatch, capsys):
    from ipc_dlt.cli import main

    monkeypatch.setattr(defaults, "CAP_DATASET_BYTES", 100)
    root = build(tmp_path / "d", RECIPE)
    seed = seed_file(tmp_path)
    args = ["generate", str(root), str(seed)]
    assert main([*args, "--plan", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["over_cap"] is True

    assert main([*args, str(tmp_path / "out"), "--json"]) == 1
    captured = capsys.readouterr()
    assert "estimated" in captured.err
    assert "over the cap" in json.loads(captured.out)["refused"]

    assert main([*args, str(tmp_path / "quiet"), "--continue-over-cap", "--json"]) == 1
    captured = capsys.readouterr()
    assert captured.err == "" and "over the cap" in json.loads(captured.out)["refused"]


def test_cli_plan_and_cap(tmp_path, monkeypatch):
    root = build(tmp_path / "d", RECIPE)
    seed = seed_file(tmp_path)
    r = ipc_dlt("generate", str(root), str(seed), "--plan", "--json")
    assert r.returncode == 0 and json.loads(r.stdout)["sub_tracks"]["partial"]
    assert not (tmp_path / "out").exists()
    r = ipc_dlt("generate", str(root), str(seed))
    assert r.returncode == 2
# Online --------------------------------------------------------------------


def test_online_problems_match_the_dataset_one_to_one_as_byte_copies(tmp_path):
    out = bundle(tmp_path)
    ids = json.loads((out / "online" / "dataset.json").read_text())["problems"]
    assert sorted(p.stem for p in (out / "online-problems").iterdir()) == ids
    meta = json.loads((out / "generation.json").read_text())
    entry = meta["sub_tracks"]["online"]
    assert "traces" not in entry
    for pid, info in entry["problems"].items():
        src = tmp_path / "dout" / "domain" / "problems" / f"{info['stem']}.pddl"
        assert (out / "online-problems" / f"{pid}.pddl").read_bytes() == src.read_bytes()


def test_online_budget_defaults_to_the_rule_and_honours_an_override(tmp_path):
    out = bundle(tmp_path)
    meta = json.loads((out / "generation.json").read_text())
    assert meta["recipe"]["action_budget"] == 4 * 3 * meta["recipe"]["max_trace_length"]
    assert "action_budget" not in (out / "online" / "dataset.json").read_text()
    out = bundle(tmp_path, out="o2", rec=recipe(traces_per_problem=4, flip_rate=0.5, action_budget=17))
    assert json.loads((out / "generation.json").read_text())["recipe"]["action_budget"] == 17


def test_online_ids_are_shuffled_independently_and_subset_is_honoured(tmp_path):
    out = bundle(tmp_path, rec=recipe(online_problems=["p-a", "p-b"], sub_tracks=["online"]))
    meta = json.loads((out / "generation.json").read_text())
    assert sorted(i["stem"] for i in meta["sub_tracks"]["online"]["problems"].values()) == ["p-a", "p-b"]
    assert sorted(p.name for p in out.iterdir()) == ["generation.json", "heldout", "online", "online-problems"]
    assert check_dataset(out / "online") == []


def test_online_is_absent_when_not_chosen_and_never_holds_the_seed(tmp_path):
    out = bundle(tmp_path, rec=recipe(sub_tracks=["partial"]))
    assert not (out / "online").exists() and not (out / "online-problems").exists()
    out = bundle(tmp_path, seed=123456789, out="s")
    for p in list((out / "online").rglob("*")) + list((out / "online-problems").rglob("*")):
        assert b"123456789" not in p.read_bytes() and b"123456789" not in p.name.encode()


def test_online_bundles_are_reproducible(tmp_path):
    assert files(bundle(tmp_path, out="a")) == files(bundle(tmp_path, out="b"))


def test_auto_is_ignored_when_noisy_is_not_chosen(tmp_path, monkeypatch):
    from ipc_dlt.generation import defaults

    monkeypatch.setattr(defaults, "AUTO_FLIP_TARGET_FRACTION", 5.0)
    out = bundle(tmp_path, rec=recipe(traces_per_problem=2, sub_tracks=["partial"]))
    meta = json.loads((out / "generation.json").read_text())
    assert meta["recipe"]["flip_rate"] == "auto" and meta["recipe"]["flip_target"] is None
