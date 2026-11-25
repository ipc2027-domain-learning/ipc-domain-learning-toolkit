import json

import pytest

from ipc_dlt import check_dataset, shell

REFERENCE = """
(define (domain Toy)
  (:requirements :strips :typing)
  (:types place)
  (:constants L1 L2 - place)
  (:predicates (at ?p - place))
  (:action move :parameters (?from ?to - place)
    :precondition (at ?from)
    :effect (and (not (at ?from)) (at ?to)))
)
"""

RUN = {
    "format_version": 1,
    "wall_clock_seconds": 3600,
    "memory_mib": 8192,
    "cores": 1,
    "sigterm_grace_seconds": 30,
    "output_quota_mib": 100,
    "tmp_quota_mib": 200,
    "log_cap_mib": 10,
}

STATES = {
    "noisy": [{"true": ["(at L1)"]}, {"true": ["(at L2)"]}],
    "partial": [{"true": ["(at L1)"], "unknown": []}, {"true": [], "unknown": ["(at L2)"]}],
}


def dump(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def trace(problem="p01", sub_track="noisy"):
    data = {"format_version": 1, "problem": problem}
    if sub_track in STATES:
        data["states"] = STATES[sub_track]
    data["actions"] = ["(move L1 L2)"]
    return data


def run_json(sub_track):
    run = dict(RUN)
    if sub_track == "online":
        run |= {"action_budget": 1000, "simulator_url": "http://127.0.0.1:8080"}
    return run


def dataset_json(sub_track, problems=("p01",)):
    data = {"format_version": 1, "sub_track": sub_track, "problems": list(problems)}
    if sub_track == "partial":
        data["hide_rate"] = 0.25
    if sub_track == "noisy":
        data["flip_rate"] = 0.1
        data["flip_mode"] = "fixed"
        data["flip_target"] = None
    if sub_track != "online":
        data["max_trace_length"] = 10
    return data


def build(tmp_path, sub_track, problems=("p01",), traces=None, run=False):
    """A valid dataset directory; ``traces`` defaults to one per problem.

    With ``run``, it is a valid input directory: the dataset plus ``run.json``.
    """
    root = tmp_path / "dataset"
    root.mkdir()
    (root / "domain.pddl").write_text(shell(REFERENCE, sub_track))
    dump(root / "dataset.json", dataset_json(sub_track, problems))
    if run:
        dump(root / "run.json", run_json(sub_track))
    if sub_track != "online":
        (root / "traces").mkdir()
        if traces is None:
            traces = [trace(p, sub_track) for p in problems]
        for i, data in enumerate(traces):
            dump(root / "traces" / f"{i:04d}.json", data)
    return root


def codes(root):
    return [v.code for v in check_dataset(root)]


SUB_TRACKS = ["online", "partial", "noisy", "action-only"]


@pytest.mark.parametrize("sub_track", SUB_TRACKS)
def test_a_valid_dataset_passes(tmp_path, sub_track):
    assert codes(build(tmp_path, sub_track)) == []


# The files' own checks ------------------------------------------------------


def test_a_shell_that_fails_against_itself_is_reported(tmp_path):
    root = build(tmp_path, "noisy")
    text = (root / "domain.pddl").read_text()
    (root / "domain.pddl").write_text(text.replace(":typing", ":typing :fluents"))
    assert codes(root) == ["requirement-outside-fragment", "shell-wrong-requirements"]


def test_a_full_reference_domain_is_not_a_shell(tmp_path):
    root = build(tmp_path, "noisy")
    (root / "domain.pddl").write_text(REFERENCE)
    assert codes(root) == ["shell-action-has-body"]


@pytest.mark.parametrize("part", [":precondition (at ?from)", ":effect (at ?to)"])
def test_a_shell_action_has_no_precondition_or_effect(tmp_path, part):
    root = build(tmp_path, "noisy")
    text = (root / "domain.pddl").read_text()
    (root / "domain.pddl").write_text(text.replace("?to - place)", f"?to - place) {part}"))
    violations = check_dataset(root)
    assert [v.code for v in violations] == ["shell-action-has-body"]
    assert violations[0].location.line == 8


@pytest.mark.parametrize("requirements", [
    ":typing",
    ":strips :typing :typing",
])
def test_a_shell_declares_exactly_the_fragment_requirements(tmp_path, requirements):
    root = build(tmp_path, "noisy")
    text = (root / "domain.pddl").read_text()
    text = text.replace(":strips :typing", requirements)
    (root / "domain.pddl").write_text(text)
    assert codes(root) == ["shell-wrong-requirements"]


def test_the_fragment_requirements_may_be_in_any_order(tmp_path):
    root = build(tmp_path, "noisy")
    text = (root / "domain.pddl").read_text()
    text = text.replace(":strips :typing", ":typing :strips")
    (root / "domain.pddl").write_text(text)
    assert codes(root) == []


def test_an_unparsable_shell_is_one_parse_error(tmp_path):
    root = build(tmp_path, "online")
    (root / "domain.pddl").write_text("(define (domain Toy)")
    assert codes(root) == ["parse-error"]


def test_dataset_json_violations_are_reported(tmp_path):
    root = build(tmp_path, "online")
    dump(root / "dataset.json", dataset_json("online", ["p02", "p01"]))
    assert codes(root) == ["problems-not-sorted"]


def test_run_json_is_ignored(tmp_path):
    root = build(tmp_path, "noisy")
    (root / "run.json").write_text("not json")
    assert codes(root) == []


def test_trace_violations_are_reported(tmp_path):
    root = build(tmp_path, "partial", traces=[trace("p01", "noisy")])
    assert codes(root) == ["trace-wrong-state-form"]


def test_traces_are_read_against_the_shell(tmp_path):
    bad = trace("p01", "noisy") | {"actions": ["(fly L1 L2)"]}
    root = build(tmp_path, "noisy", traces=[bad])
    assert codes(root) == ["trace-format"]


def test_traces_are_checked_against_the_listed_problems_and_length(tmp_path):
    long = trace("p01", "noisy") | {
        "states": [{"true": ["(at L1)"]}] * 12,
        "actions": ["(move L1 L1)"] * 11,
    }
    root = build(tmp_path, "noisy", traces=[long, trace("p07", "noisy")])
    assert codes(root) == ["trace-too-long", "trace-unknown-problem"]


# Layout ---------------------------------------------------------------------


def test_a_path_that_is_not_a_directory_is_reported(tmp_path):
    assert codes(tmp_path / "nowhere") == ["not-a-directory"]


@pytest.mark.parametrize("name", ["domain.pddl", "dataset.json"])
def test_each_missing_file_is_reported_once(tmp_path, name):
    root = build(tmp_path, "noisy")
    (root / name).unlink()
    assert codes(root) == ["missing-file"]


def test_a_directory_in_place_of_a_file_is_missing(tmp_path):
    root = build(tmp_path, "online")
    (root / "dataset.json").unlink()
    (root / "dataset.json").mkdir()
    assert codes(root) == ["missing-file"]


@pytest.mark.parametrize("sub_track", ["partial", "noisy", "action-only"])
def test_a_fixed_trace_dataset_needs_traces(tmp_path, sub_track):
    root = build(tmp_path, sub_track, traces=[])
    (root / "traces").rmdir()
    assert "missing-traces" in codes(root)


def test_an_online_dataset_has_no_traces(tmp_path):
    root = build(tmp_path, "online")
    (root / "traces").mkdir()
    assert codes(root) == ["unexpected-traces"]


@pytest.mark.parametrize("name", ["p01.pddl", "notes.txt", ".hidden"])
def test_other_entries_are_rejected(tmp_path, name):
    root = build(tmp_path, "online")
    (root / name).write_text("")
    assert codes(root) == ["unexpected-entry"]


@pytest.mark.parametrize("name", ["1.json", "00001.json", "0001.JSON", "0001.txt", "abcd.json"])
def test_trace_files_are_named_with_four_digits(tmp_path, name):
    root = build(tmp_path, "noisy")
    dump(root / "traces" / name, trace("p01"))
    assert codes(root) == ["invalid-trace-name"]


def test_a_directory_in_traces_is_not_a_trace_file(tmp_path):
    root = build(tmp_path, "noisy")
    (root / "traces" / "0001.json").mkdir()
    assert codes(root) == ["invalid-trace-name"]


def test_traces_are_numbered_from_0000(tmp_path):
    root = build(tmp_path, "noisy")
    (root / "traces" / "0000.json").rename(root / "traces" / "0001.json")
    assert codes(root) == ["trace-numbering-gap"]


def test_each_gap_in_the_numbering_is_reported(tmp_path):
    root = build(tmp_path, "noisy", traces=[trace("p01")] * 5)
    (root / "traces" / "0001.json").unlink()
    (root / "traces" / "0003.json").unlink()
    assert codes(root) == ["trace-numbering-gap", "trace-numbering-gap"]


def test_a_shell_with_predicates_is_wrong_for_action_only(tmp_path):
    root = build(tmp_path, "action-only")
    (root / "domain.pddl").write_text(shell(REFERENCE, "noisy"))
    assert codes(root) == ["shell-wrong-sub-track"]


@pytest.mark.parametrize("sub_track", ["online", "partial", "noisy"])
def test_a_shell_without_predicates_is_wrong_outside_action_only(tmp_path, sub_track):
    root = build(tmp_path, sub_track)
    (root / "domain.pddl").write_text(shell(REFERENCE, "action-only"))
    assert "shell-wrong-sub-track" in codes(root)


# Problem ids ----------------------------------------------------------------


@pytest.mark.parametrize("sub_track", ["partial", "noisy", "action-only"])
def test_every_listed_problem_is_used_by_a_trace(tmp_path, sub_track):
    root = build(
        tmp_path, sub_track, problems=["p01", "p02", "p03"],
        traces=[trace("p02", sub_track), trace("p02", sub_track)],
    )
    assert codes(root) == ["unused-problem", "unused-problem"]


def test_an_online_dataset_needs_no_traces_for_its_problems(tmp_path):
    assert codes(build(tmp_path, "online", problems=["p01", "p02"])) == []


@pytest.mark.parametrize("sub_track", SUB_TRACKS)
def test_a_dataset_lists_at_least_one_problem(tmp_path, sub_track):
    root = build(tmp_path, sub_track, problems=[], traces=[])
    assert codes(root) == ["no-problems"]


def test_a_trace_may_be_empty_and_problems_may_share_traces(tmp_path):
    empty = {"format_version": 1, "problem": "p01", "actions": []}
    traces = [empty, trace("p01", "action-only"), trace("p02", "action-only")]
    root = build(tmp_path, "action-only", problems=["p01", "p02"], traces=traces)
    assert codes(root) == []


# Robustness and codes -------------------------------------------------------


def test_an_unknown_sub_track_still_checks_the_shell_and_keeps_going(tmp_path):
    root = build(tmp_path, "noisy")
    dump(root / "dataset.json", dataset_json("noisy") | {"sub_track": "gpu"})
    (root / "domain.pddl").write_text("(define (domain Toy)")
    assert sorted(codes(root)) == ["parse-error", "unknown-sub-track"]


def test_unusable_dataset_facts_skip_the_trace_checks(tmp_path):
    root = build(tmp_path, "noisy", traces=[trace("p09")])
    dump(root / "dataset.json", dataset_json("noisy") | {"problems": "p01"})
    assert codes(root) == ["invalid-problems"]


def test_every_code_is_listed_and_described():
    from ipc_dlt.dataset import CODES

    own = [
        "not-a-directory", "missing-file", "missing-traces", "unexpected-traces",
        "unexpected-entry", "invalid-trace-name", "trace-numbering-gap",
        "shell-wrong-sub-track", "shell-wrong-requirements", "shell-action-has-body",
        "no-problems", "unused-problem",
    ]
    composed = ["parse-error", "problems-not-sorted", "trace-format"]
    for code in own + composed:
        assert code in CODES, code
    assert "shell-parse-error" not in CODES
    assert "invalid-limit" not in CODES
    assert all(CODES.values())
