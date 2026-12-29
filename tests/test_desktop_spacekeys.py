"""Space by hand (desktop/graphspace.py, main.py's canvas_*): the arrows, several sessions picked together and one
message to them all, Ctrl+Z, one link removed, the open sky between the HUDs, the zoom's label. Skipped without the
desktop extra."""

import importlib
import inspect
import math
import os
import re
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QAction, QPainter, QPixmap, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QPushButton

from tabmancer import teambus, teams
from tabmancer.desktop import board, frame, keyslist, look, rail
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import main as desktop_main
from tabmancer.desktop.actmenu import Menu
from tabmancer.desktop.spaceshapes import BACK
from tabmancer.sessions import Status

look.fonts_for_offscreen()
K, M, LEFT = Qt.Key, Qt.KeyboardModifier, Qt.MouseButton.LeftButton


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture(autouse=True)
def still(monkeypatch, qapp):
    monkeypatch.setattr(G, "motion", lambda: "off")
    yield
    for left in QApplication.topLevelWidgets():
        if isinstance(left, G.GraphSpace):
            left.close()
            left.deleteLater()
    qapp.processEvents()


def team(name, *mates):
    return [G.Member(name, n, n == "lead", session=f"{name}-{n}", model="sonnet 5.6") for n in ("lead", *mates)]


def lone(*names):
    return [G.Member("", n, session=n, project=n) for n in names]


def made(members, links=None, size=(1600, 900)):
    space = G.GraphSpace()
    space.set_canvas_mode(True)
    space.set_hud_margins(0.0, 0.0)
    space.resize(*size)
    space.show()
    space.set_members(members, links or {})
    space.fit()
    return space


def at(space, session):
    n = next(n for n in space.space.alive() if n.session == session)
    return space.to_screen(n.x, n.y).toPoint()


def picked(space):
    return space.space.nodes[space.chosen].session if space.chosen else None


# --- the keys ------------------------------------------------------------------------------------------------


def test_an_arrow_picks_the_nearest_dot_that_way(qapp):
    space = made(lone("mid", "east", "far-east", "north", "south", "west"))
    for name, (x, y) in {"mid": (0, 0), "east": (100, 10), "far-east": (200, 0), "north": (5, -100),
                         "south": (0, 100), "west": (-100, 0)}.items():
        n = next(n for n in space.space.alive() if n.session == name)
        n.x, n.y = x, y
        if name == "mid":
            space.chosen = n.key
    told = []
    space.picked.connect(lambda team, session: told.append(session))
    for key in (K.Key_Right, K.Key_Right, K.Key_Left, K.Key_Left, K.Key_Up, K.Key_Down, K.Key_Down):
        QTest.keyClick(space, key)
    assert told == ["east", "far-east", "east", "mid", "north", "mid", "south"]


def test_arrows_prefer_on_axis_over_closer_off_axis_and_refocus_across_teams(qapp):
    space = made([*team("shop", "api"), *lone("offaxis", "straight")])
    for name, (x, y) in {"shop-lead": (0, 0), "shop-api": (0, 120), "offaxis": (20, 45), "straight": (130, 0)}.items():
        n = next(n for n in space.space.alive() if n.session == name)
        n.x, n.y = x, y
    space.focus("shop")
    space.chosen = "shop/lead"
    QTest.keyClick(space, K.Key_Right)
    assert picked(space) == "straight" and space.focused is None


def test_the_arrows_reach_every_dot(qapp):
    space = made([*team("shop", "api", "ui", "tests"), *team("docs", "writer"), *lone("a", "b", "c", "d")])
    seen, todo = set(), [min(n.key for n in space.space.alive() if n.key != G.YOU)]
    while todo:
        key = todo.pop()
        if key in seen:
            continue
        seen.add(key)
        for way in G.ARROWS.values():
            space.chosen = key
            if (n := space.toward(*way)) is not None:
                todo.append(n.key)
    assert seen == {n.key for n in space.space.alive() if n.key != G.YOU}


def test_the_first_arrow_picks_the_one_in_the_middle_of_the_view(qapp):
    space = made(lone("a", "b", "c"))
    n = next(n for n in space.space.alive() if n.session == "b")
    space.cam.x, space.cam.y = n.x, n.y
    QTest.keyClick(space, K.Key_Left)
    assert picked(space) == "b"


