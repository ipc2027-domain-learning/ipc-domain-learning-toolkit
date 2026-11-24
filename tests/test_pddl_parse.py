from pathlib import Path

import pytest
from pddl.parser.domain import DomainParser
from pddl.parser.problem import ProblemParser

from ipc_dlt.pddl_parse import parse_domain, parse_problem

PRACTICE = Path(__file__).resolve().parent.parent / "practice"
DOMAINS = sorted(PRACTICE.glob("*/domain.pddl"))
PROBLEMS = sorted(PRACTICE.glob("*/problems/*.pddl")) + sorted(PRACTICE.glob("*/heldout/*.pddl"))


@pytest.mark.parametrize("path", DOMAINS, ids=lambda p: p.parent.name)
def test_domains_parse_as_pddl_parses_them(path):
    text = path.read_text()
    assert parse_domain(text) == DomainParser()(text)


def test_problems_parse_as_pddl_parses_them():
    assert PROBLEMS
    for path in PROBLEMS:
        text = path.read_text()
        assert parse_problem(text) == ProblemParser()(text), path


def test_a_typing_domain_does_not_leak_into_the_next_parse():
    typed = (PRACTICE / "gripper" / "domain.pddl").read_text()
    untyped = "(define (domain d) (:requirements :strips) (:predicates (p)) (:action a :parameters () :effect (p)))"
    parse_domain(typed)
    assert parse_domain(untyped) == DomainParser()(untyped)


@pytest.mark.parametrize(
    "text",
    [
        "(define (domain d) (:requirements :strips) (:predicates (p ?x - u)))",
        "(define (domain d)",
    ],
    ids=["rejected-by-the-transformer", "syntax"],
)
def test_bad_input_raises_what_pddl_raises(text):
    with pytest.raises(Exception) as ours:
        parse_domain(text)
    with pytest.raises(Exception) as theirs:
        DomainParser()(text)
    assert type(ours.value) is type(theirs.value)
    assert str(ours.value) == str(theirs.value)
