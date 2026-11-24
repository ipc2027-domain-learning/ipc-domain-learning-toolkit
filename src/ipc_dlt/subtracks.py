"""The sub-track tokens, as used in recipe names and ``dataset.json``."""

ONLINE = "online"
PARTIAL = "partial"
NOISY = "noisy"
ACTION_ONLY = "action-only"

SUB_TRACKS = (ONLINE, PARTIAL, NOISY, ACTION_ONLY)
"""Every sub-track token, in the order the spec lists them."""

FIXED_TRACE_SUB_TRACKS = (PARTIAL, NOISY, ACTION_ONLY)
"""Sub-tracks whose dataset carries ``traces/``."""
