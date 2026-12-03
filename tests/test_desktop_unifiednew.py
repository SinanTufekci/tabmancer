"""Tests for the unified desktop New session / New team dialog (desktop/unifiednew.py).

Offscreen Qt tests covering Session mode, Team mode, mode switching, multi-line prompt keeping Enter
as a newline, quick blank launch, cross-CLI Ctrl+R routing (Single / New team / Add to / Has it),
Ctrl+E improve, and all preserved Team features.
"""

from __future__ import annotations

import importlib
import os
import threading
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid
from test_desktop_handover import until

from tabmancer import agy, clis, improve, picks, teamforms, teams, unirouter
from tabmancer.desktop import newsession, unifiednew
from tabmancer.newforms import Project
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

    def improve_goal(text, folder):
        kept.improves.append((text, folder, threading.current_thread()))
        wait()
        return kept.better

    def refresh_quota(timeout=25, now=None):
        kept.quotas.append(threading.current_thread())
        return True

    def resolve(model="", usage=None, now=None):
        return (model if model in agy.DEFAULT_CHAIN else NEON), ""

    monkeypatch.setattr(unirouter, "suggest_plan", suggest_plan)
    monkeypatch.setattr(improve, "improve_goal", improve_goal)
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

    def make(mode=unifiednew.SESSION_MODE, ticked=frozenset(), working=(), taken=frozenset(), folder=""):
        dialog = unifiednew.UnifiedNewDialog(
            parent, world.found, set(ticked), set(taken), list(working), asker, "#00b4d8",
            initial_mode=mode, initial_folder=folder,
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
    assert dialog.session_card.isVisible() and not dialog.team_card.isVisible()
    dialog.prompt.setFocus()
    QTest.keyClicks(dialog.prompt, "Line one")
    key(dialog.prompt, Qt.Key.Key_Return)
    QTest.keyClicks(dialog.prompt, "Line two")
    assert opened.sessions == [] and dialog.prompt.toPlainText() == "Line one\nLine two"
    assert "Opens 2 tabs" in text_of(dialog.opens_card.title)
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
    assert dialog.team_card.isVisible() and dialog.runs_card.isVisible() and not dialog.session_card.isVisible()
    key(dialog.team_name, Qt.Key.Key_O, CTRL)  # Team mode: toggles worktrees
    assert dialog.team_form.worktrees and "[x] Own git worktrees" in dialog.wt_btn.text()


def test_router_can_switch_from_session_to_mixed_team_with_auto_name(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("Build Stripe checkout with backend, frontend and review")
    world.gate = threading.Event()
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: world.routed)
    assert world.routed[0][3] is not MAIN
    assert dialog.route_banner.isVisible() and "Routing" in text_of(dialog.route_banner)
    world.gate.set()
    until(qapp, lambda: not dialog.routing)
    assert dialog.mode == unifiednew.TEAM_MODE
    assert dialog.team_name.text() == "checkout-flow"
    drawn = text_of(dialog.team_drawn)
    assert "Antigravity · Neon" in drawn and "Codex · gpt-5.4" in drawn and "Claude · opus" in drawn
    assert "Router → New team" in text_of(dialog.route_banner)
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
    assert "Router → Session" in text_of(dialog.route_banner)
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
    assert dialog.at_work.isVisible() and "shop" in text_of(dialog.at_work)
    dialog.prompt.setPlainText("Add end-to-end checkout tests for shop")
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: not dialog.routing)
    assert dialog.mode == unifiednew.TEAM_MODE and dialog.team_form.toward is not None
    key(dialog.members, Qt.Key.Key_S, CTRL)
    assert len(opened.teams) == 1 and isinstance(opened.teams[0], JoinTeam)

    # HAS_IT + Ctrl+N leaves toward
    world.plan = unirouter.Plan(kind=unirouter.HAS_IT, why="Already covered", team="shop",
                                to="shop-lead", message="Handle refunds too")
    dialog2 = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop, working=[(shop_team, {"lead", "api"})])
    dialog2.prompt.setPlainText("Handle Stripe refund webhooks in shop")
    key(dialog2.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: not dialog2.routing)
    assert dialog2.team_form.toward is not None
    key(dialog2.members, Qt.Key.Key_N, CTRL)
    assert dialog2.team_form.toward is None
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
    assert dialog.most_row.isVisible() and dialog.members.toPlainText() == teamforms.LEAD_LINE
    dialog.most.setText("3")
    key(dialog.team_name, Qt.Key.Key_B, CTRL)
    assert dialog.team_form.background
    key(dialog.members, Qt.Key.Key_G, CTRL)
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
