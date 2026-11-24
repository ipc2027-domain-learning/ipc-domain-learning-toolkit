"""check_domain_dir, part 2: the problems and the reference domain themselves."""

import pytest
from test_domain_dir import REFERENCE, build, codes, problem, recipe

from ipc_dlt import check_domain_dir


def write(root, path, text):
    (root / path).write_text(text)


def found(root):
    return [(v.code, v.location.file) for v in check_domain_dir(root)]


# The dataset and Online problems -------------------------------------------


def test_a_problem_whose_domain_is_another_is_reported(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-a.pddl", problem("p-a").replace("(:domain switches)", "(:domain lights)"))
    assert found(root) == [("problem-domain-mismatch", str(root / "problems/p-a.pddl"))]


def test_the_domain_name_must_match_case_included(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-a.pddl", problem("p-a").replace("(:domain switches)", "(:domain Switches)"))
    assert codes(root) == ["problem-domain-mismatch"]


def test_a_problem_that_does_not_parse_against_the_reference_is_reported(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-b.pddl", problem("p-b").replace("(:domain switches)", "(:domain switches) (:requirements :adl)"))
    assert found(root) == [("problem-parse-error", str(root / "problems/p-b.pddl"))]


def test_a_problem_that_is_not_pddl_is_reported(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-b.pddl", "(define (problem")
    assert codes(root) == ["problem-parse-error"]


def test_a_problem_with_no_goal_is_reported(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-b.pddl", problem("p-b").replace("(:goal (on s1))", "(:goal (and))"))
    assert codes(root) == ["missing-goal"]


def test_a_problem_that_declares_objects_is_reported(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-c.pddl", problem("p-c").replace("(:init", "(:objects s3 - switch)\n  (:init"))
    [violation] = check_domain_dir(root)
    assert violation.code == "problem-has-objects"
    assert violation.location.file == str(root / "problems/p-c.pddl")
    assert violation.location.line == 3


def test_an_empty_objects_section_declares_no_objects(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-c.pddl", problem("p-c").replace("(:init", "(:objects)\n  (:init"))
    assert codes(root) == []


def test_an_objects_section_that_redeclares_a_constant_is_one_fault(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-c.pddl", problem("p-c").replace("(:init", "(:objects s1 - switch)\n  (:init"))
    assert codes(root) == ["problem-has-objects"]


def test_an_online_problem_is_checked_like_a_dataset_problem(tmp_path):
    root = build(
        tmp_path,
        recipe(problems=["p-a", "p-b", "p-c"], online_problems=["p-d"]),
        problems=("p-a", "p-b", "p-c", "p-d"),
    )
    write(root, "problems/p-d.pddl", problem("p-d").replace("(:init", "(:objects s3 - switch)\n  (:init"))
    assert found(root) == [("problem-has-objects", str(root / "problems/p-d.pddl"))]


def test_two_problems_that_declare_the_same_name_are_reported(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-b.pddl", problem("p-a"))
    assert found(root) == [("duplicate-problem-name", str(root / "problems/p-b.pddl"))]


def test_a_dataset_and_an_online_problem_with_the_same_name_are_reported(tmp_path):
    root = build(
        tmp_path,
        recipe(problems=["p-a", "p-b", "p-c"], online_problems=["p-d"]),
        problems=("p-a", "p-b", "p-c", "p-d"),
    )
    write(root, "problems/p-d.pddl", problem("p-a"))
    assert found(root) == [("duplicate-problem-name", str(root / "problems/p-d.pddl"))]


def test_problem_names_differing_only_in_case_are_the_same_name(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-b.pddl", problem("P-A"))
    assert codes(root) == ["duplicate-problem-name"]


def test_a_problem_that_is_both_dataset_and_online_is_no_duplicate(tmp_path):
    root = build(tmp_path, recipe(problems=["p-a", "p-b", "p-c"], online_problems=["p-a"]))
    assert codes(root) == []


def test_a_heldout_problem_may_share_a_dataset_problem_name(tmp_path):
    root = build(tmp_path)
    write(root, "heldout/h-a.pddl", problem("p-a"))
    assert codes(root) == []


def test_a_problem_with_no_applicable_action_is_reported(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-a.pddl", problem("p-a").replace("(:init (on s1) (on s2))", "(:init)"))
    assert found(root) == [("problem-cannot-move", str(root / "problems/p-a.pddl"))]


def test_a_problem_with_one_applicable_action_can_move(tmp_path):
    root = build(tmp_path)
    write(root, "problems/p-a.pddl", problem("p-a").replace("(:init (on s1) (on s2))", "(:init (on s1))"))
    assert codes(root) == []


def test_a_heldout_problem_need_not_move(tmp_path):
    root = build(tmp_path)
    write(root, "heldout/h-a.pddl", problem("h-a").replace("(:init (on s1) (on s2))", "(:init)"))
    assert codes(root) == []


@pytest.mark.parametrize("goal, code", [
    ("(not (on s1))", "goal-outside-fragment"),
    ("(and (on s1) (not (on s2)))", "goal-outside-fragment"),
    ("(or (on s1) (on s2))", "problem-parse-error"),  # pddl refuses an undeclared `or`
])
def test_a_goal_outside_the_fragment_is_reported(tmp_path, goal, code):
    root = build(tmp_path)
    write(root, "problems/p-a.pddl", problem("p-a").replace("(:goal (on s1))", f"(:goal {goal})"))
    assert codes(root) == [code]


def test_only_the_listed_problems_are_checked(tmp_path):
    root = build(tmp_path, recipe(problems=["p-a", "p-b", "p-c"], online_problems=["p-a"]),
                 problems=("p-a", "p-b", "p-c", "p-z"))
    write(root, "problems/p-z.pddl", "not pddl at all")
    assert codes(root) == ["unlisted-problem-file"]


def test_the_problems_are_checked_when_the_recipe_has_other_faults(tmp_path):
    root = build(tmp_path, recipe(traces_per_problem=0, colour="blue"))
    write(root, "problems/p-a.pddl", problem("p-a").replace("(:init (on s1) (on s2))", "(:init)"))
    assert sorted(codes(root)) == ["problem-cannot-move", "recipe-bad-value", "recipe-unknown-key"]


def test_the_problems_are_checked_without_a_reference_domain(tmp_path):
    root = build(tmp_path)
    (root / "domain.pddl").unlink()
    write(root, "problems/p-a.pddl", problem("p-a").replace("(:init", "(:objects s3 - switch)\n  (:init"))
    assert codes(root) == ["missing-file", "problem-has-objects"]


# The reference domain ------------------------------------------------------


def test_a_reference_that_fails_check_domain_keeps_its_code(tmp_path):
    root = build(tmp_path)
    write(root, "domain.pddl", REFERENCE.replace(
        "(:action flip-off",
        "(:action flip-on :parameters (?s - switch) :precondition (not (on ?s)) :effect (on ?s))\n  (:action flip-off",
    ))
    assert found(root) == [("negative-precondition", str(root / "domain.pddl"))]


@pytest.mark.parametrize(
    "sub_tracks, expected",
    [(["partial"], []), (["online", "noisy"], []), (["action-only"], ["predicate-name-clash"]),
     (["partial", "action-only"], ["predicate-name-clash"])],
)
def test_the_reference_is_checked_against_each_chosen_sub_tracks_shell(tmp_path, sub_tracks, expected):
    # A predicate named like an action is fine except in the Action-only shell.
    root = build(tmp_path, recipe(sub_tracks=sub_tracks))
    write(root, "domain.pddl", REFERENCE.replace("(on ?s - switch))", "(on ?s - switch) (flip-off))"))
    assert found(root) == [(code, str(root / "domain.pddl")) for code in expected]


def test_a_reference_that_does_not_parse_is_reported(tmp_path):
    root = build(tmp_path)
    write(root, "domain.pddl", "(define (domain")
    assert "reference-parse-error" in codes(root)


# The held-out problems -----------------------------------------------------


def test_a_heldout_problem_that_fails_check_heldout_keeps_its_code(tmp_path):
    root = build(tmp_path)
    write(root, "heldout/h-a.pddl", problem("h-a").replace("(:goal (on s1))", "(:goal (and))"))
    assert found(root) == [("missing-goal", str(root / "heldout/h-a.pddl"))]


def test_a_heldout_problem_may_declare_objects(tmp_path):
    root = build(tmp_path)
    write(root, "heldout/h-a.pddl", problem("h-a").replace("(:init", "(:objects s3 - switch)\n  (:init"))
    assert codes(root) == []


def test_a_heldout_problem_that_redeclares_a_constant_is_reported(tmp_path):
    root = build(tmp_path)
    write(root, "heldout/h-a.pddl", problem("h-a").replace("(:init", "(:objects s1 - switch)\n  (:init"))
    assert found(root) == [("redeclared-constant", str(root / "heldout/h-a.pddl"))]


def test_only_the_listed_heldout_problems_are_checked(tmp_path):
    root = build(tmp_path, recipe(heldout=["h-a"]), heldout=("h-a", "h-z"))
    write(root, "heldout/h-z.pddl", "not pddl at all")
    assert codes(root) == ["unlisted-problem-file"]


@pytest.mark.parametrize(
    "code", ["problem-has-objects", "duplicate-problem-name", "problem-cannot-move",
             "problem-domain-mismatch", "problem-parse-error", "missing-goal",
             "redeclared-constant", "undeclared-requirement", "reference-parse-error"],
)
def test_every_code_of_the_second_part_is_listed_in_codes(code):
    from ipc_dlt.generation import domain_dir

    assert code in domain_dir.CODES


@pytest.mark.parametrize("old, new", [("(:goal (on s1))", "(:goal (on s9))"), ("(:init (on s1)", "(:init (on s7) (on s1)")])
def test_a_dataset_problem_naming_an_undeclared_object_is_reported(tmp_path, old, new):
    root = build(tmp_path)
    write(root, "problems/p-a.pddl", problem("p-a").replace(old, new))
    assert found(root) == [("problem-unknown-object", str(root / "problems/p-a.pddl"))]


def test_a_heldout_problem_naming_an_undeclared_object_is_reported(tmp_path):
    root = build(tmp_path)
    write(root, "heldout/h-a.pddl", problem("h-a").replace("(:goal (on s1))", "(:goal (on s9))"))
    assert found(root) == [("problem-unknown-object", str(root / "heldout/h-a.pddl"))]


def test_a_heldout_problem_may_use_its_own_objects(tmp_path):
    root = build(tmp_path)
    write(root, "heldout/h-a.pddl", problem("h-a").replace("(:init (on s1) (on s2))", "(:objects s3 - switch)\n  (:init (on s3))"))
    assert codes(root) == []
