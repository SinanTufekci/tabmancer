"""Tests for the unified desktop New session / New team dialog (desktop/unifiednew.py).

Offscreen Qt tests covering Session mode, Team mode, mode switching, multi-line prompt keeping Enter
as a newline, quick blank launch, cross-CLI Ctrl+R routing (Single / New team / Add to / Has it),
Ctrl+E improve, and all preserved Team features.
"""

from __future__ import annotations

import importlib
import json
import os
import threading
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid
from test_desktop_handover import until

from tabmancer import accounts, agy, clis, improve, picks, teamforms, teams, unirouter, usage
from tabmancer.desktop import look, newsession, unifiednew
from tabmancer.newforms import Note, Project
from tabmancer.sessions import folder_key
from tabmancer.teamforms import JoinTeam, TellTeam

MAIN = threading.main_thread()
CTRL = Qt.KeyboardModifier.ControlModifier
NEON, HYDROGEN = agy.DEFAULT_CHAIN


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    clis.set_enabled(["claude", "agy", "codex"])
    monkeypatch.setattr(agy, "installed", lambda: True)
    shop, api = tmp_path / "shop", tmp_path / "api"
    shop.mkdir()
    api.mkdir()
    now = datetime.now()
    kept = SimpleNamespace(
        found=[
            Project(str(shop), 4, now - timedelta(hours=1)),
            Project(str(api), 2, now - timedelta(days=1), {"agy", "codex"}),
        ],
        shop=str(shop),
        api=str(api),
        routed=[],
        improves=[],
        quotas=[],
        gate=None,
        plan=unirouter.Plan(
            kind=unirouter.NEW_TEAM,
            why="API, UI and review can run in parallel",
            team_name="checkout-flow",
            lines=("lead: coordinates checkout @opus @high\n"
                   "api: payment endpoints [src/api] @sonnet @medium\n"
                   "ui: payment screens [src/ui] @agy\n"
                   "review: checks diffs @codex @gpt-5.4"),
            count=3,
            lead=True,
        ),
        failing="",
        better="Add Stripe checkout with API endpoints, UI screens, and end-to-end tests.",
        asks=(),
    )

    def wait():
        if kept.gate is not None:
            assert kept.gate.wait(10)

    def suggest_plan(goal, folders, working=None, taken=None, enabled_clis=None, refresh_agy=True):
        kept.routed.append((goal, list(folders), list(working or []), threading.current_thread()))
        wait()
        if kept.failing:
            raise OSError(kept.failing)
        return kept.plan

    def better(text, folders, team=False):
        kept.improves.append((text, list(folders), threading.current_thread(), team))
        wait()
        return improve.Better(kept.better or text, kept.asks)

    def refresh_quota(timeout=25, now=None):
        kept.quotas.append(threading.current_thread())
        return True

    def resolve(model="", usage=None, now=None):
        return (model if model in agy.DEFAULT_CHAIN else NEON), ""

    monkeypatch.setattr(unirouter, "suggest_plan", suggest_plan)
    monkeypatch.setattr(improve, "better", better)
    monkeypatch.setattr(agy, "refresh_quota", refresh_quota)
    monkeypatch.setattr(agy, "resolve", resolve)
    return kept


@pytest.fixture
def opened(qapp, world):
    parent = QWidget()
    parent.resize(1500, 920)
    parent.show()
    asker = newsession.Asker(parent)
    sessions_out: list = []
    teams_out: list = []

    def make(mode=unifiednew.SESSION_MODE, ticked=frozenset(), working=(), taken=frozenset(), folder="", drafts=None):
        dialog = unifiednew.UnifiedNewDialog(
            parent, world.found, set(ticked), set(taken), list(working), asker, "#00b4d8",
            initial_mode=mode, initial_folder=folder, drafts=drafts,
        )
        dialog.session_requested.connect(sessions_out.append)
        dialog.team_made.connect(teams_out.append)
        dialog.open()
        qapp.processEvents()
        return dialog

    yield SimpleNamespace(make=make, sessions=sessions_out, teams=teams_out, asker=asker)
    if world.gate is not None:
        world.gate.set()
    asker.settle()
    qapp.processEvents()
    parent.close()
    parent.deleteLater()
    qapp.processEvents()


def foot(dialog) -> str:
    """What the foot says opens, or is still needed."""
    return text_of(dialog.now)


def noted(dialog) -> str:
    """The note in the foot's second line, '' for none."""
    assert dialog.noted is None or dialog.keys.text() == dialog.noted.words
    return dialog.noted.words if dialog.noted is not None else ""


def text_of(widget) -> str:
    doc = QTextDocument()
    doc.setHtml(widget.text())
    return doc.toPlainText().replace("\xa0", " ")


def closed(dialog) -> bool:
    return not isValid(dialog) or not dialog.isVisible()


def key(widget, which, modifier=Qt.KeyboardModifier.NoModifier) -> None:
    QTest.keyClick(widget, which, modifier)
    QApplication.processEvents()


def test_session_mode_keeps_multiline_prompt_as_one_session_and_supports_multi_project(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop), folder_key(world.api)})
    assert dialog.mode == unifiednew.SESSION_MODE
    assert dialog.card.isVisible() and not dialog.stage.isVisible()
    dialog.prompt.setFocus()
    QTest.keyClicks(dialog.prompt, "Line one")
    key(dialog.prompt, Qt.Key.Key_Return)
    QTest.keyClicks(dialog.prompt, "Line two")
    assert opened.sessions == [] and dialog.prompt.toPlainText() == "Line one\nLine two"
    assert "Opens 2 tabs, one a project" in foot(dialog) and "shop, api" in foot(dialog)
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert len(opened.sessions) == 1
    req = opened.sessions[0]
    assert req.folders == [world.shop, world.api] and req.prompt == "Line one\nLine two"
    launches = unifiednew.build_launches(req)
    assert len(launches) == 2 and all(item.prompt == "Line one\nLine two" for item in launches)
    assert closed(dialog)


def test_quick_blank_launch_with_enter_in_folder_list(qapp, world, opened):
    dialog = opened.make()
    dialog.folders.setFocus()
    dialog.folders.setCurrentRow(1)
    key(dialog.folders, Qt.Key.Key_Return)
    assert len(opened.sessions) == 1 and opened.sessions[0].folders == [world.api] and opened.sessions[0].prompt == ""


def test_switching_to_team_mode_keeps_one_project_and_ctrl_o_changes_meaning(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop), folder_key(world.api)})
    key(dialog.folders, Qt.Key.Key_O, CTRL)  # Session mode: cycles CLI to codex
    assert dialog.session_form.cli == "codex"
    key(dialog.folders, Qt.Key.Key_O, CTRL)  # cycles CLI to agy
    assert dialog.session_form.cli == "agy"
    key(dialog.folders, Qt.Key.Key_M, CTRL)  # toggles to Team mode
    assert dialog.mode == unifiednew.TEAM_MODE
    assert len(dialog.session_form.ticked) == 1 and dialog.primary_folder() == world.shop
    assert dialog.stage.isVisible() and not dialog.card.isVisible()
    key(dialog.team_name, Qt.Key.Key_O, CTRL)  # Team mode: toggles worktrees
    assert dialog.team_form.worktrees and dialog.stage.worktrees.on


def test_router_can_switch_from_session_to_mixed_team_with_auto_name(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("Build Stripe checkout with backend, frontend and review")
    world.gate = threading.Event()
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: world.routed)
    assert world.routed[0][3] is not MAIN
    assert dialog.goal.told.isVisible() and "Tabmancer reads it" in dialog.goal.told.text()
    world.gate.set()
    until(qapp, lambda: not dialog.routing)
    assert dialog.mode == unifiednew.TEAM_MODE
    assert dialog.team_name.text() == "checkout-flow"
    assert [(c.member.name, c.member.cli, c.model) for c in dialog.crew.cards] == [
        ("lead", "claude", "opus"), ("api", "claude", "sonnet"), ("ui", "agy", "Neon (High)"),
        ("review", "codex", "gpt-5.4")]
    assert "A lead and 3 members. API, UI and review can run in parallel." in dialog.goal.told.text()
    assert "Opens 4 tabs in shop" in foot(dialog)  # the lead's counted in
    key(dialog.team_name, Qt.Key.Key_S, CTRL)
    assert len(opened.teams) == 1 and isinstance(opened.teams[0], teams.Team)
    created = opened.teams[0]
    assert created.name == "checkout-flow" and Path(created.cwd) == Path(world.shop).resolve()
    assert {m.cli for m in created.members} == {"claude", "agy", "codex"}


def test_router_can_switch_from_team_to_single_codex_session(qapp, world, opened):
    world.plan = unirouter.Plan(
        kind=unirouter.SINGLE,
        why="Small standalone task; Codex has plenty of quota",
        cli="codex",
        pick=picks.Pick("gpt-5.4"),
    )
    dialog = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop)
    dialog.prompt.setPlainText("Refactor the CLI argument parser cleanly")
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: not dialog.routing and dialog.mode == unifiednew.SESSION_MODE)
    assert dialog.session_form.cli == "codex"
    assert dialog.session_pick() == picks.Pick("gpt-5.4")
    assert "One session: Codex · gpt-5.4." in dialog.goal.told.text()
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert len(opened.sessions) == 1
    assert opened.sessions[0].cli == "codex" and opened.sessions[0].pick == picks.Pick("gpt-5.4")


