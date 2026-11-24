from ipc_dlt import canonical_json


def test_written_text_matches_macqs_trace_file_layout(tmp_path):
    path = tmp_path / "x.json"
    canonical_json.write(path, {"format_version": 1, "problem": "pé", "actions": ["(a b)"], "s": []})
    assert path.read_bytes() == (
        b'{\n'
        b'  "format_version": 1,\n'
        b'  "problem": "p\\u00e9",\n'
        b'  "actions": [\n'
        b'    "(a b)"\n'
        b'  ],\n'
        b'  "s": []\n'
        b'}\n'
    )


def test_what_is_written_reads_back_with_no_violations(tmp_path):
    path = tmp_path / "x.json"
    data = {"b": [0.25, 1, None, True], "a": {"z": "y"}}
    canonical_json.write(path, data)
    assert canonical_json.read(path) == (data, [])
