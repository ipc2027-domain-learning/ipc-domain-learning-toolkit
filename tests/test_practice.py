"""The committed practice domains and bundles stay valid and reproducible."""

from pathlib import Path

import pytest

from ipc_dlt import check_domain_dir, regenerate_check

PRACTICE = Path(__file__).resolve().parent.parent / "practice"
SEED = PRACTICE / "seed.json"
DOMAINS = sorted(p.name for p in PRACTICE.iterdir() if (p / "recipe.json").is_file())


def test_the_practice_domains_are_found():
    assert {"blocksworld", "lamps", "gripper", "logistics", "ferry"} <= set(DOMAINS)


@pytest.mark.parametrize("name", DOMAINS)
def test_domain_directory_is_valid(name):
    assert check_domain_dir(PRACTICE / name) == []
    assert (PRACTICE / name / "SOURCE.md").is_file()


@pytest.mark.parametrize("name", DOMAINS)
def test_committed_bundle_regenerates_exactly(name):
    report = regenerate_check(PRACTICE / "bundles" / name, PRACTICE / name, SEED)
    assert report.violations == []
    assert report.ok, "\n".join(report.lines())