def test_a_dot_picked_out_of_sight_comes_into_the_open_sky(qapp):
    space = made(lone("a", "b", "c", "d", "e", "f"), size=(1000, 700))
    space.set_hud_margins(250.0, 220.0)
    space.zoom_by(3.0)
    for key in (K.Key_Left, K.Key_Left, K.Key_Up, K.Key_Right, K.Key_Right, K.Key_Down):
        QTest.keyClick(space, key)
        spot = at(space, picked(space))
        assert 250 + 40 < spot.x() < 1000 - 220 - 40 and 60 < spot.y() < 640, (key, spot)


def test_home_brings_everyone_in_view_and_the_dock_leaves_the_arrows_alone(qapp):
    space = made([*team("shop", "api"), *lone("a", "b")])
    asked = []
    space.undo_asked.connect(lambda: asked.append("undo"))
    space.message_asked.connect(lambda: asked.append("msg"))
    space.zoom_by(3.0)
    QTest.keyClick(space, K.Key_Home)
    assert space.fitting and all(space.rect().contains(at(space, n.session)) for n in space.space.alive() if n.session)
    QTest.keyClick(space, K.Key_Return, M.ControlModifier)  # nothing picked together: no message box asked
    assert not asked
    space.set_canvas_mode(False)
    QTest.keyClick(space, K.Key_Right)
    QTest.keyClick(space, K.Key_Z, M.ControlModifier)
    assert space.chosen is None and not asked


# --- several at once -------------------------------------------------------------------------------------------


def test_shift_click_picks_several_and_a_teams_name_all_of_it(qapp):
    space = made([*team("shop", "api"), G.Member("shop", "old", session="shop-old", live=False), *lone("a", "b")])
    told = []
    space.many_changed.connect(told.append)
    QTest.mouseClick(space, LEFT, pos=at(space, "a"))
    QTest.mouseClick(space, LEFT, M.ShiftModifier, at(space, "a"))
    assert space.many == ["a"]  # Shift+clicking the one already chosen never duplicates it
    QTest.mouseClick(space, LEFT, M.ShiftModifier, at(space, "b"))
    assert space.many == ["a", "b"]  # the one picked before is the first of them
    space.grab()  # the names' places
    QTest.mouseClick(space, LEFT, M.ShiftModifier, space.labels["shop"].center().toPoint())
    assert space.many == ["a", "b", "shop-lead", "shop-api"]  # closed team member left out
    QTest.mouseClick(space, LEFT, M.ShiftModifier, space.labels["shop"].center().toPoint())
    assert space.many == ["a", "b"]  # a second Shift+click on the team's name lets the whole team go
    QTest.mouseClick(space, LEFT, M.ShiftModifier, space.labels["shop"].center().toPoint())
    assert space.many == ["a", "b", "shop-lead", "shop-api"]
    QTest.mouseClick(space, LEFT, M.ShiftModifier, at(space, "a"))
    assert space.many == ["b", "shop-lead", "shop-api"] == told[-1]
    QTest.mouseClick(space, LEFT, pos=at(space, "a"))
    assert space.many == [] and picked(space) == "a"


def test_shift_with_a_drag_moves_nothing(qapp):
    space = made([*team("shop", "api"), *lone("a")])
    homes = space.homes_now()
    spot = at(space, "a")
    QTest.mousePress(space, LEFT, M.ShiftModifier, spot)
    QTest.mouseMove(space, spot + QPoint(200, 100))
    QTest.mouseRelease(space, LEFT, M.ShiftModifier, spot + QPoint(200, 100))
    assert space.homes_now() == homes and space.dragging is None and space.many == ["a"]


def test_shift_and_an_arrow_adds_the_next_and_esc_lets_them_go(qapp):
    space = made(lone("a", "b", "c"))
    QTest.mouseClick(space, LEFT, pos=at(space, "a"))
    way = next(k for k, way in G.ARROWS.items() if space.toward(*way) is not None)
    QTest.keyClick(space, way, M.ShiftModifier)
    assert len(space.many) == 2 and space.many[0] == "a"
    QTest.keyClick(space, K.Key_Escape)
    assert space.many == []


def test_a_session_gone_is_no_longer_picked(qapp):
    space = made(lone("a", "b"))
    space.pick_together(["a", "b"])
    space.set_members(lone("a"), {})
    assert space.many == ["a"]


# --- what a drag moved -------------------------------------------------------------------------------------------


