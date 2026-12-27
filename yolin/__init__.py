"""Yolin: narrated, animated videos from a storyboard."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ROOT / "runtime"


class YolinError(Exception):
    """A problem the user can fix. The message is shown without a traceback."""
