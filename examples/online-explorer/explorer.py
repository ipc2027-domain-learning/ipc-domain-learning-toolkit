"""Online explorer: a template for using the simulator client.

It resets each problem in turn and tries random well-formed ground actions over
the shell's constants. It stops when the action budget is used up or a margin
before the wall clock in run.json is reached, then writes the shell as
domain.pddl. It learns nothing: replace explore() and the final write.

Usage: explorer.py <input-dir> <output-dir>
"""

import itertools
import json
import os
import random
import re
import shutil
import sys
import tempfile
import time

from simulator_client import BudgetExhausted, Simulator

START = time.monotonic()
MARGIN = 0.1  # stop this fraction of the wall clock early
STEPS_PER_VISIT = 20  # actions tried before moving on to the next problem


def tokens(text):
    return re.sub(r";[^\n]*", "", text).replace("(", " ( ").replace(")", " ) ").split()


def sexp(toks):
    """Parse the token list into nested lists."""
    stack = [[]]
    for t in toks:
        if t == "(":
            stack.append([])
        elif t == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(t.lower())
    return stack[0][0]


def typed(items):
    """[a, b, '-', t, c] -> [(a, t), (b, t), (c, 'object')]."""
    out, pending, i = [], [], 0
    while i < len(items):
        if items[i] == "-":
            out += [(n, items[i + 1]) for n in pending]
            pending, i = [], i + 2
        else:
            pending.append(items[i])
            i += 1
    return out + [(n, "object") for n in pending]


def read_shell(path):
    """Constants with their types, the type parents and the actions' parameters."""
    with open(path, encoding="utf-8") as f:
        tree = sexp(tokens(f.read()))
    constants, parents, actions = [], {}, {}
    for part in tree[2:]:
        if part[0] == ":constants":
            constants = typed(part[1:])
        elif part[0] == ":types":
            parents = dict(typed(part[1:]))
        elif part[0] == ":action":
            params = part[part.index(":parameters") + 1]
            actions[part[1]] = typed(params)
    return constants, parents, actions


def is_a(kind, wanted, parents):
    while kind != wanted:
        if kind not in parents:
            return wanted == "object"
        kind = parents[kind]
    return True


def ground_actions(constants, parents, actions):
    """Every well-formed ground action: each parameter filled by a constant of its type."""
    out = []
    for name, params in actions.items():
        choices = [[c for c, k in constants if is_a(k, t, parents)] for _, t in params]
        out += [f"({' '.join((name, *args))})" for args in itertools.product(*choices)]
    return out


def time_is_up(wall_clock):
    return time.monotonic() - START >= wall_clock * (1 - MARGIN)


def explore(sim, problems, candidates, wall_clock):
    """Reset each problem in turn and try random actions until budget or time is gone."""
    rng = random.Random(0)
    if not candidates:
        return
    try:
        for problem in itertools.cycle(problems):
            obs = sim.reset(problem)
            for _ in range(min(STEPS_PER_VISIT, obs.budget_remaining)):
                if time_is_up(wall_clock):
                    return
                result = sim.act(rng.choice(candidates))
                # result.applied and result.state are what a learner would learn from
                if result.budget_remaining == 0:
                    return
            if obs.budget_remaining == 0 or time_is_up(wall_clock):
                return
    except BudgetExhausted:
        return


def main(in_dir, out_dir):
    run_json = os.path.join(in_dir, "run.json")
    with open(run_json, encoding="utf-8") as f:
        wall_clock = json.load(f)["wall_clock_seconds"]
    with open(os.path.join(in_dir, "dataset.json"), encoding="utf-8") as f:
        problems = json.load(f)["problems"]
    shell = os.path.join(in_dir, "domain.pddl")
    candidates = ground_actions(*read_shell(shell))
    explore(Simulator.from_run_json(run_json), problems, candidates, wall_clock)
    # Write to a temporary file, then rename, so domain.pddl is never half-written.
    fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=".domain.pddl.")
    os.close(fd)
    shutil.copyfile(shell, tmp)
    os.chmod(tmp, 0o644)
    os.replace(tmp, os.path.join(out_dir, "domain.pddl"))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: explorer.py <input-dir> <output-dir>")
    main(*sys.argv[1:])
