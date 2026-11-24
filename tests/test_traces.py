import json

import pytest
from macq.io import read_trace, write_trace
from macq.observation import ActionObservation, PartialObservation
from pddl import parse_domain

from ipc_dlt import atom_set, check_trace

SHELL = """
(define (domain Toy)
  (:requirements :strips :typing)
  (:types place)
  (:constants L1 L2 - place)
  (:predicates (at ?p - place) (handempty))
  (:action move :parameters (?from ?to - place))
)
"""

PROBLEMS = ["p00", "p01"]


@pytest.fixture
def shell(tmp_path):
    path = tmp_path / "domain.pddl"
    path.write_text(SHELL)
    return parse_domain(str(path))


@pytest.fixture
def full_trace(tmp_path, shell):
    """A two-action trace with full states, read by macq's own reader."""
    path = tmp_path / "source.json"
    path.write_text(json.dumps({
        "format_version": 1,
        "problem": "p01",
        "states": [{"true": ["(at L1)"]}, {"true": ["(at L2)"]}, {"true": ["(at L1)"]}],
        "actions": ["(move L1 L2)", "(move L2 L1)"],
    }))
    return read_trace(path, shell)


def write(tmp_path, source, problem="p01"):
    path = tmp_path / "0000.json"
    write_trace(path, source, problem=problem)
    return path


def noisy(tmp_path, trace, **kw):
    return write(tmp_path, trace, **kw)


def partial(tmp_path, trace, **kw):
    hidden = {next(iter(trace[0].state))}
    return write(tmp_path, trace.tokenize(PartialObservation, hide=hidden), **kw)


def action_only(tmp_path, trace, **kw):
    return write(tmp_path, trace.tokenize(ActionObservation), **kw)


def edit(path, change):
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data, indent=2) + "\n")
    return path


def codes(path, shell, sub_track, problems=PROBLEMS, max_trace_length=10):
    return [v.code for v in check_trace(path, shell, sub_track, problems, max_trace_length)]


@pytest.mark.parametrize(
    "sub_track, form", [("noisy", noisy), ("partial", partial), ("action-only", action_only)]
)
def test_a_trace_macq_writes_passes_in_its_sub_track(tmp_path, shell, full_trace, sub_track, form):
    assert codes(form(tmp_path, full_trace), shell, sub_track) == []


def test_a_file_macq_rejects_is_a_trace_format_violation(tmp_path, shell, full_trace):
    path = edit(noisy(tmp_path, full_trace), lambda d: d["actions"].__setitem__(0, "(fly L1 L2)"))
    assert codes(path, shell, "noisy") == ["trace-format"]


def test_a_file_that_is_not_json_is_a_trace_format_violation(tmp_path, shell):
    path = tmp_path / "0000.json"
    path.write_text("{not json")
    assert codes(path, shell, "noisy") == ["trace-format"]


def test_a_missing_file_is_a_trace_format_violation(tmp_path, shell):
    assert codes(tmp_path / "0000.json", shell, "noisy") == ["trace-format"]


def test_atoms_must_be_canonical(tmp_path, shell, full_trace):
    path = edit(noisy(tmp_path, full_trace), lambda d: d["states"][0].__setitem__("true", ["(at  L1)"]))
    assert codes(path, shell, "noisy") == ["trace-format"]


def test_names_keep_the_shell_case(tmp_path, shell, full_trace):
    path = edit(noisy(tmp_path, full_trace), lambda d: d["actions"].__setitem__(0, "(move l1 L2)"))
    assert codes(path, shell, "noisy") == ["trace-format"]


def test_the_states_are_read_against_the_atom_set(tmp_path, shell, full_trace):
    trace = read_trace(noisy(tmp_path, full_trace), shell)
    read = sorted("(" + " ".join([f.name, *(o.name for o in f.objects)]) + ")" for f in trace[0].state)
    assert read == atom_set(shell) == ["(at L1)", "(at L2)", "(handempty)"]


