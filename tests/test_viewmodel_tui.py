"""The terminal dashboard's part of test_viewmodel.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import json

import pytest
from conftest import wait_until
from teamworld import shop
from test_team_tree_tui import ready

from tabmancer import app as app_module
from tabmancer import engine
from tabmancer import viewmodel as VM
from tabmancer.app import TEAM_ROW, SessionPicker


def test_the_list_uses_the_view_models_words_and_colours():
    # The list's own tables are made from the view model's: one place says how a state reads.
    for status, (label, style) in app_module.STATUS_LABEL.items():
        assert (label, style) == (VM.STATUS[status][0], app_module.TONE[VM.STATUS[status][1]])
    assert app_module.LIVE_STATES["blocked"][:2] == ("needs you", app_module.TONE["your-turn!"])


async def test_the_whole_view_matches_the_list_and_goes_out_as_json(fake_home, tmp_path, monkeypatch):
    shop(fake_home, tmp_path, monkeypatch)
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await ready(pilot, app)
        view = app.view()
        data = json.loads(json.dumps(VM.to_json(view)))  # all of it goes out as JSON
        by_id = {s["id"]: s for s in data["sessions"]}
        assert {"lead-1", "api-1", "ui-1", "one", "two"} <= by_id.keys()
        assert by_id["lead-1"]["team"] == "shop" and by_id["lead-1"]["lead"] is True
        assert by_id["api-1"]["member"] == "api" and by_id["api-1"]["state"] == "working"
        assert by_id["ui-1"]["open"] is False and by_id["ui-1"]["team"] == "shop"  # a closed member
        assert by_id["two"]["team"] is None and by_id["two"]["state"] == "done"
        opened = next(g for g in data["groups"] if g["name"] == "open")
        assert opened["teams"] == ["shop"] and opened["sessions"] == ["one"]  # in no team
        (team,) = data["teams"]
        assert [m["name"] for m in team["members"]] == ["lead", "api", "ui"] and team["open"] == 2
        assert {"from": "lead", "to": "api", "count": 1} in team["wires"]
        assert team["latest"][-1]["text"] == "endpoint done"
        assert data["cards"]["open"] == {"waiting": 1, "working": 2}
        # the list says the same as the view, row by row (open ones animate, so closed ones here)
        app.toggle_folded("shop")  # the closed member shows under its team's row
        for sid in ("ui-1", "two"):
            assert app.table.get_cell(sid, "status").plain == by_id[sid]["label"]


async def test_actions_by_id_go_the_way_of_the_keys(fake_home, tmp_path, monkeypatch):
    shop(fake_home, tmp_path, monkeypatch)
    opened, focused, handed = [], [], []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    monkeypatch.setattr(app_module.focus, "focus_tab", lambda title: focused.append(title) or True)
    app = SessionPicker(days=14)
    monkeypatch.setattr(app, "hand_over", lambda session, how: handed.append((session.session_id, how)))
    async with app.run_test(size=(150, 44)) as pilot:
        await ready(pilot, app)
        assert app.act("open", "two") == "opening" and [launch.session_id for launch in opened] == ["two"]
        assert app.act("open", "two") == "already opening"  # as Enter twice
        assert app.act("focus", "api-1") == "going to its tab"
        assert app.act("focus", "two") == "not open"
        await pilot.pause(0.3)
        assert focused == ["shop-api"]
        assert app.act("handover", "two", how="transcript") == "handing over"
        await pilot.pause(0.1)
        assert handed == [("two", "transcript")]
        assert app.act("continue_at_reset", "two") == "not at a limit"
        with pytest.raises(KeyError):
            app.act("explode", "two")
        with pytest.raises(KeyError):
            app.act("open", "nobody")
        assert f"{TEAM_ROW}shop" in app.table.rows  # nothing changed the list's shape


async def test_the_dashboards_info_line_is_the_view_models(fake_home):
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await wait_until(pilot, lambda: app.sessions)
        app.card_filter, app.selected = "continue", {"two"}
        app.update_status()
        assert (app.bar_info, app.sub_title) == VM.info_words(2, 0, 14, card=("3", "TO CONTINUE"), selected=1)
        await pilot.press("l")
        await pilot.pause(0.1)
        assert app.live_mode and app.bar_info == ""
        assert app.sub_title == VM.live_words(list(app.sessions.values()), engine.LIVE_REFRESH_SECONDS)