def test_router_add_to_and_has_it_active_team_and_ctrl_n_resets(qapp, world, opened):
    shop_team = teams.new_team("shop", world.shop, "Storefront",
                               teams.parse_members("lead: lead\napi: api", lead_ok=True))
    world.plan = unirouter.Plan(
        kind=unirouter.ADD_TO,
        why="Adds QA coverage to active shop team",
        lines="tests: checkout tests [tests] @agy",
        count=1,
        team="shop",
        to="shop-lead",
        message="Tests joins for checkout.",
    )
    dialog = opened.make(mode=unifiednew.SESSION_MODE, ticked={folder_key(world.shop)},
                         working=[(shop_team, {"lead", "api"})])
    assert "shop (2 open) at work here" in dialog.goal.aside[0]
    dialog.prompt.setPlainText("Add end-to-end checkout tests for shop")
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: not dialog.routing)
    assert dialog.mode == unifiednew.TEAM_MODE and dialog.team_form.toward is not None
    assert [c.member.name for c in dialog.crew.cards] == ["tests"] and "Adds 1 to shop" in foot(dialog)
    assert dialog.submit_btn.text() == "Add them" and not dialog.team_name.isVisible()
    assert "Tests joins for checkout." in dialog.stage.how.text()  # what its lead is told
    key(dialog.crew.cards[0], Qt.Key.Key_S, CTRL)
    assert len(opened.teams) == 1 and isinstance(opened.teams[0], JoinTeam)

    # HAS_IT + Ctrl+N leaves toward
    world.plan = unirouter.Plan(kind=unirouter.HAS_IT, why="Already covered", team="shop",
                                to="shop-lead", message="Handle refunds too")
    dialog2 = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop, working=[(shop_team, {"lead", "api"})])
    dialog2.prompt.setPlainText("Handle Stripe refund webhooks in shop")
    key(dialog2.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: not dialog2.routing)
    assert dialog2.team_form.toward is not None and dialog2.members.isVisible()  # a message is words, not cards
    assert dialog2.members.toPlainText() == "Handle refunds too" and "Sends it to shop-lead" in foot(dialog2)
    key(dialog2.members, Qt.Key.Key_N, CTRL)
    assert dialog2.team_form.toward is None and dialog2.crew.isVisible() and not dialog2.members.isVisible()
    dialog2.reject()
    qapp.processEvents()
    assert not isinstance(opened.teams[-1], TellTeam)


def test_ctrl_e_improves_prompt_off_thread_and_ctrl_z_reverts(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("stripe checkout + tests")
    world.gate = threading.Event()
    key(dialog.prompt, Qt.Key.Key_E, CTRL)
    until(qapp, lambda: world.improves)
    assert world.improves[0][2] is not MAIN and dialog.prompt.isReadOnly()
    world.gate.set()
    until(qapp, lambda: dialog.prompt.toPlainText() == world.better)
    assert not dialog.prompt.isReadOnly()
    dialog.prompt.undo()
    assert dialog.prompt.toPlainText() == "stripe checkout + tests"


def test_team_features_preserved_presets_lead_decides_background_and_role_dialog(qapp, world, opened):
    dialog = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop)
    dialog.set_team_name("checkout", auto=False)
    dialog.prompt.setPlainText("Add Stripe checkout with tests")
    while dialog.team_form.picked() != teams.DECIDE:
        key(dialog.team_name, Qt.Key.Key_T, CTRL)
    assert dialog.crew.later.isVisible() and dialog.members.toPlainText() == teamforms.LEAD_LINE
    key(dialog.crew.later, Qt.Key.Key_3)
    assert dialog.most == 3
    key(dialog.team_name, Qt.Key.Key_B, CTRL)
    assert dialog.team_form.background
    key(dialog.crew.cards[0], Qt.Key.Key_G, CTRL)
    roles = [w for w in qapp.topLevelWidgets() if isinstance(w, unifiednew.RoleDialog) and w.isVisible()]
    assert roles
    for role_dlg in roles:
        role_dlg.reject()
    qapp.processEvents()
    dialog.activateWindow()
    dialog.team_name.setFocus()
    qapp.processEvents()
    key(dialog.team_name, Qt.Key.Key_S, CTRL)
    assert len(opened.teams) == 1 and opened.teams[0].decide == 3 and opened.teams[0].background


def test_agy_model_discovery_and_effort_selector_in_unified_dialog(qapp, world, opened, monkeypatch):
    monkeypatch.setattr(agy, "_last_models_read", None)
    monkeypatch.setattr(agy, "_run_models", lambda timeout: (
        "Fetching available models...\n"
        "gemini-4-neon-high\tGemini 4 Neon (High)\n"
        "gemini-4-neon-xhigh\tGemini 4 Neon (XHigh)\n"
        "gemini-4-neon-medium\tGemini 4 Neon (Medium)\n"
        "gemini-4-neon-low\tGemini 4 Neon (Low)\n"
        "gemini-4-carbon-high\tGemini 4 Carbon (High)\n"
        "gemini-4-carbon-medium\tGemini 4 Carbon (Medium)\n"
        "gemini-4-carbon-low\tGemini 4 Carbon (Low)\n"
        "gemini-4-hydrogen-high\tGemini 4 Hydrogen (High)\n"
        "gemini-4-hydrogen-low\tGemini 4 Hydrogen (Low)\n"
        "claude-opus-5-5-high\tClaude Opus 5.5 (High)\n"
    ))
    monkeypatch.setattr(agy, "resolve", lambda model="", usage=None, now=None: (model or NEON, ""))
    assert agy.refresh_models()

    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.cli_picked("agy")
    qapp.processEvents()
    assert dialog.card.shown_rows() == ["cli", "agy-model", "agy-effort"]
    assert dialog.rows["agy-model"].words == ["chain", "gemini-4-neon", "gemini-4-hydrogen", "gemini-4-carbon"]
    assert not any(agy.is_claude(w) for w in dialog.rows["agy-model"].words)
    assert "auto (High)" in dialog.rows["agy-effort"].labels.values()
    assert dialog.rows["agy-effort"].about[0] == "Now: Neon (High)"

    # Picking Carbon switches effort row to Carbon's own tiers (no XHigh)
    dialog.rows["agy-model"].pick("gemini-4-carbon")
    qapp.processEvents()
    assert dialog.rows["agy-effort"].words == ["low", "medium", "high"]
    dialog.rows["agy-effort"].pick("medium")
    qapp.processEvents()
    assert dialog.session_pick() == picks.Pick("gemini-4-carbon-medium")
    assert dialog.rows["agy-effort"].about[0] == "Now: Carbon (Medium)"
    assert dialog.rows["agy-model"].about[0] == "Carbon (Medium)"

    # Picking chain + xhigh uses Neon XHigh
    dialog.rows["agy-model"].pick("chain")
    qapp.processEvents()
    dialog.rows["agy-effort"].pick("xhigh")
    qapp.processEvents()
    assert dialog.session_pick() == picks.Pick("gemini-4-neon-xhigh")
    assert dialog.rows["agy-effort"].about[0] == "Now: Neon (XHigh)"


def test_stale_route_discarded_when_prompt_changes_and_fallback_banner_shown(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("Build Stripe checkout with backend, frontend and review")
    world.gate = threading.Event()
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: world.routed)
    # User edits prompt while router is in flight -> cancels pending route
    dialog.prompt.setPlainText("Fix one small typo in docs")
    assert not dialog.routing and not dialog.goal.told.isVisible()
    world.gate.set()
    opened.asker.settle()
    qapp.processEvents()
    assert dialog.mode == unifiednew.SESSION_MODE  # stale NEW_TEAM plan was NOT applied

    # Fallback (guessed) plan displays clearly in amber and resets stale Claude pills
    dialog.rows["model"].pick("opus")
    dialog.rows["effort"].pick("max")
    world.plan = unirouter.Plan(
        kind=unirouter.SINGLE,
        why="Fallback (timed out): focused task fits a single Claude Code session",
        cli="claude",
        pick=picks.Pick("haiku", "", "200k"),
        guessed=True,
    )
    world.gate = None
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: not dialog.routing and dialog.last_plan is not None)
    assert dialog.rows["model"].value == "haiku"
    assert dialog.rows["effort"].value == picks.DEFAULT  # reset, not stuck at 'max'
    assert "A guess, no answer came: One session" in dialog.goal.told.text()
    assert dialog.goal.told.things[0][1] == look.AMBER


def shown_parts(dialog) -> list:
    """What stands on the window's ground, by itself or on its cards."""
    stage, goal = dialog.stage, dialog.goal
    return [part for part in (goal.prompt, goal.improve, goal.route, goal.told, stage.name, stage.presets, stage.keep,
                              stage.text_btn, stage.instead, stage.how, stage.crew, stage.members, stage.runs,
                              stage.worktrees, stage.quiet, stage.cap) if part.isVisible()]


