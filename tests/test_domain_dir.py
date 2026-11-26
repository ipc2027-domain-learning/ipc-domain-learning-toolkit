"""check_domain_dir, part 1: the recipe and the directory's layout."""

import json

import pytest

from ipc_dlt import check_domain_dir
from ipc_dlt.generation import defaults, read_domain_dir

REFERENCE = """\
(define (domain switches)
  (:requirements :strips :typing)
  (:types switch)
  (:constants s1 s2 - switch)
  (:predicates (on ?s - switch))
  (:action flip-off
    :parameters (?s - switch)
    :precondition (on ?s)
    :effect (not (on ?s))))
"""


def problem(name):
    return f"""\
(define (problem {name})
  (:domain switches)
  (:init (on s1) (on s2))
  (:goal (on s1)))
"""


def build(
    tmp_path,
    recipe=None,
    problems=("p-a", "p-b", "p-c"),
    heldout=("h-a",),
    recipe_text=None,
):
    """A domain directory: problems/ and heldout/ hold one file per stem."""
    root = tmp_path / "domain"
    root.mkdir(parents=True)
    (root / "domain.pddl").write_text(REFERENCE)
    for directory, stems in (("problems", problems), ("heldout", heldout)):
        if stems is None:
            continue
        (root / directory).mkdir()
        for stem in stems:
            (root / directory / f"{stem}.pddl").write_text(problem(stem))
    if recipe_text is None:
        recipe_text = json.dumps(recipe or {"format_version": 1}, indent=2) + "\n"
    (root / "recipe.json").write_text(recipe_text)
    return root


def codes(root):
    return [v.code for v in check_domain_dir(root)]


ORDER = [
    "format_version", "problems", "online_problems", "heldout", "traces_per_problem",
    "max_trace_length", "hide_rate", "flip_rate", "action_budget", "sub_tracks",
]


def recipe(**keys):
    """A recipe with its keys in the format's order (unknown keys last)."""
    keys = {"format_version": 1, **keys}
    return dict(sorted(keys.items(), key=lambda kv: ORDER.index(kv[0]) if kv[0] in ORDER else 99))


# A valid directory ---------------------------------------------------------


def test_a_minimal_domain_directory_is_valid(tmp_path):
    assert codes(build(tmp_path)) == []


def test_a_recipe_with_every_key_is_valid(tmp_path):
    root = build(
        tmp_path,
        recipe(
            problems=["p-a", "p-b", "p-c"],
            online_problems=["p-a", "p-b", "p-c"],
            heldout=["h-a"],
            traces_per_problem=4,
            max_trace_length=7,
            hide_rate=0.25,
            flip_rate=0.1,
            action_budget=99,
            sub_tracks=["partial", "noisy"],
        ),
    )
    assert codes(root) == []


def test_other_files_in_the_domain_directory_are_ignored(tmp_path):
    root = build(tmp_path)
    (root / "SOURCE.md").write_text("written for the toolkit\n")
    assert codes(root) == []


# The recipe defaults -------------------------------------------------------


def test_the_format_version_alone_is_a_complete_recipe(tmp_path):
    domain_dir, violations = read_domain_dir(
        build(tmp_path, problems=("p-c", "p-a", "p-b"), heldout=("h-b", "h-a"))
    )
    assert violations == []
    r = domain_dir.recipe
    assert r.problems == ("p-a", "p-b", "p-c")
    assert r.online_problems == ("p-a", "p-b", "p-c")
    assert r.heldout == ("h-a", "h-b")
    assert r.traces_per_problem == 10
    assert r.max_trace_length == 50
    assert r.hide_rate == 0.3
    assert r.flip_rate == "auto"
    assert r.action_budget == 10 * 3 * 50
    assert r.sub_tracks == ("online", "partial", "noisy", "action-only")


def test_online_problems_default_to_the_dataset_problems(tmp_path):
    root = build(tmp_path, recipe(problems=["p-a", "p-b", "p-c"], online_problems=["p-d"]),
                 problems=("p-a", "p-b", "p-c", "p-d"))
    assert read_domain_dir(root)[0].recipe.online_problems == ("p-d",)
    root = build(tmp_path / "x", recipe(problems=["p-c", "p-a", "p-b"]))
    assert read_domain_dir(root)[0].recipe.online_problems == ("p-c", "p-a", "p-b")


def test_the_budget_rule_follows_the_recipe(tmp_path):
    root = build(tmp_path, recipe(traces_per_problem=2, max_trace_length=5))
    assert read_domain_dir(root)[0].recipe.action_budget == 2 * 3 * 5


