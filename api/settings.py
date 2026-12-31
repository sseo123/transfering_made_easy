"""
settings.py  --  one place for the ASSIST download switch.

Until ASSIST grants permission, Transferly stays in saved-only mode: it
reads answers already stored on disk and never contacts assist.org.

One setting turns downloads on later:

    ASSIST_MODE=live

Leave it unset, or set ASSIST_MODE=saved-only, to keep the default.
ASSIST_MODE=sample serves the checked-in test fixtures, with an optional
delay, and still never contacts assist.org.
"""

import os

SAVED_ONLY = "saved-only"
LIVE = "live"
SAMPLE = "sample"

_LIVE_VALUES = {LIVE, "download", "downloads", "online"}
_SAMPLE_VALUES = {SAMPLE, "fixtures", "fixture"}


def assist_mode(environ=None):
    """Return saved-only, live, or sample. Unknown values stay saved-only."""
    env = os.environ if environ is None else environ
    raw = (env.get("ASSIST_MODE") or SAVED_ONLY).strip().lower()
    if raw in _LIVE_VALUES:
        return LIVE
    if raw in _SAMPLE_VALUES:
        return SAMPLE
    return SAVED_ONLY


def downloads_enabled(environ=None):
    """True only when ASSIST_MODE asks for live downloads."""
    return assist_mode(environ) == LIVE
