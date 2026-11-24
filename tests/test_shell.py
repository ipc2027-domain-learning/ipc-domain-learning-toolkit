import subprocess
import sys
from pathlib import Path

import pytest
from pddl.parser.domain import DomainParser

from ipc_dlt import ShellError, shell
from ipc_dlt.shell import CODES

REFERENCE = """(define (domain Logistics)
  (:requirements :strips :typing :conditional-effects :equality)
  (:types truck place - object city - place Loc - place)
  (:constants Depot - Loc c1 c2 - city)
  (:predicates (at ?t - truck ?l - place) (handempty) (in-city ?l - Loc ?c - city))
  (:action Drive
    :parameters (?t - truck ?from ?to - place)
    :precondition (and (at ?t ?from) (not (= ?from ?to)))
    :effect (and (not (at ?t ?from)) (at ?t ?to)))
  (:action noop
    :parameters ()
    :precondition (handempty)
    :effect (when (handempty) (handempty)))
)
"""

FRAGMENT = {":strips", ":typing"}


def parse(text):
    return DomainParser()(text)


def signature(action):
    return [(str(p.name), sorted(map(str, p.type_tags))) for p in action.parameters]


def test_shell_keeps_name_types_and_constants():
    derived = parse(shell(REFERENCE, "noisy"))
    assert str(derived.name) == "Logistics"
    assert {str(k): v and str(v) for k, v in derived.types.items()} == {
        "truck": None, "place": None, "city": "place", "Loc": "place"
    }
    assert {(str(c.name), str(c.type_tag)) for c in derived.constants} == {
        ("Depot", "Loc"), ("c1", "city"), ("c2", "city")
    }


def test_shell_keeps_actions_with_parameters_and_no_bodies():
    derived = parse(shell(REFERENCE, "partial"))
    actions = {str(a.name): a for a in derived.actions}
    assert set(actions) == {"Drive", "noop"}
    assert signature(actions["Drive"]) == [
        ("t", ["truck"]), ("from", ["place"]), ("to", ["place"])
    ]
    assert signature(actions["noop"]) == []
    assert all(a.precondition is None and a.effect is None for a in actions.values())


@pytest.mark.parametrize("sub_track", ["online", "partial", "noisy", "action-only"])
def test_shell_declares_exactly_the_fragment_requirements(sub_track):
    derived = parse(shell(REFERENCE, sub_track))
    assert {str(r) for r in derived.requirements} == FRAGMENT


def test_shell_of_an_untyped_reference_still_declares_the_fragment():
    reference = "(define (domain d) (:predicates (p ?x)) (:action a :parameters (?x) :effect (p ?x)))"
    derived = parse(shell(reference, "online"))
    assert {str(r) for r in derived.requirements} == FRAGMENT


@pytest.mark.parametrize("sub_track", ["online", "partial", "noisy"])
def test_shell_keeps_predicates_outside_action_only(sub_track):
    derived = parse(shell(REFERENCE, sub_track))
    assert {(str(p.name), p.arity) for p in derived.predicates} == {
        ("at", 2), ("handempty", 0), ("in-city", 2)
    }


def test_action_only_shell_has_no_predicates():
    text = shell(REFERENCE, "action-only")
    assert ":predicates" not in text
    assert parse(text).predicates == frozenset()


def test_shell_drops_functions_and_derived_predicates():
    reference = """(define (domain d)
      (:requirements :strips :derived-predicates :numeric-fluents)
      (:predicates (p) (q))
      (:functions (cost))
      (:derived (q) (p))
      (:action a :parameters () :effect (p)))"""
    text = shell(reference, "noisy")
    assert ":functions" not in text and ":derived" not in text
    assert {str(p.name) for p in parse(text).predicates} == {"p", "q"}


def test_shell_accepts_a_path_or_a_parsed_domain(tmp_path):
    path = tmp_path / "domain.pddl"
    path.write_text(REFERENCE)
    expected = shell(REFERENCE, "noisy")
    assert shell(path, "noisy") == expected
    assert shell(parse(REFERENCE), "noisy") == expected


def test_shell_text_ends_with_one_newline():
    text = shell(REFERENCE, "noisy")
    assert text.endswith(")\n") and not text.endswith("\n\n")


def test_shell_is_byte_reproducible_across_processes(tmp_path):
    path = tmp_path / "domain.pddl"
    path.write_text(REFERENCE)
    code = (
        "import sys, pathlib; from ipc_dlt import shell\n"
        "sys.stdout.write(shell(pathlib.Path(sys.argv[1]), sys.argv[2]))\n"
    )
    for sub_track in ("noisy", "action-only"):
        outputs = {
            subprocess.run(
                [sys.executable, "-c", code, str(path), sub_track],
                env={"PYTHONHASHSEED": seed},
                capture_output=True,
                check=True,
            ).stdout
            for seed in ("0", "1", "2", "12345")
        }
        assert len(outputs) == 1


def test_unparsable_reference_raises_with_a_code():
    with pytest.raises(ShellError) as info:
        shell("(define (domain d) (:action", "noisy")
    assert [v.code for v in info.value.violations] == ["reference-parse-error"]


def test_unknown_sub_track_is_a_value_error():
    with pytest.raises(ValueError):
        shell(REFERENCE, "gpu")


def test_codes_are_described():
    assert set(CODES) == {"reference-parse-error"}
