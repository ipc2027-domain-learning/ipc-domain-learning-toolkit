import json

from test_cli import ipc_dlt
from test_dataset import build, trace


def test_valid_dataset_exits_0(tmp_path):
    assert ipc_dlt("check-dataset", build(tmp_path, "online")).returncode == 0


def test_invalid_dataset_exits_1_and_reports_codes_as_json(tmp_path):
    root = build(tmp_path, "noisy", problems=["p01", "p02"], traces=[trace("p01")])
    result = ipc_dlt("check-dataset", "--json", root)
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["valid"] is False
    assert [v["code"] for v in report["violations"]] == ["unused-problem"]


def test_a_path_that_is_not_a_directory_is_a_usage_error(tmp_path):
    assert ipc_dlt("check-dataset", tmp_path / "nowhere").returncode == 2


def test_check_input_exits_0_for_a_valid_input_directory(tmp_path):
    assert ipc_dlt("check-input", build(tmp_path, "online", run=True)).returncode == 0


def test_check_input_needs_run_json(tmp_path):
    result = ipc_dlt("check-input", "--json", build(tmp_path, "online"))
    assert result.returncode == 1
    assert [v["code"] for v in json.loads(result.stdout)["violations"]] == ["missing-file"]


def test_check_input_on_a_missing_directory_is_a_usage_error(tmp_path):
    assert ipc_dlt("check-input", tmp_path / "nowhere").returncode == 2
