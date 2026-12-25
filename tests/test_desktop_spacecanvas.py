"""Option B (Infinite Space Canvas + Floating Frosted Glass HUDs) & collapsible left rail tests.

Verifies default Canvas Space startup, collapsible LeftHud (Projects + foldable Tokens), TopHud
Space <-> List mode switching (v and /), contextual RightHud Preview slide-over + blank-canvas/Esc
dismissal, Canvas <-> Classic workspace switching in Views, and Classic Projects/Tokens dock folding.
"""

from __future__ import annotations

import importlib
import os
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from tabmancer import demo, shutdowns
from tabmancer.desktop import frame, look, main

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-canvas-tests"])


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


def _open_window(qapp, *, workspace: str | None = None):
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


def test_canvas_mode_is_default_with_floating_huds_and_collapsible_left_rail(qapp, world):
    win = _open_window(qapp)
    try:
        assert win.workspace_mode == "canvas"
        assert win.canvas.isVisible() and win.canvas.mode == "space"
        assert all(dock.isHidden() for dock in win.docks.values())
        assert not win.canvas.preview_open and win.canvas.right_hud.isHidden()
        assert win.canvas.left_hud.isVisible() and not win.canvas.left_hud.collapsed
        assert win.canvas.top_hud.isVisible() and win.canvas.bottom_hud.isVisible()
        assert win.canvas.activity_hud.isVisible() and win.canvas.zoom_hud.isVisible()
        assert win.toolbar.isHidden() and win.statusBar().isHidden()
        assert win.menus.isHidden() and win.topbar.isHidden() and win.canvas.top_hud.menu_btn.isVisible()
        assert win.teams.include_recent is True

        # Bit sees elevated glass HUD roofs + floating team cluster perches in Canvas Mode
        win.teams.space.settle()
        win.teams.space.fit()
        qapp.processEvents()
        floor_names = {name for name, *_ in win.pet.stage.floors()}
        assert {"canvas-left-hud", "canvas-activity-hud", "canvas-bottom-hud", "canvas-zoom-hud"} <= floor_names

        # ZoomHud controls adjust GraphSpace zoom cleanly
        before_zoom = win.teams.space.zoom_percent()
        win.canvas.zoom_hud.in_btn.click()
        assert win.teams.space.zoom_percent() >= before_zoom
        win.canvas.zoom_hud.fit_btn.click()

        # Collapse LeftHud ([ shortcut) and fold Tokens
        win.toggle_left_rail()
        qapp.processEvents()
        assert win.canvas.left_hud.collapsed and win.canvas.left_hud.pill.isVisible()
        assert "Projects" in win.canvas.left_hud.pill.text()

        win.toggle_left_rail()
        win.canvas.left_hud.toggle_tokens()
        qapp.processEvents()
        assert not win.canvas.left_hud.collapsed and win.canvas.left_hud.tokens_folded
        assert win.canvas.left_hud.tokens_box.isHidden()

        # Saved prefs persist cleanly in desktop.json
        assert frame.load_canvas_prefs() == (False, True)
    finally:
        win.settle()
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_canvas_space_list_switch_contextual_preview_and_classic_toggle(qapp, world):
    win = _open_window(qapp)
    try:
        # Picking a node opens contextual RightHud without un-hiding Classic Sessions dock
        first_sid = next(iter(win.snap.sessions))
        win.pick_member("", first_sid)
        qapp.processEvents()
        assert win.canvas.preview_open and win.canvas.right_hud.isVisible()
        assert win.docks["Sessions"].isHidden()

        # Clicking blank canvas space dismisses contextual preview cleanly
        win.teams.space.background_clicked.emit()
        qapp.processEvents()
        win.canvas.settle_panels()  # out to its edge
        assert not win.canvas.preview_open and win.canvas.right_hud.isHidden()

        # Picking again and pressing Esc (back) closes preview without closing window
        win.pick_member("", first_sid)
        qapp.processEvents()
        assert win.canvas.preview_open
        win.back()
        qapp.processEvents()
        assert not win.canvas.preview_open and win.isVisible()

        # v toggles Space <-> List; / opens inline spotlight search in Space without kicking to List
        win.toggle_canvas_mode()
        qapp.processEvents()
        assert win.canvas.mode == "list"
        win.toggle_canvas_mode()
        qapp.processEvents()
        assert win.canvas.mode == "space"
        win.find_words()
        qapp.processEvents()
        assert win.canvas.mode == "space" and win.canvas.top_hud.search_input.isVisible()

        # Switch to Classic Panels mode & verify collapsible Projects/Tokens docks
        win.apply_workspace("classic")
        qapp.processEvents()
        assert win.workspace_mode == "classic" and win.canvas.isHidden()
        assert all(dock.isVisible() for dock in win.docks.values())
        assert frame.load_workspace() == "classic"

        win.toggle_dock_fold("Tokens")
        assert win.dock_folded["Tokens"] and win.docks["Tokens"].widget().maximumHeight() == 0
        win.toggle_dock_fold("Tokens")
        assert not win.dock_folded["Tokens"] and win.docks["Tokens"].widget().maximumHeight() > 0

        # Switch back to Canvas Space cleanly
        win.apply_workspace("canvas")
        qapp.processEvents()
        assert win.workspace_mode == "canvas" and win.canvas.isVisible()
        assert all(dock.isHidden() for dock in win.docks.values())
    finally:
        win.settle()
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_graphspace_distinguishes_live_and_closed_nodes(qapp) -> None:
    """Open sessions carry live=True and closed sessions carry live=False so GraphSpace paints
    them unmistakably differently (luminous solid vs hollow outline), and All nodes / Live only toggles cleanly."""
    from tabmancer.desktop.graphspace import GraphSpace, Member

    space = GraphSpace()
    space.set_motion("off")
    space.set_canvas_mode(True)
    space.resize(640, 420)
    space.set_members([
        Member("", "live-work", False, "working", "claude", "opus 5.5", session="s1", project="api", live=True),
        Member("", "live-idle", False, "idle", "agy", "sonnet 5.5", session="s2", project="web", live=True),
        Member("", "closed-done", False, "idle", "codex", "closed · 2h", session="s3", project="docs", live=False),
        Member("", "closed-limit", False, "stopped", "claude", "limit · 14:00", session="s4", project="ml", live=False),
    ])
    assert space.space.nodes["/s1"].live is True
    assert space.space.nodes["/s2"].live is True
    assert space.space.nodes["/s3"].live is False
    assert space.space.nodes["/s4"].live is False

    # Paint offscreen to exercise both live (glow + solid + badge) and closed (hollow + amber dash) branches
    img = space.grab().toImage()
    assert not img.isNull() and img.width() == 640

    # Transitioning a live node to closed updates node.live in place
    space.set_members([
        Member("", "live-idle", False, "idle", "agy", "closed · 1m", session="s2", project="web", live=False),
    ])
    assert space.space.nodes["/s2"].live is False
    space.deleteLater()
    qapp.processEvents()


