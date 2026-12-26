"""Tests for the left Tokens panel (rail.TokensPanel + spacecanvas.LeftHud) and right Up Next panel
(spacecanvas.ActivityHud + main.sync_canvas_hud project resolution)."""

from __future__ import annotations

import dataclasses
import importlib
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QDialog

from tabmancer import demo, shutdowns, tokens
from tabmancer import viewmodel as VM
from tabmancer.desktop import frame, look, main, rail
from tabmancer.desktop import spacecanvas as SC
from tabmancer.sessions import Exit, Session, Status, folder_key
from tabmancer.store import DashSnapshot

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-panels-tests"])


@pytest.fixture
def world(tmp_path, monkeypatch):
    for name in frame.DEMO_ENV:
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    told: list[str] = []
    for module, name, value in demo.stand_ins(tmp_path, live, told.append):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    return told


def _open_window(qapp, *, workspace: str = "canvas"):
    win = main.MainWindow(start=False, demo=True, workspace=workspace)
    win.resize(1400, 860)
    win.show()
    win.poll()
    deadline = time.monotonic() + 20.0
    while win.waiting and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()
    return win


def _sample_report(today: date) -> tuple[tokens.Report, dict[str, Session]]:
    first = today - timedelta(days=6)
    cells = {}
    for offset, amt in enumerate((100_000, 200_000, 0, 300_000, 150_000, 250_000, 400_000)):
        day_ord = (first + timedelta(days=offset)).toordinal()
        if amt:
            cells[("s1", day_ord)] = tokens.Tokens(
                input=amt // 10,
                cache_write=amt // 10,
                cache_read=(amt * 7) // 10,
                output=amt // 10,
            )
    report = tokens.Report(
        first=first,
        days=7,
        cells=cells,
        folders={"s1": "C:/repos/shop"},
    )
    sess = {
        "s1": Session(
            session_id="s1",
            path=Path("s1.jsonl"),
            cwd="C:/repos/shop",
            title="Checkout tests",
            exit=Exit.RUNNING,
            status=Status.RUNNING,
            live_state="idle",
            turn_over=True,
            last_active=datetime.now(),
        )
    }
    return report, sess


