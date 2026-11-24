from pathlib import Path

from ipc_dlt import check_domain
from ipc_dlt.domain_check import CODES

SHELL = """\
(define (domain blocks)
  (:requirements :strips :typing)
  (:types block)
  (:predicates (on ?x - block ?y - block) (clear ?x - block) (handempty))
  (:action stack
    :parameters (?x - block ?y - block))
)
"""


def model(
    requirements=":strips :typing",
    precondition="(and (clear ?x) (clear ?y))",
    effect="(and (on ?x ?y) (not (clear ?y)))",
    types="(:types block)",
    predicates="(:predicates (on ?x - block ?y - block) (clear ?x - block) (handempty))",
    parameters="(?x - block ?y - block)",
    extra="",
):
    reqs = f"(:requirements {requirements})" if requirements is not None else ""
    return f"""\
(define (domain blocks)
  {reqs}
  {types}
  {predicates}
  {extra}
  (:action stack
    :parameters {parameters}
    :precondition {precondition}
    :effect {effect})
)
"""


def codes(domain, shell=SHELL):
    return [v.code for v in check_domain(domain, shell)]


def test_a_model_in_the_fragment_is_valid():
    assert codes(model()) == []


def test_unparsable_model():
    assert codes("(define (domain blocks)") == ["parse-error"]
    assert codes(model(effect="(and (on ?x ?y)")) == ["parse-error"]


def test_a_negative_precondition_is_outside_the_fragment():
    assert codes(model(precondition="(and (clear ?y) (not (on ?x ?y)))")) == [
        "negative-precondition"
    ]
    assert sorted(
        codes(
            model(
                requirements=":strips :typing :negative-preconditions",
                precondition="(and (clear ?y) (not (on ?x ?y)))",
            )
        )
    ) == ["negative-precondition", "requirement-outside-fragment"]


def test_a_negative_effect_is_a_delete_and_is_fine():
    assert codes(model(effect="(and (on ?x ?y) (not (clear ?y)) (not (handempty)))")) == []


def test_equality_is_outside_the_fragment():
    # pddl refuses `=` without :equality; it is still reported as the construct.
    assert codes(model(precondition="(and (clear ?y) (= ?x ?y))")) == ["equality"]
    assert codes(model(precondition="(and (clear ?y) (not (= ?x ?y)))")) == [
        "negative-precondition",
        "equality",
    ]
    assert sorted(
        codes(
            model(
                requirements=":strips :typing :equality",
                precondition="(and (clear ?y) (= ?x ?y))",
            )
        )
    ) == ["equality", "requirement-outside-fragment"]


def test_undeclared_typing_is_a_requirement_violation():
    assert codes(model(requirements=None)) == ["undeclared-requirement"]


def test_each_undeclared_requirement_is_reported():
    assert codes(model(requirements=":strips")) == ["undeclared-requirement"]


def test_declaring_unused_fragment_requirements_is_allowed():
    assert codes(model(precondition="(clear ?y)")) == []


UNTYPED_SHELL = """\
(define (domain blocks)
  (:requirements :strips :typing)
  (:predicates (on ?x ?y) (clear ?x) (handempty))
  (:action stack
    :parameters (?x ?y))
)
"""


def test_a_strips_model_may_leave_out_requirements():
    assert (
        codes(
            model(
                requirements=None,
                types="",
                predicates="(:predicates (on ?x ?y) (clear ?x) (handempty))",
                parameters="(?x ?y)",
                precondition="(clear ?y)",
                effect="(on ?x ?y)",
            ),
            UNTYPED_SHELL,
        )
        == []
    )


def test_declaring_a_requirement_outside_the_fragment():
    fragment = ":strips :typing"
    assert codes(model(requirements=fragment + " :conditional-effects")) == [
        "requirement-outside-fragment"
    ]
    assert codes(model(requirements=fragment + " :adl :action-costs")) == [
        "requirement-outside-fragment"
    ] * 2


def test_adl_counts_as_declaring_what_it_implies():
    assert codes(model(requirements=":adl")) == ["requirement-outside-fragment"]


def test_requirements_are_spelled_in_lowercase():
    assert codes(
        model(requirements=":STRIPS :typing")
    ) == ["requirement-outside-fragment"]


def test_conditional_effects_are_outside_the_fragment():
    when = "(and (on ?x ?y) (when (clear ?x) (not (clear ?y))))"
    # pddl accepts `when` without :conditional-effects; only the construct is reported.
    assert codes(model(effect=when)) == ["conditional-effect"]
    assert sorted(
        codes(
            model(
                requirements=":strips :typing"
                " :conditional-effects",
                effect=when,
            )
        )
    ) == ["conditional-effect", "requirement-outside-fragment"]


def test_disjunction_is_outside_the_fragment():
    assert codes(model(precondition="(or (clear ?x) (clear ?y))")) == ["disjunction"]
    assert codes(model(precondition="(imply (clear ?x) (clear ?y))")) == ["disjunction"]


def test_existential_quantifier_is_outside_the_fragment():
    assert codes(model(precondition="(exists (?z - block) (on ?z ?x))")) == [
        "existential-quantifier"
    ]