def test_a_drag_tells_what_it_moved_and_put_back_restores_it(qapp):
    space = made([*team("shop", "api", "ui"), *team("docs", "api"), *lone("a", "b")])
    space.grab()
    before, told = space.homes_now(), []
    space.moved_by_hand.connect(lambda *what: told.append(what))
    spot = space.labels["shop"].center().toPoint()
    QTest.mousePress(space, LEFT, pos=spot)
    QTest.mouseMove(space, spot + QPoint(80, 40))
    QTest.mouseMove(space, spot + QPoint(260, 60))
    QTest.mouseRelease(space, LEFT, pos=spot + QPoint(260, 60))
    ((_, homes, pins),) = told
    assert {"spot:shop/lead", "spot:shop/api", "spot:shop/ui"} <= homes.keys() and not pins
    lead = "spot:shop/lead"
    assert math.hypot(space.space.homes[lead].x - before[lead].x, space.space.homes[lead].y - before[lead].y) > 20
    space.put_back(homes, pins)
    after = space.homes_now()
    for key, home in before.items():
        assert (after[key].x, after[key].y) == pytest.approx((home.x, home.y), abs=0.5), key


def test_a_click_or_a_pan_is_no_move(qapp):
    space = made([*team("shop", "api"), *lone("a")])
    told = []
    space.moved_by_hand.connect(lambda *what: told.append(what))
    QTest.mouseClick(space, LEFT, pos=at(space, "a"))
    QTest.mousePress(space, LEFT, pos=QPoint(5, 5))
    QTest.mouseMove(space, QPoint(90, 60))
    QTest.mouseRelease(space, LEFT, pos=QPoint(90, 60))
    assert not told


def test_a_pinned_dot_dragged_goes_back_where_it_was(qapp):
    space = made(lone("a", "b", "c"))
    space.pin_session("a")
    was, told = dict(space.pinned_positions), []
    space.moved_by_hand.connect(lambda *what: told.append(what))
    spot = at(space, "a")
    QTest.mousePress(space, LEFT, pos=spot)
    QTest.mouseMove(space, spot + QPoint(30, 90))
    QTest.mouseMove(space, spot + QPoint(60, 200))
    space.drop_target = None
    QTest.mouseRelease(space, LEFT, pos=spot + QPoint(60, 200))
    assert space.pinned_positions != was
    space.put_back(*told[0][1:])
    n = next(n for n in space.space.alive() if n.session == "a")
    assert space.pinned_positions == was and (n.x, n.y) == was["a"] and n.pinned


# --- the view ----------------------------------------------------------------------------------------------------


def test_the_zoom_label_says_the_zoom_the_view_goes_to(qapp):
    space = made([*team("shop", "api"), *lone("a", "b")])
    label = []
    space.zoom_changed.connect(label.append)
    space.zoom_by(2.0)
    assert label[-1] == space.zoom_percent()
    space.fit()
    assert label[-1] == space.zoom_percent() == round(space.aim.s * 100)
    told = len(label)
    space.fit()
    assert len(label) == told  # the same percent is not told again
    space.resize(420, 300)
    qapp.processEvents()
    assert len(label) > told and label[-1] == space.zoom_percent()
    told = len(label)
    space.set_members([*team("shop", "api"), *lone("a", "b"), *team("docs", *"abcdefgh"), *team("blog", *"abcdefgh")], {})
    assert len(label) > told and label[-1] == space.zoom_percent()


def test_with_the_huds_folded_the_whole_width_is_used(qapp):
    space = made([m for name in "abcdefgh" for m in team(name, "x", "y", "z", "w")], size=(1300, 1200))
    whole = space.aim.s
    space.set_hud_margins(320.0, 320.0)
    space.aim_fit()
    assert space.aim.s < whole * 0.8


