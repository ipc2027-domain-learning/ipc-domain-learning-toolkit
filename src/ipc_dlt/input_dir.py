"""A learner's input directory: ``check_input_dir(dir)``.

An input directory is a dataset (see :mod:`ipc_dlt.dataset`) plus the
harness's ``run.json``, which must be valid for the dataset's sub-track: it
has ``action_budget`` and ``simulator_url`` exactly in Online. The harness runs
this check on every input directory before starting an entry.
"""

from __future__ import annotations

from os import PathLike
from pathlib import Path

from . import dataset, run_json
from .dataset import DATASET_JSON, RUN_JSON, check_dataset
from .json_schema import load_object
from .run_json import check_run_json
from .subtracks import SUB_TRACKS
from .violations import Location, Violation

CODES: dict[str, str] = {
    **dataset.CODES,
    **run_json.CODES,
    "sub-track-mismatch": "the dataset names a different sub-track from the requested run",
}
"""Every violation code ``check_input_dir`` can emit."""


def check_input_dir(
    directory: str | PathLike, *, expected_sub_track: str | None = None
) -> list[Violation]:
    """Check an input directory: the dataset, ``run.json``, and their consistency.

    A caller preparing a run can supply the sub-track it intends to launch.
    Every violation is returned at once; invalid input never raises.
    """
    root = Path(directory)
    violations = check_dataset(root)
    if not root.is_dir():
        return violations
    path = root / RUN_JSON
    if not path.is_file():
        return violations + [
            Violation("missing-file", f"the input directory has no {RUN_JSON} file",
                      Location(file=str(path)))
        ]
    sub_track = (load_object(root / DATASET_JSON) or {}).get("sub_track")
    if isinstance(sub_track, str) and sub_track in SUB_TRACKS:
        if expected_sub_track is not None and sub_track != expected_sub_track:
            violations.append(Violation(
                "sub-track-mismatch",
                f"dataset names {sub_track!r}, but the run requested {expected_sub_track!r}",
                Location(file=str(root / DATASET_JSON), json_path="/sub_track"),
            ))
        violations += check_run_json(path, sub_track)
    return violations
