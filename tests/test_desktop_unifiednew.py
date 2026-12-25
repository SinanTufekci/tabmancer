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

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid
from test_desktop_handover import until

from tabmancer import agy, clis, improve, picks, teamforms, teams, unirouter
from tabmancer.desktop import newsession, unifiednew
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
    assert "Antigravity · Neon (High)" in drawn and "Codex · gpt-5.4" in drawn and "Claude · opus" in drawn
    assert "Router → New team" in text_of(dialog.route_banner)
    assert "a lead and 3 members" in text_of(dialog.route_banner)  # and four tabs, said below it
    assert "Opens 4 tabs" in text_of(dialog.team_preview_card.title)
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
    assert dialog.row_widgets["agy-model"].isVisible()
    assert dialog.row_widgets["agy-effort"].isVisible()
    assert dialog.rows["agy-model"].words == ["chain", "gemini-4-neon", "gemini-4-hydrogen", "gemini-4-carbon"]
    assert not any(agy.is_claude(w) for w in dialog.rows["agy-model"].words)
    assert "auto (High)" in dialog.rows["agy-effort"].labels.values()
    assert "Antigravity · Neon (High)" in text_of(dialog.opens_card.title)

    # Picking Carbon switches effort row to Carbon's own tiers (no XHigh)
    dialog.rows["agy-model"].pick("gemini-4-carbon")
    qapp.processEvents()
    assert dialog.rows["agy-effort"].words == ["low", "medium", "high"]
    dialog.rows["agy-effort"].pick("medium")
    qapp.processEvents()
    assert dialog.session_pick() == picks.Pick("gemini-4-carbon-medium")
    assert "Antigravity · Carbon (Medium)" in text_of(dialog.opens_card.title)
    assert "Carbon (Medium)" in text_of(dialog.pick_words)

    # Picking chain + xhigh uses Neon XHigh
    dialog.rows["agy-model"].pick("chain")
    qapp.processEvents()
    dialog.rows["agy-effort"].pick("xhigh")
    qapp.processEvents()
    assert dialog.session_pick() == picks.Pick("gemini-4-neon-xhigh")
    assert "Antigravity · Neon (XHigh)" in text_of(dialog.opens_card.title)


def test_stale_route_discarded_when_prompt_changes_and_fallback_banner_shown(qapp, world, opened):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("Build Stripe checkout with backend, frontend and review")
    world.gate = threading.Event()
    key(dialog.prompt, Qt.Key.Key_R, CTRL)
    until(qapp, lambda: world.routed)
    # User edits prompt while router is in flight -> cancels pending route
    dialog.prompt.setPlainText("Fix one small typo in docs")
    assert not dialog.routing and not dialog.route_banner.isVisible()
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
    assert "Fallback → Session" in text_of(dialog.route_banner)


def test_unified_dialog_layout_has_no_overlaps_or_clipping_in_team_mode(qapp, world, opened):
    shop_team = teams.new_team("shop", world.shop, "Storefront",
                               teams.parse_members("lead: lead\napi: api", lead_ok=True))
    dialog = opened.make(
        mode=unifiednew.TEAM_MODE,
        ticked={folder_key(world.shop)},
        working=[(shop_team, {"lead", "api"})],
    )
    dialog.prompt.setPlainText("Line 1\nLine 2\nLine 3\nLine 4\nLine 5")
    dialog.improve_note.outcome = ("✓ improved (132 → 149 words) · Ctrl+Z puts yours back", "#22c55e")
    dialog.improve_note.about = dialog.prompt.toPlainText()
    dialog.apply_plan(unirouter.Plan(
        kind=unirouter.NEW_TEAM,
        why="Backend, frontend, panels, wrapped, and space can run cleanly in parallel",
        team_name="demo-upgrade",
        lines=(
            "lead: coordinates upgrade @opus @high\n"
            "api: backend endpoints [src/api] @sonnet @medium\n"
            "ui: desktop panels [src/ui] @agy\n"
            "tests: automated test suite [tests] @codex @gpt-5.4\n"
            "docs: user guides [docs] @haiku @low"
        ),
        count=4,
        lead=True,
    ))
    dialog.resize(1140, 740)
    qapp.processEvents()

    # 1. Zero overlap inside Goal card: prompt -> prompt_bar_holder -> at_work -> route_banner
    prompt_rect = dialog.prompt.geometry()
    bar_rect = dialog.prompt_bar_holder.geometry()
    at_work_rect = dialog.at_work.geometry()
    banner_rect = dialog.route_banner.geometry()
    assert dialog.at_work.isVisible() and dialog.route_banner.isVisible()
    assert prompt_rect.bottom() < bar_rect.top()
    assert bar_rect.bottom() < at_work_rect.top()
    assert at_work_rect.bottom() < banner_rect.top()
    assert not prompt_rect.intersects(bar_rect)

    # 2. Banners are tall enough for their wrapped label content (not vertically clipped)
    assert dialog.at_work.height() >= dialog.at_work.label.sizeHint().height()
    assert dialog.route_banner.height() >= dialog.route_banner.label.sizeHint().height()

    # 3. Project list disables horizontal scrollbar and fits Antigravity without clipping
    assert dialog.folders.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    api_row = dialog.folders.item(1).text()
    assert "Antigravity" in api_row

    # 4. Preview card uses a QScrollArea, right column fits horizontally without clipping, and cards do not overlap
    assert dialog.team_drawn_scroll.widget() is dialog.team_drawn
    assert dialog.folders_card.width() >= 400
    assert dialog.right_scroll.width() >= 560
    assert dialog.right_pane.width() <= dialog.right_scroll.viewport().width()
    assert dialog.prompt_card.geometry().bottom() < dialog.team_card.geometry().top()
    assert dialog.team_card.geometry().bottom() < dialog.team_preview_card.geometry().top()
    assert "Antigravity · Neon (High)" in text_of(dialog.team_drawn)