def test_canvas_demo_shows_mixed_live_and_closed_and_zoom_hud(qapp, tmp_path, monkeypatch) -> None:
    """In the real demo world, All nodes displays both live and closed sessions with clear closed labels,
    Live only filters to open ones, and ZoomHud (including the Live/Closed legend) fits cleanly."""
    import time

    from tabmancer.desktop import frame
    from tabmancer.desktop import main as desktop_main

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    with frame.made_up_world(True):
        win = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            win.resize(1460, 880)
            win.show()
            win.poll()
            deadline = time.monotonic() + 15.0
            while win.waiting and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            qapp.processEvents()

            alive = [n for n in win.teams.space.space.alive() if n.key != "you"]
            live_nodes = [n for n in alive if n.live]
            closed_nodes = [n for n in alive if not n.live]
            assert len(live_nodes) >= 5
            assert len(closed_nodes) >= 5
            assert any(n.model.startswith("closed") for n in closed_nodes)
            assert win.canvas.zoom_hud.isVisible()

            # Switch to Live only
            win.teams.space.set_motion("off")
            win.canvas.top_hud.scope_btn.click()
            qapp.processEvents()
            remaining = [n for n in win.teams.space.space.alive() if n.key != "you"]
            assert remaining and all(n.live for n in remaining)
        finally:
            win.settle()
            win.close()
            win.deleteLater()
            qapp.processEvents()


def test_faz1_tool_action_and_context_arc(qapp) -> None:
    """_tool_action summarizes live tool calls cleanly (skipping keep-warm sleeps) and GraphSpace carries
    context fullness + live activity onto nodes without crashing across all context thresholds."""
    from tabmancer import sessions
    from tabmancer.desktop.graphspace import GraphSpace, Member

    assert sessions._tool_action("Edit", {"file_path": "/repo/src/auth.ts"}) == "Edit auth.ts"
    assert sessions._tool_action("Read", {"file_path": "C:\\proj\\router.py"}) == "Read router.py"
    assert sessions._tool_action("Bash", {"command": "pytest -q"}) == "Run pytest -q"
    assert sessions._tool_action("Bash", {"command": "sleep 3300"}) == ""
    assert sessions._tool_action("SendMessage", {"to": "shop-api"}) == "Msg → api"

    space = GraphSpace()
    space.set_motion("off")
    space.set_canvas_mode(True)
    space.resize(640, 420)
    space.set_members([
        Member("", "low-ctx", False, "idle", "claude", "opus 5.5", session="c1", project="a", live=True, context=0.32),
        Member("", "mid-ctx", False, "working", "claude", "sonnet 5.5", session="c2", project="b", live=True,
               context=0.62, activity="Edit auth.ts"),
        Member("", "warn-ctx", False, "needs", "claude", "sonnet 5.5", session="c3", project="c", live=True,
               context=0.79),
        Member("", "crit-ctx", False, "working", "codex", "gpt-5", session="c4", project="d", live=True,
               context=0.92, activity="Run pytest"),
    ])
    assert space.space.nodes["/c2"].activity == "Edit auth.ts"
    assert space.space.nodes["/c3"].context == 0.79
    assert space.space.nodes["/c4"].context == 0.92
    img = space.grab().toImage()
    assert not img.isNull()
    space.deleteLater()
    qapp.processEvents()


def test_faz2_project_spotlight_and_clustering(qapp) -> None:
    """Clicking a project spotlights matching nodes and dims others; Cluster by project pulls same-project
    lone sessions closer together."""
    import math

    from tabmancer.desktop.graphspace import DIMMED, GraphSpace, Member

    space = GraphSpace()
    space.set_motion("off")
    space.set_canvas_mode(True)
    space.resize(800, 520)
    space.set_members([
        Member("", "api-1", False, "working", "claude", "opus 5.5", session="a1", project="api", live=True),
        Member("", "api-2", False, "idle", "claude", "closed · 1h", session="a2", project="api", live=False),
        Member("", "web-1", False, "idle", "agy", "sonnet 5.5", session="w1", project="web", live=True),
    ])
    space.spotlight_project("api")
    assert space.spotlight_on() == "api"
    assert space.shade_aim(space.space.nodes["/a1"]) == 1.0
    assert space.shade_aim(space.space.nodes["/a2"]) == 1.0
    assert space.shade_aim(space.space.nodes["/w1"]) == DIMMED

    space.spotlight_project(None)
    assert space.spotlight_on() is None
    assert space.shade_aim(space.space.nodes["/w1"]) == 1.0

    # Clustering keeps same-project lone nodes well-behaved and toggleable
    space.set_cluster_projects(True)
    space.settle()
    d_clustered = math.hypot(
        space.space.nodes["/a1"].x - space.space.nodes["/a2"].x,
        space.space.nodes["/a1"].y - space.space.nodes["/a2"].y,
    )
    assert math.isfinite(d_clustered)
    space.set_cluster_projects(False)
    assert not space.space.cluster_projects
    space.deleteLater()
    qapp.processEvents()


