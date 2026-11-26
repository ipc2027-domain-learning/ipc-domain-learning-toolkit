"""The Online simulator, tested only through its Python client.

One server subprocess serves the module on a practice bundle's Online problems;
tests ``reset`` between themselves. The budget test starts its own server.
"""

import ast
import json
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from ipc_dlt import canonical_json, simulator_client
from ipc_dlt.simulator_client import (
    BudgetExhausted,
    Malformed,
    NoProblem,
    Simulator,
    VersionError,
)

BUNDLE = Path(__file__).resolve().parent.parent / "practice" / "bundles" / "gripper"
START = {
    "(at ball1 rooma)", "(at ball2 rooma)", "(at ball3 roomb)", "(at ball4 roomb)",
    "(at-robby rooma)", "(free left)", "(free right)",
}


@pytest.mark.parametrize("metadata", [{}, {"recipe": []}, {"recipe": {"action_budget": False}}])
def test_standalone_simulator_refuses_invalid_bundle_budget(tmp_path, metadata):
    shutil.copytree(BUNDLE / "online-problems", tmp_path / "online-problems")
    (tmp_path / "heldout").mkdir()
    shutil.copy(BUNDLE / "heldout/domain.pddl", tmp_path / "heldout")
    canonical_json.write(tmp_path / "generation.json", metadata)
    result = subprocess.run(
        [sys.executable, "-m", "ipc_dlt", "simulator", str(tmp_path), "--port", "0"],
        capture_output=True, text=True, timeout=5,
    )
    assert result.returncode == 2 and "action_budget" in result.stderr
    assert "Traceback" not in result.stderr