@pytest.mark.parametrize("size", [(1200, 760), (1060, 600)])
@pytest.mark.parametrize("what", ["team", "toward", "text"])
def test_nothing_stands_on_anything_else_in_team_mode(qapp, world, opened, size, what):
    shop_team = teams.new_team("shop", world.shop, "Storefront",
                               teams.parse_members("lead: lead\napi: api", lead_ok=True))
    dialog = opened.make(mode=unifiednew.TEAM_MODE, ticked={folder_key(world.shop)},
                         working=[(shop_team, {"lead", "api"})])
    dialog.prompt.setPlainText("Line 1\nLine 2\nLine 3\nLine 4\nLine 5")
    if what == "toward":
        world.plan = unirouter.Plan(kind=unirouter.ADD_TO, why="It adds to it", lines="tests: checkout tests", count=1,
                                    team="shop", to="shop-lead", message="Tests joins for checkout. " * 20)
    dialog._routed_prompt = dialog.prompt.toPlainText()
    dialog.apply_plan(replace(world.plan, why="Backend, frontend, panels and docs can run cleanly in parallel. " * 5))
    if what == "text":
        dialog.toggle_text()
    dialog.resize(*size)
    qapp.processEvents()
    parts = [(part, QRect(part.mapTo(dialog, QPoint(0, 0)), part.size())) for part in shown_parts(dialog)]
    for i, (one, r) in enumerate(parts):
        assert dialog.scroll.geometry().contains(r), one
        for two, q in parts[i + 1:]:
            assert not r.intersects(q), (one, two)
    assert dialog.goal.geometry().bottom() < dialog.stage.geometry().top()
    assert dialog.projects.geometry().right() < dialog.goal.geometry().left()
    assert (what == "text") == dialog.members.isVisible() == (not dialog.crew.isVisible())


def test_a_project_is_ticked_at_its_tick_and_picked_at_its_name(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})

    def click(row: int, x: int) -> None:
        r = dialog.folders.visualItemRect(dialog.folders.item(row))
        QTest.mouseClick(dialog.folders.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(x, r.center().y()))

    click(1, 80)
    assert not dialog.session_form.ticked and [Path(f).name for f in dialog.active_folders()] == ["api"]
    click(0, 17)
    click(1, 17)
    assert dialog.session_form.ticked == {folder_key(world.shop), folder_key(world.api)}
    assert dialog.projects.many == "2 ticked"
    click(1, 17)
    assert dialog.session_form.ticked == {folder_key(world.shop)}
    key(dialog.folders, Qt.Key.Key_M, CTRL)
    click(1, 80)  # a team works in one: anywhere on its row picks it
    assert Path(dialog.primary_folder()).name == "api" and "2 sessions" in dialog.folders.item(1).text()


def test_the_cards_and_the_text_are_one_line_up(qapp, world, opened, monkeypatch):
    monkeypatch.setattr(unifiednew, "screen_room", lambda widget: QSize(1600, 1000))  # all in sight at any scale
    dialog = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop)
    dialog.set_team_name("checkout", auto=False)
    dialog.prompt.setPlainText("Add a made-up checkout")
    dialog.members.setPlainText("lead: hands out the work\napi: the endpoints @opus")
    assert dialog.stage.presets.value == teamforms.OWN and dialog.stage.about[0] == "2 members, one leads"
    card = dialog.crew.cards[1]
    card.setFocus()
    dialog.crew.put_on(card, "codex")
    dialog.crew.advisor_changed.emit("opus")
    key(card, Qt.Key.Key_P, CTRL)
    assert dialog.members.isVisible() and dialog.members.toPlainText() == ("lead: hands out the work\n"
                                                                           "api: the endpoints @codex")
    dialog.members.appendPlainText("ui: the screens @agy")
    key(dialog.members, Qt.Key.Key_P, CTRL)
    assert [c.member.cli for c in dialog.crew.cards] == ["claude", "codex", "agy"] and dialog.crew.isVisible()
    flying: list = []
    dialog.heads_go.connect(lambda heads, tint: flying.append((heads, tint, len(opened.teams))))
    key(dialog.crew.cards[0], Qt.Key.Key_S, CTRL)
    [(heads, tint, before)] = flying
    assert tint == dialog.crew.tint and before == 0  # they are told first, then the team
    assert [(h.name, h.cli, h.lead) for h in heads] == [("lead", "claude", True), ("api", "codex", False),
                                                        ("ui", "agy", False)]
    (made,) = opened.teams
    assert [(m.name, m.cli, m.advisor) for m in made.members] == [
        ("lead", "claude", "opus"), ("api", "codex", ""), ("ui", "agy", "")]


def test_what_is_wrong_with_the_team_stands_beside_its_name(qapp, world, opened):
    dialog = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop, taken={"checkout"})
    dialog.set_team_name("checkout", auto=False)
    dialog.members.setPlainText("lead: hands out the work\n: nobody\napi: the endpoints")
    words, ink = dialog.stage.about
    assert "checkout exists already" in words and "1 line without a card" in words and ink == look.AMBER
    dialog.submit(force=True)
    assert "Still needed: the goal" in foot(dialog) or "another name" in foot(dialog)
    dialog.set_team_name("checkout-2", auto=False)
    dialog.members.setPlainText("lead: hands out the work @fable\napi: the endpoints")
    dialog.set_team_advisor("opus")
    assert "opus cannot advise" in dialog.stage.about[0]


def test_question_mark_shows_every_key_but_not_while_writing(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})

    def lists() -> list:
        return [d for d in dialog.findChildren(unifiednew.AllKeys) if d.isVisible()]

    dialog.prompt.setFocus()
    QTest.keyClicks(dialog.prompt, "why?")
    assert dialog.prompt.toPlainText() == "why?" and not lists()
    dialog.folders.setFocus()
    QTest.keyClicks(dialog.folders, "?")
    (keys,) = lists()
    assert not dialog.filter.text()
    keys.reject()
    qapp.processEvents()
    said = " ".join(name for name, _ in unifiednew.KEYS)
    assert all(made.key().toString() in f"{said} F1" for made in dialog.shortcuts)


def test_improve_and_route_labels_reflect_active_backend_dynamically(qapp, world, opened, monkeypatch):
    from tabmancer import summarize

    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("Refactor the session parser cleanly")

    monkeypatch.setattr(summarize, "backend", lambda: "claude")
    dialog.improving, dialog.improve_note.since = "x", dialog.clock()
    dialog.show_told()
    assert f"Improving it with {improve.MODEL}" in dialog.goal.told.text()

    # Switching main CLI / backend after dialog opened updates both improve and route labels dynamically
    monkeypatch.setattr(summarize, "backend", lambda: "agy")
    dialog.show_told()
    assert "Improving it with Antigravity · Neon (High)" in dialog.goal.told.text()
    dialog.improving = dialog.improve_note.since = None

    dialog.routing = True
    dialog.route_since = dialog.clock()
    dialog.show_told()
    assert "asks Antigravity · Neon (High) who fits" in dialog.goal.told.text()


def test_agy_out_of_quota_or_not_installed_blocks_submit_and_keeps_prompt(qapp, world, opened, monkeypatch):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("Keep this multi-line prompt intact\nsecond line")
    dialog.cli_picked("agy")
    qapp.processEvents()

    # All chain models out of quota: ready pill shows unavailable and submit does not close dialog.
    monkeypatch.setattr(agy, "resolve", lambda model="", usage=None, now=None: ("", "Neon and Hydrogen out"))
    dialog.refresh_view()
    assert "unavailable" in foot(dialog)
    dialog.submit(force=True)
    assert not dialog.answered and dialog.isVisible() and opened.sessions == []
    assert "Neon and Hydrogen out" in noted(dialog)
    assert "Keep this multi-line prompt intact" in dialog.prompt.toPlainText()

    # Antigravity not installed: also blocks submit cleanly and keeps prompt.
    monkeypatch.setattr(agy, "installed", lambda: False)
    dialog.refresh_view()
    assert "unavailable" in foot(dialog)
    dialog.submit(force=True)
    assert not dialog.answered and dialog.isVisible() and opened.sessions == []
    assert "not installed" in noted(dialog)
    assert "Keep this multi-line prompt intact" in dialog.prompt.toPlainText()


def test_apply_plan_ignores_model_rows_when_recommended_cli_is_disabled(qapp, world, opened, monkeypatch):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.cli_picked("claude")
    dialog.rows["model"].pick("sonnet")
    dialog.rows["effort"].pick("medium")
    qapp.processEvents()

    monkeypatch.setattr(clis, "enabled", lambda: ["claude"])
    dialog.apply_plan(unirouter.Plan(
        kind=unirouter.SINGLE,
        why="Use codex",
        cli="codex",
        pick=picks.Pick(model="gpt-5.4"),
    ))
    assert dialog.session_form.cli == "claude"
    assert dialog.rows["model"].value == "sonnet" and dialog.rows["effort"].value == "medium"


def test_quota_answer_updates_ready_indicator_and_relative_initial_folder_ticks(qapp, world, opened, monkeypatch, tmp_path):
    # Relative initial_folder normalizes consistently and auto-ticks in the folder list.
    rel_dir = tmp_path / "extra-proj"
    rel_dir.mkdir()
    monkeypatch.chdir(tmp_path)
    dialog = opened.make(folder="extra-proj")
    qapp.processEvents()
    assert dialog.active_folders() == [str(rel_dir.resolve())]

    # Background QUOTA answer updates the header ready/unavailable pill too.
    dialog.cli_picked("agy")
    monkeypatch.setattr(agy, "resolve", lambda model="", usage=None, now=None: ("", "Neon out"))
    dialog.refresh_view()
    assert "unavailable" in foot(dialog)
    monkeypatch.setattr(agy, "resolve", lambda model="", usage=None, now=None: ("gemini-4-neon-high", "40% left"))
    dialog.answered_by(dialog, "quota", True)
    assert "Opens 1 tab in extra-proj" in foot(dialog)