def test_the_numbers_on_hover_cover_no_word_where_there_is_room(qapp, monkeypatch):
    space = made(team("shop", "api", "ui", "tests"), {("shop/api", "shop/lead"): G.Wire("lead", 3, 1.0, "api"),
                                                      ("shop/lead", "shop/ui"): G.Wire("lead", 9, 1.0, "ui")})
    monkeypatch.setattr(space, "clock", lambda: 7200.0)
    space.hovered = "shop/lead"
    drawn = []

    class Recorder:
        def __init__(self, p):
            self.p = p

        def __getattr__(self, name):
            return getattr(self.p, name)

        def drawRoundedRect(self, box, *_):
            drawn.append(box)

    canvas = QPixmap(space.size())
    p = QPainter(canvas)
    alive = sorted(space.space.nodes.values(), key=lambda n: n.key)
    words = [spot for _, _, spot, _ in space.word_spots(space.now(), alive, set())]
    space.draw_talk(Recorder(p), "shop/lead", words)
    first = drawn[0]
    words.append(first.adjusted(-2, -2, 2, 2))  # words where the first number stood: it slides on
    drawn.clear()
    space.draw_talk(Recorder(p), "shop/lead", words)
    assert len(drawn) == 2
    bare = [w.adjusted(G.HALO, G.HALO, -G.HALO, -G.HALO) for w in words]
    assert not [1 for box in drawn for w in bare if box.intersects(w)]
    # A bystander dot sitting right on a link's midpoint also pushes the chip away, even with no words
    api, lead, bystander = (space.space.nodes[k] for k in ("shop/api", "shop/lead", "shop/tests"))
    bystander.x, bystander.y = (api.x + lead.x) / 2, (api.y + lead.y) / 2
    drawn.clear()
    space.draw_talk(Recorder(p), "shop/lead", [])
    p.end()
    bspot = space.to_screen(bystander.x, bystander.y)
    reach = bystander.radius * space.cam.s
    dot_box = QRectF(bspot.x() - reach, bspot.y() - reach, 2 * reach, 2 * reach)
    assert len(drawn) == 2 and not any(box.intersects(dot_box) for box in drawn)


# --- the window ----------------------------------------------------------------------------------------------------


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    with frame.made_up_world(True):
        win = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            win.resize(1500, 880)
            win.show()
            win.poll()
            end = time.monotonic() + 15.0
            while win.waiting and time.monotonic() < end:
                qapp.processEvents()
                time.sleep(0.01)
            win.activateWindow()
            win.teams.space.setFocus()
            win.heard = []
            say = win.say
            monkeypatch.setattr(win, "say", lambda words, *a, **k: (win.heard.append(words), say(words, *a, **k)))
            yield win
        finally:
            win.settle()
            win.close()
            win.deleteLater()
            qapp.processEvents()


def open_lone(win):
    return [n.session for n in win.teams.space.space.alive() if not n.team and n.session and n.live
            and win.snap.sessions[n.session].status is Status.RUNNING]


def test_ctrl_z_puts_back_links_pins_and_moves_and_nothing_else(qapp, window):
    win, space = window, window.teams.space
    a, b, c = [n.session for n in space.space.alive() if not n.team and n.session][:3]

    def undo():
        QTest.keyClick(space, K.Key_Z, M.ControlModifier)

    def same(some, others):
        return all(math.hypot(some[k].x - h.x, some[k].y - h.y) < 0.5 for k, h in others.items())

    win.link_related_sessions(a, b)
    win.link_related_sessions(a, c)
    both = set(win.canvas_links)
    win.canvas_remove_link(b, a)  # the ends either way round
    assert win.canvas_links == {tuple(sorted((a, c)))} == {tuple(p) for p in frame.load_canvas_links()}
    undo()
    assert win.canvas_links == both == {tuple(p) for p in frame.load_canvas_links()}
    win.unlink_related_sessions(a)
    assert not win.canvas_links
    undo()
    assert win.canvas_links == both
    undo()
    assert win.canvas_links == {tuple(sorted((a, b)))}
    undo()
    assert not win.canvas_links
    win.canvas_toggle_pin(a)
    where = dict(frame.load_canvas_pins())
    win.canvas_toggle_pin(b)
    win.canvas_unpin_all()
    assert not frame.load_canvas_pins()
    undo()
    assert set(frame.load_canvas_pins()) == {a, b}
    undo()
    assert dict(frame.load_canvas_pins()) == where
    undo()
    assert not frame.load_canvas_pins() and not space.is_pinned(a)
    homes = space.homes_now()
    space.grab()
    spot = next(iter(space.labels.values())).center().toPoint()
    QTest.mousePress(space, LEFT, pos=spot)
    QTest.mouseMove(space, spot + QPoint(60, 60))
    QTest.mouseMove(space, spot + QPoint(150, 150))
    QTest.mouseRelease(space, LEFT, pos=spot + QPoint(150, 150))
    moved = space.homes_now()
    assert not same(moved, homes)
    space.arrange_again()
    undo()
    assert win.heard[-1] == "Undone: the tidying up." and same(space.homes_now(), moved)
    undo()
    assert win.heard[-1] == "Undone: the move." and same(space.homes_now(), homes)
    was = set(teams.load())
    undo()
    assert win.heard[-1] == "Nothing to undo in Space." and set(teams.load()) == was
    for i in range(desktop_main.CANVAS_STEPS + 5):
        win.canvas_did(desktop_main.CanvasStep(f"step {i}"))
    assert len(win.canvas_steps) == desktop_main.CANVAS_STEPS
    win.canvas_steps.clear()