def test_universal_quantifier_is_outside_the_fragment_in_preconditions_and_effects():
    assert codes(model(precondition="(forall (?z - block) (clear ?z))")) == [
        "universal-quantifier"
    ]
    assert codes(model(effect="(forall (?z - block) (not (on ?z ?x)))")) == [
        "universal-quantifier"
    ]


def test_derived_predicates_are_outside_the_fragment():
    assert codes(model(extra="(:derived (handempty) (and))")) == ["derived-predicate"]
    assert sorted(codes(model(extra="(:derived (handempty) (exists (?z - block) (clear ?z)))"))) == [
        "derived-predicate",
        "existential-quantifier",
    ]


def test_either_types_are_outside_the_fragment():
    assert codes(model(parameters="(?x - (either block) ?y - block)")) == ["either-type"]


def test_action_costs_are_outside_the_fragment_even_when_undeclared():
    found = codes(
        model(
            extra="(:functions (total-cost))",
            effect="(and (on ?x ?y) (increase (total-cost) 1))",
        )
    )
    assert found == ["outside-fragment", "outside-fragment"]


def test_negating_a_compound_condition_is_outside_the_fragment():
    assert codes(model(precondition="(not (and (clear ?x) (clear ?y)))")) == [
        "negative-precondition"
    ]
    # pddl can't parse a negated compound effect either.
    assert "outside-fragment" in codes(
        model(effect="(and (on ?x ?y) (not (and (clear ?x) (clear ?y))))")
    )


def test_durative_actions_are_outside_the_fragment():
    durative = """(:durative-action move :parameters (?x - block)
      :duration (= ?duration 1) :condition (at start (clear ?x))
      :effect (at end (not (clear ?x))))"""
    assert "outside-fragment" in codes(model(extra=durative))


def test_non_ascii_names_are_rejected_without_hiding_other_violations():
    found = codes(
        model(
            requirements=":strips",
            types="(:types blocé)",
            predicates="(:predicates (on ?x - blocé ?y - blocé) (clear ?x - blocé))",
            parameters="(?x - blocé ?y - blocé)",
        )
    )
    # The renamed type is also not the shell's, which part 2 of the check reports.
    assert {"non-ascii-name", "undeclared-requirement"} <= set(found)


def test_non_ascii_text_in_comments_is_fine():
    assert codes("; café\n" + model()) == []


def test_names_that_differ_only_by_case_clash():
    assert codes(
        model(predicates="(:predicates (on ?x - block ?y - block) (clear ?x - block) (Clear ?x - block))")
    ) == ["case-clash"]
    # pddl also refuses case-duplicates in a typed list, so this one doesn't parse.
    assert "case-clash" in codes(model(types="(:types block Block)"))
    assert codes(
        model(parameters="(?x - block ?X - block)", precondition="(clear ?x)", effect="(clear ?X)")
    ) == ["case-clash"]
    assert codes(
        model(predicates="(:predicates (on ?x - block ?X - block) (clear ?x - block))")
    ) == ["case-clash"]


def test_same_name_in_different_kinds_of_name_is_not_a_clash():
    predicates = "(:predicates (on ?x - block ?y - block) (clear ?x - block) (Block ?x - block))"
    shell = SHELL.replace("(handempty)", "(Block ?x - block)")
    assert codes(model(predicates=predicates), shell) == []


def test_violations_name_the_file_and_line(tmp_path):
    path = tmp_path / "domain.pddl"
    path.write_text(model(precondition="(and (clear ?y) (not (on ?x ?y)))"))
    shell = tmp_path / "shell.pddl"
    shell.write_text(SHELL)
    [violation] = check_domain(path, shell)
    assert violation.code == "negative-precondition"
    assert violation.location.file == str(path)
    assert violation.location.line == 8  # the :precondition line


def test_an_unparsable_shell_is_reported():
    assert codes(model(), shell="(define (domain blocks)") == ["shell-parse-error"]


def test_a_missing_file_is_reported_not_raised(tmp_path):
    assert codes(tmp_path / "nowhere.pddl") == ["parse-error"]


def test_every_violation_is_reported_at_once_with_a_documented_code():
    found = codes(
        model(
            requirements=":strips :typing :adl",
            types="(:types block blöck)",
            predicates="(:predicates (on ?x - block ?y - block) (clear ?x - block) (Clear ?x - block))",
            extra="(:derived (handempty) (and)) (:functions (total-cost))",
            parameters="(?x - (either block) ?y - block)",
            precondition="(and (or (clear ?x) (clear ?y)) (exists (?z - block) (on ?z ?x)))",
            effect="(and (forall (?z - block) (when (clear ?z) (on ?x ?y))) (increase (total-cost) 1))",
        )
    )
    assert set(found) >= {
        "parse-error",
        "non-ascii-name",
        "case-clash",
        "requirement-outside-fragment",
        "conditional-effect",
        "disjunction",
        "existential-quantifier",
        "universal-quantifier",
        "derived-predicate",
        "either-type",
        "outside-fragment",
    }
    assert set(found) <= set(CODES)
