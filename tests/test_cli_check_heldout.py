import json

from test_cli import ipc_dlt
from test_heldout import PROBLEM, heldout


def test_valid_directory_exits_0(tmp_path):
    assert ipc_dlt("check-heldout", heldout(tmp_path, {"p01.pddl": PROBLEM})).returncode == 0


def test_invalid_directory_exits_1_and_reports_codes_as_json(tmp_path):
    root = heldout(tmp_path, {"P01.pddl": PROBLEM})
    result = ipc_dlt("check-heldout", "--json", root)
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["valid"] is False
    assert [v["code"] for v in report["violations"]] == ["problem-file-name"]


def test_missing_directory_is_a_usage_error(tmp_path):
    assert ipc_dlt("check-heldout", tmp_path / "nowhere").returncode == 2
