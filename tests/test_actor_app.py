"""G4 in the dashboard: of two dashboards one acts (actor.py), the other watches and takes over when
the first is gone; a queued handover is handed over once, whichever window queued it."""

from __future__ import annotations

import os

from tabmancer import actor


def test_two_real_dashboards_never_both_hold_it(tmp_path):
    """The seam itself: a second process sees this one's lock as held."""
    import subprocess
    import sys

    assert actor.claim()
    script = "from tabmancer import actor; print(actor.claim())"
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=60, check=False,
                         env={**os.environ}).stdout.strip()
    assert out == "False"
    actor.release()