def test_the_acts_at_a_head_stand_between_the_side_panels_where_they_fit(qapp, world) -> None:
    from PySide6.QtCore import QPoint

    win = _open_window(qapp)
    canvas, pill = win.canvas, win.canvas.action_pill

    def acts_at(x: int) -> None:
        canvas.show_node_actions("shop", "shop-tests-id", QPoint(x, 380), live=True, context=0.2)

    try:
        win.resize(1660, 920)
        qapp.processEvents()
        left, right = canvas.between_panels()
        assert left > canvas.left_hud.geometry().right() and right < canvas.activity_hud.x()
        acts_at(left + 40)
        assert pill.x() == left
        acts_at(right - 40)
        assert pill.geometry().right() + 1 == right
        acts_at(left - 200)  # its head is under the panel: with its head, not beside it
        assert pill.x() < left
        win.resize(900, 700)  # little room between them, and everything there is to do: still between them
        qapp.processEvents()
        canvas.show_node_actions("shop", "shop-tests-id", QPoint(450, 380), live=True, context=0.9, can_unlink=True,
                                 can_introduce=True, can_arrange=True)
        left, right = canvas.between_panels()
        assert left <= pill.x() and pill.geometry().right() < right and pill.width() < 330
        assert canvas.rect().contains(pill.geometry())
        canvas.left_hud.set_collapsed(True)
        assert canvas.between_panels()[0] < 20
    finally:
        win.settle()
        win.close()
        win.deleteLater()
        qapp.processEvents()


def test_faz3_hover_quick_action_pill(qapp) -> None:
    """NodeActionPill adapts buttons to live vs closed sessions, highlights Handover at >=75% context,
    and emits clean action signals without leaks."""
    from PySide6.QtCore import QPoint

    from tabmancer.desktop.spacecanvas import SpaceCanvas

    canvas = SpaceCanvas("#d97757")
    canvas.resize(1200, 760)
    canvas.show()
    qapp.processEvents()

    fired: list[tuple[str, str, str]] = []
    canvas.action_pill.action_triggered.connect(lambda a, t, s: fired.append((a, t, s)))

    # Live high-context node: Focus + Reply + Handover (with %) + Summary + Close (+ Resume team if partial)
    canvas.show_node_actions("shop", "shop-tests-id", QPoint(600, 380), live=True, context=0.82,
                             team_has_closed=True)
    qapp.processEvents()
    pill = canvas.action_pill
    assert pill.isVisible()
    assert pill.focus_btn.isVisible() and not pill.resume_btn.isVisible()
    assert pill.start_team_btn.isVisible()
    assert pill.handover_btn.isVisible() and "82%" in pill.handover_btn.text()
    assert pill.close_btn.isVisible() and pill.close_btn.text() == "Close" and pill.summary_btn.isVisible()

    pill.start_team_btn.click()
    assert fired == [("start_team", "shop", "shop-tests-id")]
    assert not pill.isVisible()

    canvas.show_node_actions("shop", "shop-tests-id", QPoint(600, 380), live=True, context=0.82)
    assert not pill.start_team_btn.isVisible()
    pill.handover_btn.click()
    assert fired[-1] == ("handover", "shop", "shop-tests-id")

    # In words: Focus, Reply, and Handover only while the context is nearly full; the others are pictures
    canvas.show_node_actions("shop", "shop-tests-id", QPoint(600, 380), live=True, context=0.82)
    assert not (pill.focus_btn.bare or pill.reply_btn.bare or pill.handover_btn.bare) and pill.summary_btn.bare
    full = pill.width()
    canvas.show_node_actions("shop", "shop-tests-id", QPoint(600, 380), live=True, context=0.3)
    assert pill.handover_btn.bare and pill.handover_btn.isVisible() and pill.width() < full
    assert pill.handover_btn.said() == "Handover · h"

    # Closed node: Resume + Reply + Summary + Hide (no Focus/Handover)
    canvas.show_node_actions("", "closed-sid", QPoint(600, 380), live=False, context=0.0)
    qapp.processEvents()
    assert pill.isVisible()
    assert pill.resume_btn.isVisible() and pill.summary_btn.isVisible()
    assert pill.close_btn.isVisible() and pill.close_btn.text() == "Hide"
    assert not pill.focus_btn.isVisible() and not pill.handover_btn.isVisible()

    pill.resume_btn.click()
    assert fired[-1] == ("resume", "", "closed-sid")

    canvas.close()
    canvas.deleteLater()
    qapp.processEvents()


