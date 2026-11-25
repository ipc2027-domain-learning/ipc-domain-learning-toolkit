"""The standalone Online simulator: ``ipc-dlt simulator <bundle>``.

A single-threaded ``http.server`` with HTTP/1.1 keep-alive, serving the API of
the format reference on the loopback interface. The reference domain is the
bundle's ``heldout/domain.pddl`` and the problems are ``online-problems/*.pddl``;
a pddl-utils ``Task`` is built for a problem on its first ``/reset``. One
budget counter covers the whole run. Run as ``python -m ipc_dlt.simulator``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from pddl.core import Domain
from pddlutils import Task
from pddlutils.exceptions import PDDLLogicError

from . import json_schema
from .atoms import canonical
from .limits import SIMULATOR_PORT, load_limits
from .names import ascii_fold, is_symbol
from .pddl_parse import read_domain, read_problem

FORMAT_VERSION = 1


class _Refusal(Exception):
    def __init__(self, status: int, error: str, message: str):
        super().__init__(message)
        self.status, self.error, self.message = status, error, message


def _malformed(message: str) -> _Refusal:
    return _Refusal(400, "malformed", message)


EXCERPT_BYTES = 1024


class RequestLog:
    """The JSON Lines request log: a header, then one line per request."""

    def __init__(self, path: Path):
        self._file = open(path, "w", encoding="utf-8")
        self._start = time.monotonic()
        self._seq = 0
        self._write({"format_version": FORMAT_VERSION})

    def record(self, endpoint, raw, request, status, result, simulator) -> None:
        self._seq += 1
        line = {
            "seq": self._seq,
            "t": round(time.monotonic() - self._start, 3),
            "endpoint": endpoint,
        }
        if request is not None:
            line["request"] = request
        else:
            line["request_excerpt"] = raw[:EXCERPT_BYTES].decode("utf-8", "replace")
        atoms = simulator.rendered_state()
        line |= {
            "status": status,
            "result": result,
            "budget_remaining": simulator.budget,
            "state_hash": state_hash(atoms),
            "state_atoms": len(atoms),
        }
        self._write(line)

    def _write(self, line: dict) -> None:
        self._file.write(json.dumps(line) + "\n")
        self._file.flush()


def state_hash(atoms: list[str]) -> str:
    """SHA-256 of the sorted atoms, one per line, UTF-8."""
    return hashlib.sha256("\n".join(sorted(atoms)).encode()).hexdigest()


class Simulator:
    """The simulator's state: the domain, the problems, the budget, the state."""

    def __init__(self, bundle: Path, action_budget: int | None = None):
        self.domain: Domain = read_domain(bundle / "heldout" / "domain.pddl")
        self.problems = {
            p.stem: p for p in sorted((bundle / "online-problems").glob("*.pddl"))
        }
        if action_budget is None:
            generation = json_schema.load_object(bundle / "generation.json") or {}
            action_budget = generation["recipe"]["action_budget"]
        self.budget = action_budget
        self._tasks: dict[str, Task] = {}
        self.task: Task | None = None
        self.state = frozenset()

    def reset(self, problem: object) -> dict:
        if not isinstance(problem, str) or problem not in self.problems:
            raise _malformed(f"unknown problem {problem!r}")
        if problem not in self._tasks:
            self._tasks[problem] = Task(
                self.domain, read_problem(self.problems[problem])
            )
        self.task = self._tasks[problem]
        self.state = self.task.initial_state
        return {"state": self._render(self.state), "budget_remaining": self.budget}

    def act(self, action: object) -> dict:
        if self.task is None:
            raise _Refusal(409, "no_problem", "no /reset yet")
        if self.budget <= 0:
            raise _Refusal(409, "budget_exhausted", "the action budget is used up")
        ground = self._ground(action)
        applied = self.task.is_applicable(self.state, ground)
        if applied:
            self.state = self.task.progress(self.state, ground)
        self.budget -= 1
        return {
            "applied": applied,
            "state": self._render(self.state),
            "budget_remaining": self.budget,
        }

    def rendered_state(self) -> list[str]:
        return self._render(self.state)

    def _ground(self, action: object):
        """Parse and ground ``action``; anything malformed is refused, free of charge."""
        if not isinstance(action, str):
            raise _malformed("action must be a string")
        text = action.strip()
        if not (text.startswith("(") and text.endswith(")")):
            raise _malformed("action must be written (name object ...)")
        tokens = text[1:-1].split()
        if not tokens or not all(is_symbol(t) for t in tokens):
            raise _malformed("action must be (name object ...) of ASCII symbols")
        actions = {ascii_fold(str(a.name)): str(a.name) for a in self.domain.actions}
        if ascii_fold(tokens[0]) not in actions:
            raise _malformed(f"{tokens[0]} is not an action of the domain")
        objects = {ascii_fold(str(o.name)): str(o.name) for o in self.task.objects}
        names = []
        for token in tokens[1:]:
            if ascii_fold(token) not in objects:
                raise _malformed(f"{token} is not an object of the domain")
            names.append(objects[ascii_fold(token)])
        try:
            return self.task.ground(actions[ascii_fold(tokens[0])], *names)
        except PDDLLogicError as e:
            raise _malformed(str(e)) from None

    @staticmethod
    def _render(state) -> list[str]:
        return sorted(
            canonical(str(a.name), [str(t.name) for t in a.terms]) for a in state
        )


