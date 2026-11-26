import json

import pytest

from ipc_dlt import check_run_json


def canonical(data):
    """The serialization macq's trace writer uses, written out independently."""
    return json.dumps(data, indent=2) + "\n"


def codes(tmp_path, data_or_text, sub_track="noisy"):
    text = data_or_text if isinstance(data_or_text, str) else canonical(data_or_text)
    path = tmp_path / "run.json"
    path.write_text(text, encoding="utf-8", newline="\n")
    return sorted(v.code for v in check_run_json(path, sub_track))


FIXED = {
    "format_version": 1,
    "wall_clock_seconds": 3600,
    "memory_mib": 8192,
    "cores": 4,
    "sigterm_grace_seconds": 30,
    "output_quota_mib": 100,
    "tmp_quota_mib": 200,
    "log_cap_mib": 10,
}
ONLINE = dict(FIXED, action_budget=10000, simulator_url="http://127.0.0.1:8080")


def test_valid_run_json_in_every_sub_track(tmp_path):
    for sub_track in ("partial", "noisy", "action-only"):
        assert codes(tmp_path, FIXED, sub_track) == [], sub_track
    assert codes(tmp_path, ONLINE, "online") == []


def test_serialization_is_checked(tmp_path):
    assert codes(tmp_path, "[\n") == ["invalid-json"]
    assert codes(tmp_path, json.dumps(FIXED)) == ["not-canonical"]
    assert codes(tmp_path, ["x"]) == ["not-an-object"]
    assert codes(tmp_path, None) == ["not-an-object"]


def test_only_format_version_1_is_accepted(tmp_path):
    for bad in (2, "1", 1.0, None):
        assert codes(tmp_path, dict(FIXED, format_version=bad)) == [
            "unsupported-format-version"
        ], bad


def test_unknown_keys_are_rejected(tmp_path):
    assert codes(tmp_path, dict(FIXED, wall_clock_secs=10)) == ["unknown-key"]


def test_online_keys_outside_online_are_unknown(tmp_path):
    assert codes(tmp_path, ONLINE, "partial") == ["unknown-key", "unknown-key"]


def test_online_needs_the_budget_and_the_simulator_url(tmp_path):
    assert codes(tmp_path, FIXED, "online") == ["missing-key", "missing-key"]


def test_missing_limit(tmp_path):
    data = {k: v for k, v in FIXED.items() if k != "cores"}
    assert codes(tmp_path, data) == ["missing-key"]


def test_keys_out_of_order(tmp_path):
    data = dict(reversed(list(FIXED.items())))
    assert codes(tmp_path, data) == ["key-order"]


LIMITS = (
    "wall_clock_seconds",
    "memory_mib",
    "cores",
    "sigterm_grace_seconds",
    "output_quota_mib",
    "tmp_quota_mib",
    "log_cap_mib",
    "action_budget",
)


@pytest.mark.parametrize("key", LIMITS)
def test_limits_are_positive_integers(tmp_path, key):
    assert codes(tmp_path, dict(ONLINE, **{key: 1}), "online") == []
    for bad in (0, -5, 1.5, 10.0, "10", True, None):
        assert codes(tmp_path, dict(ONLINE, **{key: bad}), "online") == [
            "invalid-limit"
        ], bad


def test_simulator_url_is_loopback_http(tmp_path):
    for good in (
        "http://127.0.0.1:8080",
        "http://localhost:5000",
        "http://[::1]:8080",
        "http://127.0.0.1:8080/",
    ):
        assert codes(tmp_path, dict(ONLINE, simulator_url=good), "online") == [], good
    for bad in (
        "https://127.0.0.1:8080",
        "http://10.0.0.1:8080",
        "http://example.org",
        "http://127.0.0.1:notaport",
        "127.0.0.1:8080",
        "http://user@127.0.0.1:8080",
        "http://127.0.0.1:8080/?q=1",
        "",
        8080,
        None,
    ):
        assert codes(tmp_path, dict(ONLINE, simulator_url=bad), "online") == [
            "invalid-simulator-url"
        ], bad


def test_every_violation_is_reported_at_once(tmp_path):
    data = dict(ONLINE, format_version=3, cores=0, simulator_url="ftp://x", gpu=1)
    assert codes(tmp_path, data, "online") == [
        "invalid-limit",
        "invalid-simulator-url",
        "unknown-key",
        "unsupported-format-version",
    ]


def test_an_unknown_sub_track_argument_is_a_caller_error(tmp_path):
    path = tmp_path / "run.json"
    path.write_text(canonical(FIXED))
    with pytest.raises(ValueError):
        check_run_json(path, "gpu")


def test_every_code_emitted_is_listed_in_codes():
    from ipc_dlt.run_json import CODES

    for code in (
        "invalid-json", "not-canonical", "not-an-object", "missing-key",
        "unknown-key", "key-order", "unsupported-format-version",
        "invalid-limit", "invalid-simulator-url",
    ):
        assert code in CODES, code


def test_tmp_quota_is_required_and_sits_after_the_output_quota(tmp_path):
    data = {k: v for k, v in FIXED.items() if k != "tmp_quota_mib"}
    assert codes(tmp_path, data) == ["missing-key"]
    keys = list(FIXED)
    keys[-2], keys[-1] = keys[-1], keys[-2]
    assert codes(tmp_path, {k: FIXED[k] for k in keys}) == ["key-order"]