def start_server(*extra):
    proc = subprocess.Popen(
        [sys.executable, "-m", "ipc_dlt.simulator", str(BUNDLE), "--port", "0", *extra],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    return proc, proc.stdout.readline().strip()


@pytest.fixture(scope="module")
def url():
    proc, url = start_server()
    yield url
    proc.terminate()
    proc.wait()


@pytest.fixture
def sim(url):
    return Simulator(url)


def test_act_before_any_reset_is_no_problem(url):
    # Runs first in the module: the server has not been reset yet.
    with pytest.raises(NoProblem):
        Simulator(url).act("(move rooma roomb)")


def test_reset_returns_initial_state_and_is_free(sim):
    first = sim.reset("p01")
    second = sim.reset("p01")
    assert set(first.state) == START
    assert list(first.state) == sorted(first.state)
    assert second.budget_remaining == first.budget_remaining


def test_unknown_problem_id_is_malformed(sim):
    with pytest.raises(Malformed):
        sim.reset("p99")


def test_applied_act_changes_state_and_costs_one(sim):
    before = sim.reset("p01")
    result = sim.act("(move rooma roomb)")
    assert result.applied
    assert set(result.state) == (START - {"(at-robby rooma)"}) | {"(at-robby roomb)"}
    assert result.budget_remaining == before.budget_remaining - 1


def test_inapplicable_act_keeps_state_and_costs_one(sim):
    before = sim.reset("p01")
    result = sim.act("(move roomb rooma)")
    assert not result.applied
    assert set(result.state) == START
    assert result.budget_remaining == before.budget_remaining - 1


@pytest.mark.parametrize(
    "action",
    [
        "move rooma roomb",  # unparsable
        "(move rooma roomb",
        "()",
        "(move (rooma) roomb)",
        "(fly rooma roomb)",  # unknown action
        "(move rooma)",  # wrong arity
        "(move rooma nowhere)",  # object not in the shell
        "(move ball1 roomb)",  # type-inconsistent
    ],
)
def test_malformed_actions_cost_nothing(sim, action):
    before = sim.reset("p01")
    with pytest.raises(Malformed):
        sim.act(action)
    assert sim.reset("p01").budget_remaining == before.budget_remaining


def test_case_and_whitespace_are_tolerated(sim):
    sim.reset("p01")
    result = sim.act("  ( MOVE   RoomA\tROOMB )  ")
    assert result.applied
    assert "(at-robby roomb)" in result.state  # canonical, in the domain's case


def test_non_json_body_is_malformed(url):
    import urllib.error
    import urllib.request

    request = urllib.request.Request(url + "act", data=b"not json", method="POST")
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(request)
    assert caught.value.code == 400
    assert json.load(caught.value)["error"] == "malformed"


def test_responses_carry_format_version(url):
    import urllib.request

    request = urllib.request.Request(
        url + "reset", data=b'{"problem": "p01"}', method="POST"
    )
    assert json.load(urllib.request.urlopen(request))["format_version"] == 1


def test_unknown_format_version_is_a_version_error():
    class Future(BaseHTTPRequestHandler):
        def do_POST(self):
            data = b'{"format_version": 2, "state": [], "budget_remaining": 1}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Future)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(VersionError):
            Simulator(f"http://127.0.0.1:{server.server_port}/").reset("p01")
    finally:
        server.shutdown()


def test_budget_override_and_exhaustion(tmp_path):
    limits = tmp_path / "limits.json"
    limits.write_text(canonical_json.dumps({"format_version": 1, "action_budget": 2}))
    proc, url = start_server("--limits", str(limits))
    try:
        sim = Simulator(url)
        assert sim.reset("p01").budget_remaining == 2
        sim.act("(move rooma roomb)")
        sim.act("(move rooma roomb)")
        with pytest.raises(BudgetExhausted):
            sim.act("(move roomb rooma)")
        with pytest.raises(BudgetExhausted):  # even a malformed one: budget first
            sim.act("(fly)")
        assert sim.reset("p01").budget_remaining == 0
    finally:
        proc.terminate()
        proc.wait()


def test_from_run_json(tmp_path, url):
    run = tmp_path / "run.json"
    run.write_text(json.dumps({"format_version": 1, "simulator_url": url}))
    assert set(Simulator.from_run_json(run).reset("p01").state) == START


def test_client_imports_only_the_standard_library():
    tree = ast.parse(Path(simulator_client.__file__).read_text())
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative import"
            modules.add(node.module.split(".")[0])
    assert modules <= set(sys.stdlib_module_names)


def state_hash(atoms):
    import hashlib

    return hashlib.sha256("\n".join(sorted(atoms)).encode()).hexdigest()


def read_log(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()]


def test_request_log(tmp_path):
    import urllib.error
    import urllib.request

    log = tmp_path / "sim.jsonl"
    proc, url = start_server("--log", str(log))
    try:
        sim = Simulator(url)
        reset = sim.reset("p01")
        moved = sim.act("(move rooma roomb)")
        sim.act("(move rooma roomb)")  # inapplicable now
        with pytest.raises(Malformed):
            sim.act("(fly)")
        junk = b"x" * 3000
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(
                urllib.request.Request(url + "act", data=junk, method="POST")
            )
    finally:
        proc.terminate()
        proc.wait()
    header, *lines = read_log(log)
    assert header == {"format_version": 1}
    assert [line["seq"] for line in lines] == [1, 2, 3, 4, 5]
    assert all(line["t"] >= 0 for line in lines)
    assert lines[0]["endpoint"] == "/reset"
    assert lines[0]["request"] == {"problem": "p01"}
    assert (lines[0]["status"], lines[0]["result"]) == (200, "reset")
    assert lines[0]["budget_remaining"] == reset.budget_remaining
    assert lines[0]["state_hash"] == state_hash(reset.state)
    assert lines[0]["state_atoms"] == len(reset.state)
    assert lines[1]["request"] == {"action": "(move rooma roomb)"}
    assert lines[1]["result"] == "applied"
    assert lines[1]["state_hash"] == state_hash(moved.state)
    assert lines[2]["result"] == "inapplicable"
    assert lines[2]["state_hash"] == state_hash(moved.state)
    assert (lines[3]["status"], lines[3]["result"]) == (400, "malformed")
    assert lines[3]["budget_remaining"] == moved.budget_remaining - 1
    assert "request" not in lines[4]
    assert lines[4]["request_excerpt"] == "x" * 1024
    assert lines[4]["status"] == 400


def raw_post(url, head, body=b""):
    import socket

    host, port = url.removeprefix("http://").rstrip("/").split(":")
    with socket.create_connection((host, int(port)), timeout=5) as s:
        s.sendall(head + b"\r\nConnection: close\r\n\r\n" + body)
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    status = int(data.split()[1])
    return status, json.loads(data.split(b"\r\n\r\n", 1)[1])


def test_a_bad_content_length_gets_a_json_error(url):
    status, body = raw_post(url, b"POST /act HTTP/1.1\r\nHost: x\r\nContent-Length: abc")
    assert status == 400 and body["error"] == "malformed"
    status, body = raw_post(url, b"POST /act HTTP/1.1\r\nHost: x\r\nContent-Length: -5")
    assert status == 400 and body["error"] == "malformed"


def test_an_unexpected_exception_gets_a_json_500():
    from ipc_dlt.simulator import _handler

    class Broken:
        budget = 1

        def reset(self, problem):
            raise RuntimeError("boom")

        def rendered_state(self):
            return []

    server = HTTPServer(("127.0.0.1", 0), _handler(Broken()))
    thread = threading.Thread(target=server.handle_request)
    thread.start()
    try:
        body = b'{"problem": "p01"}'
        status, got = raw_post(
            f"http://127.0.0.1:{server.server_port}/",
            b"POST /reset HTTP/1.1\r\nHost: x\r\nContent-Length: %d" % len(body), body,
        )
    finally:
        thread.join()
        server.server_close()
    assert status == 500 and got["error"] == "internal"


def test_a_json_null_body_is_malformed_and_logged_as_an_excerpt(tmp_path):
    import urllib.error
    import urllib.request

    log = tmp_path / "sim.jsonl"
    proc, url = start_server("--log", str(log))
    try:
        with pytest.raises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(urllib.request.Request(url + "act", data=b"null", method="POST"))
        assert caught.value.code == 400
    finally:
        proc.terminate()
        proc.wait()
    line = read_log(log)[1]
    assert "request" not in line and line["request_excerpt"] == "null" and line["status"] == 400