def _handler(simulator: Simulator, log: RequestLog | None = None):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self):
            raw, parsed, request = b"", False, None
            try:
                raw = self.rfile.read(self._length())
                request, parsed = self._parse(raw), True
                body = self._dispatch(request)
                status, result = 200, self._result(body)
                body = {"format_version": FORMAT_VERSION, **body}
            except _Refusal as e:
                status, result = e.status, e.error
                body = {"error": e.error, "message": e.message}
            except Exception as e:  # always answer, in JSON
                status, result = 500, "internal"
                body = {"error": "internal", "message": f"{type(e).__name__}: {e}"}
            if log:
                log.record(
                    self.path, raw, request if parsed and request is not None else None,
                    status, result, simulator,
                )
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _length(self) -> int:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length < 0:
                self.close_connection = True  # the body's extent is unknown
                raise _malformed("Content-Length is not a non-negative integer")
            return length

        def _parse(self, raw: bytes):
            if self.path not in ("/reset", "/act"):
                raise _Refusal(404, "malformed", f"no such endpoint {self.path}")
            try:
                return json.loads(raw)
            except ValueError:
                raise _malformed("the body is not JSON") from None

        def _result(self, body: dict) -> str:
            if self.path == "/reset":
                return "reset"
            return "applied" if body["applied"] else "inapplicable"

        def _dispatch(self, request) -> dict:
            key = "problem" if self.path == "/reset" else "action"
            if not isinstance(request, dict) or key not in request:
                raise _malformed(f"the body must be an object with {key!r}")
            run = simulator.reset if self.path == "/reset" else simulator.act
            return run(request[key])

        def log_message(self, *args):
            pass

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m ipc_dlt.simulator", description="Serve the Online simulator."
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("bundle", type=Path, help="a generated bundle directory")
    parser.add_argument(
        "--port", type=int, default=SIMULATOR_PORT,
        help=f"port on 127.0.0.1 (default {SIMULATOR_PORT}, 0 picks a free one)",
    )
    parser.add_argument(
        "--log", type=Path, help="write the request log (JSON Lines) to this file"
    )
    parser.add_argument(
        "--limits", type=Path, help="a limits.json whose action_budget overrides the bundle's"
    )


def run(args: argparse.Namespace) -> int:
    budget = load_limits(args.limits).get("action_budget") if args.limits else None
    simulator = Simulator(args.bundle, budget)
    server = HTTPServer(
        ("127.0.0.1", args.port),
        _handler(simulator, RequestLog(args.log) if args.log else None),
    )
    print(f"http://127.0.0.1:{server.server_port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
