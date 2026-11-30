"""The terminal dashboard's part of test_background.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import pytest
import test_background
from conftest import wait_until as until

from tabmancer import background as B
from tabmancer import bgjobs, sessions

cli = test_background.cli  # test_background.py's fixture


def test_jobs_is_none_without_the_cli(monkeypatch):
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: None)
    assert B.jobs() is None


async def test_the_dialog_stops_removes_and_cleans_up(fake_home, cli, monkeypatch):
    from tabmancer import app as app_module
    from tabmancer.app import SessionPicker

    opened = []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await until(pilot, lambda: bool(app.sessions))
        await pilot.press("B")
        await until(pilot, lambda: isinstance(app.screen, B.BackgroundDialog))
        dialog = app.screen
        assert dialog.current().id == "ask1"

        await pilot.press("x")  # it waits for an answer: a first press only asks
        assert cli == [] and dialog.armed == ("stop", "ask1")
        await pilot.press("x")
        await until(pilot, lambda: cli == [("stop", "ask1")])
        await until(pilot, lambda: not dialog.busy and not next(j for j in dialog.jobs if j.id == "ask1").running)

        await pilot.press("down")  # moving on drops a pending confirmation
        await pilot.press("d")
        assert dialog.armed is not None
        await pilot.press("up")
        assert dialog.armed is None

        cli.clear()
        await pilot.press("c", "c")  # every idle or stopped one: stopped first if it still runs
        await until(pilot, lambda: len(cli) == 4 and not dialog.busy)
        assert cli == [("stop", "idle1"), ("rm", "idle1"), ("rm", "ask1"), ("rm", "gone1")]
        await until(pilot, lambda: [job.id for job in dialog.jobs] == ["busy1"])

        await pilot.press("enter")  # attaches in a new tab
        await until(pilot, lambda: not isinstance(app.screen, B.BackgroundDialog))
        assert [launch.argv for launch in opened] == [["claude", "attach", "busy1"]]


def test_what_acts_on_a_job_is_bgjobs_alone():
    """A stand-in set on background for stop, remove or _run would not reach the CLI: they are not
    there, so setting one fails (the demo's and the tests' stand-ins go on bgjobs)."""
    assert not any(hasattr(B, name) for name in ("stop", "remove", "_run"))
    assert B.jobs is bgjobs.jobs and B.Job is bgjobs.Job  # what lists them is named there too
    with pytest.raises(AttributeError):
        pytest.MonkeyPatch().setattr(B, "_run", lambda *args: "")