def test_quota_headroom_badge_shows_cached_claude_and_agy_headroom(qapp, world, opened, monkeypatch):
    from tabmancer import usage

    # Cached Claude limits show remaining session/week % left in the Session settings header.
    monkeypatch.setattr(
        usage, "latest",
        lambda max_age=None, now=None, account=None: [
            usage.Limit("session", 35, None, "4pm"),
            usage.Limit("week", 72, None, "Mon"),
        ],
    )
    dialog = opened.make(ticked={folder_key(world.shop)})
    assert "session 65% left" in dialog.cli_choice.about[1]
    assert "week 28% left" in dialog.cli_choice.about[1]

    # Switching to Antigravity surfaces cached chain model headroom (or out-of-quota pill).
    monkeypatch.setattr(
        agy, "quota_view",
        lambda quota=None, now=None: {"chain": [{"name": "Neon", "left": 74.0, "back": None}]},
    )
    dialog.cli_picked("agy")
    assert "Neon 74% left" in dialog.cli_choice.about[1]

    monkeypatch.setattr(
        agy, "quota_view",
        lambda quota=None, now=None: {"chain": [{"name": "Neon", "left": 0.0, "back": "18:00"}]},
    )
    dialog.show_session_pick()
    assert "chain out" in dialog.cli_choice.about[1]


def test_quiet_workers_defaults_on_toggles_with_ctrl_k_and_updates_role_preview(qapp, world, opened, monkeypatch):
    monkeypatch.setattr(unifiednew, "screen_room", lambda widget: QSize(1600, 1000))  # all in sight at any scale
    dialog = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop)
    dialog.set_team_name("checkout", auto=False)
    dialog.prompt.setPlainText("Add Stripe checkout with tests")
    assert dialog.team_form.quiet_workers is True
    quiet = dialog.stage.quiet
    assert quiet.isEnabled() and quiet.on

    # Toggle off with Ctrl+K and check role preview on a worker line omits the quiet rule.
    key(dialog.team_name, Qt.Key.Key_K, CTRL)
    assert dialog.team_form.quiet_workers is False and not quiet.on
    key(dialog.crew.cards[1], Qt.Key.Key_G, CTRL)
    roles = [w for w in qapp.topLevelWidgets() if isinstance(w, unifiednew.RoleDialog) and w.isVisible()]
    assert roles and "not your tab" not in roles[0].role.toPlainText()
    for r in roles:
        r.reject()
    qapp.processEvents()

    # Toggle back on by a click, and the role of the line the cursor is on, as text, includes it.
    QTest.mouseClick(quiet, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert dialog.team_form.quiet_workers is True and quiet.on
    dialog.activateWindow()
    qapp.processEvents()
    key(dialog.crew.cards[0], Qt.Key.Key_P, CTRL)
    assert dialog.members.hasFocus() and not dialog.crew.isVisible()
    lines = dialog.members.toPlainText().splitlines()
    cursor = dialog.members.textCursor()
    cursor.setPosition(len(lines[0]) + 1)
    dialog.members.setTextCursor(cursor)
    qapp.processEvents()
    key(dialog.members, Qt.Key.Key_G, CTRL)
    roles = [w for w in qapp.topLevelWidgets() if isinstance(w, unifiednew.RoleDialog) and w.isVisible()]
    assert roles and "not your tab" in roles[0].role.toPlainText()
    for r in roles:
        r.reject()
    qapp.processEvents()

    # Peers line-up disables quiet_btn and shows note on Ctrl+K.
    dialog.members.setPlainText("api: endpoints\nui: screens")
    dialog.activateWindow()
    dialog.team_name.setFocus()
    qapp.processEvents()
    assert not quiet.isEnabled() and not quiet.on
    key(dialog.team_name, Qt.Key.Key_K, CTRL)
    assert "Peers each talk to you directly" in noted(dialog)

    # Back to a lead team with quiet_workers off: created team carries quiet_workers=False.
    dialog.members.setPlainText(f"{teamforms.LEAD_LINE}\napi: endpoints")
    QTest.mouseClick(quiet, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert dialog.team_form.quiet_workers is False
    dialog.activateWindow()
    dialog.team_name.setFocus()
    key(dialog.team_name, Qt.Key.Key_S, CTRL)
    assert len(opened.teams) == 1 and opened.teams[0].quiet_workers is False


# --- which project opens, and what the window says of it --------------------------------------------------


def names(request) -> list[str]:
    return [Path(folder).name for folder in request.folders]


def test_enter_opens_the_highlighted_project_not_the_one_the_window_opened_on(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})  # as n opens it with the rail on shop
    assert Path(dialog.primary_folder()).name == "shop" and not dialog.session_form.ticked
    key(dialog.folders, Qt.Key.Key_Down)
    assert "Opens 1 tab in api." in foot(dialog) and dialog.card.projects == ["api"]
    assert "opens the highlighted project" in dialog.keys.text()
    key(dialog.folders, Qt.Key.Key_Return)
    assert [names(r) for r in opened.sessions] == [["api"]] and closed(dialog)


def test_it_opens_on_its_project_wherever_that_stands_in_the_list(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.api)})  # the second row
    key(dialog.folders, Qt.Key.Key_Return)
    assert [names(r) for r in opened.sessions] == [["api"]]


def test_enter_in_the_filter_opens_the_only_one_it_leaves(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.filter.setFocus()
    QTest.keyClicks(dialog.filter, "api")
    assert [p.name for p in dialog.session_form.shown.values()] == ["api"]
    key(dialog.filter, Qt.Key.Key_Return)
    assert [names(r) for r in opened.sessions] == [["api"]]


def test_projects_ticked_by_hand_win_over_the_highlighted_one_and_the_foot_says_so(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    key(dialog.folders, Qt.Key.Key_Space)
    key(dialog.folders, Qt.Key.Key_Down)
    assert "opens the ticked one: shop" in dialog.keys.text()
    key(dialog.folders, Qt.Key.Key_Space)
    assert "opens the 2 ticked: shop, api" in dialog.keys.text()
    key(dialog.folders, Qt.Key.Key_Space)
    key(dialog.folders, Qt.Key.Key_Return)
    assert [names(r) for r in opened.sessions] == [["shop"]]


def test_nothing_ticked_the_button_the_card_and_ctrl_s_agree(qapp, world, opened):
    dialog = opened.make()
    assert dialog.submit_btn.isEnabled() and "Open 1 session" in dialog.submit_btn.text()
    assert "Opens 1 tab in shop." in foot(dialog)
    dialog.filter.setText("no such project")
    assert not dialog.submit_btn.isEnabled() and foot(dialog) == "Still needed: a project"
    dialog.filter.clear()
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert [names(r) for r in opened.sessions] == [["shop"]]


def test_session_to_team_and_back_keeps_every_tick(qapp, world, opened):
    both = {folder_key(world.shop), folder_key(world.api)}
    dialog = opened.make(ticked=both)
    key(dialog.folders, Qt.Key.Key_M, CTRL)
    assert dialog.session_form.ticked == {folder_key(world.shop)} and "2 ticks come back" in noted(dialog)
    dialog.toggle_folder(folder_key(world.api))  # the team in the other project
    key(dialog.folders, Qt.Key.Key_M, CTRL)
    assert dialog.session_form.ticked == both and "Open 2 sessions" in dialog.submit_btn.text()
    key(dialog.folders, Qt.Key.Key_M, CTRL)
    assert Path(dialog.primary_folder()).name == "api"  # as Team was left


def test_a_project_picked_in_team_is_the_one_session_goes_on_with(qapp, world, opened):
    dialog = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop)
    dialog.toggle_folder(folder_key(world.api))
    key(dialog.folders, Qt.Key.Key_M, CTRL)
    assert Path(dialog.primary_folder()).name == "api" and not dialog.session_form.ticked


# --- a key held down --------------------------------------------------------------------------------------


def held(qapp, widget, which, modifier=Qt.KeyboardModifier.NoModifier) -> None:
    """Pressed and not let go: after half a second it comes again by itself, to whatever has the keys then."""
    widget.window().activateWindow()
    widget.setFocus()
    key(widget, which, modifier)
    for _ in range(4):
        now = QApplication.focusWidget() or widget
        QTest.simulateEvent(now, True, which, modifier, "", True)
        qapp.processEvents()


def test_enter_held_on_a_typed_path_ticks_it_and_opens_nothing(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.filter.setText(world.api)
    held(qapp, dialog.filter, Qt.Key.Key_Return)
    assert not opened.sessions and dialog.session_form.ticked == {folder_key(world.api)}
    key(dialog.folders, Qt.Key.Key_Return)  # let go, and pressed again
    assert [names(r) for r in opened.sessions] == [["api"]]


def test_ctrl_l_held_forgets_no_line_up(qapp, world, opened):
    teams.keep_lineup("mine", "api: endpoints\nui: screens")
    dialog = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop)
    dialog.pick_preset("mine")
    held(qapp, dialog.prompt, Qt.Key.Key_L, CTRL)
    assert "again to forget" in noted(dialog) and "mine" in teams.saved_lineups()
    key(dialog.prompt, Qt.Key.Key_L, CTRL)
    assert "mine" not in teams.saved_lineups()


def test_del_held_on_a_card_takes_that_one_out_alone(qapp, world, opened):
    dialog = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop)
    dialog.members.setPlainText("lead: hands out the work\napi: endpoints\nui: screens\ntests: runs them")
    held(qapp, dialog.crew.cards[1], Qt.Key.Key_Delete)
    assert [m.member.name for m in dialog.crew.cards] == ["lead", "ui", "tests"]


