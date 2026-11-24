"""Every default, cap and guidance number of the dataset layer.

This is the only place these numbers are written. The recipe, the domain
directory check, the plan and generation read them from here, always as
``defaults.NAME`` at call time (never ``from .defaults import NAME``), so that
revising one is a one-line change and a test can override one with
``monkeypatch.setattr``. The format reference (``docs/formats.md`` in the
organizers' repo) renders its table of defaults and caps from this module.
"""

from __future__ import annotations

from ..subtracks import SUB_TRACKS as _ALL_SUB_TRACKS

# Recipe defaults -----------------------------------------------------------

TRACES_PER_PROBLEM = 10
"""Default ``traces_per_problem``: walks per dataset problem."""

MAX_TRACE_LENGTH = 50
"""Default ``max_trace_length``: the most actions in one walk."""

HIDE_RATE = 0.3
"""Default ``hide_rate`` (Partial)."""

FLIP_RATE = "auto"
"""Default ``flip_rate`` (Noisy): resolved from ``AUTO_FLIP_TARGET_FRACTION``."""

AUTO_FLIP_TARGET_FRACTION = 0.1
"""``auto`` flips this fraction of the mean number of true atoms per state."""

SUB_TRACKS = _ALL_SUB_TRACKS
"""Default ``sub_tracks``: every sub-track."""


def action_budget(traces_per_problem: int, problems: int, max_trace_length: int) -> int:
    """The default Online ``action_budget``: the fixed traces' total capacity.

    ``traces_per_problem × |problems| × max_trace_length``.
    """
    return traces_per_problem * problems * max_trace_length


# Caps ----------------------------------------------------------------------

CAP_MAX_TRACE_LENGTH = 200
"""The largest ``max_trace_length`` a recipe may set."""

CAP_ACTIONS_PER_DATASET = 20_000
"""The most actions one dataset may hold: number of traces × maximum length."""

CAP_DATASET_BYTES = 256 * 2**20
"""The most bytes one dataset directory may hold (256 MiB)."""

# Minimums ------------------------------------------------------------------

MIN_DATASET_PROBLEMS = 3
"""The fewest dataset problems a domain directory may list."""

MIN_HELDOUT_PROBLEMS = 1
"""The fewest held-out problems a domain directory may list."""

# Guidance (for REFERENCE-DOMAINS.md and the plan report; never enforced) ---

GUIDANCE_DATASET_PROBLEMS = 5
"""The suggested number of dataset problems per domain."""

GUIDANCE_HELDOUT_PROBLEMS = 10
"""The suggested number of held-out problems per domain."""

GUIDANCE_ATOM_POOL = 10_000
"""The suggested largest atom pool per domain."""