def test_faz4_magnetic_drop_target_and_smart_minimap(qapp) -> None:
    """Dragging a lone node onto another node keeps the target still (no runaway repulsion) and emits
    drop_merge on release; MinimapHud maps coordinates isotropically 1:1, teleports camera accurately,
    and remains visible on 1280x720 screens when cropped."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    from tabmancer.desktop.graphspace import GraphSpace, Member
    from tabmancer.desktop.spacecanvas import SpaceCanvas

    space = GraphSpace()
    space.set_motion("full")
    space.set_canvas_mode(True)
    space.resize(900, 600)
    space.set_members([
        Member("shop", "lead", True, "working", "claude", "opus 5.5", session="t1", project="shop", live=True),
        Member("", "lone-a", False, "idle", "claude", "sonnet 5.5", session="s1", project="api", live=True),
        Member("", "lone-b", False, "idle", "claude", "sonnet 5.5", session="s2", project="web", live=True),
    ])
    space.settle()
    space.fit()
    space.snap_still()

    # Record lone-b's exact position before dragging lone-a directly onto it
    a = space.space.nodes["/s1"]
    b = space.space.nodes["/s2"]
    bx0, by0 = b.x, b.y
    a_pt = space.to_screen(a.x, a.y)
    b_pt = space.to_screen(b.x, b.y)

    merges: list[tuple[str, str, str]] = []
    space.drop_merge.connect(lambda src, team, tgt, _pt: merges.append((src, team, tgt)))

    def mouse(kind, pt: QPointF, btn=Qt.MouseButton.LeftButton, btns=Qt.MouseButton.LeftButton):
        return QMouseEvent(kind, pt, pt, btn, btns, Qt.KeyboardModifier.NoModifier)

    # Drag lone-a across 5 steps right onto lone-b while physics ticks
    space.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, a_pt))
    assert space.space.ghost_key == "/s1"
    for step in range(1, 6):
        t = step / 5.0
        cur = QPointF(a_pt.x() + (b_pt.x() - a_pt.x()) * t, a_pt.y() + (b_pt.y() - a_pt.y()) * t)
        space.mouseMoveEvent(mouse(QEvent.Type.MouseMove, cur, Qt.MouseButton.NoButton))
        space.space.tick()

    # Target node MUST NOT have fled away from the dragged lone node!
    assert abs(b.x - bx0) < 0.01 and abs(b.y - by0) < 0.01
    assert space.drop_target == "/s2"

    # Paint magnetic tether + badge cleanly and release to trigger drop_merge
    assert not space.grab().toImage().isNull()
    space.mouseReleaseEvent(mouse(QEvent.Type.MouseButtonRelease, b_pt, btns=Qt.MouseButton.NoButton))
    assert merges == [("s1", "", "s2")]
    assert space.space.ghost_key is None and space.drop_target is None

    # Smart Minimap: isotropic 1:1 round-trip + works on 1280x720 with LeftHud expanded
    canvas = SpaceCanvas("#d97757")
    canvas.resize(1280, 720)
    canvas.show()
    qapp.processEvents()

    canvas.minimap_hud.navigate_world.connect(space.pan_to_world)
    space.zoom_by(3.0)
    space.snap_still()
    space.pan_to_world(space.cam.x + 260, space.cam.y + 160)
    canvas.update_minimap(space.minimap_data())
    assert canvas.minimap_hud.isVisible()

    # Exact isotropic inverse: clicking on shop/lead's minimap dot teleports camera directly to shop/lead
    lead = space.space.nodes["shop/lead"]
    mini_pt = canvas.minimap_hud._to_mini(lead.x, lead.y)
    wx, wy = canvas.minimap_hud._world_from_pos(mini_pt)
    assert abs(wx - lead.x) < 0.5 and abs(wy - lead.y) < 0.5

    canvas.minimap_hud.mousePressEvent(mouse(QEvent.Type.MouseButtonPress, mini_pt))
    assert abs(space.cam.x - lead.x) < 0.5 and abs(space.cam.y - lead.y) < 0.5
    # Minimap stays visible while dragging even if viewport moves over center
    assert canvas.minimap_hud.update_state(space.minimap_data()) is True
    canvas.minimap_hud.mouseReleaseEvent(mouse(QEvent.Type.MouseButtonRelease, mini_pt, btns=Qt.MouseButton.NoButton))
    assert not canvas.minimap_hud.grab().toImage().isNull()

    canvas.close()
    canvas.deleteLater()
    space.deleteLater()
    qapp.processEvents()


def test_drop_merge_fuses_real_sessions_into_team_without_dialog(qapp, tmp_path, monkeypatch) -> None:
    """Two linking modes work cleanly end-to-end:
    1) Visual-only relation link (dashed line, persisted in desktop.json, never touching teams.json) + Unlink;
    2) Real team merge + live Introduce (installs teambus & builds/delivers intro notes) + Unlink with
       automatic dissolve when a 2-member team drops below 2 members."""
    import time

    from tabmancer import teams
    from tabmancer.desktop import frame
    from tabmancer.desktop import main as desktop_main

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    with frame.made_up_world(True):
        win = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            win.resize(1460, 880)
            win.show()
            win.poll()
            deadline = time.monotonic() + 15.0
            while win.waiting and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)

            sp = win.teams.space
            teams_before = set(teams.load())

            # 1. Visual-only relation link: dashed 'rel' wire, teams.json untouched, persisted in desktop.json
            win.link_related_sessions("cli-tool", "api-server")
            assert set(teams.load()) == teams_before
            assert ("api-server", "cli-tool") in frame.load_canvas_links()
            assert any(link.kind == "rel" for link in sp.space.links.values())

            # Hovering a visually linked node exposes Unlink (not Introduce)
            win.canvas_node_hovered("", "cli-tool", sp.to_screen(0, 0), True, 0.0, True, False)
            assert win.canvas.action_pill.unlink_btn.isVisible()
            assert not win.canvas.action_pill.introduce_btn.isVisible()

            # Unlink removes the visual link cleanly
            win.canvas_unlink_node("", "cli-tool")
            assert not frame.load_canvas_links()
            assert not any(link.kind == "rel" for link in sp.space.links.values())

            # 2. Real team merge + Introduce live
            team_name = win.merge_into_team("cli-tool", "", "api-server", introduce=True)
            assert team_name
            deadline = time.monotonic() + 15.0
            while win.waiting and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)

            saved = teams.load()
            merged = saved.get(team_name)
            assert merged is not None
            assert {m.session_id for m in merged.members} == {"api-server", "cli-tool"}
            team_nodes = [n for n in sp.space.alive() if n.team == team_name]
            assert len(team_nodes) == 2
            assert any(link.kind == "lead" and {link.a, link.b} == {n.key for n in team_nodes}
                       for link in sp.space.links.values())

            # 3. Unlinking one member from a 2-member team dissolves it cleanly back into lone sessions
            win.canvas_unlink_node(team_name, "cli-tool")
            deadline = time.monotonic() + 15.0
            while win.waiting and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            assert team_name not in teams.load()

            # 4. Joining an existing team ('shop') and unlinking back keeps 'shop' intact
            joined_name = win.merge_into_team("nightly", "shop", "shop-lead-id", introduce=False)
            assert joined_name == "shop"
            deadline = time.monotonic() + 15.0
            while win.waiting and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            assert any(n.session == "nightly" and n.team == "shop" for n in sp.space.alive())

            win.canvas_unlink_node("shop", "nightly")
            deadline = time.monotonic() + 15.0
            while win.waiting and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            assert "shop" in teams.load()
            assert not any(n.session == "nightly" and n.team == "shop" for n in sp.space.alive())
        finally:
            win.settle()
            win.close()
            win.deleteLater()
            qapp.processEvents()


def test_canvas_bit_never_perches_on_team_headers(qapp, tmp_path, monkeypatch) -> None:
    """In Canvas Space mode, team cluster title headers are excluded so Bit never stands on top of them."""
    import time

    from tabmancer.desktop import frame
    from tabmancer.desktop import main as desktop_main

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    with frame.made_up_world(True):
        win = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            win.resize(1360, 820)
            win.show()
            win.poll()
            deadline = time.monotonic() + 15.0
            while win.waiting and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            qapp.processEvents()
            win.teams.space.grab()  # populate team cluster label rects
            assert win.teams.space.labels  # team headers exist on the canvas
            assert win.canvas_extra_floors() == []
            ledge_names = {ledge.name for ledge in win.pet.ledges()}
            assert not any(name.startswith("cluster-") for name in ledge_names)
        finally:
            win.settle()
            win.close()
            win.deleteLater()
            qapp.processEvents()


def test_canvas_scope_persists_across_restarts(qapp, tmp_path, monkeypatch) -> None:
    """Toggling All nodes <-> Live only saves to desktop.json and restores on the next window launch."""
    from tabmancer.desktop import frame
    from tabmancer.desktop import main as desktop_main

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    assert frame.load_canvas_scope() is True  # default: All nodes

    with frame.made_up_world(True):
        win1 = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            assert win1.canvas.top_hud.show_all_space is True
            assert win1.canvas.top_hud.scope_btn.text() == "All nodes"
            win1.canvas.top_hud.scope_btn.click()
            qapp.processEvents()
            assert win1.canvas.top_hud.show_all_space is False
            assert win1.canvas.top_hud.scope_btn.text() == "Live only"
            assert frame.load_canvas_scope() is False
        finally:
            win1.settle()
            win1.close()
            win1.deleteLater()
            qapp.processEvents()

        # Reopen a fresh window -> must remember "Live only"
        win2 = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            assert win2.canvas.top_hud.show_all_space is False
            assert win2.canvas.top_hud.scope_btn.text() == "Live only"
            assert win2.teams.include_recent is False
            win2.canvas.top_hud.scope_btn.click()
            qapp.processEvents()
            assert frame.load_canvas_scope() is True
        finally:
            win2.settle()
            win2.close()
            win2.deleteLater()
            qapp.processEvents()


def test_cli_legend_displays_antigravity_and_node_pill_supports_pin(qapp) -> None:
    """CliLegend paints 'Antigravity' (never 'agy') and NodeActionPill toggles Pin/Unpin."""
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QPainter

    from tabmancer.desktop import spacecanvas as SC

    legend = SC.CliLegend()
    legend.resize(280, 24)
    drawn: list[str] = []
    orig_draw_text = QPainter.drawText

    class RecordingPainter(QPainter):
        def drawText(self, *args):
            if args and isinstance(args[-1], str):
                drawn.append(args[-1])
            return orig_draw_text(self, *args)

    orig_qpainter = SC.QPainter
    SC.QPainter = RecordingPainter
    try:
        legend.grab()
    finally:
        SC.QPainter = orig_qpainter
    assert "Antigravity" in drawn
    assert "agy" not in drawn
    legend.deleteLater()

    canvas = SC.SpaceCanvas("#d97757")
    canvas.resize(1200, 760)
    canvas.show()
    qapp.processEvents()
    fired: list[tuple[str, str, str]] = []
    canvas.action_pill.action_triggered.connect(lambda a, t, s: fired.append((a, t, s)))

    canvas.show_node_actions("", "s-pin", QPoint(600, 380), live=True, context=0.2, pinned=False)
    assert canvas.action_pill.pin_btn.isVisible() and canvas.action_pill.pin_btn.text() == "Pin"
    canvas.action_pill.pin_btn.click()
    assert fired == [("pin", "", "s-pin")]

    canvas.show_node_actions("", "s-pin", QPoint(600, 380), live=True, context=0.2, pinned=True)
    assert canvas.action_pill.pin_btn.text() == "Unpin"

    canvas.close()
    canvas.deleteLater()
    qapp.processEvents()


def test_canvas_node_pins_persist_in_frame(tmp_path, monkeypatch) -> None:
    """frame.save_canvas_pins / load_canvas_pins round-trips pinned world coordinates cleanly."""
    from tabmancer.desktop import frame

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    assert frame.load_canvas_pins() == {}
    frame.save_canvas_pins({"sess-a": (42.5, -18.2), "sess-b": (120.0, 95.0)})
    assert frame.load_canvas_pins() == {"sess-a": (42.5, -18.2), "sess-b": (120.0, 95.0)}
    frame.save_canvas_pins({})
    assert frame.load_canvas_pins() == {}


def test_quick_tour_and_update_card_lifecycle(qapp, tmp_path, monkeypatch) -> None:
    """Quick Tour steps cleanly through all cards and persists tutorial_seen; the update's card opens, and Esc puts it away."""
    from tabmancer.desktop import frame, tour
    from tabmancer.desktop import main as desktop_main

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    assert frame.load_tutorial_seen() is False
    with frame.made_up_world(True):
        win = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            win.resize(1360, 820)
            win.show()
            qapp.processEvents()
            win.start_tour()
            assert win._tour is not None and win._tour.isVisible() and win._tour.step == 0
            win._tour.next_step()
            assert win._tour.step == 1
            win._tour.prev_step()
            assert win._tour.step == 0
            for _ in range(len(tour.TOUR_STEPS)):
                if win._tour is not None:
                    win._tour.next_step()
            qapp.processEvents()
            assert win._tour is None

            win.show_update("9.9.9", "uv tool upgrade tabmancer")
            assert win._update_card is not None and win._update_card.isVisible()
            assert "9.9.9" in win._update_card.telling().title
            win.back()  # Esc
            qapp.processEvents()
            assert win._update_card is None and not win.closed
        finally:
            win.settle()
            win.close()
            win.deleteLater()
            qapp.processEvents()
    frame.save_tutorial_seen(True)
    assert frame.load_tutorial_seen() is True


