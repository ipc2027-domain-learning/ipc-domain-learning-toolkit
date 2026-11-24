"""``regenerate_check``: prove that a bundle matches its domain directory and seed."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass, field
from os import PathLike
from pathlib import Path

from .. import canonical_json
from ..violations import Violation
from .bundle import GENERATION_JSON, GenerationRefused, generate, versions


@dataclass
class RegenerateReport:
    """What a regeneration found. ``ok`` means an exact match.

    ``violations`` are the inputs' own (domain directory, seed); when there are
    any, nothing was compared. ``versions`` maps a package to
    ``(bundle's version, current version)`` for each one that differs; report
    it before the file differences, since other versions may legitimately give
    other bytes.
    """

    violations: list[Violation] = field(default_factory=list)
    versions: dict[str, tuple[str | None, str | None]] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    differing: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (
            self.violations or self.versions or self.missing or self.extra or self.differing
        )

    def lines(self) -> list[str]:
        out = [
            f"version differs: {name}: bundle {old}, current {new}"
            for name, (old, new) in sorted(self.versions.items())
        ]
        out += [f"missing: {p}" for p in self.missing]
        out += [f"extra: {p}" for p in self.extra]
        out += [f"differs: {p}" for p in self.differing]
        return out or ["bundle matches"]

    def to_json(self) -> dict:
        return {
            "valid": self.ok,
            "violations": [v.to_dict() for v in self.violations],
            "versions": {k: list(v) for k, v in sorted(self.versions.items())},
            "missing": self.missing,
            "extra": self.extra,
            "differing": self.differing,
        }


def _files(root: Path) -> dict[str, Path]:
    return {
        p.relative_to(root).as_posix(): p
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _bundle_versions(bundle: Path) -> dict | None:
    data, _ = canonical_json.read(bundle / GENERATION_JSON)
    found = data.get("versions") if isinstance(data, dict) else None
    return found if isinstance(found, dict) else None


def regenerate_check(
    bundle: str | PathLike, domain_dir: str | PathLike, seed_file: str | PathLike
) -> RegenerateReport:
    """Regenerate into a temporary directory and compare every file's bytes.

    Raises ``GenerationRefused`` if ``bundle`` is not a directory. The
    temporary directory is always removed.
    """
    bundle = Path(bundle)
    if not bundle.is_dir():
        raise GenerationRefused(f"{bundle} is not a directory")
    tmp = Path(tempfile.mkdtemp(prefix=".regenerate."))
    try:
        fresh = tmp / "bundle"
        violations = generate(domain_dir, seed_file, fresh, continue_over_cap=True)
        if violations:
            return RegenerateReport(violations=violations)
        report = RegenerateReport()
        old, new = _bundle_versions(bundle), versions()
        if old is not None:
            for name in sorted(old.keys() | new.keys()):
                if old.get(name) != new.get(name):
                    report.versions[name] = (old.get(name), new.get(name))
        have, want = _files(bundle), _files(fresh)
        report.missing = sorted(want.keys() - have.keys())
        report.extra = sorted(have.keys() - want.keys())
        report.differing = sorted(
            p
            for p in want.keys() & have.keys()
            if want[p].read_bytes() != have[p].read_bytes()
        )
        return report
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