def test_an_explicit_action_budget_wins(tmp_path):
    root = build(tmp_path, recipe(action_budget=7))
    assert read_domain_dir(root)[0].recipe.action_budget == 7


def test_the_defaults_are_read_from_the_defaults_module(tmp_path, monkeypatch):
    monkeypatch.setattr(defaults, "TRACES_PER_PROBLEM", 2)
    monkeypatch.setattr(defaults, "HIDE_RATE", 0.5)
    r = read_domain_dir(build(tmp_path))[0].recipe
    assert (r.traces_per_problem, r.hide_rate, r.action_budget) == (2, 0.5, 2 * 3 * 50)


def test_read_domain_dir_gives_no_domain_dir_when_there_are_violations(tmp_path):
    domain_dir, violations = read_domain_dir(build(tmp_path, problems=("p-a",)))
    assert domain_dir is None
    assert [v.code for v in violations] == ["too-few-problems"]


def test_read_domain_dir_locates_the_files(tmp_path):
    root = build(tmp_path)
    domain_dir = read_domain_dir(root)[0]
    assert domain_dir.domain_file == root / "domain.pddl"
    assert domain_dir.problem_file("p-b") == root / "problems" / "p-b.pddl"
    assert domain_dir.heldout_file("h-a") == root / "heldout" / "h-a.pddl"


# The recipe schema ---------------------------------------------------------


def test_an_unknown_key_is_reported(tmp_path):
    root = build(tmp_path, recipe(trace_per_problem=5))
    [v] = check_domain_dir(root)
    assert v.code == "recipe-unknown-key"
    assert v.location.file == str(root / "recipe.json")
    assert v.location.json_path == "/trace_per_problem"


def test_keys_for_sub_tracks_not_chosen_are_allowed(tmp_path):
    root = build(tmp_path, recipe(hide_rate=0.2, flip_rate=0.1, sub_tracks=["online"]))
    assert codes(root) == []


@pytest.mark.parametrize(
    "key,value",
    [
        ("problems", "p-a"),
        ("problems", [1, 2, 3]),
        ("problems", ["p-a", "p-b", "p-c", "p-a"]),
        ("online_problems", None),
        ("online_problems", ["p-a", "p-a"]),
        ("heldout", ["h-a", "h-a"]),
        ("traces_per_problem", 0),
        ("traces_per_problem", -1),
        ("traces_per_problem", 1.5),
        ("traces_per_problem", 2.0),
        ("traces_per_problem", True),
        ("traces_per_problem", "10"),
        ("max_trace_length", 0),
        ("max_trace_length", None),
        ("hide_rate", 1),
        ("hide_rate", 1.5),
        ("hide_rate", -0.1),
        ("hide_rate", "0.3"),
        ("hide_rate", False),
        ("flip_rate", 1.0),
        ("flip_rate", "manual"),
        ("flip_rate", -0.5),
        ("action_budget", 0),
        ("action_budget", 3.5),
        ("sub_tracks", []),
        ("sub_tracks", "noisy"),
        ("sub_tracks", ["gpu"]),
        ("sub_tracks", ["noisy", "noisy"]),
        ("sub_tracks", ["Noisy"]),
    ],
)
def test_a_bad_value_is_reported(tmp_path, key, value):
    root = build(tmp_path, recipe(**{key: value}))
    [v] = check_domain_dir(root)
    assert v.code == "recipe-bad-value"
    assert v.location.file == str(root / "recipe.json")
    assert v.location.json_path.startswith(f"/{key}")


@pytest.mark.parametrize(
    "key,value",
    [
        ("traces_per_problem", 1),
        ("max_trace_length", 1),
        ("hide_rate", 0),
        ("hide_rate", 0.99),
        ("flip_rate", 0),
        ("flip_rate", 0.5),
        ("flip_rate", "auto"),
        ("action_budget", 1),
        ("sub_tracks", ["action-only"]),
        ("sub_tracks", ["noisy", "online"]),
    ],
)
def test_a_good_value_is_accepted(tmp_path, key, value):
    assert codes(build(tmp_path, recipe(**{key: value}))) == []