# --- its notes --------------------------------------------------------------------------------------------


def test_a_note_goes_once_what_it_asks_for_is_there(qapp, world, opened):
    dialog = opened.make()
    for which in (Qt.Key.Key_E, Qt.Key.Key_R):
        dialog.prompt.clear()
        key(dialog.prompt, which, CTRL)
        assert "needs a prompt" in noted(dialog)
        dialog.prompt.setPlainText("Fix")
        assert noted(dialog)  # one word is not enough yet
        dialog.prompt.setPlainText("Fix the made-up login")
        assert not noted(dialog)
    assert not world.improves and not world.routed


def test_a_note_goes_after_its_seconds(qapp, world, opened):
    dialog = opened.make()
    dialog.say(Note("a moment", seconds=0.05))
    assert noted(dialog) == "a moment" and dialog.note_timer.isActive()
    until(qapp, lambda: not noted(dialog))
    dialog.say(Note("no time named"))
    assert dialog.note_timer.interval() == unifiednew.NOTE_SECONDS * 1000
    dialog.say(Note("longer", "error", 8))  # the next one's own time
    assert dialog.note_timer.interval() == 8000 and noted(dialog) == "longer"


# --- a small screen ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", [unifiednew.SESSION_MODE, unifiednew.TEAM_MODE])
def test_on_a_small_screen_its_middle_scrolls_and_the_title_and_the_foot_stand(qapp, world, opened, monkeypatch, mode):
    room = QSize(1264, 632)  # 1920 x 1080 at 150%, less the taskbar and the window's own title bar
    monkeypatch.setattr(unifiednew, "screen_room", lambda widget: room)
    dialog = opened.make(mode=mode, folder=world.shop)
    qapp.processEvents()
    assert dialog.height() <= room.height() and dialog.width() <= room.width()
    for shown in (dialog.title, dialog.submit_btn, dialog.cancel_btn, dialog.keys):
        assert dialog.rect().contains(shown.rect().translated(shown.mapTo(dialog, QPoint(0, 0))))
    area = dialog.scroll  # nothing cut at a side, all of it to be reached
    assert area.widget().width() <= area.viewport().width()
    assert area.widget().height() <= area.viewport().height() + area.verticalScrollBar().maximum()
    dialog.reject()


# --- what was typed is kept over a closing ----------------------------------------------------------------


def again(opened, drafts, **how):
    """The window opened as the dashboard opens it, over the drafts it keeps."""
    dialog = opened.make(drafts=drafts, **how)
    notes: list = []
    dialog.said.connect(notes.append)
    return dialog, notes


def test_esc_keeps_what_was_typed_for_the_next_opening_and_says_so_once(qapp, world, opened):
    drafts = unifiednew.Drafts()
    dialog, notes = again(opened, drafts, ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("Fix the made-up login")
    dialog.rows["model"].pick("opus")
    key(dialog.folders, Qt.Key.Key_Down)
    key(dialog.folders, Qt.Key.Key_Space)
    key(dialog.folders, Qt.Key.Key_Escape)
    assert closed(dialog) and notes == [unifiednew.KEPT] and not opened.sessions
    dialog, notes = again(opened, drafts, ticked={folder_key(world.shop)})
    assert dialog.prompt.toPlainText() == "Fix the made-up login" and dialog.rows["model"].value == "opus"
    assert dialog.session_form.ticked == {folder_key(world.api)}
    dialog.cancel_btn.click()
    assert notes == []  # said already
    dialog, _ = again(opened, drafts, ticked={folder_key(world.shop)})
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert opened.sessions[0].prompt == "Fix the made-up login" and opened.sessions[0].pick.model == "opus"
    dialog, notes = again(opened, drafts, ticked={folder_key(world.shop)})  # started: nothing is left over
    assert not drafts and dialog.prompt.toPlainText() == "" and dialog.rows["model"].value == picks.DEFAULT
    dialog.reject()
    assert notes == []


def test_ticks_of_another_opening_do_not_come_back_on_another_project(qapp, world, opened):
    drafts = unifiednew.Drafts()
    dialog, _ = again(opened, drafts, ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("Fix the made-up login")
    key(dialog.folders, Qt.Key.Key_Space)
    dialog.reject()
    dialog, _ = again(opened, drafts, ticked={folder_key(world.api)})
    assert dialog.prompt.toPlainText() == "Fix the made-up login"
    assert not dialog.session_form.ticked and Path(dialog.primary_folder()).name == "api"
    dialog.reject()


def test_a_team_closed_unstarted_comes_back_whole_and_a_session_started_meanwhile_leaves_it(qapp, world, opened):
    drafts = unifiednew.Drafts()
    team = {"mode": unifiednew.TEAM_MODE, "folder": world.shop}
    dialog, _ = again(opened, drafts, **team)
    dialog.prompt.setPlainText("Add a made-up checkout")
    dialog.set_team_name("checkout", auto=False)
    dialog.members.setPlainText("lead: hands out the work\napi: the endpoints @opus")
    key(dialog.members, Qt.Key.Key_K, CTRL)
    dialog.reject()
    dialog, _ = again(opened, drafts)  # n: a session, with words of its own
    assert dialog.prompt.toPlainText() == ""
    dialog.prompt.setPlainText("Something else first")
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert [r.prompt for r in opened.sessions] == ["Something else first"]
    dialog, _ = again(opened, drafts, **team)
    assert dialog.prompt.toPlainText() == "Add a made-up checkout" and dialog.team_name.text() == "checkout"
    assert dialog.user_named and not dialog.team_form.quiet_workers and not dialog.stage.quiet.on
    assert [c.member.name for c in dialog.crew.cards] == ["lead", "api"]
    assert dialog.members.toPlainText() == "lead: hands out the work\napi: the endpoints @opus"
    key(dialog.members, Qt.Key.Key_S, CTRL)
    assert opened.teams[0].name == "checkout" and not drafts


def test_words_go_along_through_the_switch_and_never_over_others_left_there(qapp, world, opened):
    drafts = unifiednew.Drafts()
    dialog, _ = again(opened, drafts)
    dialog.prompt.setPlainText("Written in Session")
    key(dialog.prompt, Qt.Key.Key_M, CTRL)
    assert dialog.prompt.toPlainText() == "Written in Session"
    dialog.reject()
    assert drafts.words == {m: "Written in Session" for m in (unifiednew.SESSION_MODE, unifiednew.TEAM_MODE)}
    drafts.words[unifiednew.SESSION_MODE] = "Another one"
    dialog, _ = again(opened, drafts)
    dialog.prompt.setPlainText("Another one, longer")
    key(dialog.prompt, Qt.Key.Key_M, CTRL)
    dialog.reject()
    assert drafts.words == {unifiednew.SESSION_MODE: "Another one, longer", unifiednew.TEAM_MODE: "Written in Session"}
    dialog, _ = again(opened, drafts)
    dialog.prompt.clear()
    key(dialog.prompt, Qt.Key.Key_M, CTRL)
    assert dialog.prompt.toPlainText() == "Written in Session"  # an empty box takes the words left there
    dialog.reject()


def on_a_card(dialog, words):
    dialog.crew.opened(dialog.crew.cards[1], "area")
    dialog.crew.writing.setPlainText(words)
    return dialog.crew.writing


def test_ctrl_s_and_closing_take_what_is_being_typed_on_a_card_along(qapp, world, opened):
    drafts = unifiednew.Drafts()
    dialog = opened.make(unifiednew.TEAM_MODE, {folder_key(world.shop)}, drafts=drafts)
    on_a_card(dialog, "the tills")
    dialog.close()
    qapp.processEvents()
    assert "the tills" in drafts.fields[unifiednew.TEAM_MODE]["members"]
    dialog = opened.make(unifiednew.TEAM_MODE, {folder_key(world.shop)}, drafts=drafts)
    dialog.team_name.setText("tills")
    dialog.prompt.setPlainText("Build the tills of the shop")
    key(on_a_card(dialog, "the tills and the receipts"), Qt.Key.Key_S, CTRL)
    assert [m.focus for m in opened.teams[0].members][1] == "the tills and the receipts"


def test_what_did_not_start_gives_what_was_typed_back(qapp, world, opened):
    drafts = unifiednew.Drafts()
    dialog = opened.make(unifiednew.TEAM_MODE, {folder_key(world.shop)}, drafts=drafts)
    dialog.team_name.setText("tills")
    dialog.prompt.setPlainText("Build the tills of the shop")
    dialog.submit(force=True)
    assert len(opened.teams) == 1 and not drafts
    drafts.give_back()
    dialog = opened.make(unifiednew.TEAM_MODE, {folder_key(world.shop)}, drafts=drafts)
    assert (dialog.prompt.toPlainText(), dialog.team_name.text()) == ("Build the tills of the shop", "tills")
    dialog.prompt.setPlainText("Something newer")
    dialog.close()
    drafts.give_back()  # once only, and never over what is newer
    assert drafts.words[unifiednew.TEAM_MODE] == "Something newer"


def test_ctrl_z_brings_back_the_line_up_from_before_a_preset_or_route(qapp, world, opened):
    dialog = opened.make(unifiednew.TEAM_MODE, {folder_key(world.shop)})
    form, mine = dialog.team_form, "lead: leads @opus\napi: endpoints @sonnet @high\nui: pages @agy"
    dialog.members.setPlainText(mine)
    dialog.prompt.setPlainText("Build the tills of the shop")
    first = form.picked()

    def cards():
        return [(card.member.name, card.member.model, card.member.effort, card.member.cli) for card in dialog.crew.cards]

    was = cards()
    dialog.pick_preset(teams.DECIDE)
    assert form.deciding(dialog.members.toPlainText())
    key(dialog.crew.cards[0], Qt.Key.Key_Z, CTRL)  # on a card
    assert (dialog.members.toPlainText(), form.picked(), cards()) == (mine, first, was)
    dialog.next_lineup()
    second = form.picked()
    key(dialog.prompt, Qt.Key.Key_Z, CTRL)  # in the goal, untouched since
    assert (dialog.members.toPlainText(), form.picked(), dialog.prompt.toPlainText()) == (mine, first, "Build the tills of the shop")
    dialog.members.redo()
    assert form.picked() == second
    dialog.members.undo()
    world.plan = unirouter.Plan(kind=unirouter.NEW_TEAM, why="two parts", lines="lead: leads\ntills: the tills", count=1,
                                team_name="tills")
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: not dialog.routing)
    assert "tills" in [name for name, *_ in cards()]
    key(dialog.prompt, Qt.Key.Key_Z, CTRL)
    assert (dialog.members.toPlainText(), cards()) == (mine, was)


def test_ctrl_z_after_route_found_a_team_at_work_is_a_team_of_your_own_again(qapp, world, opened):
    shop_team = teams.new_team("shop", world.shop, "Storefront", teams.parse_members("lead: lead\napi: api", lead_ok=True))
    world.plan = unirouter.Plan(kind=unirouter.HAS_IT, why="Already covered", team="shop", to="shop-lead", message="Handle refunds too")
    dialog = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop, working=[(shop_team, {"lead", "api"})])
    mine = "lead: leads\nrefunds: what comes back @sonnet"
    dialog.members.setPlainText(mine)
    dialog.prompt.setPlainText("Handle Stripe refund webhooks in shop")
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: not dialog.routing)
    assert dialog.team_form.toward is not None and dialog.members.toPlainText() == "Handle refunds too"
    key(dialog.prompt, Qt.Key.Key_Z, CTRL)
    assert dialog.team_form.toward is None and dialog.members.toPlainText() == mine
    dialog.members.redo()  # the message to the other team is not read as members
    assert dialog.members.toPlainText() == mine
    dialog.team_name.setText("refunds")
    dialog.submit(force=True)
    assert [m.name for m in opened.teams[-1].members] == ["lead", "refunds"]


