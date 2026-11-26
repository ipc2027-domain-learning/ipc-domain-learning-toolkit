import json

from ipc_dlt import check_dataset_json


def write(tmp_path, text):
    path = tmp_path / "dataset.json"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def canonical(data):
    """The serialization macq's trace writer uses, written out independently."""
    return json.dumps(data, indent=2) + "\n"


def codes(tmp_path, data_or_text):
    text = data_or_text if isinstance(data_or_text, str) else canonical(data_or_text)
    return sorted(v.code for v in check_dataset_json(write(tmp_path, text)))


PARTIAL = {
    "format_version": 1,
    "sub_track": "partial",
    "problems": ["p00", "p01", "p12"],
    "hide_rate": 0.25,
    "max_trace_length": 50,
}


def test_valid_partial_dataset_json(tmp_path):
    assert codes(tmp_path, PARTIAL) == []


def test_file_that_is_not_json(tmp_path):
    assert codes(tmp_path, "{not json\n") == ["invalid-json"]


def test_file_that_is_not_utf8(tmp_path):
    path = tmp_path / "dataset.json"
    path.write_bytes(canonical(PARTIAL).replace("partial", "parti\xe9l").encode("latin-1"))
    assert [v.code for v in check_dataset_json(path)] == ["invalid-json"]


def test_missing_file(tmp_path):
    assert [v.code for v in check_dataset_json(tmp_path / "dataset.json")] == [
        "invalid-json"
    ]


def test_serialization_must_be_canonical(tmp_path):
    compact = json.dumps(PARTIAL) + "\n"
    no_newline = canonical(PARTIAL)[:-1]
    crlf = canonical(PARTIAL).replace("\n", "\r\n")
    tabs = json.dumps(PARTIAL, indent="\t") + "\n"
    number = canonical(PARTIAL).replace("0.25", "0.250")
    for text in (compact, no_newline, crlf, tabs, number):
        assert codes(tmp_path, text) == ["not-canonical"], repr(text)


def test_non_ascii_must_be_escaped_as_macq_does(tmp_path):
    data = dict(PARTIAL, sub_track="partial")
    raw = canonical(data).replace('"partial"', '"partial\\u00e9"')
    literal = raw.replace("\\u00e9", "é")
    assert "not-canonical" not in codes(tmp_path, raw)
    assert "not-canonical" in codes(tmp_path, literal)


NOISY = {
    "format_version": 1,
    "sub_track": "noisy",
    "problems": ["p00"],
    "flip_rate": 0.1,
    "flip_mode": "fixed",
    "flip_target": None,
    "max_trace_length": 10,
}
NOISY_AUTO = dict(NOISY, flip_mode="auto", flip_target=3)
ACTION_ONLY = {
    "format_version": 1,
    "sub_track": "action-only",
    "problems": ["p00", "p01"],
    "max_trace_length": 0,
}
ONLINE = {"format_version": 1, "sub_track": "online", "problems": ["p03"]}


def test_valid_dataset_json_in_every_sub_track(tmp_path):
    for data in (PARTIAL, NOISY, NOISY_AUTO, ACTION_ONLY, ONLINE):
        assert codes(tmp_path, data) == [], data["sub_track"]


def test_top_level_must_be_an_object(tmp_path):
    assert codes(tmp_path, ["p00"]) == ["not-an-object"]
    assert codes(tmp_path, None) == ["not-an-object"]


def test_missing_key(tmp_path):
    data = {k: v for k, v in PARTIAL.items() if k != "hide_rate"}
    assert codes(tmp_path, data) == ["missing-key"]
    assert codes(tmp_path, {"format_version": 1, "sub_track": "online"}) == [
        "missing-key"
    ]


def test_unknown_key(tmp_path):
    assert codes(tmp_path, dict(ONLINE, seed=3)) == ["unknown-key"]


def test_rate_of_the_other_sub_track_is_an_unknown_key(tmp_path):
    data = dict(PARTIAL)
    data["flip_rate"] = data.pop("hide_rate")
    data["max_trace_length"] = data.pop("max_trace_length")
    assert codes(tmp_path, data) == ["missing-key", "unknown-key"]


def test_online_has_no_max_trace_length(tmp_path):
    assert codes(tmp_path, dict(ONLINE, max_trace_length=5)) == ["unknown-key"]


def test_keys_out_of_order(tmp_path):
    data = {k: PARTIAL[k] for k in ("format_version", "problems", "sub_track",
                                    "hide_rate", "max_trace_length")}
    assert codes(tmp_path, data) == ["key-order"]


def test_only_format_version_1_is_accepted(tmp_path):
    for bad in (2, 0, "1", 1.0, True, None):
        assert codes(tmp_path, dict(PARTIAL, format_version=bad)) == [
            "unsupported-format-version"
        ], bad


def test_unknown_sub_track(tmp_path):
    for bad in ("Partial", "action_only", "", 3, None):
        assert codes(tmp_path, dict(ONLINE, sub_track=bad)) == ["unknown-sub-track"], bad


def test_unknown_sub_track_still_reports_unknown_keys(tmp_path):
    assert codes(tmp_path, dict(ONLINE, sub_track="gpu", seed=1)) == [
        "unknown-key",
        "unknown-sub-track",
    ]