@pytest.mark.parametrize(
    "text,expected",
    [
        ("not json", ["invalid-json"]),
        ('{"format_version": 1}', ["not-canonical"]),
        ("[\n  1\n]\n", ["not-an-object"]),
        ("null\n", ["not-an-object"]),
        ("{}\n", ["missing-key"]),
        ('{\n  "format_version": 2\n}\n', ["unsupported-format-version"]),
        ('{\n  "format_version": "1"\n}\n', ["unsupported-format-version"]),
        ('{\n  "hide_rate": 0.1,\n  "format_version": 1\n}\n', ["key-order"]),
    ],
)
def test_the_recipe_is_read_like_dataset_json(tmp_path, text, expected):
    assert codes(build(tmp_path, recipe_text=text)) == expected


# Caps ----------------------------------------------------------------------


def test_max_trace_length_up_to_the_cap_is_accepted(tmp_path):
    assert codes(build(tmp_path, recipe(max_trace_length=200, traces_per_problem=1))) == []


def test_max_trace_length_over_the_cap_is_reported(tmp_path):
    root = build(tmp_path, recipe(max_trace_length=201, traces_per_problem=1))
    [v] = check_domain_dir(root)
    assert v.code == "recipe-over-cap"
    assert v.location.json_path == "/max_trace_length"


def test_actions_per_dataset_up_to_the_cap_is_accepted(tmp_path):
    # 133 traces per problem x 3 problems x 50 actions = 19,950.
    assert codes(build(tmp_path, recipe(traces_per_problem=133))) == []


def test_actions_per_dataset_over_the_cap_is_reported(tmp_path):
    # 134 x 3 x 50 = 20,100.
    assert codes(build(tmp_path, recipe(traces_per_problem=134))) == ["recipe-over-cap"]


def test_actions_per_dataset_counts_the_dataset_problems(tmp_path):
    # 100 x 5 x 50 = 25,000, but the default length on 3 problems is 15,000.
    stems = ("p-a", "p-b", "p-c", "p-d", "p-e")
    assert codes(build(tmp_path, recipe(traces_per_problem=100), problems=stems)) == [
        "recipe-over-cap"
    ]
    assert codes(build(tmp_path / "x", recipe(traces_per_problem=100))) == []


def test_the_caps_are_read_from_the_defaults_module(tmp_path, monkeypatch):
    monkeypatch.setattr(defaults, "CAP_ACTIONS_PER_DATASET", 1499)
    assert codes(build(tmp_path)) == ["recipe-over-cap"]
    monkeypatch.setattr(defaults, "CAP_ACTIONS_PER_DATASET", 1500)
    monkeypatch.setattr(defaults, "CAP_MAX_TRACE_LENGTH", 49)
    assert codes(build(tmp_path / "x")) == ["recipe-over-cap"]


# Stems and files -----------------------------------------------------------


def test_a_problem_file_with_a_bad_stem_is_reported(tmp_path):
    root = build(tmp_path, problems=("p-a", "p-b", "p-c", "P_D"))
    [v] = check_domain_dir(root)
    assert v.code == "bad-problem-stem"
    assert v.location.file == str(root / "problems" / "P_D.pddl")


def test_a_heldout_file_with_a_bad_stem_is_reported(tmp_path):
    assert codes(build(tmp_path, heldout=("h-a", "h.b"))) == ["bad-problem-stem"]


def test_a_listed_bad_stem_is_reported(tmp_path):
    root = build(tmp_path, recipe(heldout=["h-a", "H-A"]))
    [v] = check_domain_dir(root)
    assert v.code == "bad-problem-stem"
    assert v.location.json_path == "/heldout/1"


@pytest.mark.parametrize(
    "keys,path",
    [
        ({"problems": ["p-a", "p-b", "p-c", "p-z"]}, "/problems/3"),
        ({"online_problems": ["p-z"]}, "/online_problems/0"),
        ({"heldout": ["h-a", "h-z"]}, "/heldout/1"),
    ],
)
def test_a_listed_stem_with_no_file_is_reported(tmp_path, keys, path):
    root = build(tmp_path, recipe(**keys))
    found = check_domain_dir(root)
    assert [v.code for v in found] == ["missing-problem-file"]
    assert found[0].location.json_path == path


def test_a_problem_file_no_list_names_is_reported(tmp_path):
    root = build(tmp_path, recipe(problems=["p-a", "p-b", "p-c"]),
                 problems=("p-a", "p-b", "p-c", "p-d"))
    [v] = check_domain_dir(root)
    assert v.code == "unlisted-problem-file"
    assert v.location.file == str(root / "problems" / "p-d.pddl")


def test_a_problem_file_named_only_by_online_problems_is_listed(tmp_path):
    root = build(tmp_path, recipe(problems=["p-a", "p-b", "p-c"], online_problems=["p-d"]),
                 problems=("p-a", "p-b", "p-c", "p-d"))
    assert codes(root) == []


