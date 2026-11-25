import json
import subprocess
import sys


def ipc_dlt(*args, cwd=None):
    """Run the command without a terminal attached."""
    return subprocess.run(
        [sys.executable, "-m", "ipc_dlt", *map(str, args)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        cwd=cwd,
    )


VALID_RECIPE = """Bootstrap: docker
From: ubuntu:24.04

%labels
    Name mine
    Authors A. Person
    Description A learner.
    License MIT

%runscript
    exec /opt/run.sh "$@"
"""


def recipe(tmp_path, name):
    path = tmp_path / name
    path.write_text(VALID_RECIPE)
    return path


def test_valid_recipe_exits_0(tmp_path):
    assert ipc_dlt("check-recipe", recipe(tmp_path, "Apptainer.mine.noisy")).returncode == 0


def test_invalid_recipe_exits_1(tmp_path):
    result = ipc_dlt("check-recipe", recipe(tmp_path, "Apptainer.Mine.noisy"))
    assert result.returncode == 1
    assert "invalid-shortname" in result.stdout


def test_json_output_lists_violation_codes(tmp_path):
    result = ipc_dlt("check-recipe", "--json", recipe(tmp_path, "Apptainer.mine.gpu"))
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert report["valid"] is False
    assert [v["code"] for v in report["violations"]] == ["unknown-sub-track"]
    assert all(isinstance(v["message"], str) for v in report["violations"])


def test_json_output_for_a_valid_recipe(tmp_path):
    result = ipc_dlt("check-recipe", "--json", recipe(tmp_path, "Apptainer.mine.online"))
    assert result.returncode == 0
    assert json.loads(result.stdout) == {"valid": True, "violations": []}


def test_missing_recipe_file_is_a_usage_error(tmp_path):
    assert ipc_dlt("check-recipe", tmp_path / "Apptainer.mine.online").returncode == 2


def test_unknown_subcommand_is_a_usage_error():
    assert ipc_dlt("no-such-command").returncode == 2


def test_no_arguments_without_a_terminal_prints_usage_and_exits_2():
    result = ipc_dlt()
    assert result.returncode == 2
    assert "usage" in result.stderr.lower()
    assert "check-recipe" in result.stderr


SHELL_REFERENCE = """(define (domain d)
  (:requirements :strips)
  (:predicates (p))
  (:action a :parameters () :precondition (p) :effect (not (p))))
"""


def test_shell_prints_the_shell_and_exits_0(tmp_path):
    path = tmp_path / "domain.pddl"
    path.write_text(SHELL_REFERENCE)
    result = ipc_dlt("shell", path, "noisy")
    assert result.returncode == 0
    assert result.stdout.startswith("(define (domain d)")


def test_shell_json_carries_the_shell_text(tmp_path):
    path = tmp_path / "domain.pddl"
    path.write_text(SHELL_REFERENCE)
    result = ipc_dlt("shell", "--json", path, "action-only")
    assert result.returncode == 0
    report = json.loads(result.stdout)
    assert report["valid"] is True and report["violations"] == []
    assert report["shell"].startswith("(define (domain d)")


def test_shell_of_an_unparsable_reference_exits_1(tmp_path):
    path = tmp_path / "domain.pddl"
    path.write_text("(define (domain")
    result = ipc_dlt("shell", "--json", path, "noisy")
    assert result.returncode == 1
    assert [v["code"] for v in json.loads(result.stdout)["violations"]] == [
        "reference-parse-error"
    ]


def test_shell_usage_errors_exit_2(tmp_path):
    path = tmp_path / "domain.pddl"
    path.write_text(SHELL_REFERENCE)
    assert ipc_dlt("shell", path, "gpu").returncode == 2
    assert ipc_dlt("shell", tmp_path / "missing.pddl", "noisy").returncode == 2


def test_recipe_without_runscript_or_labels_reports_their_codes(tmp_path):
    path = tmp_path / "Apptainer.mine.online"
    path.write_text("Bootstrap: docker\nFrom: ubuntu:24.04\n")
    result = ipc_dlt("check-recipe", "--json", path)
    assert result.returncode == 1
    codes = [v["code"] for v in json.loads(result.stdout)["violations"]]
    assert codes == ["missing-label"] * 4 + ["missing-runscript"]


def test_simulator_is_listed_in_help():
    assert "simulator" in ipc_dlt("--help").stdout
    assert "--limits" in ipc_dlt("simulator", "--help").stdout