def test_improve_and_route_labels_reflect_active_backend_dynamically(qapp, world, opened, monkeypatch):
    from tabmancer import summarize

    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("Refactor the session parser cleanly")

    monkeypatch.setattr(summarize, "backend", lambda: "claude")
    dialog.improve_note.since = dialog.clock()
    dialog.show_improving()
    assert f"improving with {improve.MODEL}" in text_of(dialog.improve_line)

    # Switching main CLI / backend after dialog opened updates both improve and route labels dynamically
    monkeypatch.setattr(summarize, "backend", lambda: "agy")
    dialog.show_improving()
    assert "improving with Antigravity · Neon (High)" in text_of(dialog.improve_line)
    dialog.improve_note.since = None

    dialog.routing = True
    dialog.route_since = dialog.clock()
    dialog.show_route_banner()
    assert "Routing with Antigravity · Neon (High)" in text_of(dialog.route_banner)


def test_agy_out_of_quota_or_not_installed_blocks_submit_and_keeps_prompt(qapp, world, opened, monkeypatch):
    dialog = opened.make(ticked={folder_key(world.shop)})
    dialog.prompt.setPlainText("Keep this multi-line prompt intact\nsecond line")
    dialog.cli_picked("agy")
    qapp.processEvents()

    # All chain models out of quota: ready pill shows unavailable and submit does not close dialog.
    monkeypatch.setattr(agy, "resolve", lambda model="", usage=None, now=None: ("", "Neon and Hydrogen out"))
    dialog.refresh_view()
    assert "unavailable" in text_of(dialog.ready)
    dialog.submit(force=True)
    assert not dialog.answered and dialog.isVisible() and opened.sessions == []
    assert "Neon and Hydrogen out" in text_of(dialog.note)
    assert "Keep this multi-line prompt intact" in dialog.prompt.toPlainText()

    # Antigravity not installed: also blocks submit cleanly and keeps prompt.
    monkeypatch.setattr(agy, "installed", lambda: False)
    dialog.refresh_view()
    assert "unavailable" in text_of(dialog.ready)
    dialog.submit(force=True)
    assert not dialog.answered and dialog.isVisible() and opened.sessions == []
    assert "not installed" in text_of(dialog.note)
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
    assert "unavailable" in text_of(dialog.ready)
    monkeypatch.setattr(agy, "resolve", lambda model="", usage=None, now=None: ("gemini-4-neon-high", "40% left"))
    dialog.answered_by(dialog, "quota", True)
    assert "ready" in text_of(dialog.ready)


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
    assert "session 65% left" in text_of(dialog.quota_headroom)
    assert "week 28% left" in text_of(dialog.quota_headroom)

    # Switching to Antigravity surfaces cached chain model headroom (or out-of-quota pill).
    monkeypatch.setattr(
        agy, "quota_view",
        lambda quota=None, now=None: {"chain": [{"name": "Neon", "left": 74.0, "back": None}]},
    )
    dialog.cli_picked("agy")
    assert "Neon 74% left" in text_of(dialog.quota_headroom)

    monkeypatch.setattr(
        agy, "quota_view",
        lambda quota=None, now=None: {"chain": [{"name": "Neon", "left": 0.0, "back": "18:00"}]},
    )
    dialog.show_session_pick()
    assert "chain out" in text_of(dialog.quota_headroom)


