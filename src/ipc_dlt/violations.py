"""The violation value that every check returns."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Location:
    """Where a violation is: a file, plus a line or a JSON path."""

    file: str | None = None
    line: int | None = None
    json_path: str | None = None

    def to_dict(self) -> dict:
        return {k: v for k, v in vars(self).items() if v is not None}


@dataclass(frozen=True)
class Violation:
    """One broken rule.

    ``code`` is stable and part of the contract; ``message`` is for people and
    may change.
    """

    code: str
    message: str
    location: Location | None = None

    def to_dict(self) -> dict:
        d = {"code": self.code, "message": self.message}
        if self.location is not None:
            d["location"] = self.location.to_dict()
        return d
