"""Part 2 of the syntax check: vocabulary, constants in actions, ``:constants``
and Action-only predicates."""

import pytest

from ipc_dlt import check_domain, shell
from ipc_dlt.subtracks import SUB_TRACKS

REFERENCE = """\
(define (domain Logistics)
  (:requirements :strips :typing)
  (:types truck place - object city Loc - place)
  (:constants Depot - Loc c1 c2 - city)
  (:predicates (at ?t - truck ?l - place) (ready) (in-city ?l - Loc ?c - city))
  (:action Drive
    :parameters (?t - truck ?from ?to - place)
    :precondition (and (at ?t ?from) (ready))
    :effect (and (not (at ?t ?from)) (at ?t ?to)))
  (:action wait
    :parameters ()
    :effect (ready))
)
"""

SHELL = shell(REFERENCE, "noisy")
ACTION_ONLY_SHELL = shell(REFERENCE, "action-only")


def model(
    name="Logistics",
    types="(:types truck place - object city Loc - place)",
    constants="",
    predicates="(:predicates (at ?t - truck ?l - place) (ready) (in-city ?l - Loc ?c - city))",
    drive_parameters="(?t - truck ?from ?to - place)",
    drive_precondition="(and (at ?t ?from))",
    drive_effect="(and (not (at ?t ?from)) (at ?t ?to))",
    actions="(:action wait :parameters () :effect (ready))",
):
    return f"""\
(define (domain {name})
  (:requirements :strips :typing)
  {types}
  {constants}
  {predicates}
  (:action Drive
    :parameters {drive_parameters}
    :precondition {drive_precondition}
    :effect {drive_effect})
  {actions}
)
"""


def codes(domain, against=SHELL):
    return sorted(v.code for v in check_domain(domain, against))


@pytest.mark.parametrize("sub_track", SUB_TRACKS)
def test_every_shell_passes_against_itself(sub_track):
    derived = shell(REFERENCE, sub_track)
    assert codes(derived, derived) == []


@pytest.mark.parametrize("sub_track", SUB_TRACKS)
def test_a_reference_domain_passes_against_its_own_shell(sub_track):
    assert codes(REFERENCE, shell(REFERENCE, sub_track)) == []


def test_a_model_with_the_shell_vocabulary_is_valid():
    assert codes(model()) == []


def test_the_domain_name_must_be_the_shells():
    assert codes(model(name="Trucks")) == ["domain-name-mismatch"]


def test_names_must_use_the_shells_case():
    assert codes(model(name="logistics")) == ["wrong-case"]


def test_the_type_hierarchy_must_be_the_shells():
    # A different parent.
    assert codes(model(types="(:types truck place - object city - place Loc - city)")) == [
        "type-hierarchy-mismatch"
    ]
    # An extra type.
    assert codes(model(types="(:types truck place van - object city Loc - place)")) == [
        "type-hierarchy-mismatch"
    ]


def test_a_missing_type_is_reported():
    found = codes(
        model(
            types="(:types truck place - object Loc - place)",
            predicates="(:predicates (at ?t - truck ?l - place) (ready) (in-city ?l - Loc ?c - place))",
        )
    )
    assert "type-hierarchy-mismatch" in found


def test_types_without_a_parent_are_children_of_object():
    assert codes(model(types="(:types truck place city Loc)")) == [
        "type-hierarchy-mismatch"
    ] * 2
    assert codes(model(types="(:types city Loc - place truck place)")) == []


def test_type_names_must_use_the_shells_case():
    assert "wrong-case" in codes(model(types="(:types Truck place - object city Loc - place)"))


def test_every_shell_action_is_required():
    assert codes(model(actions="")) == ["missing-action"]


def test_an_action_never_observed_may_have_any_body():
    odd = "(:action wait :parameters () :precondition (and (ready)) :effect (and (not (ready))))"
    assert codes(model(actions=odd)) == []


def test_each_shell_action_appears_once():
    twice = "(:action wait :parameters () :effect (ready)) (:action wait :parameters ())"
    assert codes(model(actions=twice)) == ["duplicate-action"]


def test_no_extra_actions():
    extra = "(:action wait :parameters () :effect (ready)) (:action rest :parameters ())"
    assert codes(model(actions=extra)) == ["extra-action"]