def test_tokens_panel_summary_hover_and_footer_visibility(qapp) -> None:
    today = date.today()
    report, sess = _sample_report(today)
    snap = DashSnapshot(
        at=datetime.now(),
        view=VM.build(sess, hidden=set(), pinned=set(), git={}, team_states={}, tokens={}, limits=[], armed={}, queued={}),
        sessions=sess,
        team_states={},
        hidden=set(),
        pinned=set(),
        report=report,
    )

    panel = rail.TokensPanel("#d97757")
    panel.resize(220, 118)
    panel.show()
    panel.set(snap, VM.ALL_PROJECTS, "")
    qapp.processEvents()

    assert panel.count == "today 400k"
    assert not panel.summary.counting
    assert panel.summary.today == 400_000
    assert panel.summary.week == 1_400_000
    assert panel.summary.avg == 200_000
    assert panel.summary.cache_pct == 70
    assert panel.summary.delta_pct is not None and panel.summary.delta_pct > 0
    assert panel.summary_lbl.isVisible()
    assert "7d 1.4M" in panel._summary_full and "70% cache" in panel._summary_full

    # Hovering a bar updates _hovered and produces a rich tooltip ending with tokens in <where>
    panel.set(snap, folder_key("C:/repos/shop"), "shop")
    assert panel.week.tip(len(panel.week.days) - 1).endswith("tokens in shop")
    assert "% of 7d" in panel.week.tip(len(panel.week.days) - 1)
    assert "cache" in panel.week.tip(len(panel.week.days) - 1)

    panel.week.resize(200, 80)
    pt = QPointF(185.0, 40.0)
    panel.week.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, pt, pt, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    assert panel.week._hovered == 6
    assert not panel.week.grab().isNull()
    panel.week.leaveEvent(QEvent(QEvent.Type.Leave))
    assert panel.week._hovered is None

    # Compact height (Classic TOKENS_ROOM = 76) hides footer cleanly so chart keeps >= 64px
    panel.setFixedHeight(76)
    qapp.processEvents()
    assert not panel.summary_lbl.isVisible()
    assert panel.week.height() >= 64

    # Double-click emits stats_requested
    asked: list[bool] = []
    panel.stats_requested.connect(lambda: asked.append(True))
    panel.mouseDoubleClickEvent(QMouseEvent(QEvent.Type.MouseButtonDblClick, QPointF(20, 20), QPointF(20, 20), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    assert asked == [True]

    # Resetting report to None returns to counting state
    panel.set(dataclasses.replace(snap, report=None), VM.ALL_PROJECTS, "")
    assert panel.count == rail.COUNTING and panel.summary.counting and not panel.summary_lbl.isVisible()

    panel.close()
    panel.deleteLater()
    qapp.processEvents()


def test_left_hud_tokens_header_and_stats_button(qapp, world) -> None:
    win = _open_window(qapp)
    try:
        hud = win.canvas.left_hud
        assert not win.token_panel.summary.counting
        assert hud.tokens_count.text().startswith("today ")
        assert hud.tokens_stats_btn.isVisible()
        assert win.token_panel.summary_lbl.isVisible()

        clicked: list[bool] = []
        hud.stats_requested.connect(lambda: clicked.append(True))
        hud.tokens_stats_btn.click()
        assert clicked == [True]

        # Narrowing to a project updates both TokensPanel and LeftHud
        shop = next(row for row in win.rail.projects.rows if row.name == "shop")
        win.set_project(shop.key)
        qapp.processEvents()
        assert win.token_panel.summary.where == "shop"
        assert "shop" in hud.tokens_count.toolTip()
    finally:
        for dialog in win.findChildren(QDialog):  # the stats the button opened: left open, it kept the mouse from the next test
            dialog.close()
        win.settle()
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_session_project_name_strips_worktree_bus_and_root() -> None:
    assert SC.session_project_name(r"C:\repos\alpha") == "alpha"
    assert SC.session_project_name(r"C:\repos\alpha\.claude\worktrees\worker-1") == "alpha"
    assert SC.session_project_name(r"C:\Temp\tabmancer-bus\shop-ui", team_project="shop") == "shop"
    assert SC.session_project_name(r"C:\Temp\tabmancer-bus\shop-ui", fallback_title="ui build") == "ui build"
    assert SC.session_project_name("C:\\", fallback_title="root task") == "root task"
    assert SC.session_project_name("", fallback_title="untitled") == "untitled"


def test_up_next_resolves_project_and_deduplicates_team_members(qapp, world) -> None:
    win = _open_window(qapp)
    try:
        items = win.canvas.activity_hud._items
        assert items, "demo mode should populate Up Next"
        team_items = [it for it in items if it.is_team]
        session_items = [it for it in items if not it.is_team]
        assert team_items
        # Team rows include project name in subtitle and non-empty tooltip
        assert any("shop" in it.subtitle for it in team_items)
        assert all(it.tooltip for it in items)

        # Sessions belonging to a shown team must not appear again as standalone Up Next rows
        shown_team_sids = {
            m.session
            for tv in win.snap.view.teams
            if any(it.key == tv.name for it in team_items)
            for m in tv.members
            if m.session
        }
        assert not ({it.key for it in session_items} & shown_team_sids)

        # Simulate a worktree session in shown -> Up Next must display parent project ('alpha'), not 'worker-2'
        wt_session = Session(
            session_id="wt-sess-1",
            path=Path("wt.jsonl"),
            cwd=r"C:\repos\alpha\.claude\worktrees\worker-2",
            title="Fix queue sorting",
            exit=Exit.RUNNING,
            status=Status.RUNNING,
            live_state="idle",
            turn_over=True,
            last_active=datetime.now() + timedelta(minutes=5),
        )
        win.snap.sessions["wt-sess-1"] = wt_session
        win.sync_canvas_hud([wt_session])
        qapp.processEvents()
        wt_items = [it for it in win.canvas.activity_hud._items if it.key == "wt-sess-1"]
        assert len(wt_items) == 1
        assert wt_items[0].title == "alpha"
        assert "Fix queue sorting" in wt_items[0].subtitle
        assert "worker-2" in wt_items[0].tooltip
    finally:
        win.settle()
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_tour_overlay_uses_dynamic_accent_and_left_rail_anchor(qapp, tmp_path, monkeypatch) -> None:
    from tabmancer.desktop import tour

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    with frame.made_up_world(True):
        win = main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            win.resize(1360, 820)
            win.show()
            qapp.processEvents()
            overlay = tour.TourOverlay(win, "#10b981")
            assert "rgba(16, 185, 129" in overlay.badge_lbl.styleSheet()
            overlay.step = 3  # anchor == "left"
            overlay.reposition()
            expanded_x = overlay.x()
            win.canvas.left_hud.set_collapsed(True)
            win.canvas.layout_huds()
            overlay.reposition()
            collapsed_x = overlay.x()
            assert collapsed_x < expanded_x
            assert collapsed_x >= win.canvas.left_hud.geometry().right()
            overlay.dismiss()
            qapp.processEvents()
        finally:
            win.settle()
            win.close()
            win.deleteLater()
            qapp.processEvents()


def test_legend_wraps_when_narrow_and_tour_bubbles_clamp_to_narrow_parent(qapp) -> None:
    from PySide6.QtWidgets import QWidget

    from tabmancer.desktop import tour

    legend = rail.Legend()
    legend.show()
    legend.resize(220, legend.height())
    qapp.processEvents()
    wide_h = legend.height()
    assert wide_h in (rail.Legend.LINE * 2 + 6, rail.Legend.LINE * 3 + 6)  # three in Linux's wider letters
    legend.resize(105, legend.height())
    qapp.processEvents()
    assert legend.height() > wide_h
    assert not legend.grab().isNull()
    legend.close()
    legend.deleteLater()

    host = QWidget()
    host.resize(340, 480)
    host.show()
    overlay = tour.TourOverlay(host, look.ACCENT)
    overlay.reposition()
    assert overlay.width() <= 340 - 28
    assert overlay.x() >= 14 and overlay.x() + overlay.width() <= host.width() - 14

    assert not overlay.grab().isNull()
    overlay.deleteLater()
    host.close()
    host.deleteLater()
    qapp.processEvents()


def test_keybar_reflows_trailing_pairs_when_narrow_and_projectlist_tracks_hover(qapp) -> None:
    from tabmancer.desktop.widgets import KeyBar

    bar = KeyBar([("Enter", "open"), ("j", "needs you"), ("/", "find"), ("u", "stats"), ("?", "keys")],
                 note="greyed: not yet")
    bar.resize(900, 32)
    bar.show()
    qapp.processEvents()
    assert all(p.isVisible() for p in bar._pairs)
    assert bar._note_lbl is not None and bar._note_lbl.isVisible()

    bar.resize(210, 32)
    qapp.processEvents()
    assert bar._pairs[0].isVisible()
    assert any(not p.isVisible() for p in bar._pairs[1:])
    assert not bar._note_lbl.isVisible()
    bar.close()
    bar.deleteLater()

    plist = rail.ProjectList(look.ACCENT)
    plist.set([
        VM.ProjectRow(VM.ALL_PROJECTS, "All projects", 2, "", ()),
        VM.ProjectRow("p-alpha", "alpha", 1, "open", ()),
    ], VM.ALL_PROJECTS)
    plist.resize(200, int(plist.top_of(2)))
    plist.show()
    pt = QPointF(40.0, plist.top_of(1) + 10.0)
    plist.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, pt, pt, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    assert plist._hovered == 1
    assert not plist.grab().isNull()
    plist.leaveEvent(QEvent(QEvent.Type.Leave))
    assert plist._hovered is None
    plist.close()
    plist.deleteLater()
    qapp.processEvents()


def test_a_project_wears_the_state_space_gives_its_most_urgent_session(qapp, world) -> None:
    """Red needs you, green waits for you, blue works; the panels are as tall as what they show."""
    win = _open_window(qapp)
    try:
        win.resize(1660, 920)
        qapp.processEvents()
        projects = win.rail.projects

        def colours() -> list[str]:
            named = {row.name: row for row in projects.rows}
            return [projects.mark(named[name])[1] for name in ("shop", "api-server", "cli-tool")]

        assert colours() == [look.RED, look.GREEN, look.BLUE]
        api = next(s.session_id for s in win.snap.sessions.values() if "Rate limiting" in (s.title or ""))
        win.pick_member("", api)
        assert look.GREEN in win.drawer.status.text() and look.RED not in win.drawer.status.text()
        win.canvas.set_mode("list")  # the same beside the List: one table of colours (his pick, 26 Dec)
        assert colours() == [look.RED, look.GREEN, look.BLUE]
        assert look.GREEN in win.drawer.status.text() and look.RED not in win.drawer.status.text()
        win.canvas.set_mode("space")
        assert colours() == [look.RED, look.GREEN, look.BLUE]
        shop = next(state for name, state in win.snap.team_states.items() if name == "shop")
        win._sync_right_hud(shop.sessions["tests"].session_id)
        assert win.canvas.right_hud.target == "tests" and "tests" in win.canvas.right_hud.reply_input.placeholderText()
        left = win.canvas.left_hud
        need = left.height_in(10_000, left.width())
        assert left.height() == need == left.height_in(need, left.width()) > left.height_in(need - 60, left.width())
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


@pytest.mark.parametrize("start", ["canvas", "classic"])
def test_projects_is_as_tall_as_its_lines_from_the_first_layout(qapp, world, start) -> None:
    win = _open_window(qapp, workspace=start)
    try:
        if start == "classic":
            win.resize(1660, 920)
            qapp.processEvents()
            win.apply_workspace("canvas", save=False)
        for _ in range(3):  # the window lays the canvas out in one turn, the canvas its panels in the next
            qapp.processEvents()
        first = win.canvas.left_hud.height()
        win.canvas.layout_huds()
        assert first == win.canvas.left_hud.height()  # as the second layout has it
        for size in ((1660, 920), (1660, 1100)):
            win.resize(*size)
            qapp.processEvents()
            inside = win.rail.widget()
            assert win.rail.viewport().height() == inside.height() == inside.sizeHint().height(), size  # nothing cut, no gap
    finally:
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_up_next_has_the_one_that_waited_longest_first_and_says_how_long(qapp, world) -> None:
    win = _open_window(qapp)
    try:
        now = datetime.now()
        made = [Session(sid, Path(f"{sid}.jsonl"), cwd=rf"C:\repos\{sid}", title=f"the {sid}", exit=Exit.RUNNING, status=Status.RUNNING,
                        live_state=live, last_active=now, since=now - timedelta(minutes=minutes, seconds=2))
                for sid, live, minutes in (("fresh", "idle", 0), ("early", "idle", 40), ("ok", "permission", 3), ("works", "busy", 9))]
        win.snap = dataclasses.replace(win.snap, view=dataclasses.replace(win.snap.view, teams=[]),
                                       sessions={s.session_id: s for s in made})
        win.sync_canvas_hud(made)
        items = win.canvas.activity_hud._items
        assert [(it.key, it.since) for it in items] == [("ok", "3m"), ("early", "40m"), ("fresh", ""), ("works", "")]
        for low in (False, True):
            win.canvas.activity_hud.rows.low = low
            assert not win.canvas.activity_hud.rows.grab().isNull()
    finally:
        win.settle()
        win.close()
        win.deleteLater()
        qapp.processEvents()
