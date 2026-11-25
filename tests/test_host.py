import json
from types import SimpleNamespace

import pytest

from ipc_dlt import canonical_json
from ipc_dlt.host import probe_host
from ipc_dlt.limits import DEFAULTS
from test_cli import ipc_dlt


class FakeHost:
    """A host whose probes answer from a table; ``fail`` names what breaks."""

    def __init__(self, fail=(), apptainer_version="apptainer version 1.3.2", free=100_000):
        self.fail = set(fail)
        self.version = apptainer_version
        self.free = free

    def which(self, program):
        return None if program == "apptainer" and "apptainer" in self.fail else f"/usr/bin/{program}"

    def run(self, argv, timeout=30):
        if argv[0] == "apptainer":
            return SimpleNamespace(returncode=0, stdout=self.version + "\n", stderr="")
        name = "loopback" if "-c" in argv else "userns"
        if name in self.fail or "userns" in self.fail:
            return SimpleNamespace(returncode=1, stdout="", stderr="Operation not permitted")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    def free_mib(self, path):
        if "scratch" in self.fail and str(path) == "/scratch":
            return 10
        return self.free


def by_name(report):
    return {c["name"]: c for c in report["checks"]}


def test_all_pass():
    report = probe_host(DEFAULTS, host=FakeHost())
    assert report["valid"] is True
    assert [c["name"] for c in report["checks"]] == [
        "apptainer", "apptainer-version", "user-namespaces", "loopback", "tmp-space", "output-space",
    ]
    assert all(c["ok"] for c in report["checks"])
    assert report["free_mib"] == {"tmp": 100_000, "output": 100_000}


def test_missing_apptainer_is_reported_not_raised():
    report = probe_host(DEFAULTS, host=FakeHost(fail={"apptainer"}))
    checks = by_name(report)
    assert report["valid"] is False
    assert not checks["apptainer"]["ok"]
    assert not checks["apptainer-version"]["ok"]
    assert checks["user-namespaces"]["ok"]


def test_apptainer_must_be_1x():
    checks = by_name(probe_host(DEFAULTS, host=FakeHost(apptainer_version="apptainer version 2.0.0")))
    assert checks["apptainer"]["ok"]
    assert not checks["apptainer-version"]["ok"]
    assert "2.0.0" in checks["apptainer-version"]["message"]
    checks = by_name(probe_host(DEFAULTS, host=FakeHost(apptainer_version="garbage")))
    assert not checks["apptainer-version"]["ok"]


def test_user_namespace_failure_names_the_settings():
    checks = by_name(probe_host(DEFAULTS, host=FakeHost(fail={"userns"})))
    assert not checks["user-namespaces"]["ok"]
    fix = checks["user-namespaces"]["fix"]
    assert "kernel.unprivileged_userns_clone" in fix
    assert "apparmor_restrict_unprivileged_userns" in fix
    assert not checks["loopback"]["ok"]


def test_loopback_failure_alone():
    checks = by_name(probe_host(DEFAULTS, host=FakeHost(fail={"loopback"})))
    assert checks["user-namespaces"]["ok"]
    assert not checks["loopback"]["ok"]


def test_space_is_checked_against_the_quotas_and_free_space_reported():
    limits = {**DEFAULTS, "tmp_quota_mib": 500, "output_quota_mib": 64}
    report = probe_host(limits, host=FakeHost(free=100))
    checks = by_name(report)
    assert not checks["tmp-space"]["ok"]
    assert checks["output-space"]["ok"]
    assert report["free_mib"]["tmp"] == 100


def test_a_host_that_raises_does_not_crash_the_probe():
    class Broken(FakeHost):
        def run(self, argv, timeout=30):
            raise OSError("boom")

        def free_mib(self, path):
            raise OSError("boom")

    report = probe_host(DEFAULTS, host=Broken())
    assert report["valid"] is False
    assert all("ok" in c for c in report["checks"])


def test_check_host_json_shape_on_the_real_host():
    result = ipc_dlt("check-host", "--json")
    assert result.returncode in (0, 1)
    report = json.loads(result.stdout)
    assert report["valid"] == (result.returncode == 0)
    assert {"apptainer", "user-namespaces", "loopback", "tmp-space"} <= {
        c["name"] for c in report["checks"]
    }
    assert set(report["free_mib"]) == {"tmp", "output"}
    for c in report["checks"]:
        assert isinstance(c["ok"], bool) and c["message"]
        assert c["ok"] or c["fix"]


def test_check_host_text_and_limits_file(tmp_path):
    limits = tmp_path / "limits.json"
    limits.write_text(canonical_json.dumps({"format_version": 1, "tmp_quota_mib": 999999999}))
    result = ipc_dlt("check-host", "--limits", limits, cwd=tmp_path)
    assert result.returncode == 1
    assert "tmp-space" in result.stdout


def test_check_host_bad_limits_file_is_a_usage_error(tmp_path):
    assert ipc_dlt("check-host", "--limits", tmp_path / "missing.json").returncode == 2


@pytest.mark.apptainer
def test_real_host_passes():
    report = probe_host(DEFAULTS)
    if not report["valid"]:
        pytest.skip("host can't run the harness: " + "; ".join(
            c["message"] for c in report["checks"] if not c["ok"]))
    assert ipc_dlt("check-host").returncode == 0