def test_action_names_must_use_the_shells_case():
    assert codes(model(actions="(:action Wait :parameters () :effect (ready))")) == [
        "wrong-case"
    ]


def test_parameter_names_are_free():
    assert (
        codes(
            model(
                drive_parameters="(?truck - truck ?a - place ?b - place)",
                drive_precondition="(and (at ?truck ?a))",
                drive_effect="(and (not (at ?truck ?a)) (at ?truck ?b))",
            )
        )
        == []
    )


@pytest.mark.parametrize(
    "parameters",
    [
        "(?t - truck ?from - place)",  # arity
        "(?t - truck ?from ?to - place ?x - place)",  # arity
        "(?from - place ?t - truck ?to - place)",  # order
        "(?t - truck ?from - place ?to - Loc)",  # a parameter's type
    ],
)
def test_action_signatures_must_be_the_shells(parameters):
    found = codes(
        model(
            drive_parameters=parameters,
            drive_precondition="(and)",
            drive_effect="(and)",
        )
    )
    assert found == ["action-signature-mismatch"]


def test_unused_shell_predicates_may_be_left_out():
    assert codes(model(predicates="(:predicates (at ?t - truck ?l - place) (ready))")) == []


def test_invented_predicates_are_rejected_outside_action_only():
    invented = "(:predicates (at ?t - truck ?l - place) (ready) (fueled ?t - truck))"
    assert codes(model(predicates=invented)) == ["extra-predicate"]


@pytest.mark.parametrize(
    "predicates",
    [
        "(:predicates (at ?t - truck) (ready))",
        "(:predicates (at ?t - truck ?l - city) (ready))",
        "(:predicates (at ?l - place ?t - truck) (ready))",
    ],
)
def test_predicates_keep_the_shells_signature(predicates):
    found = codes(
        model(
            predicates=predicates,
            drive_precondition="(and (ready))",
            drive_effect="(and (not (ready)))",
        )
    )
    assert found == ["predicate-signature-mismatch"]


def test_predicate_argument_names_are_free():
    assert codes(model(predicates="(:predicates (at ?a - truck ?b - place) (ready))")) == []


def test_predicate_names_must_use_the_shells_case():
    found = codes(
        model(
            predicates="(:predicates (At ?t - truck ?l - place) (ready))",
            drive_precondition="(and (At ?t ?from))",
            drive_effect="(and (not (At ?t ?from)) (At ?t ?to))",
        )
    )
    assert found == ["wrong-case"]


def test_a_predicate_is_declared_once():
    twice = "(:predicates (at ?t - truck ?l - place) (ready) (ready))"
    assert codes(model(predicates=twice)) == ["duplicate-predicate"]


def test_actions_use_only_declared_predicates():
    # pddl accepts undeclared predicates in action bodies; the check doesn't.
    left_out = "(:predicates (at ?t - truck ?l - place))"
    assert codes(model(predicates=left_out)) == ["undeclared-predicate"]


def test_predicate_uses_must_match_its_arguments():
    # pddl accepts both the wrong arity and the wrong types.
    assert codes(model(drive_effect="(and (at ?t))")) == ["predicate-use-mismatch"]
    assert codes(model(drive_effect="(and (at ?from ?t))")) == ["predicate-use-mismatch"] * 2


def test_an_argument_must_have_the_predicates_type_or_a_subtype():
    narrow = """(define (domain d)
  (:requirements :strips :typing)
  (:types place - object Loc - place)
  (:predicates (at ?l - place) (home ?l - Loc))
  (:action go :parameters (?a - Loc ?b - place))
)
"""
    go = narrow.replace(
        "(?a - Loc ?b - place))", "(?a - Loc ?b - place) :effect (and (at ?a) {}))"
    )
    assert codes(go.format("(home ?a)"), narrow) == []
    assert codes(go.format("(home ?b)"), narrow) == ["predicate-use-mismatch"]


def test_predicate_uses_must_use_the_declared_case():
    assert codes(model(drive_effect="(and (AT ?t ?to))")) == ["wrong-case"]


def test_actions_mention_only_their_own_parameters():
    # pddl accepts free variables.
    assert codes(model(drive_effect="(and (at ?t ?somewhere))")) == ["unknown-variable"]


CONSTANTS = "(:constants Depot - Loc c1 c2 - city)"