def test_a_heldout_file_no_list_names_is_reported(tmp_path):
    root = build(tmp_path, recipe(heldout=["h-a"]), heldout=("h-a", "h-b"))
    assert codes(root) == ["unlisted-problem-file"]


def test_a_file_that_is_not_a_problem_file_is_unlisted(tmp_path):
    root = build(tmp_path)
    (root / "problems" / "notes.txt").write_text("hi\n")
    (root / "heldout" / "old").mkdir()
    assert codes(root) == ["unlisted-problem-file", "unlisted-problem-file"]


def test_a_heldout_stem_equal_to_a_dataset_stem_is_reported(tmp_path):
    root = build(tmp_path, heldout=("h-a", "p-b"))
    [v] = check_domain_dir(root)
    assert v.code == "heldout-stem-clash"
    assert v.location.file == str(root / "heldout" / "p-b.pddl")


def test_a_heldout_stem_equal_to_an_online_stem_is_reported(tmp_path):
    root = build(tmp_path, recipe(problems=["p-a", "p-b", "p-c"], online_problems=["p-d"]),
                 problems=("p-a", "p-b", "p-c", "p-d"), heldout=("h-a", "p-d"))
    assert codes(root) == ["heldout-stem-clash"]


def test_missing_reference_domain_or_recipe_is_reported(tmp_path):
    root = build(tmp_path)
    (root / "domain.pddl").unlink()
    (root / "recipe.json").unlink()
    found = check_domain_dir(root)
    assert [v.code for v in found] == ["missing-file", "missing-file"]
    assert {v.location.file for v in found} == {
        str(root / "domain.pddl"), str(root / "recipe.json")
    }


def test_a_path_that_is_not_a_directory_is_reported(tmp_path):
    assert codes(tmp_path / "nowhere") == ["not-a-directory"]


# Minimum counts ------------------------------------------------------------


def test_three_dataset_problems_are_enough(tmp_path):
    assert codes(build(tmp_path, problems=("p-a", "p-b", "p-c"))) == []


@pytest.mark.parametrize("stems", [("p-a", "p-b"), (), None])
def test_too_few_dataset_problems_are_reported(tmp_path, stems):
    assert codes(build(tmp_path, problems=stems)) == ["too-few-problems"]


def test_online_only_problems_do_not_count_as_dataset_problems(tmp_path):
    root = build(tmp_path, recipe(problems=["p-a", "p-b"], online_problems=["p-c"]))
    assert codes(root) == ["too-few-problems"]


def test_an_empty_problems_list_is_too_few_problems(tmp_path):
    root = build(tmp_path, recipe(problems=[], online_problems=["p-a", "p-b", "p-c"]))
    assert codes(root) == ["too-few-problems"]


@pytest.mark.parametrize("stems", [(), None])
def test_no_heldout_problem_is_reported(tmp_path, stems):
    assert codes(build(tmp_path, heldout=stems)) == ["too-few-heldout"]


def test_the_minimums_are_read_from_the_defaults_module(tmp_path, monkeypatch):
    monkeypatch.setattr(defaults, "MIN_DATASET_PROBLEMS", 4)
    monkeypatch.setattr(defaults, "MIN_HELDOUT_PROBLEMS", 2)
    assert codes(build(tmp_path)) == ["too-few-problems", "too-few-heldout"]


# Everything at once --------------------------------------------------------


def test_every_fault_is_reported_in_one_run(tmp_path):
    root = build(
        tmp_path,
        recipe(
            heldout=["h-a", "h-z"],
            hide_rate=2,
            colour="blue",
            max_trace_length=500,
        ),
        problems=("p-a", "Bad"),
        heldout=("h-a", "p-a", "h-b"),
    )
    assert sorted(codes(root)) == sorted([
        "recipe-unknown-key",
        "recipe-bad-value",
        "recipe-over-cap",
        "bad-problem-stem",
        "missing-problem-file",
        "unlisted-problem-file",
        "unlisted-problem-file",
        "too-few-problems",
    ])


def test_every_code_check_domain_dir_gives_is_listed_in_codes():
    from ipc_dlt.generation import domain_dir

    assert {
        "recipe-unknown-key", "recipe-bad-value", "recipe-over-cap",
        "bad-problem-stem", "missing-problem-file", "unlisted-problem-file",
        "heldout-stem-clash", "too-few-problems", "too-few-heldout",
        "missing-file", "not-a-directory",
    } <= set(domain_dir.CODES)