# --- the account ------------------------------------------------------------------------------------------

@pytest.fixture
def accounts_there(world, tmp_path, monkeypatch):
    """Three Claude Code folders: the usual one, Work (kept for shop) and Side, where nobody is signed in yet."""
    home = tmp_path / "home"
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    work, side = home / ".claude-work", home / ".claude-side"
    for folder, email in ((home, "deniz@example.com"), (work, "deniz@example-labs.com")):
        folder.mkdir()
        (folder / ".claude.json").write_text(json.dumps({"oauthAccount": {
            "emailAddress": email, "organizationType": "claude_team"}}), encoding="utf-8")
    accounts.save_claude_profiles([accounts.ClaudeProfile("Work", work, allowed_folders=(world.shop,)),
                                   accounts.ClaudeProfile("Side", side)])
    return SimpleNamespace(usual=str(home / ".claude"), work=str(work), side=str(side))


def test_no_word_of_accounts_with_one(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    assert "account" not in dialog.card.shown_rows()
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert [one.env for one in unifiednew.build_launches(opened.sessions[0])] == [()]


def test_a_session_opens_in_the_account_picked(qapp, world, opened, accounts_there, monkeypatch):
    monkeypatch.setattr(usage, "latest", lambda *_a, **_k: [
        usage.Limit("session", 10, None, ""), usage.Limit("Work session", 70, None, "")])
    dialog = opened.make(ticked={folder_key(world.shop)})
    row = dialog.account
    assert dialog.card.shown_rows()[:3] == ["cli", "account", "model"] and row.value == accounts_there.usual
    assert row.about[:2] == ("deniz@example.com", "Team") and "90%" in dialog.cli_choice.about[1]
    assert "Opens 1 tab in shop." in foot(dialog)
    row.setFocus()
    key(row, Qt.Key.Key_Right)
    assert row.value == accounts_there.work and row.about[0] == "deniz@example-labs.com"
    assert "30%" in dialog.cli_choice.about[1] and "Opens 1 tab in shop, on Work." in foot(dialog)
    dialog.highlight(folder_key(world.api))
    assert row.about[0] == "▲ api" and row.about[2] == look.AMBER  # Work is kept for shop
    key(row, Qt.Key.Key_Right)
    assert "Nobody is signed in there yet" in row.about[0] and dialog.cli_choice.about[1] == ""
    key(row, Qt.Key.Key_S, CTRL)
    assert [one.env for one in unifiednew.build_launches(opened.sessions[0])] == [(("CLAUDE_CONFIG_DIR", accounts_there.side),)]


def test_the_usual_account_is_opened_as_ever_and_another_cli_has_none(qapp, world, opened, accounts_there):
    dialog = opened.make(ticked={folder_key(world.shop)})
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert [one.env for one in unifiednew.build_launches(opened.sessions[0])] == [()]
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.account.pick(accounts_there.work)
    dialog.cli_choice.pick("codex")
    assert "account" not in dialog.card.shown_rows() and "Work" not in foot(dialog)
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert [one.env for one in unifiednew.build_launches(opened.sessions[1])] == [()]


def test_the_account_picked_is_there_again_unless_it_is_gone(qapp, world, opened, accounts_there):
    drafts = unifiednew.Drafts()
    opened.make(drafts=drafts).account.pick(accounts_there.work)
    for dialog in QApplication.topLevelWidgets():
        if isinstance(dialog, unifiednew.UnifiedNewDialog):
            dialog.reject()
    dialog = opened.make(drafts=drafts)
    assert dialog.account.value == accounts_there.work
    dialog.reject()
    accounts.save_claude_profiles([])
    dialog = opened.make(drafts=drafts)
    assert "account" not in dialog.card.shown_rows()


def test_the_account_picked_when_the_folders_change_under_it(qapp, world, opened, accounts_there, monkeypatch):
    monkeypatch.setattr(accounts, "claude", lambda: accounts.Account("claude", "deniz@example.com"))
    monkeypatch.setattr(accounts, "known", lambda: [(accounts.Account("claude", mail), "") for mail in ("deniz@example.com", "b@example.com")])
    dialog = opened.make(ticked={folder_key(world.shop)})
    row = dialog.account
    row.pick(accounts_there.work)
    work = accounts.ClaudeProfile("Work", Path(accounts_there.work))
    usual = accounts.ClaudeProfile("Own", Path(accounts_there.usual) / ".." / ".claude")  # the same one, written otherwise
    accounts.save_claude_profiles([usual, work])
    dialog.accounts_changed()
    assert [row.shown(word) for word in row.words_] == ["Own", "Work"] and row.shown(row.value) == "Work"
    row.pick(row.words_[0])
    accounts.save_claude_profiles([work])
    dialog.accounts_changed()
    assert row.words_ == [accounts_there.usual, accounts_there.work] and row.value == accounts_there.usual
    accounts.save_claude_profiles([])  # forgotten again
    dialog.accounts_changed()
    assert row.words_ == [""] and row.shown("") == "deniz@example.com" and row.door
    key(row, Qt.Key.Key_S, CTRL)
    assert [one.env for one in unifiednew.build_launches(opened.sessions[0])] == [()]


@pytest.fixture
def two_seen(world, tmp_path, monkeypatch):
    """One folder, and two accounts seen in it: the row says the one signed in now and has the door."""
    home = tmp_path / "home"
    home.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)

    def sign_in(email: str) -> None:
        (home / ".claude.json").write_text(json.dumps({"oauthAccount": {
            "emailAddress": email, "accountUuid": email, "organizationUuid": email, "organizationType": "claude_max"}}), encoding="utf-8")

    monkeypatch.setattr(accounts, "known", lambda: [
        (accounts.Account("claude", email, "Max", email, email), "") for email in ("deniz@example.com", "deniz@example-labs.com")])
    sign_in("deniz@example.com")
    return SimpleNamespace(home=home, sign_in=sign_in)