def test_undo_never_holds_a_message_or_a_team_change(qapp, window):
    win = window
    team_name = win.merge_into_team(*open_lone(win)[:1], "", open_lone(win)[1], introduce=False)
    win.teams.space.pick_together(open_lone(win) or ["shop-api-id"])
    win.canvas_message_many("hello")
    assert team_name and not win.canvas_steps


def test_a_link_right_clicked_offers_to_remove_that_one(qapp, window, monkeypatch):
    win, space = window, window.teams.space
    a, b, c = [n.session for n in space.space.alive() if not n.team and n.session][:3]
    win.link_related_sessions(a, b)
    win.link_related_sessions(a, c)
    nodes = {n.session: n for n in space.space.alive()}
    mid = space.to_screen((nodes[a].x + nodes[b].x) / 2, (nodes[a].y + nodes[b].y) / 2)
    assert set(space.link_at(mid)) == {nodes[a].key, nodes[b].key}
    assert space.link_at(mid + QPointF(400, 400)) != space.link_at(mid)
    # Non-rel links (team spokes) are never hit by link_at
    team_link = next(link for link in space.space.links.values() if link.kind != "rel")
    ta, tb = space.space.nodes[team_link.a], space.space.nodes[team_link.b]
    assert space.link_at(space.to_screen((ta.x + tb.x) / 2, (ta.y + tb.y) / 2)) is None
    menus = []
    monkeypatch.setattr(QMenu, "popup", lambda menu, *_: menus.append(menu))
    space.link_menu_asked.emit(a, b, QPoint(0, 0))
    (only,) = menus[-1].actions()
    only.trigger()
    assert win.canvas_links == {tuple(sorted((a, c)))}
    win.link_related_sessions(a, b)
    win.canvas_node_action("unlink", "", a)  # two of them: it asks which
    assert len(win.canvas_links) == 2 and len(menus) == 2
    assert [act.text() for act in menus[-1].actions()][-1] == "Remove all 2 links"
    win.canvas_remove_link(a, c)
    win.canvas_node_action("unlink", "", a)  # one: gone at once
    assert not win.canvas_links and len(menus) == 2
    # A team member with a visual link gets a menu offering both the link and leaving the team
    member = next(n for n in space.space.alive() if n.team and n.session and not n.lead)
    win.link_related_sessions(member.session, a)
    win.canvas_node_action("unlink", member.team, member.session)
    assert len(menus) == 3
    assert f"Take it off team {member.team}" in [act.text() for act in menus[-1].actions()]
    win.canvas_remove_link(member.session, a)


def test_enter_in_the_box_sends_to_those_picked_and_opens_nothing(qapp, window, monkeypatch):
    win, space, hud = window, window.teams.space, window.canvas.many_hud
    opened, shots = [], []
    monkeypatch.setattr(win.opener, "open", lambda *a, **k: opened.append(a))
    monkeypatch.setattr(win.opener, "go_to", lambda *a, **k: opened.append(a))
    real_shoot = space.shoot_to_session
    monkeypatch.setattr(space, "shoot_to_session", lambda sid, *a, **k: (shots.append(sid), real_shoot(sid, *a, **k)))
    sids = open_lone(win)
    heard_before = len(win.heard)
    space.pick_together(sids)
    assert hud.isVisible() and hud.words.text() == f"{len(sids)} picked" and not shots and len(win.heard) == heard_before
    QTest.keyClick(space, K.Key_Return, M.ControlModifier)
    assert hud.box.hasFocus()
    # Blank text or Esc in the box sends nothing; Esc lets go and returns focus to Space
    QTest.keyClicks(hud.box, "   ")
    QTest.keyClick(hud.box, K.Key_Return)
    assert not shots and len(win.heard) == heard_before and space.many == sids
    QTest.keyClick(hud.box, K.Key_Escape)
    assert not shots and space.many == [] and not hud.isVisible() and not hud.box.text() and space.hasFocus()
    # Window back() (Esc outside Space) clears many before closing an open Preview
    space.pick_together(sids)
    win.canvas.open_preview("preview")
    win.back()
    assert space.many == [] and win.canvas.preview_open and not shots
    win.canvas.close_preview()
    # Sending with Enter delivers once per picked session and opens nothing
    space.pick_together(sids)
    QTest.keyClick(space, K.Key_Return, M.ControlModifier)
    QTest.keyClicks(hud.box, "commit")
    QTest.keyClick(hud.box, K.Key_Return)
    assert shots == sids and len(win.heard) == heard_before + 1
    assert win.heard[-1] == f"Nothing is sent in the demo. For real, this goes to {len(sids)} sessions." and not opened
    assert space.many == [] and not hud.isVisible() and not hud.box.text() and space.hasFocus()