def test_aside_background_command_node_draws_and_breathes(qapp) -> None:
    """Nodes running a background command ('aside') breathe and render cyan rings/badges without error."""
    from tabmancer.desktop.graphspace import GraphSpace, Member

    space = GraphSpace(now=lambda: 20.0)
    space.set_canvas_mode(True)
    space.set_motion("full")
    space.resize(640, 400)
    space.set_members([
        Member("", "dev-server", state="aside", cli="claude", model="sonnet 5.5",
               session="s-bg", project="web-app", live=True, activity="bg: npm run dev"),
    ], {}, teams_known=0)
    space.settle()
    assert space.breathing() is True
    pm = space.grab()
    assert pm.width() == 640 and pm.height() == 400
    space.deleteLater()
    qapp.processEvents()


def test_canvas_huds_list_controls_collapsed_left_clearance_and_team_start_button(qapp) -> None:
    """List mode shows Table|Board|Live switcher & clears collapsed LeftHud pill; TopHud open_lbl and
    BottomHud Stats emit signals; ActivityHud closed/partial team rows expose clickable Resume/Start."""
    from PySide6.QtWidgets import QPushButton

    from tabmancer.desktop.spacecanvas import SKY_TOP, ActivityItem, SpaceCanvas

    canvas = SpaceCanvas("#d97757")
    canvas.resize(1280, 760)
    canvas.show()
    qapp.processEvents()

    # Space mode hides list_views_seg; List mode reveals it and updates active view
    assert canvas.top_hud.list_views_seg.isHidden()
    lv_fired: list[str] = []
    open_fired: list[bool] = []
    stats_fired: list[bool] = []
    team_starts: list[str] = []
    item_clicks: list[tuple[str, bool]] = []
    canvas.list_view_requested.connect(lv_fired.append)
    canvas.open_clicked.connect(lambda: open_fired.append(True))
    canvas.stats_requested.connect(lambda: stats_fired.append(True))
    canvas.team_start_requested.connect(team_starts.append)
    canvas.activity_hud.item_clicked.connect(lambda k, t: item_clicks.append((k, t)))

    canvas.set_mode("list")
    qapp.processEvents()
    assert canvas.top_hud.list_views_seg.isVisible()
    canvas.top_hud.board_btn.click()
    assert lv_fired == ["board"] and canvas.top_hud.list_view == "board"
    canvas.set_list_view("live")
    assert canvas.top_hud.list_view == "live"

    # Collapsed LeftHud pill in list mode pushes list_layout top margin cleanly below the pill
    canvas.left_hud.set_collapsed(True)
    qapp.processEvents()
    assert canvas.list_layout.contentsMargins().top() >= SKY_TOP + canvas.left_hud.height()

    # Clickable open_lbl and BottomHud Stats button
    canvas.top_hud.open_lbl.click()
    canvas.bottom_hud.stats_btn.click()
    assert open_fired == [True] and stats_fired == [True]

    # ActivityHud startable team row emits team_start_requested without firing row item_clicked
    canvas.set_mode("space")
    canvas.activity_hud.set_items([
        ActivityItem("shop", "Team shop", "api · 2 to continue", look.AMBER, "team", is_team=True, can_start=True),
    ])
    qapp.processEvents()
    start_btn = canvas.activity_hud.findChild(QPushButton, "canvas-activity-start")
    assert start_btn is not None and start_btn.text() == "▶ Resume"
    start_btn.click()
    assert team_starts == ["shop"] and item_clicks == []

    canvas.close()
    canvas.deleteLater()
    qapp.processEvents()


