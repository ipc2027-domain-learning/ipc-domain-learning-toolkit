import json

from ipc_dlt import check_initial_states

SHELL = """\
(define (domain toy)
  (:requirements :strips :typing)
  (:types truck place - object city - place)
  (:constants t1 - truck L1 L2 - place c1 - city)
  (:action drive
    :parameters (?t - truck ?from - place ?to - place))
)
"""

MODEL = """\
(define (domain toy)
  (:requirements :strips :typing)
  (:types truck place - object city - place)
  (:predicates (at ?t - truck ?p - place) (ready) (big ?c - city))
  (:action drive
    :parameters (?t - truck ?from - place ?to - place)
    :precondition (at ?t ?from)
    :effect (and (not (at ?t ?from)) (at ?t ?to)))
)
"""

PROBLEMS = ["p01", "p02"]


def check(tmp_path, data, problems=PROBLEMS):
    path = tmp_path / "initial_states.json"
    text = data if isinstance(data, str) else json.dumps(data, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    shell = tmp_path / "shell.pddl"
    shell.write_text(SHELL)
    model = tmp_path / "model.pddl"
    model.write_text(MODEL)
    return check_initial_states(path, problems, model, shell)


def codes(tmp_path, data, problems=PROBLEMS):
    return [v.code for v in check(tmp_path, data, problems)]


def test_null_action_only_entry_output_is_valid(tmp_path):
    assert codes(tmp_path, {"format_version": 1, "states": {"p01": [], "p02": []}}) == []


def test_file_that_is_not_json_is_unreadable(tmp_path):
    assert codes(tmp_path, "{not json") == ["invalid-json"]


def test_missing_file_is_unreadable(tmp_path):
    shell = tmp_path / "shell.pddl"
    shell.write_text(SHELL)
    model = tmp_path / "model.pddl"
    model.write_text(MODEL)
    found = check_initial_states(tmp_path / "nope.json", PROBLEMS, model, shell)
    assert [v.code for v in found] == ["invalid-json"]


def test_top_level_must_be_an_object(tmp_path):
    assert codes(tmp_path, [1]) == ["not-an-object"]
    assert codes(tmp_path, None) == ["not-an-object"]


def test_missing_keys_are_reported(tmp_path):
    assert codes(tmp_path, {"format_version": 1}) == ["missing-key"]
    assert codes(tmp_path, {"states": {"p01": [], "p02": []}}) == ["missing-key"]


def test_unknown_keys_are_rejected(tmp_path):
    data = {"format_version": 1, "states": {"p01": [], "p02": []}, "seed": 3}
    assert codes(tmp_path, data) == ["unknown-key"]


def test_only_format_version_1_is_accepted(tmp_path):
    for version in (2, 0, "1", True, 1.0):
        data = {"format_version": version, "states": {"p01": [], "p02": []}}
        assert codes(tmp_path, data) == ["unsupported-format-version"], version


def test_states_must_be_an_object(tmp_path):
    assert codes(tmp_path, {"format_version": 1, "states": [[], []]}) == ["invalid-states"]


def test_every_problem_id_needs_a_state(tmp_path):
    assert codes(tmp_path, {"format_version": 1, "states": {"p01": []}}) == [
        "missing-initial-state"
    ]
    assert codes(tmp_path, {"format_version": 1, "states": {}}) == [
        "missing-initial-state"
    ] * 2


def test_a_state_for_an_id_not_in_the_dataset_is_rejected(tmp_path):
    data = {"format_version": 1, "states": {"p01": [], "p02": [], "p03": []}}
    assert codes(tmp_path, data) == ["extra-initial-state"]


def states(p01, p02=()):
    return {"format_version": 1, "states": {"p01": list(p01), "p02": list(p02)}}


def test_a_state_must_be_a_list_of_strings(tmp_path):
    data = {"format_version": 1, "states": {"p01": {"true": []}, "p02": [1]}}
    assert codes(tmp_path, data) == ["invalid-initial-state"] * 2


def test_valid_atoms_over_the_models_predicates_and_shell_constants(tmp_path):
    assert codes(tmp_path, states(["(at t1 L1)", "(big c1)", "(ready)"], ["(at t1 c1)"])) == []


def test_atoms_must_be_canonical_strings(tmp_path):
    for bad in ("at t1 L1", "(at  t1 L1)", "( at t1 L1)", "(at t1 L1 )", "(at\tt1 L1)", "()", "(at (t1) L1)"):
        assert codes(tmp_path, states([bad])) == ["atom-not-canonical"], bad


def test_predicate_must_be_one_of_the_models(tmp_path):
    assert codes(tmp_path, states(["(on t1 L1)"])) == ["atom-unknown-predicate"]
    assert codes(tmp_path, states(["(AT t1 L1)"])) == ["atom-unknown-predicate"]


def test_atom_must_have_the_predicates_arity(tmp_path):
    assert codes(tmp_path, states(["(at t1)", "(ready t1)"])) == ["atom-wrong-arity"] * 2


def test_arguments_must_be_shell_constants(tmp_path):
    assert codes(tmp_path, states(["(at t2 L1)"])) == ["atom-unknown-object"]
    assert codes(tmp_path, states(["(at T1 L1)"])) == ["atom-unknown-object"]


def test_arguments_must_fit_the_parameter_types(tmp_path):
    assert codes(tmp_path, states(["(at L1 L2)"])) == ["atom-wrong-type"]
    assert codes(tmp_path, states(["(big L1)"])) == ["atom-wrong-type"]


def test_an_atom_listed_twice_is_rejected(tmp_path):
    assert codes(tmp_path, states(["(ready)", "(ready)"])) == ["duplicate-atom"]


def test_atoms_must_be_sorted_by_code_point(tmp_path):
    # "L" sorts before "c" by code point.
    assert codes(tmp_path, states(["(at t1 L1)", "(at t1 c1)"])) == []
    assert codes(tmp_path, states(["(at t1 c1)", "(at t1 L1)"])) == ["atoms-not-sorted"]


CANONICAL = """\
{
  "format_version": 1,
  "states": {
    "p01": [
      "(at t1 L1)",
      "(ready)"
    ],
    "p02": []
  }
}
"""


def test_canonically_written_file_is_valid(tmp_path):
    assert codes(tmp_path, CANONICAL) == []


def test_file_must_be_written_canonically(tmp_path):
    variants = {
        "compact": json.dumps(json.loads(CANONICAL)) + "\n",
        "no trailing newline": CANONICAL.rstrip("\n"),
        "four-space indent": json.dumps(json.loads(CANONICAL), indent=4) + "\n",
    }
    for name, text in variants.items():
        assert json.loads(text) == json.loads(CANONICAL), name
        assert codes(tmp_path, text) == ["not-canonical"], name


def test_keys_must_be_in_order(tmp_path):
    text = CANONICAL.replace('  "format_version": 1,\n', "").replace(
        "  }\n}\n", '  },\n  "format_version": 1\n}\n'
    )
    assert json.loads(text) == json.loads(CANONICAL)
    assert codes(tmp_path, text) == ["key-order"]


def test_problem_ids_must_be_sorted(tmp_path):
    data = {"format_version": 1, "states": {"p02": [], "p01": ["(at t1 L1)", "(ready)"]}}
    assert codes(tmp_path, data) == ["initial-states-not-sorted"]


def test_model_and_shell_may_be_given_as_parsed_domains(tmp_path):
    from pddl import parse_domain

    path = tmp_path / "initial_states.json"
    path.write_text(json.dumps(states(["(on t1 L1)"]), indent=2) + "\n")
    (tmp_path / "m.pddl").write_text(MODEL)
    (tmp_path / "s.pddl").write_text(SHELL)
    model, shell = parse_domain(tmp_path / "m.pddl"), parse_domain(tmp_path / "s.pddl")
    found = check_initial_states(path, PROBLEMS, model, shell)
    assert [v.code for v in found] == ["atom-unknown-predicate"]


def test_codes_lists_every_violation_code():
    from ipc_dlt.initial_states import CODES

    assert set(CODES) == {
        "invalid-json",
        "not-canonical",
        "not-an-object",
        "missing-key",
        "unknown-key",
        "key-order",
        "unsupported-format-version",
        "invalid-states",
        "missing-initial-state",
        "extra-initial-state",
        "initial-states-not-sorted",
        "invalid-initial-state",
        "atom-not-canonical",
        "atom-unknown-predicate",
        "atom-wrong-arity",
        "atom-unknown-object",
        "atom-wrong-type",
        "duplicate-atom",
        "atoms-not-sorted",
    }
    assert all(isinstance(d, str) and d for d in CODES.values())


def test_atom_violations_are_located_by_json_pointer(tmp_path):
    (found,) = check(tmp_path, states(["(ready)"], ["(at t1 L1)", "(on t1 L1)"]))
    assert found.location.file == str(tmp_path / "initial_states.json")
    assert found.location.json_path == "/states/p02/1"
