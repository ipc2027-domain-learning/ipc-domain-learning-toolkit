import json

from test_cli import ipc_dlt

SHELL = """\
(define (domain d)
  (:requirements :strips :typing)
  (:predicates (p))
  (:action a :parameters ()))
"""

VALID = """\
(define (domain d)
  (:requirements :strips)
  (:predicates (p))
  (:action a :parameters () :precondition (p) :effect (not (p))))
"""


def files(tmp_path, domain):
    (tmp_path / "domain.pddl").write_text(domain)
    (tmp_path / "shell.pddl").write_text(SHELL)
    return tmp_path / "domain.pddl", tmp_path / "shell.pddl"


def test_valid_domain_exits_0(tmp_path):
    assert ipc_dlt("check-domain", *files(tmp_path, VALID)).returncode == 0


def test_invalid_domain_exits_1_and_reports_codes_as_json(tmp_path):
    domain = VALID.replace("(p) :effect", "(not (p)) :effect")
    result = ipc_dlt("check-domain", "--json", *files(tmp_path, domain))
    assert result.returncode == 1
    report = json.loads(result.stdout)
    assert [v["code"] for v in report["violations"]] == ["negative-precondition"]


def test_missing_file_is_a_usage_error(tmp_path):
    domain, shell = files(tmp_path, VALID)
    assert ipc_dlt("check-domain", tmp_path / "nowhere.pddl", shell).returncode == 2
    assert ipc_dlt("check-domain", domain, tmp_path / "nowhere.pddl").returncode == 2
