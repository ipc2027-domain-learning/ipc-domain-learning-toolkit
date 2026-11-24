import pytest

from ipc_dlt import check_heldout
from ipc_dlt.heldout import CODES

REFERENCE = """\
(define (domain Trucks)
  (:requirements :strips :typing)
  (:types truck place)
  (:constants Depot - place)
  (:predicates (at ?t - truck ?l - place))
  (:action drive
    :parameters (?t - truck ?from ?to - place)
    :precondition (at ?t ?from)
    :effect (and (not (at ?t ?from)) (at ?t ?to))))
"""

PROBLEM = """\
(define (problem p1)
  (:domain Trucks)
  (:objects t1 - truck l1 - place)
  (:init (at t1 l1))
  (:goal (at t1 Depot)))
"""


def heldout(tmp_path, problems=None, reference=REFERENCE):
    if reference is not None:
        (tmp_path / "domain.pddl").write_text(reference)
    if problems is not None:
        (tmp_path / "problems").mkdir()
        for name, text in problems.items():
            (tmp_path / "problems" / name).write_text(text)
    return tmp_path


def codes(violations):
    return [v.code for v in violations]


def test_valid_directory_has_no_violations(tmp_path):
    assert check_heldout(heldout(tmp_path, {"p01.pddl": PROBLEM, "easy-2.pddl": PROBLEM})) == []


def test_missing_reference_domain(tmp_path):
    assert codes(check_heldout(heldout(tmp_path, {"p01.pddl": PROBLEM}, reference=None))) == [
        "missing-domain"
    ]


@pytest.mark.parametrize("problems", [None, {}])
def test_missing_or_empty_problems_directory(tmp_path, problems):
    assert codes(check_heldout(heldout(tmp_path, problems))) == ["missing-problems"]


@pytest.mark.parametrize("name", ["P01.pddl", "p_1.pddl", "p01.PDDL", "p01", ".pddl", "p01.pddl.txt"])
def test_problem_file_name_must_match_the_pattern(tmp_path, name):
    violations = check_heldout(heldout(tmp_path, {"p00.pddl": PROBLEM, name: PROBLEM}))
    assert codes(violations) == ["problem-file-name"]
    assert violations[0].location.file.endswith(name)


def test_a_directory_inside_problems_is_not_a_problem_file(tmp_path):
    root = heldout(tmp_path, {"p00.pddl": PROBLEM})
    (root / "problems" / "extra").mkdir()
    assert codes(check_heldout(root)) == ["problem-file-name"]


def test_reference_must_pass_its_own_syntax_check(tmp_path):
    reference = REFERENCE.replace(":effect (and", ":effect (when (at ?t ?to) (and").replace(
        "(at ?t ?to))))", "(at ?t ?to)))))"
    )
    violations = check_heldout(heldout(tmp_path, {"p01.pddl": PROBLEM}, reference))
    # The syntax check's own codes, located in the reference.
    assert codes(violations) == ["conditional-effect"]
    assert violations[0].location.file.endswith("domain.pddl")
    assert violations[0].location.line == 9


def test_reference_that_does_not_parse(tmp_path):
    violations = check_heldout(heldout(tmp_path, {"p01.pddl": PROBLEM}, "(define (domain"))
    assert codes(violations) == ["reference-parse-error"]


@pytest.mark.parametrize(
    "problem",
    [
        "(define (problem p1)",
        PROBLEM.replace("(:init", "(:init (and"),
        PROBLEM.replace("l1 - place", "l1 - city"),  # a type the reference lacks
        PROBLEM.replace("(:domain Trucks)", "(:domain Trucks) (:requirements :adl)"),
    ],
)
def test_problem_must_parse_against_the_reference(tmp_path, problem):
    violations = check_heldout(heldout(tmp_path, {"p00.pddl": PROBLEM, "p01.pddl": problem}))
    assert codes(violations) == ["problem-parse-error"]
    assert violations[0].location.file.endswith("p01.pddl")


@pytest.mark.parametrize("name", ["trucks", "Logistics"])
def test_problem_domain_must_match_the_reference_name_exactly(tmp_path, name):
    problem = PROBLEM.replace("(:domain Trucks)", f"(:domain {name})")
    violations = check_heldout(heldout(tmp_path, {"p01.pddl": problem}))
    assert codes(violations) == ["problem-domain-mismatch"]


@pytest.mark.parametrize("declared", ["Depot - place", "Depot - truck", "Depot"])
def test_problem_must_not_redeclare_a_shell_constant(tmp_path, declared):
    problem = PROBLEM.replace("l1 - place", f"l1 - place {declared}")
    violations = check_heldout(heldout(tmp_path, {"p01.pddl": problem}))
    assert codes(violations) == ["redeclared-constant"]
    assert violations[0].location.line == 3


