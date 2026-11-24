import pytest
from test_dataset import RUN, SUB_TRACKS, build, dataset_json, dump

from ipc_dlt import check_input_dir


def codes(root):
    return [v.code for v in check_input_dir(root)]


@pytest.mark.parametrize("sub_track", SUB_TRACKS)
def test_a_valid_input_directory_passes(tmp_path, sub_track):
    assert codes(build(tmp_path, sub_track, run=True)) == []


def test_a_dataset_without_run_json_is_not_an_input_directory(tmp_path):
    assert codes(build(tmp_path, "noisy")) == ["missing-file"]


def test_run_json_is_checked_for_the_dataset_sub_track(tmp_path):
    root = build(tmp_path, "noisy", run=True)
    dump(root / "run.json", RUN | {"action_budget": 10, "simulator_url": "http://127.0.0.1"})
    assert sorted(codes(root)) == ["unknown-key", "unknown-key"]


def test_online_run_json_needs_the_budget_and_simulator(tmp_path):
    root = build(tmp_path, "online", run=True)
    dump(root / "run.json", RUN)
    assert sorted(codes(root)) == ["missing-key", "missing-key"]


def test_dataset_violations_are_reported(tmp_path):
    root = build(tmp_path, "online", run=True)
    dump(root / "dataset.json", dataset_json("online", ["p02", "p01"]))
    assert codes(root) == ["problems-not-sorted"]


def test_a_path_that_is_not_a_directory_is_reported(tmp_path):
    assert codes(tmp_path / "nowhere") == ["not-a-directory"]


def test_every_code_is_listed_and_described():
    from ipc_dlt.input_dir import CODES

    for code in ["missing-file", "invalid-limit", "unused-problem", "trace-format"]:
        assert code in CODES, code
    assert all(CODES.values())