def test_enter_in_the_quick_reply_sends_it(qapp, window, monkeypatch):
    sent = []
    window.canvas.right_hud.reply_sent.disconnect(window.canvas_quick_reply)
    window.canvas.right_hud.reply_sent.connect(sent.append)
    monkeypatch.setattr(window.opener, "go_to", lambda *a, **k: sent.append("opened"))
    window.canvas_node_action("reply", "", open_lone(window)[0])
    box = window.canvas.right_hud.reply_input
    QTest.keyClicks(box, "go on")
    QTest.keyClick(box, K.Key_Return)
    assert sent == ["go on"] and not box.text()


def test_a_quick_reply_the_bus_does_not_take_stays_in_its_card(qapp, window, monkeypatch):
    def refused(*args, **named):
        raise OSError("held")

    sid, shots, said = open_lone(window)[0], [], []
    monkeypatch.setattr(window, "demo", False)
    monkeypatch.setattr(window, "_bus_member", lambda session: ("shop", "api"))
    monkeypatch.setattr(teambus, "send", refused)
    monkeypatch.setattr(window.teams.space, "shoot_to_session", lambda *a: shots.append(a))
    monkeypatch.setattr(window, "say", lambda words, *a, **k: said.append(words))
    window.canvas_node_action("reply", "", sid)
    box = window.canvas.right_hud.reply_input
    QTest.keyClicks(box, "go on")
    QTest.keyClick(box, K.Key_Return)
    assert box.text() == "go on" and not shots
    assert said[-1].startswith("Not sent to api") and not [words for words in said if words.startswith("Sent")]


def test_one_message_goes_over_the_bus_and_into_the_tabs_once_each(qapp, window, monkeypatch):
    win, space = window, window.teams.space
    a, b = open_lone(win)[:2]
    closed = next(n.session for n in space.space.alive() if n.session and not n.live)
    bus, typed = [], []
    monkeypatch.setattr(win, "demo", False)
    monkeypatch.setattr(win, "_bus_member", lambda sid: ("shop", "api") if sid == "shop-api-id" else None)
    monkeypatch.setattr(teambus, "send", lambda *what: bus.append(what))
    monkeypatch.setattr(win.front, "types_in", lambda sessions, words: True)
    monkeypatch.setattr(win.front, "deliver_notes", lambda: typed.append(dict(win.front.notes())))
    win.front.notes()[a] = ("a", "first")
    space.pick_together(["shop-api-id", a, b, closed])
    win.canvas_message_many("hello")
    assert bus == [("shop", teams.YOU, "api", "hello")]
    ((notes),) = typed
    assert notes[a][1] == "first\n\nhello" and notes[b][1] == "hello" and set(notes) == {a, b}
    assert "1 over the team bus, 2 typed in" in win.heard[-1] and "1 closed, left out" in win.heard[-1]
    assert space.many == []  # cleared after send so nothing goes twice
    win.front.notes().clear()
    bus.clear()
    typed.clear()
    # All closed: nothing sent anywhere
    space.pick_together([closed])
    win.canvas_message_many("hello")
    assert not bus and not typed and win.heard[-1] == "None of them is open: nothing was sent."
    # Bus write failure + clipboard fallback (types_in -> False): handled cleanly, nothing queued
    monkeypatch.setattr(teambus, "send", lambda *_: (_ for _ in ()).throw(OSError("disk full")))
    monkeypatch.setattr(win.front, "types_in", lambda sessions, words: False)
    space.pick_together(["shop-api-id", a])
    win.canvas_message_many("fallback")
    assert not typed and not win.front.notes()
    assert "for 1 it is on the clipboard, to paste" in win.heard[-1] and "1 could not be written" in win.heard[-1]


def test_no_dot_stands_under_a_hud_at_any_width(qapp, window):
    win, space, canvas = window, window.teams.space, window.canvas
    for wide in (860, 960, 1100, 1300, 1600):
        for folded in (False, True):
            win.resize(wide, 760)
            canvas.left_hud.set_collapsed(folded)
            canvas.activity_hud.set_collapsed(folded)
            canvas.inbox_hud.collapsed = folded
            canvas.layout_huds()
            qapp.processEvents()
            space.fit()
            qapp.processEvents()
            huds = [hud.geometry() for hud in (canvas.left_hud, canvas.activity_hud, canvas.inbox_hud)]
            under = [n.key for n in space.space.alive()
                     if any(hud.contains(space.to_screen(n.x, n.y).toPoint()) for hud in huds)]
            assert not under, (wide, folded, under)
            if folded:
                assert space.hud_margins == (0.0, 0.0)


