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
import json
import os
import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

from . import canonical_json
from .domain_check import check_domain
from .host import LO_UP_SCRIPT, UNSHARE, probe_host
from .input_dir import check_input_dir
from .json_schema import load_object
from .limits import SIMULATOR_PORT, check_limits, load_limits, write_run_json
from .subtracks import FIXED_TRACE_SUB_TRACKS, ONLINE
from .supervisor import dir_size, supervise
from .violations import Violation

FORMAT_VERSION = 1
INPUT, OUTPUT, SCRATCH = "input", "output", "tmp"
RESULT_JSON, STDOUT_LOG, STDERR_LOG = "result.json", "stdout.log", "stderr.log"
SIMULATOR_LOG, START_MARKER, SIMULATOR_PID = "simulator.jsonl", "started", "simulator.pid"
SIMULATOR_START_SECONDS = 60

# Run inside the namespace: bring lo up, then exec the rest of argv.
_LO_UP_EXEC = LO_UP_SCRIPT + "import os, sys\nos.execvp(sys.argv[1], sys.argv[1:])\n"

# Online: after lo is up, start the simulator in the namespace and wait until it
# answers, then touch the marker (the wall clock starts) and exec the entry.
# argv: marker, simulator pid file, port, timeout, then the simulator command, "--", then the entry command.
# The simulator stays in the process group; the supervisor kills it when the entry ends.
_ONLINE_EXEC = LO_UP_SCRIPT + r"""
import os, subprocess, sys, time
marker, pidfile, port, timeout = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
cut = sys.argv.index("--")
sim = subprocess.Popen(sys.argv[5:cut], stdout=subprocess.DEVNULL)
open(pidfile, "w").write(str(sim.pid))  # the supervisor leaves it out of the entry's memory
deadline = time.monotonic() + timeout
while True:  # connect only: a request would show up in the log
    try:
        socket.create_connection(("127.0.0.1", port), 2).close()
        break
    except OSError:
        if sim.poll() is not None or time.monotonic() > deadline:
            sys.exit("the simulator did not start")
        time.sleep(0.05)
open(marker, "w").close()
os.execvp(sys.argv[cut + 1], sys.argv[cut + 1:])
"""


class RunRefused(Exception):
    """The harness refused to run; nothing was launched. ``violations`` may be set."""

    def __init__(self, message: str, violations: list[Violation] | None = None):
        self.violations = violations or []
        super().__init__(message)


