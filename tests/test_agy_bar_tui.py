"""The terminal dashboard's part of test_agy_bar.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import test_agy_bar
from conftest import workers_done
from test_agy_bar import read
from test_agy_picker import BOTH_OUT, HYDROGEN, NEON, TABLE

from tabmancer import agy, clis
from tabmancer.sessions import Exit, Session
from tabmancer.usage import Limit

usage = test_agy_bar.usage  # test_agy_picker.py's fixture, which here asks for
here = test_agy_bar.here  # test_agy_bar.py's fixture


async def test_the_top_bar_shows_agy_only_while_it_is_used_and_first_when_it_is_main(fake_home, here, monkeypatch):
    from tabmancer.app import SessionPicker

    read(here, TABLE)
    limits = [Limit("session", 30, None, "")]
    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 40)) as pilot:
        await pilot.pause(0.1)
        shown = lambda: str(app.topbar.query_one("#usage").content)
        assert not app.uses_agy()
        await workers_done(pilot, app, "usage")  # the mount's own reading
        app.refresh_usage()
        await workers_done(pilot, app, "usage")
        assert app.agy_bar == {}  # no agy session: agy's quota is not even read
        app.sessions["g"] = Session(session_id="g", path=None, cli="agy", model=NEON, exit=Exit.RUNNING)
        assert app.uses_agy()
        app.agy_bar = agy.bar_view()
        app.show_usage(limits)
        assert shown().startswith("session ") and "Antigravity week ▰▰▰▰▱▱▱▱ 46%" in shown()
        monkeypatch.setattr(clis, "main_cli", lambda: "agy")
        app.show_usage(limits)
        assert shown().startswith("Antigravity week ▰▰▰▰▱▱▱▱ 46%") and "   session " in shown()
        app.show_usage([])
        assert shown().startswith("Antigravity week ▰▰▰▰▱▱▱▱ 46%")
        assert HYDROGEN  # the chain the bar names, as test_agy_picker has it


async def test_bit_says_every_agy_model_is_out_once(fake_home, here, monkeypatch):
    from tabmancer.app import SessionPicker

    read(here, BOTH_OUT)
    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 40)) as pilot:
        await pilot.pause(0.1)
        said = []
        monkeypatch.setattr(app.mascot, "say", lambda text, colour="", seconds=4: said.append(text))
        app.agy_bar = agy.bar_view()
        app.show_usage([])
        app.show_usage([])  # the next reading: still out, said already
        assert said == [app.agy_bar["said"]]
        app.agy_bar = {}  # back (or no agy any more), then out again: said again
        app.show_usage([])
        app.agy_bar = agy.bar_view()
        app.show_usage([])
        assert len(said) == 2
