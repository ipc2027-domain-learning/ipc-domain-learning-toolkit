from ipc_dlt import check_recipe_name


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
    assert given == set(CODES)
