"""The terminal dashboard's part of test_switch_over.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import pytest
import test_switch_over
from test_switch_over import exits

from tabmancer import cli

window = test_switch_over.window  # test_switch_over.py's fixture


@pytest.fixture
def no_terminal_dashboard(monkeypatch):
    """The terminal dashboard must not start: its picker and its demo fail the test if they do."""
    from tabmancer import app, demo

    class Picker:
        def __init__(self, *args, **kwargs):
            pytest.fail("the terminal dashboard started")

    monkeypatch.setattr(app, "SessionPicker", Picker)
    monkeypatch.setattr(demo, "run", lambda days=14: pytest.fail("the terminal demo started"))


@pytest.mark.parametrize(("argv", "asked"), [
    ([], (False, "", False, 14, False, "", "")),
    (["--days", "3", "--all"], (False, "", False, 3.0, True, "", "")),
    (["--tabs-window", "mine"], (False, "", False, 14, False, "mine", "")),
    (["--demo"], (False, "", True, 14, False, "", "")),
    (["live"], (False, "", False, 14, False, "", "live")),
    (["live", "--days", "2"], (False, "", False, 2.0, False, "", "live")),
    (["team", "watch", "shop"], (True, "shop", False, 14, False, "", "")),
    (["team", "watch"], (True, "", False, 14, False, "", "")),
])
def test_with_textual_too_the_dashboard_is_the_window(window, no_terminal_dashboard, capsys, argv, asked):
    assert cli.has_textual()  # this suite's Python has the terminal dashboard: it is passed over
    assert exits(argv) == 0 and window == [asked]
    err = capsys.readouterr().err
    if argv[:1] in (["live"], ["team"]):
        assert len(err.strip().splitlines()) == 1 and "--terminal" in err  # one line: what it is now
    else:
        assert err == ""


def test_terminal_is_the_terminal_dashboard(monkeypatch, window):
    from tabmancer import app, demo, sixel

    made = []

    class Picker:
        def __init__(self, days, include_all=False, live=False, tabs_window=""):
            made.append((days, include_all, live, tabs_window))

        def run(self):
            return None

    monkeypatch.setattr(app, "SessionPicker", Picker)
    monkeypatch.setattr(sixel, "probe", lambda: None)
    monkeypatch.setattr(demo, "run", lambda days=14: made.append(("demo", days)))
    watched = []
    monkeypatch.setattr(cli, "team_watch", lambda name, days, tabs_window="": watched.append((name, tabs_window)) or 0)
    cli.main(["--terminal"])
    cli.main(["--terminal", "--days", "3", "--all", "--tabs-window", "mine"])
    cli.main(["--terminal", "live"])
    cli.main(["--terminal", "--demo", "--days", "2"])
    assert exits(["--terminal", "--tabs-window", "mine", "team", "watch", "shop"]) == 0
    assert made == [(14, False, False, ""), (3.0, True, False, "mine"), (14, False, True, ""), ("demo", 2.0)]
    assert watched == [("shop", "mine")] and window == []  # the window never asked for
