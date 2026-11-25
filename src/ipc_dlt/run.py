"""``run``: one entry image on one domain bundle in a fixed-trace sub-track.

The single-run building block of the learner harness (ADR 0005): probe the host,
build the input directory, run ``apptainer run --containall`` in a private
user+network namespace under the supervisor, check the model and write the run
record (``result.json``, format 1). The run record is informational and never
scores. The scratch directory (the entry's ``/tmp``) lives in the run directory
only while the run lasts.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

from . import canonical_json
from .domain_check import check_domain
from .host import UNSHARE, probe_host
from .input_dir import check_input_dir
from .json_schema import load_object
from .limits import check_limits, load_limits, write_run_json
from .subtracks import FIXED_TRACE_SUB_TRACKS
from .supervisor import dir_size, supervise
from .violations import Violation

FORMAT_VERSION = 1
INPUT, OUTPUT, SCRATCH = "input", "output", "tmp"
RESULT_JSON, STDOUT_LOG, STDERR_LOG = "result.json", "stdout.log", "stderr.log"

# Run inside the namespace: bring lo up, then exec the rest of argv.
_LO_UP_EXEC = r"""
import fcntl, os, socket, struct, sys
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
flags = struct.unpack("16sH", fcntl.ioctl(s, 0x8913, struct.pack("16sH", b"lo", 0))[:18])[1]
fcntl.ioctl(s, 0x8914, struct.pack("16sH", b"lo", flags | 1))
os.execvp(sys.argv[1], sys.argv[1:])
"""


class RunRefused(Exception):
    """The harness refused to run; nothing was launched. ``violations`` may be set."""

    def __init__(self, message: str, violations: list[Violation] | None = None):
        self.violations = violations or []
        super().__init__(message)


def launch_argv(image: Path, input_dir: Path, output_dir: Path, scratch_dir: Path) -> list[str]:
    """The argv the supervisor runs: a loopback-only namespace around Apptainer."""
    return [
        *UNSHARE, sys.executable, "-c", _LO_UP_EXEC,
        "apptainer", "run", "--containall",
        "--bind", f"{input_dir}:/input:ro",
        "--bind", f"{output_dir}:/output:rw",
        "--bind", f"{scratch_dir}:/tmp:rw",
        str(image), "/input", "/output",
    ]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _domain_name(domain_file: Path) -> str | None:
    m = re.search(r"\(\s*domain\s+([^\s()]+)", domain_file.read_text(errors="replace"), re.I)
    return m.group(1) if m else None


def _toolkit_version() -> str:
    try:
        return metadata.version("ipc-domain-learning-toolkit")
    except metadata.PackageNotFoundError:
        return "unknown"


def run(image, bundle, sub_track: str, run_dir, limits=None, *, host=None) -> dict:
    """Run ``image`` on ``bundle``'s ``sub_track`` in ``run_dir``; return the run record.

    ``limits`` is the path of a limits file (default: the defaults). Raises
    ``RunRefused`` before launching anything if the run dir isn't empty, the
    limits or the input directory are invalid, or the host can't run the harness.
    A crash or a hit limit is not a refusal: it is in the record.
    """
    image, bundle, run_dir = Path(image), Path(bundle), Path(run_dir)
    if sub_track not in FIXED_TRACE_SUB_TRACKS:
        raise RunRefused(
            f"sub-track {sub_track!r} isn't a fixed-trace sub-track "
            f"({', '.join(FIXED_TRACE_SUB_TRACKS)})"
        )
    if not image.is_file():
        raise RunRefused(f"the image {image} is not a file")
    source = bundle / sub_track
    if not source.is_dir():
        raise RunRefused(f"the bundle {bundle} has no {sub_track}/ directory")
    if run_dir.exists() and (not run_dir.is_dir() or any(run_dir.iterdir())):
        raise RunRefused(f"the run directory {run_dir} is not empty")
    if limits is not None:
        bad = check_limits(limits)
        if bad:
            raise RunRefused(f"invalid limits file {limits}: {bad[0].message}", bad)
    merged = load_limits(limits)
    merged.pop("action_budget", None)

    run_dir.mkdir(parents=True, exist_ok=True)
    report = probe_host(merged, host=host, tmp_dir=run_dir, output_dir=run_dir)
    if not report["valid"]:
        lines = [f"{c['message']} (fix: {c['fix']})" for c in report["checks"] if not c["ok"]]
        raise RunRefused("the host can't run the harness: " + "; ".join(lines))

    input_dir, output_dir, scratch = run_dir / INPUT, run_dir / OUTPUT, run_dir / SCRATCH
    shutil.copytree(source, input_dir)
    write_run_json(input_dir / "run.json", sub_track, limits_file=limits)
    violations = check_input_dir(input_dir)
    if violations:
        raise RunRefused(f"the input directory is invalid: {violations[0].message}", violations)

    output_dir.mkdir()
    scratch.mkdir()
    try:
        outcome = supervise(
            launch_argv(image.resolve(), input_dir.resolve(), output_dir.resolve(), scratch.resolve()),
            merged, output_dir, scratch, run_dir / STDOUT_LOG, run_dir / STDERR_LOG,
        )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)

    model = output_dir / "domain.pddl"
    present = model.is_file() and not model.is_symlink()
    codes = sorted({v.code for v in check_domain(model, input_dir / "domain.pddl")}) if present else []
    record = {
        "format_version": FORMAT_VERSION,
        "toolkit_version": _toolkit_version(),
        "image_sha256": _sha256(image),
        "domain": _domain_name(input_dir / "domain.pddl"),
        "sub_track": sub_track,
        "run_json": load_object(input_dir / "run.json"),
        "ended_by": outcome.ended_by,
        "exit_code": outcome.exit_code,
        "signal": outcome.signal,
        "wall_seconds": round(outcome.wall_seconds, 3),
        "peak_rss_bytes": outcome.peak_rss_bytes,
        "peak_tmp_bytes": outcome.peak_tmp_bytes,
        "output_bytes": dir_size(output_dir),
        "model_present": present,
        "violations": codes,
    }
    canonical_json.write(run_dir / RESULT_JSON, record)
    return record