def test_constants_in_actions_are_rejected():
    assert codes(model(constants=CONSTANTS, drive_effect="(and (at ?t Depot))")) == [
        "constant-in-action"
    ]
    assert codes(
        model(constants=CONSTANTS, drive_precondition="(and (at ?t Depot))")
    ) == ["constant-in-action"]
    assert codes(
        model(constants=CONSTANTS, actions="(:action wait :parameters () :effect (in-city Depot c1))")
    ) == ["constant-in-action", "constant-in-action"]


def test_an_undeclared_constant_in_an_action_is_still_a_constant_in_an_action():
    assert "constant-in-action" in codes(model(drive_effect="(and (at ?t Depot))"))


def test_constants_may_be_left_out_or_copied_exactly():
    assert codes(model(constants="")) == []
    assert codes(model(constants=CONSTANTS)) == []
    assert codes(model(constants="(:constants c1 - city Depot - Loc c2 - city)")) == []


@pytest.mark.parametrize(
    "constants",
    [
        "(:constants Depot - Loc c1 - city)",  # one left out
        "(:constants Depot - Loc c1 c2 c3 - city)",  # one added
        "(:constants Depot - place c1 c2 - city)",  # another type
        "(:constants depot - Loc c1 c2 - city)",  # another spelling
    ],
)
def test_constants_that_are_not_an_exact_copy_are_rejected(constants):
    assert codes(model(constants=constants)) == ["constants-mismatch"]


def test_constants_are_rejected_when_the_shell_has_none():
    untyped = REFERENCE.replace("(:constants Depot - Loc c1 c2 - city)", "")
    assert codes(model(constants=CONSTANTS), shell(untyped, "noisy")) == [
        "constants-mismatch"
    ]


def action_only_model(predicates):
    return model(
        predicates=f"(:predicates {predicates})",
        drive_precondition="(and)",
        drive_effect="(and)",
        actions="(:action wait :parameters ())",
    )


def test_action_only_predicates_are_free():
    found = codes(action_only_model("(fueled ?t - truck) (near ?a ?b - place)"), ACTION_ONLY_SHELL)
    assert found == []
    assert codes(model(), ACTION_ONLY_SHELL) == []


@pytest.mark.parametrize("name", ["drive", "WAIT", "loc", "Truck", "depot", "C1"])
def test_action_only_predicates_must_not_clash_with_shell_names(name):
    found = codes(action_only_model(f"({name})"), ACTION_ONLY_SHELL)
    assert found == ["predicate-name-clash"]


def test_shell_names_may_be_predicates_outside_action_only():
    reference = REFERENCE.replace("(ready)", "(Truck)").replace("(ready)", "(Truck)")
    assert codes(reference, shell(reference, "noisy")) == []


PART_TWO_CODES = {
    "domain-name-mismatch",
    "wrong-case",
    "type-hierarchy-mismatch",
    "missing-action",
    "duplicate-action",
    "extra-action",
    "action-signature-mismatch",
    "duplicate-predicate",
    "extra-predicate",
    "predicate-signature-mismatch",
    "undeclared-predicate",
    "predicate-use-mismatch",
    "unknown-variable",
    "constant-in-action",
    "constants-mismatch",
}


def test_vocabulary_violations_are_reported_at_once_with_documented_codes():
    from ipc_dlt.domain_check import CODES

    found = codes(
        model(
            name="Trucks",
            types="(:types Truck place van - object city Loc - place)",
            constants="(:constants Depot - Loc)",
            predicates="(:predicates (at ?t - truck) (ready) (ready) (fueled) (in-city ?c - city ?l - Loc))",
            drive_parameters="(?t - truck ?from - place)",
            drive_precondition="(and (at ?t ?from) (empty ?t) (in-city ?from ?t))",
            drive_effect="(and (at ?w) (at Depot))",
            actions="(:action rest :parameters ()) (:action rest :parameters ())",
        )
    )
    assert set(found) == PART_TWO_CODES
    assert PART_TWO_CODES | {"predicate-name-clash"} <= set(CODES)


def test_vocabulary_violations_name_the_file_and_line(tmp_path):
    path = tmp_path / "domain.pddl"
    path.write_text(model(actions="(:action wait :parameters ()) (:action rest :parameters ())"))
    [violation] = check_domain(path, SHELL)
    assert violation.code == "extra-action"
    assert violation.location.file == str(path)
    assert violation.location.line == 10
