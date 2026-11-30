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
We recommend a virtual environment, for example with [uv](https://docs.astral.sh/uv/): `uv venv .venv && uv pip install --python .venv/bin/python .`.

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

Your entry is an Apptainer recipe named `Apptainer.<shortname>.<subtrack>` (shortname: lowercase letters, digits and hyphens, at most 32 characters). Give each configuration a distinct shortname and provide a recipe for each sub-track it enters. Each recipe must set the labels `Name`, `Authors`, `Description` and `License`, and have a `%runscript`. It is run as `run <input-dir> <output-dir>`, once per domain and sub-track. The input directory is read-only:

```
domain.pddl        the domain shell
dataset.json       the sub-track, the problem ids and the hide/flip rate
run.json           the limits of this run
traces/0000.json   one file per trace (not in Online)
```

- **`domain.pddl`** is the *domain shell*: the reference domain's name, types, constants, predicates and action signatures, with every precondition and effect removed. Its `:requirements` are always `:strips :typing`. In Action-only the predicates are removed too. Every object in the traces is one of the shell's constants (dataset problems declare no objects of their own), so a learner that declares the objects it observes must drop the shell's `:constants` first.
- **`dataset.json`** lists opaque problem ids (`p00`, `p01`, …). An id only tells you which traces share an initial state. It also gives `max_trace_length`, and `hide_rate` or `flip_rate` where relevant. In Noisy, `flip_mode` says how the rate was set: `"auto"` (the toolkit chose it, and `flip_target` is the exact number of atoms flipped in every state) or `"fixed"` (the organizers chose it, and `flip_target` is null).
- **`run.json`** gives the wall-clock, memory, core, output and log limits, plus `action_budget` and `simulator_url` in Online. Read your limits from here instead of hard-coding them.
- **Trace files** are in [macq](https://github.com/ai-planning/macq)'s trace format, so `macq.io.read_trace(trace_path, shell_path)` loads them directly. A Partial trace, shown compactly (the real files are `json.dumps(..., indent=2)` plus a newline):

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

  `states[i]` is the state before `actions[i]`. Any atom not listed is false. Partial states always have an `unknown` list, Noisy states never do, and Action-only traces have no `states`. Atoms and actions are written `(name arg1 arg2)` with single spaces. Since the fragment has no equality, an action can name one object for two parameters, such as `(move rooma rooma)` in gripper, and the traces contain such actions.

The **Online simulator** listens on `simulator_url` (loopback only). `POST /reset {"problem": "p01"}` is free and returns the initial state. `POST /act {"action": "(drive t1 L1 L2)"}` costs one unit of the budget whether or not the action applies; it returns `applied` and the (possibly unchanged) state. Malformed requests cost nothing. Responses are JSON: `state` is the sorted list of true atoms and `budget_remaining` the budget left, plus `applied` from `/act`. A refusal costs nothing and returns `{"error": ..., "message": ...}`: 409 `no_problem` for an `/act` before any `/reset`, 409 `budget_exhausted` once the budget is used up, and 400 `malformed` for a malformed request or an unknown problem.

The default Online budget is the number of traces per dataset problem times the number of dataset problems times the maximum trace length. Each practice domain allows 2,500 actions across all its problem ids. The competition budget is tentative. Use the value in `run.json`.

Each run gets a fresh container, no network (except the simulator in Online) and no GPU. At the time limit, or past the memory, output or `/tmp` limit, your entry gets SIGTERM, then SIGKILL after `sigterm_grace_seconds` (at once if memory or a quota passes twice its limit in the meantime). Logs past `log_cap_mib` are truncated; that never ends a run.

## What your entry writes

Only `<output-dir>/domain.pddl` is read. You may overwrite it at any time (write to a temporary file in the output directory and rename it: `/tmp` is a separate mount, and a rename across mounts fails), and whatever is there at the end counts. A copy of the shell is always valid, so it makes a safe first output.

The learned model must:

- be STRIPS with typing: preconditions are conjunctions of atoms, and effects add and delete atoms. Negative preconditions, equality (`=`), conditional effects, `or`, quantifiers, derived predicates and `either` types are rejected. Declare `:typing` when using types; only `:strips` and `:typing` may be declared;
- keep the shell's domain name, types and spelling, including case;
- have each shell action exactly once, with the same parameter types in the same order (variable names are yours), and no other actions;
- use only the shell's predicates with their argument types. In Action-only you invent your own predicates instead;
- mention only the action's own parameters in preconditions and effects (no constants). The `:constants` block is either left out or copied exactly from the shell.

Models are evaluated on held-out problems, which may add new objects. Their goals are conjunctions of atoms. In Action-only you may also write `initial_states.json`, giving an initial state for each problem in your own predicates. _Provisional._ Shown compactly:

```json
{"format_version": 1, "states": {"p00": ["(clear b1)", "(on b1 b2)"], "p01": []}}
```

It gives one state for each problem id in `dataset.json`: its true atoms, in your predicates over the shell's constants (an empty list is allowed). The file is written canonically: these two keys in this order, problem ids and each state's atoms sorted by code point, and the whole as `json.dumps(data, indent=2)` plus a newline. Check it from Python with `ipc_dlt.check_initial_states`.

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

`examples/null-entry/` is a complete entry for every sub-track that outputs a copy of the shell, and `examples/online-explorer/` shows the Python simulator client. Start from one of them. These steps need Linux, [Apptainer](https://apptainer.org/) 1.x and unprivileged user namespaces; run them from the toolkit's root.

Check that your machine can run the harness:

```
ipc-dlt check-host
```

It checks Apptainer, a user+network namespace, loopback and free space in `/tmp` and the working directory, and names the setting to change when one fails. On Ubuntu 24.04 the AppArmor user-namespace restriction usually has to be lifted first: `sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0` (or add an AppArmor profile for `unshare`).

Build an image from a recipe. `build` checks the recipe, then runs Apptainer from the recipe's directory, so `%files` paths are relative to it:

```
ipc-dlt build examples/null-entry/Apptainer.null.partial -o null.partial.sif
```

Contest builds have internet access, so a recipe can download its dependencies while building. Include them in the image for use during the run. The organizers will inspect recipes to check that builds do not use code added or changed after the feature stop. The time and storage available for builds will be announced separately.

Run it exactly as the competition will, on a generated bundle's sub-track (a practice bundle is one). The run directory must be empty or new:

```
ipc-dlt run null.partial.sif practice/bundles/blocksworld partial try/
```

The harness copies the sub-track to `try/input/`, writes `run.json`, and runs the image in a fresh container with `input/` read-only at `/input`, `output/` at `/output`, a private `/tmp` with its own quota (`tmp_quota_mib`) and no network. It prints how the run ended, wall time, peak memory, whether a model was left and its violations. It exits 0 whenever the harness itself completes, even if your entry crashed, timed out or left no valid model, so read the outcome there or in `result.json`. The run directory keeps `input/`, `output/`, `stdout.log`, `stderr.log`, `result.json` and, in Online, `simulator.jsonl`; `--json` prints the run record instead. Your runscript must `exec` the learner (or forward signals), or the SIGTERM at a limit never reaches it.

By default the run uses the competition limits. A `run.json` written by the harness looks like this (Online adds `action_budget` and `simulator_url`):

```json
{
  "format_version": 1,
  "wall_clock_seconds": 86400,
  "memory_mib": 16384,
  "cores": 1,
  "sigterm_grace_seconds": 60,
  "output_quota_mib": 64,
  "tmp_quota_mib": 8192,
  "log_cap_mib": 50
}
```

To test with other limits, say a short wall clock, pass `--limits limits.json`, whose keys are all optional. Like every JSON file here it is written as `json.dumps(data, indent=2)` plus a newline, for example `{\n  "wall_clock_seconds": 600\n}\n`.

Check the model it wrote:

```
ipc-dlt check-domain try/output/domain.pddl try/input/domain.pddl
```

For Online, `ipc-dlt run` starts the simulator for you. To develop against it without the harness, serve a bundle yourself and point your learner at `http://127.0.0.1:8765/`:

```
ipc-dlt simulator practice/bundles/gripper --port 8765 --log sim.jsonl
```

### The contest server's acceptance suite

The same harness runs the competition, and `pytest -m apptainer` is its acceptance suite: it builds and runs the example entries end to end. On the contest server, run `ipc-dlt check-host` and then the suite before the first dry run:

```
.venv/bin/pytest -m apptainer
```

Tests marked `apptainer` skip when Apptainer is missing, so a skip is not a pass on the server.

## For organizers

```
ipc-dlt check-domain-dir my-domain/
ipc-dlt new-seed seed.json                           # keep this out of the domain directory
ipc-dlt generate --plan my-domain/ seed.json         # size estimates, writes nothing
ipc-dlt generate my-domain/ seed.json out/
ipc-dlt regenerate --check out/ my-domain/ seed.json
```
A domain directory holds the reference `domain.pddl`, `problems/` (the problems the dataset and Online walks start from), `heldout/` and `recipe.json`; `practice/` has five examples. Every object the dataset and Online problems use is a constant of the reference domain, so they declare no `:objects`. Held-out problems may declare new objects, but not the reference's constants.

If a dataset is estimated to exceed 256 MiB, `generate` warns and continues without asking. The limit applies separately to the sum of file sizes in each dataset. Before writing each file, including the shell, metadata and any traces, `generate` checks whether its encoded size would take the dataset over the limit. If so, that file is not written: generation stops, removes its temporary output and refuses the bundle. A total exactly at the limit is allowed, and a final check covers every dataset before the bundle is accepted. The cap counts file bytes; total disk use also includes filesystem overhead, other datasets and copied Online and held-out problems. Traces are still serialized in memory before checking. With `--plan`, the command writes no bundle and exits with status 1 if the estimate exceeds the limit.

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
