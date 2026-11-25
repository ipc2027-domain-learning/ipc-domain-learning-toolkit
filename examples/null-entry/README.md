# Null entry

The smallest valid entry. It copies the domain shell to `<output-dir>/domain.pddl` and stops. A copy of the shell is always a valid model, so this is a starting point to build your learner from, not something that learns.

| File | What it is |
| --- | --- |
| `Apptainer.null.online` | recipe for the Online sub-track |
| `Apptainer.null.partial` | recipe for the Partial sub-track |
| `Apptainer.null.noisy` | recipe for the Noisy sub-track |
| `Apptainer.null.action-only` | recipe for the Action-only sub-track |
| `run.sh` | the learner, shared by all four recipes |

To make it yours:

1. Rename the recipes to `Apptainer.<your-shortname>.<subtrack>`, keeping only the sub-tracks you enter. Check each name with `ipc-dlt check-recipe`.
2. Set the `Name`, `Authors`, `Description` and `License` labels in each recipe.
3. Replace `run.sh` with your learner, and install what it needs in a `%post` section. Keep writing `domain.pddl` the same way: to a temporary file in the output directory, then renamed over `domain.pddl`, so the file is never half-written.

The `%files` path (`run.sh`) is relative to the recipe's directory, which is where `ipc-dlt build` runs Apptainer. Build with `ipc-dlt build Apptainer.<shortname>.<subtrack>`.

The base image is `debian:bookworm-slim`, with nothing added. The Online recipe doesn't call the simulator; see `../online-explorer/` for an entry that does.

See "Packaging and testing your entry" in the toolkit README for building, running and checking the images.
