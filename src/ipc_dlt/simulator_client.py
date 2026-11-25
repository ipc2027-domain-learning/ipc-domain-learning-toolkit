"""The Online simulator's Python client: one file, standard library only.

Competitors may copy this module into an image on its own. It imports nothing
from the toolkit.

    sim = Simulator.from_run_json("run.json")   # or Simulator(url)
    obs = sim.reset("p01")                      # obs.state, obs.budget_remaining
    res = sim.act("(move rooma roomb)")         # res.applied, res.state, ...
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

FORMAT_VERSION = 1


class SimulatorError(Exception):
    """Any error answered by the simulator or found in its answer."""


class Malformed(SimulatorError):
    """The request is malformed: it cost nothing."""


class BudgetExhausted(SimulatorError):
    """The action budget is used up."""


class NoProblem(SimulatorError):
    """An action was sent before any reset."""


class VersionError(SimulatorError):
    """A response's ``format_version`` is missing or not one this client knows."""


_ERRORS = {
    "malformed": Malformed,
    "budget_exhausted": BudgetExhausted,
    "no_problem": NoProblem,
}


@dataclass(frozen=True)
class Observation:
    """What ``reset`` returns: the state (sorted true atoms) and the budget left."""

    state: tuple[str, ...]
    budget_remaining: int


@dataclass(frozen=True)
class ActResult:
    """What ``act`` returns: whether it applied, the state and the budget left."""

    applied: bool
    state: tuple[str, ...]
    budget_remaining: int


class Simulator:
    def __init__(self, url: str):
        self.url = url if url.endswith("/") else url + "/"

    @classmethod
    def from_run_json(cls, path) -> Simulator:
        """The simulator at the ``simulator_url`` of a ``run.json``."""
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f)["simulator_url"])

    def reset(self, problem: str) -> Observation:
        """Go to the initial state of ``problem``. Free."""
        body = self._post("reset", {"problem": problem})
        return Observation(tuple(body["state"]), body["budget_remaining"])

    def act(self, action: str) -> ActResult:
        """Try a ground action such as ``"(move rooma roomb)"``."""
        body = self._post("act", {"action": action})
        return ActResult(
            body["applied"], tuple(body["state"]), body["budget_remaining"]
        )

    def _post(self, path: str, payload: dict) -> dict:
        request = urllib.request.Request(
            self.url + path,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request) as response:
                body = json.load(response)
        except urllib.error.HTTPError as e:
            try:
                error = json.load(e)
            except ValueError:
                raise SimulatorError(f"HTTP {e.code} without an error body") from e
            kind = _ERRORS.get(error.get("error"), SimulatorError)
            raise kind(error.get("message", "")) from None
        if body.get("format_version") != FORMAT_VERSION:
            raise VersionError(
                f"unknown format_version {body.get('format_version')!r}, "
                f"this client reads {FORMAT_VERSION}"
            )
        return body
