"""The terminal dashboard's part of test_agy_picker.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import pytest
import test_agy_picker
from conftest import box_has_focus
from conftest import wait_until as until
from test_agy_picker import ARGON, BOTH_OUT, HYDROGEN, NEON, TABLE, neon_out

from tabmancer import agy, newforms, router
from tabmancer.app import SessionPicker
from tabmancer.newsessions import NewSessions
from tabmancer.picks import Pick

usage = test_agy_picker.usage  # test_agy_picker.py's fixture


async def open_dialog(pilot, app):
    await until(pilot, lambda: bool(app.sessions))
    await pilot.press("n")
    await until(pilot, lambda: isinstance(app.screen, NewSessions))
    await box_has_focus(pilot, app)
    return app.screen


async def test_the_agy_model_row_holds_the_chain_and_no_claude(fake_home, usage):
    usage["table"] = TABLE
    neon_out()
    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        dialog = await open_dialog(pilot, app)
        claude_row, agy_row = dialog.query_one("#new-model"), dialog.query_one("#new-agy-model")
        assert claude_row.display and not agy_row.display
        dialog.cli = "agy"
        dialog.show_cli()
        assert agy_row.display and not claude_row.display
        assert agy_row.words == [newforms.AGY_CHAIN, NEON, HYDROGEN]
        assert not any(agy.is_claude(word) for word in agy_row.words)
        await until(pilot, lambda: dialog.pick() == Pick(HYDROGEN))  # the quota read: Neon is out
        assert usage["asked"] == 1
        words = str(dialog.query_one("#new-pick-words").render())
        assert words.startswith("Neon while its quota lasts, then Hydrogen; both out: you pick one or wait.")
        assert "Now: Hydrogen" in words and "Neon out of quota" in words

        agy_row.pick(HYDROGEN)  # picked by hand: kept
        assert dialog.pick() == Pick(HYDROGEN)
        launch, = newforms.launches(["C:/work/demo"], "agy", None, dialog.pick())
        assert launch.argv[:3] == ["agy", "--model", HYDROGEN]
        await until(pilot, lambda: "Hydrogen (High), when Neon is out of quota" in str(dialog.query_one("#new-pick-words").render()))

        dialog.take(router.Route(Pick(HYDROGEN), "Neon out: Hydrogen next", cli="agy"))
        assert agy_row.value == newforms.AGY_CHAIN  # what the chain picks now: it keeps following the quota
        assert dialog.pick() == Pick(HYDROGEN)
        assert dialog.taken(router.Route(Pick(HYDROGEN), "", cli="agy"))

        dialog.take(router.Route(Pick(NEON), "Neon while its quota lasts", cli="agy"))  # an older answer
        assert agy_row.value == NEON
        assert dialog.pick() == Pick(HYDROGEN)  # Neon asked for, but out: the chain goes on

        dialog.take(router.Route(Pick(ARGON), "an old router", cli="agy"))  # not in the chain: not taken
        assert agy_row.value == NEON

        dialog.cli = "claude"
        dialog.show_cli()
        assert claude_row.display and not agy_row.display
        assert dialog.pick().model == ""  # Claude Code's row never touched


async def test_quota_is_read_once_a_dialog(fake_home, usage):
    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        dialog = await open_dialog(pilot, app)
        for cli in ("agy", "claude", "agy"):
            dialog.cli = cli
            dialog.show_cli()
        await pilot.pause(0.2)
        assert usage["asked"] == 1
        assert dialog.pick() == Pick(NEON)  # nothing read: the chain's first


async def test_both_out_the_dialog_says_so_and_opens_nothing(fake_home, usage):
    """No model put in their place: the row says why, and the launch refuses rather than run another."""
    usage["table"] = BOTH_OUT
    app = SessionPicker(days=14)
    async with app.run_test(size=(120, 30)) as pilot:
        dialog = await open_dialog(pilot, app)
        dialog.cli = "agy"
        dialog.show_cli()
        await until(pilot, lambda: "Now: none" in str(dialog.query_one("#new-pick-words").render()))
        words = str(dialog.query_one("#new-pick-words").render())
        assert "Now: none, Neon and Hydrogen out until" in words and words.endswith("pick one or wait.")
        assert dialog.pick() == Pick("")
        launch, = newforms.launches(["C:/work/demo"], "agy", None, dialog.pick())
        with pytest.raises(agy.NoModel):
            launch.argv  # noqa: B018 - what open_tabs builds first: the tab is not opened
        dialog.query_one("#new-agy-model").pick(HYDROGEN)  # named: the chain goes on from it, out too
        assert dialog.pick() == Pick("")
