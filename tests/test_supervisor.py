"""The supervisor against small native fake entries with tiny limits."""

import os
import signal
import sys
import textwrap

import pytest

from ipc_dlt.limits import DEFAULTS
from ipc_dlt.supervisor import TRUNCATION_MARKER, supervise

MIB = 1024 * 1024


def run(tmp_path, code, start_marker=None, exclude_pid_file=None, **limits):
    out, scratch = tmp_path / "out", tmp_path / "scratch"
    out.mkdir()
    scratch.mkdir()
    merged = {**DEFAULTS, "wall_clock_seconds": 10, "sigterm_grace_seconds": 0.5, **limits}
    outcome = supervise(
        [sys.executable, "-c", textwrap.dedent(code)],
        merged,
        out,
        scratch,
        tmp_path / "stdout.log",
        tmp_path / "stderr.log",
        env={**os.environ, "OUT": str(out), "SCRATCH": str(scratch)},
        poll_seconds=0.05,
        start_marker=start_marker,
        exclude_pid_file=exclude_pid_file,
    )
    return outcome, out, scratch


def test_clean_exit(tmp_path):
    outcome, _, _ = run(tmp_path, "print('hi')")
    assert outcome.ended_by == "none"
    assert outcome.exit_code == 0 and outcome.signal is None
    assert (tmp_path / "stdout.log").read_text() == "hi\n"


def test_wall_clock(tmp_path):
    outcome, _, _ = run(tmp_path, "import time; time.sleep(30)", wall_clock_seconds=0.3)
    assert outcome.ended_by == "wall_clock"
    assert outcome.signal == signal.SIGTERM
    assert outcome.wall_seconds < 3


def test_sigterm_handler_keeps_final_model(tmp_path):
    code = """
        import os, signal, sys, time
        def bye(*a):
            open(os.environ['OUT'] + '/model.json', 'w').write('{}')
            sys.exit(0)
        signal.signal(signal.SIGTERM, bye)
        print('ready', flush=True)
        time.sleep(30)
    """
    outcome, out, _ = run(tmp_path, code, wall_clock_seconds=0.5)
    assert outcome.ended_by == "wall_clock"
    assert outcome.exit_code == 0
    assert (out / "model.json").read_text() == "{}"


def test_sigterm_ignored_is_killed_after_grace(tmp_path):
    code = """
        import signal, time
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        time.sleep(30)
    """
    outcome, _, _ = run(tmp_path, code, wall_clock_seconds=0.5, sigterm_grace_seconds=0.5)
    assert outcome.ended_by == "wall_clock"
    assert outcome.signal == signal.SIGKILL
    assert 0.9 < outcome.wall_seconds < 4


HOG = "x = bytearray(400 * 1024 * 1024); import time; time.sleep(30)"


def test_memory_alone(tmp_path):
    outcome, _, _ = run(tmp_path, HOG, memory_mib=100)
    assert outcome.ended_by == "memory"
    assert outcome.peak_rss_bytes > 100 * MIB


def test_memory_through_child(tmp_path):
    code = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {HOG!r}])"
    outcome, _, _ = run(tmp_path, code, memory_mib=100)
    assert outcome.ended_by == "memory"


def test_memory_past_double_is_killed_during_grace(tmp_path):
    code = f"""
        import signal
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        {HOG}
    """
    outcome, _, _ = run(tmp_path, code, memory_mib=100, sigterm_grace_seconds=20)
    assert outcome.ended_by == "memory"
    assert outcome.signal == signal.SIGKILL
    assert outcome.wall_seconds < 10


def test_output_quota(tmp_path):
    code = """
        import os, time
        open(os.environ['OUT'] + '/big', 'wb').write(b'x' * (2 * 1024 * 1024))
        time.sleep(30)
    """
    outcome, out, _ = run(tmp_path, code, output_quota_mib=1)
    assert outcome.ended_by == "output_quota"
    assert outcome.output_bytes >= 2 * MIB


def test_tmp_quota(tmp_path):
    code = """
        import os, time
        open(os.environ['SCRATCH'] + '/big', 'wb').write(b'x' * (2 * 1024 * 1024))
        time.sleep(30)
    """
    outcome, _, _ = run(tmp_path, code, tmp_quota_mib=1)
    assert outcome.ended_by == "tmp_quota"
    assert outcome.peak_tmp_bytes >= 2 * MIB


def test_stdout_flood_is_truncated_not_killed(tmp_path):
    code = """
        import sys
        sys.stdout.write('a' * (3 * 1024 * 1024))
        sys.stderr.write('err')
    """
    outcome, _, _ = run(tmp_path, code, log_cap_mib=1)
    assert outcome.ended_by == "none" and outcome.exit_code == 0
    log = (tmp_path / "stdout.log").read_bytes()
    assert log.endswith(TRUNCATION_MARKER)
    assert len(log) == MIB + len(TRUNCATION_MARKER)
    assert (tmp_path / "stderr.log").read_text() == "err"


def test_temp_file_mid_rename_remains(tmp_path):
    code = """
        import os, time
        open(os.environ['OUT'] + '/model.json.tmp', 'w').write('{')
        time.sleep(30)
    """
    outcome, out, _ = run(tmp_path, code, wall_clock_seconds=0.5)
    assert outcome.ended_by == "wall_clock"
    assert (out / "model.json.tmp").exists()
    assert not (out / "model.json").exists()


@pytest.mark.skipif(len(os.sched_getaffinity(0)) < 2, reason="needs 2 CPUs")
@pytest.mark.parametrize("cores", [1, 2])
def test_affinity_limited_to_cores(tmp_path, cores):
    run(tmp_path, "import os; print(len(os.sched_getaffinity(0)))", cores=cores)
    assert (tmp_path / "stdout.log").read_text().strip() == str(cores)


def test_the_wall_clock_starts_when_the_start_marker_appears(tmp_path):
    marker = tmp_path / "go"
    code = f"import time, pathlib; time.sleep(1.5); pathlib.Path({str(marker)!r}).touch(); time.sleep(0.5)"
    outcome, _, _ = run(tmp_path, code, start_marker=marker, wall_clock_seconds=1)
    assert outcome.ended_by == "none"
    assert 0.4 < outcome.wall_seconds < 1.2


def test_an_excluded_process_does_not_count_toward_memory(tmp_path):
    pidfile = tmp_path / "excluded.pid"
    code = f"""
        import subprocess, sys, time, pathlib
        hog = subprocess.Popen([sys.executable, "-c", {HOG!r}])
        pathlib.Path({str(pidfile)!r}).write_text(str(hog.pid))
        time.sleep(1.5)
        hog.kill()
    """
    outcome, _, _ = run(tmp_path, code, memory_mib=100, exclude_pid_file=pidfile)
    assert outcome.ended_by == "none"
    assert outcome.peak_rss_bytes < 100 * MIB
