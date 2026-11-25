# Online explorer

An Online entry that shows how to use the Python client (`simulator_client.py`). **It is a template for using the client, not a baseline or a learning reference.** It learns nothing: it explores at random and outputs a copy of the domain shell, which is always a valid model.

What it does:

1. Reads `run.json` (`wall_clock_seconds`, `simulator_url`), `dataset.json` (the problem names) and the shell's constants, types and action parameters.
2. Resets each problem in turn and tries random well-formed ground actions over the constants, 20 per visit.
3. Stops when the action budget is used up or 90% of the wall clock has passed.
4. Writes the shell to `<output-dir>/domain.pddl`, through a temporary file and a rename.

| File | What it is |
| --- | --- |
| `Apptainer.explorer.online` | the recipe (Debian with `python3`) |
| `run.sh` | the entry point the recipe runs |
| `explorer.py` | the explorer: edit `explore()` and the final write |
| `simulator_client.py` | a copy of the toolkit's client, standard library only |

Build from this directory with `ipc-dlt build Apptainer.explorer.online`, then try it with `ipc-dlt run <image> practice/bundles/gripper online <run-dir>` (start from the null entry's notes on renaming and labels). Keep the client file identical to `src/ipc_dlt/simulator_client.py`, or copy a newer one in.