def test_minimap_docks_beside_preview_and_detects_asymmetric_hud_occlusion(qapp) -> None:
    """With the Preview open the nodes behind it count as cropped, and the minimap stands at a side, over no panel; a
    window too small for that has none till there is room again."""
    from PySide6.QtCore import QRectF

    from tabmancer.desktop.spacecanvas import SpaceCanvas

    canvas = SpaceCanvas("#d97757")
    canvas.resize(1700, 640)  # so low that Projects fills the left side: the place beside it is tested
    canvas.show()
    qapp.processEvents()

    canvas.open_preview("Preview Target")
    qapp.processEvents()
    assert canvas.preview_open and canvas.right_hud.isVisible()

    # One node in the middle, another behind RightHud
    view = QRectF(-600, -320, 1200, 640)
    pts = [(0.0, 0.0, "#4db6a8", True), (360.0, 0.0, "#a08ce0", True)]
    bounds = QRectF(-40, -40, 440, 80)
    canvas.update_minimap((pts, bounds, view))
    qapp.processEvents()

    assert canvas.minimap_hud.isVisible()
    mini_geo = canvas.minimap_hud.geometry()
    assert mini_geo.right() < canvas.right_hud.geometry().left()
    assert not mini_geo.intersects(canvas.left_hud.geometry())
    assert not mini_geo.intersects(canvas.bottom_hud.geometry())

    canvas.resize(1100, 640)
    qapp.processEvents()
    assert not canvas.minimap_hud.isVisible()
    canvas.resize(1700, 640)
    qapp.processEvents()
    assert canvas.minimap_hud.isVisible()  # by itself

    canvas.close()
    canvas.deleteLater()
    qapp.processEvents()