def test_signed_in_with_another_meanwhile_the_row_says_that_one(qapp, world, opened, two_seen, monkeypatch):
    dialog = opened.make(ticked={folder_key(world.shop)})
    assert dialog.account.shown("") == "deniz@example.com" and dialog.account.door
    two_seen.sign_in("deniz@example-labs.com")  # from the accounts window over it, or in a terminal
    monkeypatch.setattr(dialog, "isActiveWindow", lambda: True)
    qapp.sendEvent(dialog, QEvent(QEvent.Type.ActivationChange))
    assert dialog.account.shown("") == "deniz@example-labs.com"


def test_a_folder_added_and_forgotten_again_leaves_the_row_as_it_was(qapp, world, opened, two_seen):
    dialog = opened.make(ticked={folder_key(world.shop)})
    before = list(dialog.account.words_), dialog.account.door
    accounts.save_claude_profiles([accounts.ClaudeProfile("Work", two_seen.home / ".claude-work")])
    dialog.accounts_changed()
    assert not dialog.account.door and len(dialog.account.words_) == 2
    accounts.save_claude_profiles([])
    dialog.accounts_changed()
    assert (list(dialog.account.words_), dialog.account.door) == before
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert [one.env for one in unifiednew.build_launches(opened.sessions[0])] == [()]


@pytest.mark.skipif(os.name != "nt", reason="a folder's name in other letters is another one there")
def test_the_usual_folder_given_a_name_in_other_letters(qapp, world, opened, two_seen):
    dialog = opened.make(ticked={folder_key(world.shop)})
    work = accounts.ClaudeProfile("Work", two_seen.home / ".claude-work")
    for there in ([work], [work, accounts.ClaudeProfile("Main", Path(str(two_seen.home / ".claude").upper()))]):
        accounts.save_claude_profiles(there)
        dialog.accounts_changed()
        assert dialog.account.value in dialog.accounts and len(dialog.account.words_) == 2
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert [one.env for one in unifiednew.build_launches(opened.sessions[0])] == [()]


# --- Improve asks, and stands beside Route --------------------------------------------------------------

FIRST = "make the slow screen faster please"
ASKS = ("Which screen is slow, and when?", "Must it look the same?")


def told(dialog) -> list[str]:
    return dialog.goal.told.text().splitlines()


def asked(dialog) -> list[str]:
    return [line for line in told(dialog) if line.startswith(("Tabmancer asks: ", "And: "))]


def improve_it(qapp, world, dialog, words=FIRST) -> None:
    n = len(world.improves)
    dialog.prompt.setPlainText(words)
    key(dialog.prompt, Qt.Key.Key_E, CTRL)
    until(qapp, lambda: len(world.improves) > n and dialog.improving is None)


def test_what_improve_asks_stays_while_the_answer_is_written(qapp, world, opened):
    dialog = opened.make(mode=unifiednew.TEAM_MODE, ticked={folder_key(world.shop)})
    world.asks = ASKS
    improve_it(qapp, world, dialog)
    assert world.improves[0][1] == [world.shop] and world.improves[0][3] is True  # its projects, and for a team
    assert told(dialog) == [f"✓ improved (6 → {len(world.better.split())} words) · Ctrl+Z puts yours back",
                            f"Tabmancer asks: {ASKS[0]}", f"And: {ASKS[1]}"]
    dialog.prompt.insertPlainText("The list, on opening. ")
    assert told(dialog) == [f"Tabmancer asks: {ASKS[0]}", f"And: {ASKS[1]}"]
    dialog.prompt.undo()
    dialog.prompt.undo()
    assert dialog.prompt.toPlainText() == FIRST and len(asked(dialog)) == 2
    dialog.prompt.clear()
    assert not told(dialog)
    world.asks = ()
    improve_it(qapp, world, dialog)
    assert not asked(dialog) and not opened.make().goal.told.isVisible()


def test_the_next_improve_or_route_takes_the_questions_away(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    world.asks = ASKS[:1]
    improve_it(qapp, world, dialog)
    assert world.improves[0][3] is False
    world.gate = threading.Event()
    key(dialog.prompt, Qt.Key.Key_E, CTRL)
    assert not asked(dialog) and dialog.improving is not None
    world.gate.set()
    until(qapp, lambda: dialog.improving is None)
    assert asked(dialog)
    world.gate = threading.Event()
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    assert not asked(dialog) and dialog.routing
    world.gate.set()
    until(qapp, lambda: not dialog.routing)


def test_words_left_as_they_were_with_a_question_show_the_question_alone(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    world.better, world.asks = "", ASKS[:1]
    improve_it(qapp, world, dialog)
    assert told(dialog) == [f"Tabmancer asks: {ASKS[0]}"] and not noted(dialog)
    world.asks = ()
    improve_it(qapp, world, dialog)
    assert told(dialog) == ["= clear as it was: nothing changed"]


def test_a_plan_stays_when_improve_says_the_same_better(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText(FIRST)
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: dialog.last_plan is not None)
    plan = "A lead and 3 members. API, UI and review can run in parallel."
    assert told(dialog) == [plan]
    key(dialog.prompt, Qt.Key.Key_E, CTRL)
    until(qapp, lambda: dialog.improving is None)
    assert dialog.prompt.toPlainText() == world.better
    assert [line[:10] for line in told(dialog)] == ["✓ improved", plan[:10]]
    dialog.prompt.insertPlainText("Another task. ")
    assert not told(dialog)  # other words of his own: another task, as ever


def test_a_plan_for_another_project_is_not_used_and_one_laid_out_is_not_shown(qapp, world, opened):
    dialog = opened.make(mode=unifiednew.TEAM_MODE, ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText(FIRST)
    before = dialog.members.toPlainText()
    world.gate = threading.Event()
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: world.routed)
    dialog.toggle_folder(folder_key(world.api))
    world.gate.set()
    until(qapp, lambda: not dialog.routing)
    assert dialog.last_plan is None and dialog.members.toPlainText() == before and not told(dialog)
    assert "another project" in noted(dialog) and dialog.route_btn.isEnabled()
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: dialog.last_plan is not None)
    laid_out = dialog.members.toPlainText()
    assert told(dialog) and laid_out != before
    dialog.toggle_folder(folder_key(world.shop))
    assert not told(dialog) and dialog.members.toPlainText() == laid_out  # the members are his now


def test_a_plan_of_one_team_for_two_ticked_projects_is_shown(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop), folder_key(world.api)})
    dialog.prompt.setPlainText(FIRST)
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: dialog.last_plan is not None)
    assert dialog.mode == unifiednew.TEAM_MODE and told(dialog)  # it went over to one project itself