def test_every_key_of_space_is_in_the_keys_list(qapp, window):
    window.show_keys()
    (dialog,) = [w for w in qapp.topLevelWidgets() if isinstance(w, keyslist.KeysDialog) and w.isVisible()]
    lines = dialog.plain().splitlines()
    for key, _, words in desktop_main.SPACE_KEYS:
        (line,) = [line for line in lines if line.endswith(words)]
        assert line.startswith(key)
        dialog.rows.go_to(f"{desktop_main.SPACE_GROUP}:{key}")
        assert dialog.go.isEnabled() == (key in ("Home", "Ctrl+Z", "Ctrl+Enter"))  # the others are done by hand there
    dialog.close()
    space = window.teams.space
    space.zoom_by(3.0)
    window.canvas_run_key("Home")
    assert space.fitting
    # Outside Canvas Space (List mode), Space's own keys do nothing
    window.toggle_canvas_mode()
    space.zoom_by(3.0)
    window.canvas_run_key("Home")
    assert not space.fitting
    window.toggle_canvas_mode()


def told_keys() -> list[tuple[str, str]]:
    """(key, what it does) of every line in the ? list."""
    groups = [("", desktop_main.OWN_KEYS), *desktop_main.WINDOW_KEYS, ("", desktop_main.SPACE_KEYS)]
    return [(key, words) for _, keys in groups for key, _, words in keys]


def test_every_key_bound_in_the_window_is_in_the_keys_list(qapp, window):
    """A key bound and told nowhere is found by nobody: Ctrl+K, v and [ were (26 Dec)."""
    told = {seq.toString() for key, _ in told_keys() for seq in desktop_main.sequences(key)}
    bound = {seq.toString(): action.text() for action in window.findChildren(QAction) for seq in action.shortcuts()}
    bound |= {made.key().toString(): "a QShortcut" for made in window.findChildren(QShortcut)}
    assert {"Ctrl+K", "V", "[", "J", "Shift+T"} <= set(bound)
    assert not {seq: words for seq, words in bound.items() if seq not in told}


@pytest.mark.parametrize("where", [G.GraphSpace, board.Board, rail.ProjectList])
def test_every_key_a_view_reads_itself_is_told_in_the_keys_list(where):
    read = set(re.findall(r"Key\.Key_(\w+)", inspect.getsource(where.keyPressEvent)))
    told = " ".join(f"{key} {words}" for key, words in told_keys())
    names = {"Return": "Enter", "Escape": "Esc", "Up": "↑", "Down": "↓", "Left": "←", "Right": "→", "Z": "Ctrl+Z"}
    assert read and not {key for key in read if names.get(key, key) not in told}


def test_a_line_of_the_windows_own_keys_runs_it(qapp, window):
    mode = window.canvas.mode
    window.canvas_run_key("v")
    assert window.canvas.mode != mode
    window.canvas_run_key("v")
    assert window.canvas.mode == mode
    window.canvas_run_key("Ctrl+K")
    assert window.command_bar.isVisible()
    window.command_bar.hide()


