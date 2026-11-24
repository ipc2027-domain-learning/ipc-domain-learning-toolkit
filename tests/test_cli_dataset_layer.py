import json

from test_cli import ipc_dlt
from test_domain_dir import build


def test_check_domain_dir_exits_0_for_a_valid_directory(tmp_path):
    assert ipc_dlt("check-domain-dir", build(tmp_path)).returncode == 0


def test_check_domain_dir_exits_1_and_reports_codes_as_json(tmp_path):
    result = ipc_dlt("check-domain-dir", "--json", build(tmp_path, problems=("p-a",)))
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["valid"] is False
    assert [v["code"] for v in report["violations"]] == ["too-few-problems"]


def test_check_domain_dir_on_a_missing_directory_is_a_usage_error(tmp_path):
    assert ipc_dlt("check-domain-dir", tmp_path / "nowhere").returncode == 2


def test_new_seed_exits_0_and_writes_a_seed_file(tmp_path):
    path = tmp_path / "seed.json"
    result = ipc_dlt("new-seed", path)
    assert result.returncode == 0
    assert set(json.loads(path.read_text())) == {"format_version", "seed"}


def test_new_seed_json_output_is_well_formed_and_omits_the_seed(tmp_path):
    path = tmp_path / "seed.json"
    result = ipc_dlt("new-seed", "--json", path)
    assert result.returncode == 0
    json.loads(result.stdout)
    assert str(json.loads(path.read_text())["seed"]) not in result.stdout


def test_new_seed_on_an_existing_path_is_a_usage_error(tmp_path):
    path = tmp_path / "seed.json"
    path.write_text("keep me")
    assert ipc_dlt("new-seed", path).returncode == 2
    assert path.read_text() == "keep me"