def test_route_pressed_while_improving_waits_and_reads_the_new_words(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText(FIRST)
    world.gate, world.asks = threading.Event(), ASKS[:1]
    key(dialog.prompt, Qt.Key.Key_E, CTRL)
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    assert not dialog.routing and "Route is next" in told(dialog)[0] and not dialog.route_btn.isEnabled()
    world.gate.set()
    until(qapp, lambda: dialog.last_plan is not None)
    assert [one[0] for one in world.routed] == [world.better]
    assert asked(dialog)  # he has not seen it before: this Route was asked for earlier
    assert dialog.route_btn.isEnabled() and dialog.improve_btn.isEnabled() and not dialog.after


def test_improve_pressed_while_routing_waits_and_both_answers_count(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText(FIRST)
    world.gate = threading.Event()
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    key(dialog.prompt, Qt.Key.Key_E, CTRL)
    assert dialog.improving is None and "Improve is next" in told(dialog)[0] and not dialog.improve_btn.isEnabled()
    world.gate.set()
    until(qapp, lambda: dialog.prompt.toPlainText() == world.better)
    assert dialog.last_plan is not None and len(told(dialog)) == 2
    assert dialog.route_btn.isEnabled() and dialog.improve_btn.isEnabled()


def test_improve_waiting_does_not_take_the_box_from_who_writes(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText(FIRST)
    world.gate = threading.Event()
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    key(dialog.prompt, Qt.Key.Key_E, CTRL)
    dialog.prompt.insertPlainText("and ")
    assert "Improve did not start" in noted(dialog) and dialog.improve_btn.isEnabled() and dialog.route_btn.isEnabled()
    world.gate.set()
    opened.asker.settle()
    qapp.processEvents()
    assert not world.improves and dialog.improving is None and not dialog.prompt.isReadOnly()


@pytest.mark.parametrize(("why", "shown"), [("It is one small task", "It is one small task."), ("Cut short here…", "Cut short here…"),
                                            ("Done. ", "Done."), ("", "")])
def test_the_why_of_a_plan_ends_once(qapp, world, opened, why, shown):
    dialog = opened.make(ticked={folder_key(world.shop)})
    assert dialog.plan_words(replace(world.plan, why=why))[2] == shown


@pytest.mark.parametrize("mode", [unifiednew.SESSION_MODE, unifiednew.TEAM_MODE])
def test_two_long_questions_and_a_plan_have_room_in_the_smallest_window(qapp, world, opened, mode):
    dialog = opened.make(mode=mode, ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText(FIRST)
    dialog.last_plan, dialog._routed_prompt = replace(world.plan, why="They can run in parallel. " * 9), FIRST
    dialog.resize(1060, 600)
    qapp.processEvents()
    under = dialog.stage if mode == unifiednew.TEAM_MODE else dialog.card
    dialog.improved(FIRST, world.better, "", tuple("Which of the screens is the slow one, and when? " * 6 for _ in range(2)))
    qapp.processEvents()
    goal, strip = dialog.goal, dialog.goal.told
    assert strip.height() == 7 * strip.LINE and goal.rect().contains(strip.geometry())
    assert goal.prompt.geometry().bottom() < strip.geometry().top() and goal.prompt.height() >= 60
    assert goal.geometry().bottom() < under.geometry().top() and under.height() >= 251  # what it has with two lines told
    assert dialog.scroll.verticalScrollBar().maximum() >= dialog.ground.height() - dialog.scroll.viewport().height()
    assert dialog.scroll.horizontalScrollBar().maximum() == 0
    dialog.prompt.clear()
    qapp.processEvents()
    assert dialog.scroll.verticalScrollBar().maximum() == 0


# --- the other way, and back to before Route -------------------------------------------------------------

ONE = unirouter.Plan(kind=unirouter.SINGLE, why="One small thing", cli="claude", pick=picks.Pick("opus", "high", "400k"))
OTHER, BACK = Qt.Key.Key_J, (Qt.Key.Key_R, CTRL | Qt.KeyboardModifier.ShiftModifier)


def routed(qapp, world, opened, plan, **how):
    dialog = opened.make(**{"ticked": {folder_key(world.shop)}, **how})
    dialog.prompt.setPlainText(FIRST)
    world.plan = plan
    return dialog


def ask_route(qapp, dialog) -> None:
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: not dialog.routing and dialog.last_plan is not None)


def fields(dialog) -> dict:
    return dialog.state()


def test_undo_route_brings_all_back_at_once_and_leaves_the_words(qapp, world, opened):
    dialog = routed(qapp, world, opened, world.plan)
    dialog.rows["effort"].pick("max")
    was = fields(dialog)
    assert dialog.goal.undo.isHidden()
    ask_route(qapp, dialog)
    assert dialog.mode == unifiednew.TEAM_MODE and dialog.goal.undo.isVisible() and dialog.goal.other.isHidden()
    world.asks = ASKS[:1]
    key(dialog.prompt, Qt.Key.Key_E, CTRL)
    until(qapp, lambda: dialog.improving is None)
    click(dialog.goal.undo)
    assert fields(dialog) == was and dialog.prompt.toPlainText() == world.better
    assert dialog.goal.undo.isHidden() and len(asked(dialog)) == 1 and dialog.last_plan is None
    dialog.prompt.undo()
    assert dialog.prompt.toPlainText() == FIRST and fields(dialog) == was
    key(dialog.prompt, *BACK)
    assert fields(dialog) == was and "no plan" in noted(dialog)


def click(word) -> None:
    QTest.mouseClick(word, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, word.rect().center())


def test_undo_route_from_one_session_to_the_team_as_it_was(qapp, world, opened):
    dialog = routed(qapp, world, opened, replace(ONE, cli="codex", pick=picks.Pick("gpt-5.4", "", "")), mode=unifiednew.TEAM_MODE)
    dialog.team_name.setText("mine")
    dialog.members.setPlainText("lead: lead\nqa: tests")
    was = fields(dialog)
    ask_route(qapp, dialog)
    assert dialog.mode == unifiednew.SESSION_MODE and dialog.session_form.cli == "codex"
    key(dialog.prompt, *BACK)
    assert fields(dialog) == was


def test_undo_route_says_what_of_his_goes_along_before_it_goes(qapp, world, opened):
    dialog = routed(qapp, world, opened, world.plan)
    was = fields(dialog)
    ask_route(qapp, dialog)
    dialog.members.setPlainText(dialog.members.toPlainText().replace("checks diffs", "checks everything"))
    dialog.toggle_worktrees()
    changed = fields(dialog)
    key(dialog.prompt, *BACK)
    assert fields(dialog) == changed and noted(dialog) == ("You changed the members after the plan: Ctrl+Shift+R again takes "
                                                           "that back too.")
    dialog.members.setPlainText(dialog.members.toPlainText().replace("everything", "it all"))
    key(dialog.prompt, *BACK)
    assert "checks it all" in dialog.members.toPlainText()  # another change since: said again
    key(dialog.prompt, *BACK)
    assert fields(dialog) == was and dialog.team_form.worktrees  # Route had not set that one: it stays his
    dialog.set_mode(unifiednew.TEAM_MODE)
    dialog.members.undo()
    assert "checks it all" in dialog.members.toPlainText()  # and even so it is not lost


def test_the_other_way_is_a_click_there_and_back_and_undo_goes_before_both(qapp, world, opened):
    dialog = routed(qapp, world, opened, replace(world.plan, other=ONE))
    was = fields(dialog)
    ask_route(qapp, dialog)
    assert dialog.goal.other.text() == "or one session: Claude Code · opus · high · 400k context"
    dialog.members.setPlainText(dialog.members.toPlainText().replace("checks diffs", "checks everything"))
    click(dialog.goal.other)
    assert dialog.mode == unifiednew.SESSION_MODE and dialog.rows["model"].value == "opus"
    assert told(dialog) == ["One session: Claude Code · opus · high · 400k context. One small thing."]
    assert dialog.goal.other.text() == "or a team: a lead and 3 members"
    dialog.rows["model"].pick("sonnet")
    key(dialog.prompt, OTHER, CTRL)
    assert dialog.mode == unifiednew.TEAM_MODE and "checks everything" in dialog.members.toPlainText()  # as he left it
    key(dialog.prompt, OTHER, CTRL)
    assert dialog.mode == unifiednew.SESSION_MODE and dialog.rows["model"].value == "sonnet"
    key(dialog.prompt, *BACK)
    assert noted(dialog).startswith("You changed the model and the members after the plan")
    key(dialog.prompt, *BACK)
    assert fields(dialog) == was and dialog.goal.other.isHidden()
    assert dialog.prompt.toPlainText() == FIRST


def test_undo_after_there_and_back_is_the_session_it_was(qapp, world, opened):
    dialog = routed(qapp, world, opened, replace(world.plan, other=ONE))
    was = fields(dialog)
    ask_route(qapp, dialog)
    key(dialog.prompt, OTHER, CTRL)
    key(dialog.prompt, OTHER, CTRL)
    assert dialog.mode == unifiednew.TEAM_MODE
    key(dialog.prompt, *BACK)
    assert fields(dialog) == was  # it stayed on Team


def test_the_other_way_beside_a_team_at_work(qapp, world, opened):
    shop_team = teams.new_team("shop", world.shop, "Storefront", teams.parse_members("lead: lead\napi: api", lead_ok=True))
    adds = unirouter.Plan(kind=unirouter.ADD_TO, why="It adds to it", lines="tests: checkout tests", count=1, team="shop",
                          to="shop-lead", message="Tests joins.")
    dialog = routed(qapp, world, opened, replace(ONE, other=adds), working=[(shop_team, {"lead", "api"})])
    was = fields(dialog)
    ask_route(qapp, dialog)
    assert dialog.goal.other.text() == "or for shop, at work here: more members"
    click(dialog.goal.other)
    assert dialog.team_form.toward is not None and dialog.members.toPlainText() == "tests: checkout tests"
    dialog.members.setPlainText("tests: all tests")
    click(dialog.goal.other)
    assert dialog.team_form.toward is None and dialog.mode == unifiednew.SESSION_MODE
    click(dialog.goal.other)
    assert dialog.team_form.toward is not None and dialog.members.toPlainText() == "tests: all tests"
    key(dialog.prompt, *BACK)
    key(dialog.prompt, *BACK)
    assert fields(dialog) == was


def test_no_other_way_no_word_of_it_and_none_for_another_project(qapp, world, opened):
    dialog = routed(qapp, world, opened, replace(world.plan, other=ONE), mode=unifiednew.TEAM_MODE)
    ask_route(qapp, dialog)
    dialog.toggle_folder(folder_key(world.api))
    assert dialog.goal.other.isHidden() and dialog.goal.undo.isHidden()
    key(dialog.prompt, OTHER, CTRL)
    assert dialog.mode == unifiednew.TEAM_MODE  # nothing to go to
    assert {"Ctrl+J", "Ctrl+Shift+R"} <= {one for one, _does in unifiednew.KEYS}


@pytest.mark.parametrize("size", [(1460, 880), (1060, 600)])
def test_questions_a_plan_and_its_ways_have_room_together(qapp, world, opened, size):
    long = replace(ONE, cli="agy", pick=picks.Pick("gemini-4-neon-high", "", ""))
    dialog = routed(qapp, world, opened, replace(world.plan, why="They can run in parallel. " * 9, other=long))
    ask_route(qapp, dialog)
    dialog.resize(*size)
    dialog.improved(FIRST, world.better, "", tuple("Which of the screens is the slow one, and when? " * 6 for _ in range(2)))
    qapp.processEvents()
    goal = dialog.goal
    spots = [part.geometry() for part in (goal.prompt, goal.told, goal.other, goal.undo)]
    for i, one in enumerate(spots):
        assert goal.rect().contains(one) and not any(one.intersects(two) for two in spots[i + 1:])
    assert goal.other.width() == goal.other.wide() and goal.undo.width() == goal.undo.wide()
    assert goal.geometry().bottom() < dialog.stage.geometry().top() and dialog.stage.height() >= 251
    assert dialog.scroll.horizontalScrollBar().maximum() == 0
