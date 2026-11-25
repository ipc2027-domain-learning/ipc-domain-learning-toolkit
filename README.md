# IPC 2027 Domain Learning Toolkit

Tools for the **Domain Learning Track** of the International Planning Competition 2027, where competing systems learn planning domain models from observed traces. Results will be presented at ICAPS 2027.

Organized by Pascal Bercher, Alba Gragera, Daniel Lutalo, Gregor Behnke and Christian Muise.

The toolkit covers:

- **Trace generation**: building the training datasets for each sub-track from reference domains.
- **The learner interface**: how an entry is packaged and run, and checks so you can test your entry locally.
- **Evaluation**: measuring a learned domain model against the reference domain.

## Installation

Requires Python 3.10+.

```
pip install .
```

This installs the `ipc-dlt` command and the `ipc_dlt` Python package. Dependencies ([macq](https://github.com/ai-planning/macq), [pddl](https://github.com/AI-Planning/pddl), [pddl-utils](https://github.com/AI-Planning/pddl-utils)) are pinned in `requirements.txt`.

## Sub-tracks

| Sub-track | What your learner gets |
| --- | --- |
| `partial` | Traces in which some atoms of each state are marked unknown. |
| `noisy` | Traces of full states in which some atoms have been flipped, with nothing marking which. |
| `online` | No traces. A simulator you can reset to a problem and act in, within an action budget. |
| `action-only` | Traces of actions only, with no states. _Provisional: may change or be dropped._ |

Actions are never hidden or corrupted. In Partial and Noisy, each state independently hides or flips exactly `int(rate × |pool|)` atoms, chosen uniformly from every type-consistent ground atom of the domain.

## What your entry receives

Your entry is an Apptainer recipe named `Apptainer.<shortname>.<subtrack>` (shortname: lowercase letters, digits and hyphens, at most 32 characters). It is run as `run <input-dir> <output-dir>`, once per domain and sub-track. The input directory is read-only:

```
domain.pddl        the domain shell
dataset.json       the sub-track, the problem ids and the hide/flip rate
run.json           the limits of this run
traces/0000.json   one file per trace (not in Online)
```

- **`domain.pddl`** is the *domain shell*: the reference domain's name, types, constants, predicates and action signatures, with every precondition and effect removed. Its `:requirements` are always `:strips :typing`. In Action-only the predicates are removed too.
- **`dataset.json`** lists opaque problem ids (`p00`, `p01`, …). An id only tells you which traces share an initial state. It also gives `max_trace_length`, and `hide_rate` or `flip_rate` where relevant. In Noisy, `flip_mode` says how the rate was set: `"auto"` (the toolkit chose it, and `flip_target` is the exact number of atoms flipped in every state) or `"fixed"` (the organizers chose it, and `flip_target` is null).
- **`run.json`** gives the wall-clock, memory, core, output and log limits, plus `action_budget` and `simulator_url` in Online. Read your limits from here instead of hard-coding them.
- **Trace files** are in [macq](https://github.com/ai-planning/macq)'s trace format, so `macq.io.read_trace` loads them directly. A Partial trace, shown compactly (the real files are `json.dumps(..., indent=2)` plus a newline):

  ```json
  {
    "format_version": 1,
    "problem": "p01",
    "states": [
      {"true": ["(at t1 L1)", "(road L2 L1)"], "unknown": ["(road L1 L2)"]},
      {"true": ["(road L1 L2)", "(road L2 L1)"], "unknown": ["(at t1 L2)"]}
    ],
    "actions": ["(drive t1 L1 L2)"]
  }
  ```

  `states[i]` is the state before `actions[i]`. Any atom not listed is false. Partial states always have an `unknown` list, Noisy states never do, and Action-only traces have no `states`. Atoms and actions are written `(name arg1 arg2)` with single spaces.

The **Online simulator** listens on `simulator_url` (loopback only). `POST /reset {"problem": "p01"}` is free and returns the initial state. `POST /act {"action": "(drive t1 L1 L2)"}` costs one unit of the budget whether or not the action applies; it returns `applied` and the (possibly unchanged) state. Malformed requests cost nothing.

Each run gets a fresh container, no network (except the simulator in Online) and no GPU. At the time limit your entry gets SIGTERM, then SIGKILL after `sigterm_grace_seconds`.

## What your entry writes

Only `<output-dir>/domain.pddl` is read. You may overwrite it at any time (write to a temporary file and rename it), and whatever is there at the end counts. A copy of the shell is always valid, so it makes a safe first output.

The learned model must:

- be STRIPS with typing: preconditions are conjunctions of atoms, and effects add and delete atoms. Negative preconditions, equality (`=`), conditional effects, `or`, quantifiers, derived predicates and `either` types are rejected. Declare `:typing` when using types; only `:strips` and `:typing` may be declared;
- keep the shell's domain name, types and spelling, including case;
- have each shell action exactly once, with the same parameter types in the same order (variable names are yours), and no other actions;
- use only the shell's predicates with their argument types. In Action-only you invent your own predicates instead;
- mention only the action's own parameters in preconditions and effects (no constants). The `:constants` block is either left out or copied exactly from the shell.

Models are evaluated on held-out problems, which may add new objects. Their goals are conjunctions of atoms. In Action-only you may also write `initial_states.json`, giving an initial state for each problem in your own predicates. _Provisional._

## Checking your work

`practice/` has five practice domains (blocksworld, lamps, gripper, logistics, ferry) with ready-made datasets in `practice/bundles/`. Use them to build and test your learner.

```
ipc-dlt check-domain out/domain.pddl input/domain.pddl   # your model against the shell
ipc-dlt check-input input/                               # an input directory
ipc-dlt check-dataset dataset/                           # a dataset (no run.json)
ipc-dlt check-heldout heldout/                           # held-out problems you wrote
ipc-dlt check-recipe Apptainer.my-learner.partial        # a recipe filename
ipc-dlt shell domain.pddl partial                        # print a reference domain's shell
ipc-dlt simulator practice/bundles/gripper --port 8765   # serve a bundle's Online problems
```

Every command takes `--json` and `--help`. Exit codes: 0 valid, 1 violations, 2 usage error. Every violation has a stable `code` to script against. The checks are also available from Python:

```python
from pathlib import Path
from ipc_dlt import check_domain

for v in check_domain(Path("out/domain.pddl"), Path("input/domain.pddl")):
    print(v.code, v.message)
```

## Packaging and testing your entry

_Provisional: these steps will be replaced by `ipc-dlt build` and `ipc-dlt run`._

`examples/null-entry/` is a complete entry for every sub-track that outputs a copy of the shell. Start from it. These steps need [Apptainer](https://apptainer.org/) 1.x and are run from the toolkit's root.

Build an image from a recipe:

```
ipc-dlt build examples/null-entry/Apptainer.null.partial -o null.partial.sif
```

Make an input directory. A practice dataset plus a `run.json` is one (see "What your entry receives" above; Online also needs `action_budget` and `simulator_url`):

```
mkdir -p try/out
cp -r practice/bundles/blocksworld/partial try/in
cat > try/in/run.json <<'JSON'
{
  "format_version": 1,
  "wall_clock_seconds": 3600,
  "memory_mib": 8192,
  "cores": 4,
  "sigterm_grace_seconds": 30,
  "output_quota_mib": 100,
  "log_cap_mib": 10
}
JSON
ipc-dlt check-input try/in
```

Run it the way the competition will: a fresh container, the input read-only and no network (the fixed-trace sub-tracks have none):

```
cd try
apptainer run --containall --net --network none --bind in:/in:ro,out:/out ../null.partial.sif /in /out
```

Check the model it wrote:

```
ipc-dlt check-domain out/domain.pddl in/domain.pddl
```

## For organizers

```
ipc-dlt check-domain-dir my-domain/
ipc-dlt new-seed seed.json                           # keep this out of the domain directory
ipc-dlt generate --plan my-domain/ seed.json         # size estimates, writes nothing
ipc-dlt generate my-domain/ seed.json out/
ipc-dlt regenerate --check out/ my-domain/ seed.json
```

Generation is byte-reproducible from the same domain directory and seed.

## Development

```
uv venv .venv
uv pip install --python .venv/bin/python -e '.[test]'
.venv/bin/pytest
```

If you change the generated bytes on purpose, delete and regenerate the practice bundles with `ipc-dlt generate practice/<domain> practice/seed.json practice/bundles/<domain>`. CI checks that the committed bundles match.

## Citing this work

A citation will be added once the competition overview is published.