@pytest.mark.parametrize(
    "name",
    ["depot", "DEPOT", "trucks", "Truck", "PLACE", "At", "drive", "Drive"],
)
def test_new_object_names_must_differ_from_every_shell_name_ignoring_case(tmp_path, name):
    problem = PROBLEM.replace("l1 - place", f"l1 {name} - place")
    violations = check_heldout(heldout(tmp_path, {"p01.pddl": problem}))
    assert codes(violations) == ["object-name-clash"]
    assert violations[0].location.line == 3


def test_object_names_may_share_letters_with_shell_names(tmp_path):
    problem = PROBLEM.replace("l1 - place", "l1 depot2 truck-a - place")
    assert check_heldout(heldout(tmp_path, {"p01.pddl": problem})) == []


def test_new_object_names_must_be_ascii(tmp_path):
    problem = PROBLEM.replace("t1 - truck", "t1 tré - truck")
    violations = check_heldout(heldout(tmp_path, {"p01.pddl": problem}))
    assert codes(violations) == ["non-ascii-name"]
    assert violations[0].location.line == 3


@pytest.mark.parametrize("goal", ["", "(:goal (and))", "(:goal ())", "(:goal)"])
def test_every_problem_has_a_goal(tmp_path, goal):
    problem = PROBLEM.replace("(:goal (at t1 Depot))", goal)
    violations = check_heldout(heldout(tmp_path, {"p01.pddl": problem}))
    assert codes(violations) == ["missing-goal"]


@pytest.mark.parametrize("goal", ["(at t1 Depot)", "(and (at t1 Depot))", "(and (at t1 Depot) (at t1 l1))"])
def test_a_goal_is_an_atom_or_a_conjunction_of_atoms(tmp_path, goal):
    problem = PROBLEM.replace("(:goal (at t1 Depot))", f"(:goal {goal})")
    assert codes(check_heldout(heldout(tmp_path, {"p01.pddl": problem}))) == []


@pytest.mark.parametrize("goal", ["(not (at t1 l1))", "(and (at t1 Depot) (not (at t1 l1)))"])
def test_a_negative_goal_is_outside_the_fragment(tmp_path, goal):
    problem = PROBLEM.replace("(:goal (at t1 Depot))", f"(:goal {goal})")
    violations = check_heldout(heldout(tmp_path, {"p01.pddl": problem}))
    assert codes(violations) == ["goal-outside-fragment"]


def test_problems_are_still_checked_without_a_reference(tmp_path):
    problem = PROBLEM.replace("(:goal (at t1 Depot))", "")
    root = heldout(tmp_path, {"p01.pddl": problem}, reference=None)
    assert codes(check_heldout(root)) == ["missing-domain", "missing-goal"]


def test_every_code_is_documented():
    from ipc_dlt import domain_check

    assert set(CODES) == set(domain_check.CODES) - {"shell-parse-error"} | {
        "missing-domain", "missing-problems", "problem-file-name",
        "reference-parse-error", "problem-parse-error",
        "problem-domain-mismatch", "redeclared-constant", "object-name-clash",
        "non-ascii-name", "missing-goal", "problem-unknown-object",
        "goal-outside-fragment",
    }
    assert all(CODES.values())


@pytest.mark.parametrize(
    "old, new, line",
    [
        ("(:goal (at t1 Depot))", "(:goal (at t1 Nowhere))", 5),
        ("(:init (at t1 l1))", "(:init (at t1 l1) (at t9 l1))", 4),
    ],
)
def test_a_name_that_is_declared_nowhere_is_reported(tmp_path, old, new, line):
    problem = PROBLEM.replace(old, new)
    violations = check_heldout(heldout(tmp_path, {"p01.pddl": problem}))
    assert codes(violations) == ["problem-unknown-object"]
    assert violations[0].location.line == line


def test_an_unknown_name_is_reported_once_at_its_first_use(tmp_path):
    problem = PROBLEM.replace("(:goal (at t1 Depot))", "(:goal (and (at t1 Zed) (at t1 Zed)))")
    assert codes(check_heldout(heldout(tmp_path, {"p01.pddl": problem}))) == ["problem-unknown-object"]


def test_a_constant_may_differ_in_case(tmp_path):
    problem = PROBLEM.replace("(at t1 Depot)", "(at t1 DEPOT)")
    assert check_heldout(heldout(tmp_path, {"p01.pddl": problem})) == []
