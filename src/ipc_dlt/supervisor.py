"""The supervisor: runs an argv under the harness limits and returns an outcome.

It never names Apptainer, so every limit is testable with a native process.
Limits come from ``limits.DEFAULTS``-shaped dicts and may be fractional.
When a limit is hit the process group gets SIGTERM, then SIGKILL after
``sigterm_grace_seconds``; memory or a quota past twice its limit during the
grace period is an immediate SIGKILL. Logging never kills a run.
"""

from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from os import PathLike
from pathlib import Path

MIB = 1024 * 1024
POLL_SECONDS = 0.5
TRUNCATION_MARKER = b"\n[log truncated at the cap]\n"
_PAGE = os.sysconf("SC_PAGE_SIZE")


@dataclass(frozen=True)
class Outcome:
    ended_by: str  # none, wall_clock, memory, output_quota or tmp_quota
    exit_code: int | None  # None if the process died of a signal
    signal: int | None
    wall_seconds: float
    peak_rss_bytes: int
    peak_tmp_bytes: int
    output_bytes: int


def dir_size(path: str | PathLike) -> int:
    """Total size of the files under ``path``; vanishing files are skipped."""
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def tree_rss(root_pid: int, exclude: frozenset[int] = frozenset()) -> int:
    """Resident bytes of ``root_pid`` and all its descendants, from ``/proc``.

    The processes in ``exclude`` and their descendants are left out.
    """
    children: dict[int, list[int]] = {}
    rss: dict[int, int] = {}
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        pid = int(entry)
        try:
            with open(f"/proc/{pid}/stat") as f:
                stat = f.read()
            ppid = int(stat.rsplit(")", 1)[1].split()[1])
            with open(f"/proc/{pid}/statm") as f:
                rss[pid] = int(f.read().split()[1]) * _PAGE
        except (OSError, ValueError, IndexError):
            continue
        children.setdefault(ppid, []).append(pid)
    total, todo = 0, [root_pid]
    while todo:
        pid = todo.pop()
        if pid in exclude:
            continue
        total += rss.get(pid, 0)
        todo += children.get(pid, [])
    return total


def _pump(fd: int, path, cap: int) -> None:
    """Copy ``fd`` to ``path`` up to ``cap`` bytes, then drain and discard."""
    written, truncated = 0, False
    with open(path, "wb") as out, os.fdopen(fd, "rb", buffering=0) as src:
        while chunk := src.read(65536):
            room = cap - written
            if room > 0:
                out.write(chunk[:room])
                written += min(room, len(chunk))
            if len(chunk) > room and not truncated:
                out.write(TRUNCATION_MARKER)
                truncated = True


def _excluded(pid_file) -> frozenset[int]:
    try:
        return frozenset({int(Path(pid_file).read_text())}) if pid_file else frozenset()
    except (OSError, ValueError):
        return frozenset()


def _killpg(pgid: int, sig: int) -> None:
    try:
        os.killpg(pgid, sig)
    except (ProcessLookupError, PermissionError):
        pass


def supervise(
    argv: list[str],
    limits: dict,
    output_dir: str | PathLike,
    tmp_dir: str | PathLike,
    stdout_path: str | PathLike,
    stderr_path: str | PathLike,
    *,
    env: dict[str, str] | None = None,
    cwd: str | PathLike | None = None,
    poll_seconds: float = POLL_SECONDS,
    start_marker: str | PathLike | None = None,
    exclude_pid_file: str | PathLike | None = None,
) -> Outcome:
    """Run ``argv`` under ``limits`` and return how it ended.

    With ``start_marker`` the wall clock starts when that file appears (the
    launcher touches it just before the entry starts), not at launch. With ``exclude_pid_file``, the process whose pid that file holds
    (and its subtree) doesn't count toward the memory limit.
    """
    cpus = sorted(os.sched_getaffinity(0))[: max(1, int(limits["cores"]))]
    cap = int(limits["log_cap_mib"] * MIB)
    proc = subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        cwd=cwd,
        start_new_session=True,
        preexec_fn=lambda: os.sched_setaffinity(0, cpus),
    )
    # _pump owns and closes its own duplicate of each pipe.
    fds = [os.dup(p.fileno()) for p in (proc.stdout, proc.stderr)]
    proc.stdout.close()
    proc.stderr.close()
    pumps = [
        threading.Thread(target=_pump, args=(fd, path, cap), daemon=True)
        for fd, path in zip(fds, (stdout_path, stderr_path))
    ]
    for t in pumps:
        t.start()

    start = time.monotonic()
    wall = float(limits["wall_clock_seconds"])
    mem_limit = limits["memory_mib"] * MIB
    out_limit = limits["output_quota_mib"] * MIB
    tmp_limit = limits["tmp_quota_mib"] * MIB
    grace = float(limits["sigterm_grace_seconds"])
    peak_rss = peak_tmp = out_size = 0
    ended_by, kill_at, killed = "none", None, False

    while proc.poll() is None:
        time.sleep(poll_seconds)
        now = time.monotonic()
        if start_marker is not None and os.path.exists(start_marker):
            start, start_marker = now, None
        waiting = start_marker is not None
        rss = tree_rss(proc.pid, _excluded(exclude_pid_file))
        tmp_size = dir_size(tmp_dir)
        out_size = dir_size(output_dir)
        peak_rss, peak_tmp = max(peak_rss, rss), max(peak_tmp, tmp_size)
        hit = None
        if not waiting and now - start > wall:
            hit = "wall_clock"
        elif rss > mem_limit:
            hit = "memory"
        elif out_size > out_limit:
            hit = "output_quota"
        elif tmp_size > tmp_limit:
            hit = "tmp_quota"
        if ended_by == "none" and hit:
            ended_by, kill_at = hit, now + grace
            _killpg(proc.pid, signal.SIGTERM)
        elif ended_by != "none" and not killed:
            over = rss > 2 * mem_limit or out_size > 2 * out_limit or tmp_size > 2 * tmp_limit
            if over or now >= kill_at:
                _killpg(proc.pid, signal.SIGKILL)
                killed = True

    wall_seconds = time.monotonic() - start
    _killpg(proc.pid, signal.SIGKILL)  # stragglers of the process group
    for t in pumps:
        t.join(5)
    out_size = dir_size(output_dir)
    code = proc.returncode
    return Outcome(
        ended_by=ended_by,
        exit_code=code if code >= 0 else None,
        signal=-code if code < 0 else None,
        wall_seconds=wall_seconds,
        peak_rss_bytes=peak_rss,
        peak_tmp_bytes=max(peak_tmp, dir_size(tmp_dir)),
        output_bytes=out_size,
    )