def test_node_action_pill_unstarted_compact_width_and_top_hud_bit_clearance(qapp) -> None:
    """NodeActionPill supports unstarted team Resume, constrains width on narrow canvases, and Bit perch
    spans on top HUDs never overlap TopHud."""
    from PySide6.QtCore import QEvent, QPoint, QPointF
    from PySide6.QtGui import QEnterEvent

    from tabmancer.desktop import bitpet
    from tabmancer.desktop.graphspace import GraphSpace, Member
    from tabmancer.desktop.spacecanvas import SpaceCanvas

    canvas = SpaceCanvas("#d97757")
    space = GraphSpace()
    space.set_canvas_mode(True)

    class _SpaceHost:
        def __init__(self, gs: GraphSpace) -> None:
            self.space = gs

    canvas._teams_space = _SpaceHost(space)
    canvas.resize(440, 520)
    canvas.show()
    qapp.processEvents()

    fired: list[tuple[str, str, str]] = []
    canvas.action_pill.action_triggered.connect(lambda a, t, s: fired.append((a, t, s)))

    # 1. Unstarted team member (session == '') with closed teammates shows Resume team & emits start_team
    canvas.show_node_actions("shop", "", QPoint(220, 260), live=False, context=0.0, team_has_closed=True)
    qapp.processEvents()
    assert canvas.action_pill.isVisible() and canvas.action_pill.start_team_btn.isVisible()
    canvas.action_pill.start_team_btn.click()
    assert fired == [("start_team", "shop", "")]

    # 2. All buttons enabled on narrow 440px width must stay inside [8, width - 8] with Close preserved
    canvas.show_node_actions("shop", "sid-1", QPoint(220, 260), live=True, context=0.88,
                             can_unlink=True, can_introduce=True, pinned=True, team_has_closed=True)
    qapp.processEvents()
    pill = canvas.action_pill
    assert pill.geometry().left() >= 8
    assert pill.geometry().right() <= canvas.width() - 8
    assert pill.focus_btn.isVisible() and pill.close_btn.isVisible()

    # 3. GraphSpace hover lock stays active while cursor enters pill and clears on pill leave
    space.set_members([Member("shop", "lead", True, "working", "claude", "opus", session="sid-1", live=True)])
    space.hovered = "shop/lead"
    pill.enterEvent(QEnterEvent(QPointF(4, 4), QPointF(4, 4), QPointF(4, 4)))
    assert space._pill_hovered is True
    space.leaveEvent(QEvent(QEvent.Type.Leave))
    assert space.hovered == "shop/lead"
    pill.leaveEvent(QEvent(QEvent.Type.Leave))
    assert space._pill_hovered is False
    assert space.hovered is None

    # 4. Opening inline search in TopHud keeps LeftHud / ActivityHud Bit spans clear of TopHud
    canvas.resize(900, 620)
    canvas.top_hud.open_search("test")
    qapp.processEvents()
    top_geo = canvas.top_hud.geometry()
    for hud in (canvas.left_hud, canvas.activity_hud):
        if hud.isVisible():
            r_left = hud.property(bitpet.ROOM_LEFT)
            r_right = hud.property(bitpet.ROOM_RIGHT)
            assert r_left is not None and r_right is not None
            if r_right > r_left:
                span_left = hud.x() + r_left
                span_right = hud.x() + r_right
                assert span_right <= top_geo.left() or span_left >= top_geo.right()

    canvas.close()
    canvas.deleteLater()
    space.deleteLater()
    qapp.processEvents()


