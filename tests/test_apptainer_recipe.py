from ipc_dlt import check_recipe_name
from ipc_dlt.apptainer_recipe import check_recipe_text


def codes(name):
    return [v.code for v in check_recipe_name(name)]


def test_valid_recipe_name_has_no_violations():
    assert codes("Apptainer.my-learner2.online") == []


def test_name_not_of_the_form_apptainer_shortname_subtrack():
    assert codes("Singularity.mylearner.online") == ["recipe-name-pattern"]
    assert codes("Apptainer.mylearner") == ["recipe-name-pattern"]
    assert codes("Apptainer.my.learner.online") == ["recipe-name-pattern"]


def test_unknown_sub_track_token():
    assert codes("Apptainer.mylearner.Online") == ["unknown-sub-track"]
    assert codes("Apptainer.mylearner.action_only") == ["unknown-sub-track"]


def test_every_sub_track_token_is_accepted():
    for token in ("online", "partial", "noisy", "action-only"):
        assert codes(f"Apptainer.mylearner.{token}") == []


def test_shortname_must_match_the_pattern():
    for bad in ("MyLearner", "my_learner", "-mine", "mine-", "my--learner", ""):
        assert codes(f"Apptainer.{bad}.noisy") == ["invalid-shortname"], bad


def test_shortname_of_32_characters_is_accepted_and_33_is_too_long():
    assert codes("Apptainer." + "a" * 32 + ".partial") == []
    assert codes("Apptainer." + "a" * 33 + ".partial") == ["shortname-too-long"]


def test_every_problem_is_reported_at_once():
    assert sorted(codes("Apptainer." + "A" * 33 + ".gpu")) == [
        "invalid-shortname",
        "shortname-too-long",
        "unknown-sub-track",
    ]


def test_every_code_check_recipe_name_gives_is_listed_in_codes():
    from ipc_dlt.apptainer_recipe import CODES

    given = set(codes("Singularity.x.online") + codes("Apptainer.Bad_Name" + "x" * 40 + ".gpu"))
    given |= set(text_codes("Bootstrap: docker\n%labels\n    Name\n"))
    assert given == set(CODES)


VALID = """Bootstrap: docker
From: debian:bookworm-slim

%labels
    Name mine
    Authors A. Person
    Description A learner.
    License MIT

%runscript
    exec /opt/run.sh "$@"
"""


def text_codes(text):
    return [v.code for v in check_recipe_text(text)]


def test_valid_recipe_text_has_no_violations():
    assert text_codes(VALID) == []


def test_missing_label_is_reported():
    text = VALID.replace("    Authors A. Person\n", "")
    assert text_codes(text) == ["missing-label"]
    assert "Authors" in check_recipe_text(text)[0].message


def test_empty_label_is_reported():
    assert text_codes(VALID.replace("License MIT", "License")) == ["empty-label"]


def test_no_labels_section_reports_each_label_missing():
    text = VALID.replace("%labels", "%help")
    assert text_codes(text) == ["missing-label"] * 4


def test_missing_runscript_is_reported():
    text = VALID.split("%runscript")[0]
    assert text_codes(text) == ["missing-runscript"]


def test_labels_section_ends_at_the_next_section():
    text = VALID.replace("%runscript", "%environment\n    export X=1\n\n%runscript")
    assert text_codes(text) == []
    assert text_codes(VALID.replace("%labels", "%labels\n").replace("    Name mine\n", "")) == ["missing-label"]