def test_problems_must_be_a_list_of_strings(tmp_path):
    for bad in ("p00", ["p00", 1], {"p00": 1}, None):
        assert codes(tmp_path, dict(ONLINE, problems=bad)) == ["invalid-problems"], bad


def test_problem_ids_match_the_pattern(tmp_path):
    for bad in ("p0", "P00", "p", "q00", "p00a", "p-01", "p١٢", " p00"):
        assert codes(tmp_path, dict(ONLINE, problems=[bad])) == [
            "invalid-problem-id"
        ], bad
    assert codes(tmp_path, dict(ONLINE, problems=["p00", "p123456"])) == []


def test_problem_ids_are_sorted_by_code_point(tmp_path):
    assert codes(tmp_path, dict(ONLINE, problems=["p01", "p00"])) == [
        "problems-not-sorted"
    ]
    # Code-point order, not numeric order.
    assert codes(tmp_path, dict(ONLINE, problems=["p10", "p100", "p11", "p90"])) == []
    assert codes(tmp_path, dict(ONLINE, problems=["p90", "p100"])) == [
        "problems-not-sorted"
    ]


def test_problem_ids_do_not_repeat(tmp_path):
    assert codes(tmp_path, dict(ONLINE, problems=["p00", "p00"])) == [
        "duplicate-problem-id"
    ]


def test_rates_are_numbers_in_the_half_open_unit_interval(tmp_path):
    for good in (0, 0.0, 0.5, 0.999):
        assert codes(tmp_path, dict(PARTIAL, hide_rate=good)) == [], good
        assert codes(tmp_path, dict(NOISY, flip_rate=good)) == [], good
    for bad in (1, 1.0, -0.1, 2, "0.5", True, None, float("nan")):
        assert codes(tmp_path, dict(PARTIAL, hide_rate=bad)) == ["invalid-rate"], bad
        assert codes(tmp_path, dict(NOISY, flip_rate=bad)) == ["invalid-rate"], bad


def test_noisy_must_say_how_its_flip_rate_was_set(tmp_path):
    for key in ("flip_mode", "flip_target"):
        data = {k: v for k, v in NOISY.items() if k != key}
        assert codes(tmp_path, data) == ["missing-key"], key


def test_flip_keys_belong_to_noisy_only(tmp_path):
    data = dict(PARTIAL)
    data["flip_mode"] = "fixed"
    data["max_trace_length"] = data.pop("max_trace_length")
    assert codes(tmp_path, data) == ["unknown-key"]


def test_flip_mode_is_auto_or_fixed(tmp_path):
    for bad in ("Auto", "manual", "", None, 1):
        assert codes(tmp_path, dict(NOISY, flip_mode=bad)) == ["invalid-flip-mode"], bad


def test_flip_target_is_a_positive_integer_with_auto_and_null_with_fixed(tmp_path):
    for good in (1, 7, 1000):
        assert codes(tmp_path, dict(NOISY_AUTO, flip_target=good)) == [], good
    for bad in (0, -1, 1.0, "3", True, None):
        assert codes(tmp_path, dict(NOISY_AUTO, flip_target=bad)) == [
            "invalid-flip-target"
        ], bad
    for bad in (0, 3, "null"):
        assert codes(tmp_path, dict(NOISY, flip_target=bad)) == [
            "invalid-flip-target"
        ], bad


def test_max_trace_length_is_a_non_negative_integer(tmp_path):
    for good in (0, 1, 1000):
        assert codes(tmp_path, dict(ACTION_ONLY, max_trace_length=good)) == [], good
    for bad in (-1, 1.0, 2.5, "3", True, None):
        assert codes(tmp_path, dict(ACTION_ONLY, max_trace_length=bad)) == [
            "invalid-max-trace-length"
        ], bad


def test_every_violation_is_reported_at_once(tmp_path):
    data = {
        "format_version": 2,
        "sub_track": "noisy",
        "problems": ["p1", "p00", "p00"],
        "flip_rate": 1.5,
        "flip_mode": "auto",
        "flip_target": 0,
        "max_trace_length": -1,
    }
    assert codes(tmp_path, data) == [
        "duplicate-problem-id",
        "invalid-flip-target",
        "invalid-max-trace-length",
        "invalid-problem-id",
        "invalid-rate",
        "problems-not-sorted",
        "unsupported-format-version",
    ]


def test_violations_name_the_file_and_json_path(tmp_path):
    path = write(tmp_path, canonical(dict(ONLINE, problems=["p00", "x"])))
    [v] = check_dataset_json(path)
    assert v.location.file == str(path)
    assert v.location.json_path == "/problems/1"


def test_every_code_emitted_is_listed_in_codes(tmp_path):
    from ipc_dlt.dataset_json import CODES

    for code in (
        "invalid-json", "not-canonical", "not-an-object", "missing-key",
        "unknown-key", "key-order", "unsupported-format-version",
        "unknown-sub-track", "invalid-problems", "invalid-problem-id",
        "problems-not-sorted", "duplicate-problem-id", "invalid-rate",
        "invalid-max-trace-length",
    ):
        assert code in CODES, code


def test_repeats_are_found_even_when_unsorted(tmp_path):
    assert codes(tmp_path, dict(ONLINE, problems=["p01", "p00", "p01"])) == [
        "duplicate-problem-id",
        "problems-not-sorted",
    ]
