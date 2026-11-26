import json

import pytest

from ipc_dlt import canonical_json, check_input_dir, check_run_json
from ipc_dlt import limits
from ipc_dlt.limits import check_limits, load_limits, write_run_json


def write(tmp_path, data, name="limits.json"):
    path = tmp_path / name
    path.write_text(data if isinstance(data, str) else canonical_json.dumps(data))
    return path


def codes(tmp_path, data):
    return sorted(v.code for v in check_limits(write(tmp_path, data)))


def test_starting_values():
    assert limits.DEFAULTS == {
        "wall_clock_seconds": 86_400,
        "memory_mib": 16_384,
        "cores": 1,
        "sigterm_grace_seconds": 60,
        "output_quota_mib": 64,
        "tmp_quota_mib": 8_192,
        "log_cap_mib": 50,
    }


def test_valid_limits_files(tmp_path):
    assert codes(tmp_path, {}) == []
    assert codes(tmp_path, {"format_version": 1, "cores": 4, "action_budget": 9}) == []


def test_serialization_and_shape(tmp_path):
    assert codes(tmp_path, "[\n") == ["invalid-json"]
    assert codes(tmp_path, json.dumps({"cores": 2})) == ["not-canonical"]
    assert codes(tmp_path, ["x"]) == ["not-an-object"]
    assert codes(tmp_path, None) == ["not-an-object"]


def test_unknown_keys_and_versions(tmp_path):
    assert codes(tmp_path, {"gpus": 1}) == ["unknown-key"]
    assert codes(tmp_path, {"format_version": 2}) == ["unsupported-format-version"]


@pytest.mark.parametrize("key", [*limits.DEFAULTS, "action_budget"])
def test_wrong_types_and_values(tmp_path, key):
    for bad in (0, -1, 1.5, "10", True, None):
        assert codes(tmp_path, {key: bad}) == ["invalid-limit"], bad


def test_loader_without_file_gives_defaults():
    assert load_limits(None) == limits.DEFAULTS


def test_loader_overrides_only_given_keys(tmp_path):
    got = load_limits(write(tmp_path, {"format_version": 1, "cores": 4}))
    assert got == {**limits.DEFAULTS, "cores": 4}


def test_loader_keeps_action_budget_override(tmp_path):
    assert load_limits(write(tmp_path, {"action_budget": 5}))["action_budget"] == 5


def test_loader_rejects_an_invalid_file(tmp_path):
    with pytest.raises(ValueError):
        load_limits(write(tmp_path, {"cores": 0}))


def generation(tmp_path, budget=77):
    return write(tmp_path, {"recipe": {"action_budget": budget}}, "generation.json")


@pytest.mark.parametrize("sub_track", ["partial", "noisy", "action-only"])
def test_writer_output_passes_in_fixed_trace_sub_tracks(tmp_path, sub_track):
    out = tmp_path / "run.json"
    write_run_json(out, sub_track)
    assert check_run_json(out, sub_track) == []
    assert json.loads(out.read_text()) == {"format_version": 1, **limits.DEFAULTS}


def test_writer_online_takes_budget_from_generation_json(tmp_path):
    out = tmp_path / "run.json"
    write_run_json(out, "online", generation_file=generation(tmp_path))
    assert check_run_json(out, "online") == []
    data = json.loads(out.read_text())
    assert data["action_budget"] == 77
    assert data["simulator_url"] == f"http://127.0.0.1:{limits.SIMULATOR_PORT}/"
    assert list(data)[-2:] == ["action_budget", "simulator_url"]


@pytest.mark.parametrize("value", [0, False, "10"])
def test_writer_refuses_an_invalid_generation_budget(tmp_path, value):
    with pytest.raises(ValueError, match="action_budget"):
        write_run_json(tmp_path / "run.json", "online", generation_file=generation(tmp_path, value))


def test_writer_limits_override_the_generation_budget(tmp_path):
    out = tmp_path / "run.json"
    lim = write(tmp_path, {"action_budget": 5, "cores": 2})
    write_run_json(out, "online", limits_file=lim, generation_file=generation(tmp_path))
    data = json.loads(out.read_text())
    assert (data["action_budget"], data["cores"]) == (5, 2)
    assert check_run_json(out, "online") == []


def test_writer_online_without_any_budget_is_an_error(tmp_path):
    with pytest.raises(ValueError):
        write_run_json(tmp_path / "run.json", "online")


def test_writer_ignores_a_budget_outside_online(tmp_path):
    out = tmp_path / "run.json"
    write_run_json(out, "noisy", limits_file=write(tmp_path, {"action_budget": 5}))
    assert "action_budget" not in json.loads(out.read_text())
    assert check_run_json(out, "noisy") == []


def test_invalid_limit_is_a_documented_code_matching_run_json():
    from ipc_dlt import run_json

    assert limits.CODES["invalid-limit"] == run_json.CODES["invalid-limit"]
    assert all(limits.CODES.values())