def test_the_problem_id_is_required(tmp_path, shell, full_trace):
    path = edit(noisy(tmp_path, full_trace), lambda d: d.pop("problem"))
    assert codes(path, shell, "noisy") == ["trace-missing-problem"]


def test_the_problem_id_must_be_listed_in_the_dataset(tmp_path, shell, full_trace):
    path = noisy(tmp_path, full_trace, problem="p07")
    assert codes(path, shell, "noisy") == ["trace-unknown-problem"]


@pytest.mark.parametrize("sub_track", ["noisy", "partial"])
def test_noisy_and_partial_traces_need_states(tmp_path, shell, full_trace, sub_track):
    path = action_only(tmp_path, full_trace)
    assert codes(path, shell, sub_track) == ["trace-missing-states"]


@pytest.mark.parametrize("form", [noisy, partial])
def test_action_only_traces_have_no_states(tmp_path, shell, full_trace, form):
    path = form(tmp_path, full_trace)
    assert codes(path, shell, "action-only") == ["trace-unexpected-states"]


def test_noisy_states_are_full(tmp_path, shell, full_trace):
    path = partial(tmp_path, full_trace)
    assert codes(path, shell, "noisy") == ["trace-wrong-state-form"]


def test_partial_states_are_partial_even_with_nothing_unknown(tmp_path, shell, full_trace):
    path = noisy(tmp_path, full_trace)
    assert codes(path, shell, "partial") == ["trace-wrong-state-form"]
    nothing_hidden = write(tmp_path, full_trace.tokenize(PartialObservation))
    assert codes(nothing_hidden, shell, "partial") == []


def test_a_trace_has_at_most_max_trace_length_actions(tmp_path, shell, full_trace):
    path = noisy(tmp_path, full_trace)
    assert codes(path, shell, "noisy", max_trace_length=2) == []
    assert codes(path, shell, "noisy", max_trace_length=1) == ["trace-too-long"]


def test_a_trace_of_length_zero_is_valid(tmp_path, shell, full_trace):
    path = edit(noisy(tmp_path, full_trace), lambda d: (d["states"].__delitem__(slice(1, None)), d["actions"].clear()))
    assert codes(path, shell, "noisy", max_trace_length=0) == []
    stateless = edit(action_only(tmp_path, full_trace), lambda d: d["actions"].clear())
    assert codes(stateless, shell, "action-only", max_trace_length=0) == []


def test_every_violation_is_reported_at_once(tmp_path, shell, full_trace):
    def break_everything(d):
        d.pop("problem")
        d["actions"][0] = "(fly L1 L2)"
    path = edit(partial(tmp_path, full_trace), break_everything)
    assert sorted(codes(path, shell, "noisy", max_trace_length=1)) == [
        "trace-format",
        "trace-missing-problem",
        "trace-too-long",
        "trace-wrong-state-form",
    ]


def test_an_action_only_trace_passes_against_a_shell_without_predicates(tmp_path, full_trace):
    path = tmp_path / "shell.pddl"
    path.write_text(SHELL.replace("(:predicates (at ?p - place) (handempty))", ""))
    action_only_shell = parse_domain(str(path))
    assert codes(action_only(tmp_path, full_trace), action_only_shell, "action-only") == []


def test_codes_are_exposed_with_descriptions():
    from ipc_dlt.traces import CODES
    assert "trace-too-long" in CODES and all(CODES.values())


def pointers(path, shell, sub_track):
    return [v.location.json_path for v in check_trace(path, shell, sub_track, PROBLEMS, 10)]


def test_locations_are_json_pointers(tmp_path, shell, full_trace):
    unknown = noisy(tmp_path, full_trace, problem="p07")
    assert pointers(unknown, shell, "noisy") == ["/problem"]
    wrong_form = noisy(tmp_path, full_trace)
    assert pointers(wrong_form, shell, "partial") == ["/states/0"]
    missing = edit(noisy(tmp_path, full_trace), lambda d: d.pop("problem"))
    assert pointers(missing, shell, "noisy") == [""]