def test_quiet_workers_defaults_on_toggles_with_ctrl_k_and_updates_role_preview(qapp, world, opened):
    dialog = opened.make(mode=unifiednew.TEAM_MODE, folder=world.shop)
    dialog.set_team_name("checkout", auto=False)
    dialog.prompt.setPlainText("Add Stripe checkout with tests")
    assert dialog.team_form.quiet_workers is True
    assert dialog.quiet_btn.isEnabled() and dialog.quiet_btn.text() == "[x] Quiet workers"

    # Toggle off with Ctrl+K and check role preview on a worker line omits the quiet rule.
    key(dialog.team_name, Qt.Key.Key_K, CTRL)
    assert dialog.team_form.quiet_workers is False and dialog.quiet_btn.text() == "[ ] Quiet workers"
    lines = dialog.members.toPlainText().splitlines()
    worker_idx = next(i for i, line in enumerate(lines) if not line.startswith("lead"))
    cursor = dialog.members.textCursor()
    cursor.setPosition(sum(len(ln) + 1 for ln in lines[:worker_idx]))
    dialog.members.setTextCursor(cursor)
    key(dialog.members, Qt.Key.Key_G, CTRL)
    roles = [w for w in qapp.topLevelWidgets() if isinstance(w, unifiednew.RoleDialog) and w.isVisible()]
    assert roles and "not your tab" not in roles[0].role.toPlainText()
    for r in roles:
        r.reject()
    qapp.processEvents()

    # Toggle back on via button click and check role preview includes it.
    QTest.mouseClick(dialog.quiet_btn, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert dialog.team_form.quiet_workers is True and dialog.quiet_btn.text() == "[x] Quiet workers"
    dialog.activateWindow()
    dialog.members.setFocus()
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
    assert not dialog.quiet_btn.isEnabled() and dialog.quiet_btn.text() == "[ ] Quiet workers"
    key(dialog.team_name, Qt.Key.Key_K, CTRL)
    assert "Peers each talk to you directly" in text_of(dialog.note)

    # Back to a lead team with quiet_workers off: created team carries quiet_workers=False.
    dialog.members.setPlainText(f"{teamforms.LEAD_LINE}\napi: endpoints")
    dialog.quiet_btn.click()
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
    assert "api" in text_of(dialog.opens) and "shop" not in text_of(dialog.opens)
    assert "opens the highlighted project" in text_of(dialog.help)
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
    assert "opens the ticked one: shop" in text_of(dialog.help)
    key(dialog.folders, Qt.Key.Key_Space)
    assert "opens the 2 ticked: shop, api" in text_of(dialog.help)
    key(dialog.folders, Qt.Key.Key_Space)
    key(dialog.folders, Qt.Key.Key_Return)
    assert [names(r) for r in opened.sessions] == [["shop"]]


def test_nothing_ticked_the_button_the_card_and_ctrl_s_agree(qapp, world, opened):
    dialog = opened.make()
    assert dialog.submit_btn.isEnabled() and "Open 1 session" in dialog.submit_btn.text()
    assert "Opens 1 tab" in text_of(dialog.opens_card.title) and "shop" in text_of(dialog.opens)
    dialog.filter.setText("no such project")
    assert not dialog.submit_btn.isEnabled() and not text_of(dialog.ready)
    assert "Opens nothing yet" in text_of(dialog.opens_card.title)
    dialog.filter.clear()
    key(dialog.prompt, Qt.Key.Key_S, CTRL)
    assert [names(r) for r in opened.sessions] == [["shop"]]


def test_session_to_team_and_back_keeps_every_tick(qapp, world, opened):
    both = {folder_key(world.shop), folder_key(world.api)}
    dialog = opened.make(ticked=both)
    key(dialog.folders, Qt.Key.Key_M, CTRL)
    assert dialog.session_form.ticked == {folder_key(world.shop)} and "2 ticks come back" in text_of(dialog.note)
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


# --- its notes --------------------------------------------------------------------------------------------


def test_a_note_goes_once_what_it_asks_for_is_there(qapp, world, opened):
    dialog = opened.make()
    for which in (Qt.Key.Key_E, Qt.Key.Key_R):
        dialog.prompt.clear()
        key(dialog.prompt, which, CTRL)
        assert dialog.note.isVisible() and "needs a prompt" in text_of(dialog.note)
        dialog.prompt.setPlainText("Fix")
        assert dialog.note.isVisible()  # one word is not enough yet
        dialog.prompt.setPlainText("Fix the made-up login")
        assert not dialog.note.isVisible() and not dialog.note.text()
    assert not world.improves and not world.routed


def test_a_note_goes_after_its_seconds(qapp, world, opened):
    dialog = opened.make()
    dialog.say(Note("a moment", seconds=0.05))
    assert dialog.note.isVisible() and dialog.note_timer.isActive()
    until(qapp, lambda: not dialog.note.isVisible())
    dialog.say(Note("no time named"))
    assert dialog.note_timer.interval() == unifiednew.NOTE_SECONDS * 1000
    dialog.say(Note("longer", "error", 8))  # the next one's own time
    assert dialog.note_timer.interval() == 8000 and "longer" in text_of(dialog.note)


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
    for area in (dialog.left_scroll, dialog.right_scroll):  # nothing cut at a side, all of it to be reached
        assert area.widget().width() <= area.viewport().width()
        reach = area.verticalScrollBar().maximum()
        assert area.widget().height() <= area.viewport().height() + reach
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
    assert dialog.user_named and not dialog.team_form.quiet_workers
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
