"""The host probe: can this machine run the learner harness?

``probe_host`` is the one function behind ``ipc-dlt check-host``; ``run`` calls
it too, so the two can never disagree. It never raises: each failed check says
what to change. The machine is reached through a ``Host`` (``which``, ``run``,
``free_mib``) so tests can fake it.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

from .limits import DEFAULTS

USERNS_FIX = (
    "enable unprivileged user namespaces: set the sysctl kernel.unprivileged_userns_clone=1 "
    "(Debian), raise user.max_user_namespaces above 0, and on Ubuntu 23.10+ set "
    "kernel.apparmor_restrict_unprivileged_userns=0 (or add an AppArmor profile for unshare)"
)

# Run inside the namespace to bring lo up; shared with ``run``.
LO_UP_SCRIPT = r"""
import fcntl, socket, struct
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
flags = struct.unpack("16sH", fcntl.ioctl(s, 0x8913, struct.pack("16sH", b"lo", 0))[:18])[1]
fcntl.ioctl(s, 0x8914, struct.pack("16sH", b"lo", flags | 1))
"""
# ... then connect to a server on it.
LOOPBACK_SCRIPT = LO_UP_SCRIPT + r"""
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
cli = socket.create_connection(srv.getsockname(), timeout=5)
conn, _ = srv.accept(); cli.sendall(b"x"); assert conn.recv(1) == b"x"
"""
UNSHARE = ["unshare", "--user", "--map-root-user", "--net"]


class SystemHost:
    """The real machine."""

    def which(self, program):
        return shutil.which(program)

    def run(self, argv, timeout=30):
        return subprocess.run(
            argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL
        )

    def free_mib(self, path):
        return shutil.disk_usage(path).free // (1024 * 1024)


def _check(name, ok, message, fix=None):
    return {"name": name, "ok": ok, "message": message, "fix": None if ok else fix}


def _guard(name, fix, fn):
    try:
        return fn()
    except Exception as e:  # a probe reports; it never crashes
        return _check(name, False, f"probe failed: {e}", fix)


def probe_host(
    limits: Mapping[str, int] = DEFAULTS,
    *,
    host=None,
    tmp_dir: str | Path | None = None,
    output_dir: str | Path = ".",
) -> dict:
    """Probe the host against ``limits``; return ``{valid, violations, checks, free_mib}``."""
    host = host or SystemHost()
    tmp_dir = tmp_dir or tempfile.gettempdir()
    checks: list[dict] = []

    install_fix = "install Apptainer 1.x (https://apptainer.org/docs/admin/main/installation.html)"
    path = host.which("apptainer")

    def installed():
        if path is None:
            return _check("apptainer", False, "apptainer is not installed", install_fix)
        return _check("apptainer", True, f"apptainer found at {path}")

    def version():
        if path is None:
            return _check("apptainer-version", False, "no apptainer to ask for a version", install_fix)
        out = host.run(["apptainer", "--version"])
        m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", out.stdout or "")
        if out.returncode != 0 or not m:
            return _check("apptainer-version", False, "can't read the apptainer version", install_fix)
        text = m.group(0)
        if m.group(1) != "1":
            return _check(
                "apptainer-version", False, f"apptainer {text} is not 1.x",
                "install Apptainer 1.x; the harness is built for that series",
            )
        return _check("apptainer-version", True, f"apptainer {text}")

    def userns():
        if host.which("unshare") is None:
            return _check("user-namespaces", False, "unshare is not installed", "install util-linux")
        out = host.run([*UNSHARE, "true"])
        if out.returncode != 0:
            detail = (out.stderr or "").strip()
            return _check("user-namespaces", False,
                          f"can't open a user+network namespace: {detail}", USERNS_FIX)
        return _check("user-namespaces", True, "unprivileged user+network namespaces work")

    def loopback():
        ns = checks[-1]
        fix = "fix the user-namespace check first" if not ns["ok"] else (
            "the namespace's loopback isn't usable; check for a restrictive seccomp or LSM policy")
        if not ns["ok"]:
            return _check("loopback", False, "not tried: no namespace", fix)
        out = host.run([*UNSHARE, sys.executable, "-c", LOOPBACK_SCRIPT])
        if out.returncode != 0:
            tail = ((out.stderr or "").strip().splitlines() or ["no output"])[-1]
            return _check("loopback", False, f"loopback in the namespace failed: {tail}", fix)
        return _check("loopback", True, "a server in the namespace is reachable over 127.0.0.1")

    free: dict[str, int | None] = {}

    def space(label, where, quota_key):
        name = f"{label}-space"

        def probe():
            mib = host.free_mib(where)
            free[label] = mib
            need = limits[quota_key]
            if mib < need:
                return _check(name, False, f"{mib} MiB free in {where}, {quota_key} is {need} MiB",
                              f"free up space in {where} or lower {quota_key} in the limits file")
            return _check(name, True, f"{mib} MiB free in {where} (needs {need} MiB)")

        free.setdefault(label, None)
        return probe

    steps = [
        ("apptainer", install_fix, installed),
        ("apptainer-version", install_fix, version),
        ("user-namespaces", USERNS_FIX, userns),
        ("loopback", USERNS_FIX, loopback),
        ("tmp-space", "free up space", space("tmp", tmp_dir, "tmp_quota_mib")),
        ("output-space", "free up space", space("output", output_dir, "output_quota_mib")),
    ]
    for name, fix, fn in steps:
        checks.append(_guard(name, fix, fn))
    return {
        "valid": all(c["ok"] for c in checks),
        "violations": [],
        "checks": checks,
        "free_mib": free,
    }