def launch_argv(
    image: Path, input_dir: Path, output_dir: Path, scratch_dir: Path,
    *, simulator: list[str] | None = None, marker: Path | None = None,
    pid_file: Path | None = None,
) -> list[str]:
    """The argv the supervisor runs: a loopback-only namespace around Apptainer.

    With ``simulator`` (its command) the namespace first starts the simulator and
    touches ``marker`` once it answers, just before the entry's container starts,
    and writes the simulator's pid to ``pid_file``.
    """
    entry = [
        "apptainer", "run", "--containall",
        "--bind", f"{input_dir}:/input:ro",
        "--bind", f"{output_dir}:/output:rw",
        "--bind", f"{scratch_dir}:/tmp:rw",
        str(image), "/input", "/output",
    ]
    if simulator is None:
        return [*UNSHARE, sys.executable, "-c", _LO_UP_EXEC, *entry]
    return [
        *UNSHARE, sys.executable, "-c", _ONLINE_EXEC,
        str(marker), str(pid_file), str(SIMULATOR_PORT), str(SIMULATOR_START_SECONDS), *simulator, "--", *entry,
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


def _package_path() -> str:
    """PYTHONPATH that lets the namespace's simulator import this very toolkit."""
    here = str(Path(__file__).resolve().parent.parent)
    return os.pathsep.join(p for p in (here, os.environ.get("PYTHONPATH")) if p)


def _attempts_used(log: Path) -> int:
    """Actions the simulator charged: the ``/act`` requests that got a 200."""
    if not log.is_file():
        return 0
    lines = (json.loads(x) for x in log.read_text().splitlines() if x.strip())
    return sum(1 for x in lines if x.get("endpoint") == "/act" and x.get("status") == 200)


def _toolkit_version() -> str:
    try:
        return metadata.version("ipc-domain-learning-toolkit")
    except metadata.PackageNotFoundError:
        return "unknown"


def _prepare(source, bundle, sub_track, run_dir, limits, merged, host) -> Path:
    """Probe the host, copy the input directory in and check it; raise ``RunRefused``."""
    report = probe_host(merged, host=host, tmp_dir=run_dir, output_dir=run_dir)
    if not report["valid"]:
        lines = [f"{c['message']} (fix: {c['fix']})" for c in report["checks"] if not c["ok"]]
        raise RunRefused("the host can't run the harness: " + "; ".join(lines))
    input_dir = run_dir / INPUT
    shutil.copytree(source, input_dir)
    try:
        write_run_json(
            input_dir / "run.json", sub_track, limits_file=limits,
            generation_file=bundle / "generation.json" if sub_track == ONLINE else None,
        )
    except ValueError as e:
        raise RunRefused(str(e)) from None
    violations = check_input_dir(input_dir, expected_sub_track=sub_track)
    if violations:
        raise RunRefused(f"the input directory is invalid: {violations[0].message}", violations)
    return input_dir


def run(image, bundle, sub_track: str, run_dir, limits=None, *, host=None) -> dict:
    """Run ``image`` on ``bundle``'s ``sub_track`` in ``run_dir``; return the run record.

    ``limits`` is the path of a limits file (default: the defaults). Raises
    ``RunRefused`` before launching anything if the run dir isn't empty, the
    limits or the input directory are invalid, or the host can't run the harness;
    a refusal leaves the run dir as it was. A crash or a hit limit is not a
    refusal: it is in the record.
    """
    image, bundle, run_dir = Path(image), Path(bundle), Path(run_dir)
    online = sub_track == ONLINE
    if not online and sub_track not in FIXED_TRACE_SUB_TRACKS:
        raise RunRefused(
            f"sub-track {sub_track!r} isn't a sub-track the harness runs "
            f"({', '.join((*FIXED_TRACE_SUB_TRACKS, ONLINE))})"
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

    existed = run_dir.exists()
    run_dir.mkdir(parents=True, exist_ok=True)
    try:
        input_dir = _prepare(source, bundle, sub_track, run_dir, limits, merged, host)
    except RunRefused:  # leave the run dir as it was: absent, or empty
        for child in run_dir.iterdir():
            shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
        if not existed:
            run_dir.rmdir()
        raise
    output_dir, scratch = run_dir / OUTPUT, run_dir / SCRATCH
    output_dir.mkdir()
    scratch.mkdir()
    simulator = marker = pid_file = None
    if online:
        marker = (run_dir / START_MARKER).resolve()
        pid_file = (run_dir / SIMULATOR_PID).resolve()
        simulator = [
            sys.executable, "-m", "ipc_dlt.simulator", str(bundle.resolve()),
            "--port", str(SIMULATOR_PORT), "--log", str((run_dir / SIMULATOR_LOG).resolve()),
        ]
        if limits is not None:
            simulator += ["--limits", str(Path(limits).resolve())]
    try:
        outcome = supervise(
            launch_argv(
                image.resolve(), input_dir.resolve(), output_dir.resolve(), scratch.resolve(),
                simulator=simulator, marker=marker, pid_file=pid_file,
            ),
            merged, output_dir, scratch, run_dir / STDOUT_LOG, run_dir / STDERR_LOG,
            start_marker=marker, exclude_pid_file=pid_file, env={**os.environ, "PYTHONPATH": _package_path()} if online else None,
        )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        for leftover in (marker, pid_file):
            if leftover is not None:
                leftover.unlink(missing_ok=True)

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
    if online:
        record["attempts_used"] = _attempts_used(run_dir / SIMULATOR_LOG)
    canonical_json.write(run_dir / RESULT_JSON, record)
    return record
