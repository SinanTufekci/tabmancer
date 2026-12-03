"""The terminal dashboard's part of test_router.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import test_router
from conftest import box_has_focus
from conftest import wait_until as until

from tabmancer import app as app_module
from tabmancer import newsessions, router, summarize
from tabmancer.app import SessionPicker
from tabmancer.newsessions import NewSessions
from tabmancer.picks import Pick

agy_chain = test_router.agy_chain  # test_router.py's fixture
capped = test_router.capped  # test_router.py's fixture


async def open_dialog(pilot, app):
    await until(pilot, lambda: bool(app.sessions))
    await pilot.press("n")
    await until(pilot, lambda: isinstance(app.screen, NewSessions))
    await box_has_focus(pilot, app)
    return app.screen


async def test_the_n_dialog_takes_the_routers_pick_with_ctrl_r(fake_home, tmp_path, monkeypatch, capped):
    opened, asked = [], []
    monkeypatch.setattr(app_module, "open_tabs", lambda launches: opened.extend(launches) or [])
    monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180, effort="":
                        asked.append(prompt) or "Pick: sonnet medium 400k\nWhy: well-defined tests")
    folder = tmp_path / "api"
    folder.mkdir()
    monkeypatch.setattr(newsessions, "projects", lambda sessions: [newsessions.Project(str(folder))])
    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        dialog = await open_dialog(pilot, app)
        route = dialog.query_one("#new-route")
        assert dialog.query_one("#new-cap").value == "300k"  # the default cap, there to see and change
        assert "once there is a first message" in str(route.render())
        await pilot.press("space", "tab")  # tick the folder, to the first message
        await pilot.press("ctrl+r")  # too short to say anything yet
        assert not asked
        dialog.message.insert("write unit tests for the picks module")
        await pilot.press("ctrl+r")
        await until(pilot, lambda: dialog.pick() == Pick("sonnet", "medium", "400k"))
        assert len(asked) == 1 and "write unit tests for the picks module" in asked[0] and "api" in asked[0]
        assert "the router's pick" in str(route.render()) and "well-defined tests" in str(route.render())
        assert dialog.query_one(".hint").region.bottom <= 30  # the keys line still on a 120x30 screen
        await pilot.press("ctrl+s")
        await until(pilot, lambda: len(opened) == 1)
    assert opened[0].argv[-5:] == ["--effort", "medium", "--autocompact", "400k",
                                   "write unit tests for the picks module"]


async def test_the_n_dialog_asks_the_router_only_with_ctrl_r(fake_home, tmp_path, monkeypatch, capped):
    asked = []
    monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180, effort="":
                        asked.append(prompt) or "Pick: haiku low 200k\nWhy: a quick look")
    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        dialog = await open_dialog(pilot, app)
        route = dialog.query_one("#new-route")
        assert "first message" in str(route.render())  # what Ctrl+R needs, said before it is pressed
        assert "Ctrl+E improves it" in str(dialog.query_one("#message-card").border_subtitle)
        await pilot.press("tab")
        dialog.message.insert("what does the config file hold")
        await pilot.press("shift+tab")  # typed and left the box: still not asked
        await pilot.pause(0.3)
        assert not asked and dialog.pick() == Pick(cap="300k")
        assert "Ctrl+R" in str(route.render())
        await pilot.press("ctrl+r")
        await until(pilot, lambda: dialog.pick() == Pick("haiku", "low", "200k"))
        assert len(asked) == 1
        dialog.query_one("#new-model").pick("sonnet")  # changed after: the pick shows as a suggestion
        await pilot.pause(0.05)
        assert "Router suggests" in str(route.render())
        await pilot.press("ctrl+r")  # the answer is there already: taken at once, not asked again
        assert dialog.pick() == Pick("haiku", "low", "200k") and len(asked) == 1


async def test_a_router_not_reached_guesses_says_why_and_asks_again(fake_home, monkeypatch, capped):
    asked = []

    def fail(prompt, model, timeout=180, effort=""):
        asked.append(prompt)
        raise summarize.SummaryError("claude returned nothing.")

    monkeypatch.setattr(summarize, "ask", fail)
    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        dialog = await open_dialog(pilot, app)
        await pilot.press("tab")
        dialog.message.insert("refactor the session list")
        await pilot.press("ctrl+r")
        route = dialog.query_one("#new-route")
        await until(pilot, lambda: dialog.pick() == Pick("opus", "high", "300k"))  # the guess, in the rows
        shown = str(route.render())
        assert "guess (claude returned nothing" in shown and "asks the router again" in shown
        assert len(asked) == 1
        await pilot.press("ctrl+r")  # a guess is no answer: asked again, not taken again
        await until(pilot, lambda: len(asked) == 2)


async def test_a_late_claude_answer_does_not_land_while_agy_is_picked(fake_home, monkeypatch, capped, agy_chain):
    import threading

    release, asked = threading.Event(), []

    def slow(prompt, model, timeout=180, effort=""):
        asked.append(prompt)
        release.wait(5)
        return "Pick: haiku low 200k\nWhy: a look-up"

    monkeypatch.setattr(summarize, "ask", slow)
    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        dialog = await open_dialog(pilot, app)
        await pilot.press("tab")
        dialog.message.insert("what does the config file hold")
        await pilot.press("ctrl+r")  # Claude Code: asked, and slow
        await until(pilot, lambda: len(asked) == 1)
        dialog.cli = "agy"
        dialog.show_cli()
        await pilot.press("ctrl+r")  # agy for the same message: its own pick, not Claude's in waiting
        route = dialog.query_one("#new-route")
        await until(pilot, lambda: "gemini-4-hydrogen-high" in str(route.render()))
        release.set()  # Claude's answer comes now, for a CLI no longer picked
        await until(pilot, lambda: ("claude", dialog.route_key()) in dialog.routes)
        await pilot.pause(0.1)
        assert "gemini-4-hydrogen-high" in str(route.render()) and "haiku" not in str(route.render())
        dialog.cli = "claude"
        assert dialog.pick() == Pick(cap="300k")  # not taken into the Claude rows behind agy's back
        dialog.show_cli()
        await pilot.press("ctrl+r")  # back on Claude Code: its answer is there, taken without asking again
        assert dialog.pick() == Pick("haiku", "low", "200k") and len(asked) == 1


async def test_a_router_that_breaks_oddly_never_sticks_at_asking(fake_home, monkeypatch, capped):
    calls = []

    def broken(message, folders, cli="claude"):
        calls.append(cli)
        raise ValueError("something unforeseen")

    monkeypatch.setattr(router, "suggest", broken)
    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        dialog = await open_dialog(pilot, app)
        await pilot.press("tab")
        dialog.message.insert("refactor the session list")
        await pilot.press("ctrl+r")
        route = dialog.query_one("#new-route")
        await until(pilot, lambda: "something unforeseen" in str(route.render()))
        assert not dialog.routing and "asking" not in str(route.render())
        await pilot.press("ctrl+r")  # not stuck: asked again
        await until(pilot, lambda: len(calls) == 2)


async def test_the_n_dialog_says_the_agy_pick_and_leaves_the_rows(fake_home, monkeypatch, capped, agy_chain):
    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        dialog = await open_dialog(pilot, app)
        await pilot.press("tab")
        dialog.message.insert("refactor the session list")
        dialog.cli = "agy"
        dialog.show_cli()
        await pilot.press("ctrl+r")
        route = dialog.query_one("#new-route")
        await until(pilot, lambda: "gemini-4-hydrogen-high" in str(route.render()))
        assert "Hydrogen while its quota lasts" in str(route.render()) and "takes it" not in str(route.render())
        dialog.cli = "claude"  # back to Claude Code: the Claude rows were never touched
        assert dialog.pick() == Pick(cap="300k")


async def test_with_no_agy_model_to_give_the_n_dialog_says_so_and_picks_none(fake_home, monkeypatch, capped,
                                                                              agy_chain):
    agy_chain["pick"] = ("", "Neon and Hydrogen out of quota until 14:00")
    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 30)) as pilot:
        dialog = await open_dialog(pilot, app)
        await pilot.press("tab")
        dialog.message.insert("refactor the session list")
        dialog.cli = "agy"
        dialog.show_cli()
        row = dialog.query_one("#new-agy-model")
        before = row.value
        await pilot.press("ctrl+r")
        route = dialog.query_one("#new-route")
        await until(pilot, lambda: "out of quota" in str(route.render()))
        shown = " ".join(str(route.render()).split())
        assert "no Antigravity model now: pick one or wait" in shown
        assert row.value == before  # no model put in its place, silently or not