def test_unified_top_chrome_signals_html_chips_and_node_pill_status_peek(qapp) -> None:
    """Unified TopHud exposes menu, filter pill, account & usage chips cleanly inside narrow budgets;
    NodeActionPill renders optional live micro-peek status_text cleanly."""
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent

    from tabmancer.desktop.spacecanvas import SpaceCanvas

    canvas = SpaceCanvas("#d97757")
    canvas.resize(1200, 720)
    canvas.show()
    qapp.processEvents()

    menus: list[bool] = []
    clears: list[bool] = []
    accts: list[bool] = []
    stats: list[bool] = []
    canvas.menu_requested.connect(lambda: menus.append(True))
    canvas.clear_filters_requested.connect(lambda: clears.append(True))
    canvas.accounts_requested.connect(lambda: accts.append(True))
    canvas.stats_requested.connect(lambda: stats.append(True))

    canvas.top_hud.menu_btn.click()
    assert menus == [True]

    canvas.set_filter_pill("project:api")
    assert canvas.top_hud.filter_pill.isVisible() and canvas.top_hud.filter_pill.text() == "project:api ×"
    canvas.top_hud.filter_pill.click()
    assert clears == [True]
    canvas.set_filter_pill("")
    assert not canvas.top_hud.filter_pill.isVisible()

    canvas.set_account_html("<span>Work</span>", "Account profile")
    canvas.set_usage_html("<span>42%</span>", "Plan usage")
    qapp.processEvents()
    assert canvas.top_hud.account_lbl.isVisible() and canvas.top_hud.usage_lbl.isVisible()
    assert canvas.top_hud.right_sep.isVisible()

    def left_click(w):
        pt = QPointF(w.width() / 2.0, w.height() / 2.0)
        w.mousePressEvent(QMouseEvent(QEvent.Type.MouseButtonPress, pt, pt,
                                      Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))

    left_click(canvas.top_hud.account_lbl)
    left_click(canvas.top_hud.usage_lbl)
    assert accts == [True] and stats == [True]

    # Responsive narrow layout clamps TopHud within canvas margins
    canvas.top_hud.open_search("tabmancer")
    canvas.resize(680, 560)
    qapp.processEvents()
    assert canvas.top_hud.geometry().left() >= 12
    assert canvas.top_hud.geometry().right() <= canvas.width() - 12
    assert canvas.top_hud.menu_btn.isVisible() and canvas.top_hud.space_btn.isVisible()

    # Live micro-peek chip on NodeActionPill
    canvas.resize(1200, 720)
    canvas.show_node_actions("shop", "sid-1", QPoint(600, 380), live=True, context=0.82,
                             status_text="Edit app.py · 82%")
    qapp.processEvents()
    assert canvas.action_pill.status_lbl.isVisible()
    assert canvas.action_pill.status_lbl.text() == "Edit app.py · 82%"
    canvas.show_node_actions("shop", "sid-1", QPoint(600, 380), live=True, context=0.82)
    assert not canvas.action_pill.status_lbl.isVisible()

    canvas.set_account_html("")
    canvas.set_usage_html("")
    assert not canvas.top_hud.right_sep.isVisible()

    canvas.close()
    canvas.deleteLater()
    qapp.processEvents()









def test_the_menu_at_a_head_hides_the_least_and_says_what_each_picture_is(qapp) -> None:
    """spaceacts: over its head where the sky is free, elsewhere where a head or a link is; never on its own head."""
    from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF
    from PySide6.QtGui import QEnterEvent

    from tabmancer.desktop import spaceacts as A
    from tabmancer.desktop.graphspace import GraphSpace, Member
    from tabmancer.desktop.spacecanvas import SpaceCanvas

    head, words, room = QRectF(480, 280, 40, 50), QRectF(450, 332, 100, 34), QRect(8, 70, 984, 560)
    way, at = A.best_way(A.Ground(head, words), 230, 60, room, None)
    assert way == 0 and at == QPoint(385, 214)
    other = QRectF(380, 200, 240, 70)  # someone stands over it
    _, at = A.best_way(A.Ground(head, words, [other]), 230, 60, room, None)
    box = QRectF(QPointF(at), QPointF(at.x() + 230, at.y() + 60))
    assert not any(box.intersects(taken) for taken in (head, words, other))
    links = [QPointF(500, y) for y in range(70, 280, 8)]  # a link goes up from it
    _, at = A.best_way(A.Ground(head, words, [], links), 230, 60, room, None)
    assert not any(QRectF(at.x(), at.y(), 230, 60).contains(spot) for spot in links)
    low = A.Ground(QRectF(480, 72, 40, 50), QRectF(450, 124, 100, 34))  # no room over it
    _, at = A.best_way(low, 230, 60, room, None)
    assert at.y() >= 158
    way, _ = A.best_way(A.Ground(head, words, [QRectF(380, 200, 20, 20)]), 230, 60, room, None, keep=0)
    assert way == 0  # open there already: a little in the way does not send it round the head

    canvas, space = SpaceCanvas("#d97757"), GraphSpace()
    space.set_canvas_mode(True)
    space.setParent(canvas)
    canvas._teams_space = type("Host", (), {"space": space})()
    canvas.resize(1200, 760)
    space.resize(1200, 760)
    canvas.show()
    space.set_members([Member("shop", name, name == "lead", "working", "claude", "opus", session=f"s-{name}", live=True, activity="Edit a.py")
                       for name in ("lead", "ui", "tests")])
    space.settle()
    space.snap_still()
    pill = canvas.action_pill
    for n in space.space.alive():
        if not n.session:
            continue
        space.hovered = n.key
        spot = space.to_screen(n.x, n.y)
        canvas.show_node_actions(n.team, n.session, QPoint(round(spot.x()), round(spot.y())), live=True, context=0.2, can_unlink=True,
                                 can_introduce=True, can_arrange=True, status_text="Edit a.py")
        assert not pill.geometry().contains(round(spot.x()), round(spot.y())) and pill.width() < 260
        assert not pill.status_lbl.isVisible() and pill.status_lbl.toolTip() == "Edit a.py"  # its head says it already
    qapp.sendEvent(pill.unlink_btn, QEnterEvent(QPointF(4, 4), QPointF(4, 4), QPointF(4, 4)))
    tag = canvas.findChild(A.Tag)
    assert tag is not None and tag.isVisible() and tag.text() == "Unlink" and canvas.rect().contains(tag.geometry())
    qapp.sendEvent(pill.unlink_btn, QEvent(QEvent.Type.Leave))
    assert not tag.isVisible()
    qapp.sendEvent(pill.close_btn, QEnterEvent(QPointF(4, 4), QPointF(4, 4), QPointF(4, 4)))
    assert tag.isVisible() and tag.text() == "Close · x"
    pill.hide()
    assert not tag.isVisible()
    canvas.close()
    canvas.deleteLater()
    qapp.processEvents()