def test_a_team_is_arranged_from_its_actions_the_menus_and_the_palette(qapp, window):
    win, space, pill = window, window.teams.space, window.canvas.action_pill
    lead = next(n for n in space.space.alive() if n.team and n.lead)
    homes = space.homes_now()

    def moved():
        now = space.homes_now()
        return any(math.dist((now[k].x, now[k].y), (h.x, h.y)) > 0.1 for k, h in homes.items())

    space._emit_hover(lead.key)
    assert pill.arrange_btn.isVisible() and not pill.shapes.isVisible()
    over = pill.arrange_btn.mapTo(win.canvas, pill.arrange_btn.rect().center())
    pill.arrange_btn.click()
    assert pill.shapes.isVisible() and not pill.focus_btn.isVisible() and pill.geometry().contains(over)
    back = pill.shapes.buttons[BACK]
    assert not back.isEnabled()
    pill.shapes.buttons["fan"].click()
    at = pill.geometry()
    assert moved() and pill.isVisible() and back.isEnabled()
    space._emit_hover(lead.key)  # a reading tells it anew: the shapes stay open where they are
    assert pill.shapes.isVisible() and pill.geometry() == at
    back.click()
    assert not moved() and not back.isEnabled()
    pill.hide()
    space._emit_hover(lead.key)
    assert pill.focus_btn.isVisible() and not pill.shapes.isVisible()
    for n in [n for n in space.space.alive() if n.team] * 2:  # as wide as its own buttons, not the last head's
        space._emit_hover(n.key)
        assert pill.width() == pill.sizeHint().width()
        qapp.processEvents()
        assert all(b.width() >= b.sizeHint().width() for b in pill.actions.findChildren(QPushButton) if b.isVisible())

    def shapes_in(menu):
        return next(a.menu() for a in menu.actions() if a.menu() is not None and a.text().startswith("Arrange"))

    for open_menu in (lambda: win.team_menu(lead.team, QPoint(50, 50)),
                      lambda: win.member_menu(lead.team, lead.session, QPoint(50, 50))):
        open_menu()
        acts = {a.text(): a for a in shapes_in(win.popup).actions()}
        acts["Ring"].trigger()
        assert moved()
        win.popup.close()
        win.canvas_undo()
        assert not moved() and win.heard[-1] == f"Undone: the new shape of {lead.team}."
    menu = Menu()
    win.canvas_arrange_menu(menu)
    next(a for a in shapes_in(menu).actions() if a.text() == "Grid").trigger()
    assert moved()
    win.canvas_undo()
    win.open_commands()
    entry = next(c for c in win.command_bar.entries if c.words == "Arrange all teams: ring")
    win.command_bar.hide()
    win.run_command(entry)
    assert moved()


def test_the_whole_space_is_arranged_from_the_bar_the_menu_and_the_palette(qapp, window):
    win, space = window, window.teams.space
    homes, canvas = space.homes_now(), win.canvas

    def moved():
        now = space.homes_now()
        return any(math.dist((now[k].x, now[k].y), (h.x, h.y)) > 0.6 for k, h in homes.items())

    assert canvas.zoom_hud.says("arrange") is not None
    canvas.zoom_hud.click("arrange")
    panel = win.arrange_panel
    assert panel.isVisible() and not panel.back.isEnabled()
    panel.maps.look_at("rows")
    win.ahead.of("rows")  # shown once it is worked out
    assert space.tried is not None and not moved()
    panel.close()
    assert space.tried is None and not moved() and not win.canvas_steps
    canvas.zoom_hud.click("arrange")
    panel.maps.look_at("grid")
    panel.keep("grid")
    assert panel.isHidden() and moved() and space.tried is None and win.heard[-1].startswith("Grid. ")
    win.canvas_undo()
    assert not moved() and win.heard[-1] == "Undone: the new arrangement."
    menu = Menu()
    win.canvas_whole_menu(menu)
    whole = next(a.menu() for a in menu.actions() if a.menu() is not None)
    acts = {a.text().partition("\t")[0]: a for a in whole.actions()}
    assert not acts["As it was"].isEnabled()
    whole.hovered.emit(acts["Columns"])
    win.ahead.of("columns")
    assert space.tried is not None
    whole.aboutToHide.emit()  # a menu goes before what was picked in it is done
    acts["Columns"].trigger()
    assert moved() and space.tried is None
    win.open_commands()
    entry = {c.words: c for c in win.command_bar.entries}
    win.command_bar.hide()
    win.run_command(entry["Arrange the space: as it was"])
    assert not moved()
    win.run_command(entry["Arrange the space: close together"])
    assert moved()


def test_bit_flies_on_while_the_teams_open_and_does_no_tricks_meanwhile(qapp, window):
    win, space = window, window.teams.space
    win.canvas_whole("grid")
    win.pet.hush()
    win.canvas.zoom_hud.click("arrange")
    panel, life = win.arrange_panel, win.pet.life
    assert not win.pet.tricks_now()  # its panel is up
    life.fling(1400.0, -500.0)
    panel.room.setSliderDown(True)
    panel.room.setValue(4)
    seen = []
    for _ in range(240):
        life.flying(1500.0, 880.0, 1 / 60) if life.flight is not None else None
        win.ahead.go_on()
        seen.append(space.tried is not None)
        qapp.processEvents()
    panel.room.setSliderDown(False)
    panel.close()
    assert any(seen) and space.arranged_as() == "grid" and space.tried is None and space.room == 4
    win.canvas_undo()
    assert space.arranged_as() == "grid" and space.room == 2  # the places and the slider in one step
