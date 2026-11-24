import pytest

from ipc_dlt import new_seed, read_seed


def codes(path):
    return [v.code for v in read_seed(path)[1]]


def test_new_seed_writes_a_seed_file_that_reads_back(tmp_path):
    path = tmp_path / "seed.json"
    seed = new_seed(path)
    assert read_seed(path) == (seed, [])
    assert 0 <= seed < 2**128


def test_new_seed_is_written_like_dataset_json(tmp_path):
    path = tmp_path / "seed.json"
    seed = new_seed(path)
    assert path.read_bytes() == (
        f'{{\n  "format_version": 1,\n  "seed": {seed}\n}}\n'.encode()
    )


def test_new_seed_gives_a_different_seed_each_time(tmp_path):
    assert new_seed(tmp_path / "a.json") != new_seed(tmp_path / "b.json")


def test_new_seed_refuses_an_existing_file(tmp_path):
    path = tmp_path / "seed.json"
    path.write_text("keep me")
    with pytest.raises(FileExistsError):
        new_seed(path)
    assert path.read_text() == "keep me"


def test_a_hand_written_seed_file_is_valid(tmp_path):
    path = tmp_path / "seed.json"
    path.write_text('{\n  "format_version": 1,\n  "seed": 0\n}\n')
    assert read_seed(path) == (0, [])


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        '{"format_version": 1, "seed": 7}\n',  # not written canonically
        "[\n  1\n]\n",
        '{\n  "format_version": 1\n}\n',
        '{\n  "seed": 7\n}\n',
        '{\n  "seed": 7,\n  "format_version": 1\n}\n',
        '{\n  "format_version": 2,\n  "seed": 7\n}\n',
        '{\n  "format_version": 1,\n  "seed": -1\n}\n',
        '{\n  "format_version": 1,\n  "seed": 1.0\n}\n',
        '{\n  "format_version": 1,\n  "seed": "7"\n}\n',
        '{\n  "format_version": 1,\n  "seed": true\n}\n',
        '{\n  "format_version": 1,\n  "seed": 7,\n  "salt": 1\n}\n',
    ],
)
def test_a_malformed_seed_file_is_seed_file_invalid(tmp_path, text):
    path = tmp_path / "seed.json"
    path.write_text(text)
    seed, violations = read_seed(path)
    assert seed is None
    assert [v.code for v in violations] == ["seed-file-invalid"]


def test_a_missing_seed_file_is_seed_file_invalid(tmp_path):
    assert codes(tmp_path / "nowhere.json") == ["seed-file-invalid"]


def test_the_seed_never_appears_in_a_violation_message(tmp_path):
    path = tmp_path / "seed.json"
    path.write_text('{"format_version": 1, "seed": 918273645}')
    assert all("918273645" not in v.message for v in read_seed(path)[1])
