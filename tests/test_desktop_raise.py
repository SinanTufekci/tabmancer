"""Closed sessions brought back in Space (desktop/spaceraise.py, raisedesk.py): their faces in squares, when each wakes, what
comes in between, and that nothing waits for it. Skipped without the desktop extra."""

import importlib
import math
import os
import random
import threading
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QObject, QPointF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer import launch, sessions, teams
from tabmancer.desktop import (
    bitacts,
    bitfine,
    bitpet,
    frame,
    look,
    main,
    opening,
    raisedesk,
    spaceraise,
    stafflight,
)
from tabmancer.desktop import graphspace as G
from tabmancer.sessions import Status

look.fonts_for_offscreen()
NAMES = ("lead", "api", "ui", "tests")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


class Space:
    """A space with a clock of the test's own, its sessions closed but the first team's."""

    def __init__(self, qapp, monkeypatch, many=4, size=(900, 600)):
        self.at, self.moves = 100.0, "full"
        monkeypatch.setattr(G, "motion", lambda: self.moves)
        self.space = G.GraphSpace(now=lambda: self.at)
        self.space.resize(*size)
        self.space.show()
        qapp.processEvents()
        names = NAMES if many == 4 else tuple(f"m{i}" for i in range(many))
        self.members = [G.Member("shop", name, name == "lead", "idle", "claude", "", session=f"{name}-id", live=False) for name in names]
        self.space.set_members(self.members)
        self.fx: list[str] = []
        fx = self.space._spawn_arrival_fx
        monkeypatch.setattr(self.space, "_spawn_arrival_fx", lambda node, *a, **k: (self.fx.append(node.session), fx(node, *a, **k)))
        self.go(3.0)
        self.raising = self.space.raising

    def go(self, seconds, each=1 / 60):
        for _ in range(round(seconds / each)):
            self.at += each
            self.space.on_frame()

    def reading(self, *live):
        self.members = [replace(m, live=m.session in live) for m in self.members]
        self.space.set_members(self.members)

    def live(self):
        return {n.session for n in self.space.space.alive() if n.live and n.session}


@pytest.fixture
def space(qapp, monkeypatch):
    made = Space(qapp, monkeypatch)
    yield made
    made.space.close()
    made.space.deleteLater()


STAFF = QPointF(324, 260), QPointF(324, 300)  # its flame, its foot
IDS = [f"{name}-id" for name in NAMES]


def test_each_wakes_once_its_squares_are_in_the_lead_last_and_no_rings_with_it(space):
    raising = space.raising
    assert raising.can([*IDS, "nobody"]) == IDS
    raising.begin(IDS, 0.5, lambda: STAFF)
    space.reading(*IDS)  # open at once: seen so, and not shown yet
    assert not space.live() and all(raising.hides(raising.node(s)) for s in IDS)
    woke = {}
    for _ in range(300):
        space.go(1 / 60)
        for session in space.live():
            woke.setdefault(session, space.at)
    assert set(woke) == set(IDS) and max(woke, key=woke.get) == "lead-id" and len(set(woke.values())) == 4
    assert not raising.busy() and not space.fx
    assert max(woke.values()) - min(woke.values()) < 1.2


def test_one_opened_another_way_wakes_as_ever(space):
    space.raising.begin(["api-id"], 0.1)
    space.reading("ui-id")
    assert space.fx == ["ui-id"] and space.live() == {"ui-id"}


def test_awake_here_before_a_reading_says_so_and_never_shut_by_an_older_one(space):
    space.raising.begin(["api-id"], 0.1)
    space.raising.came(["api-id"])
    space.go(2.5)
    assert space.live() == {"api-id"}
    space.reading()  # one that began before it was open
    assert space.live() == {"api-id"}
    space.reading("api-id")
    space.go(1)
    space.reading()  # and closed again
    assert not space.live()


def test_a_late_one_waits_in_squares_and_one_that_never_comes_falls_apart(space):
    over = []
    space.raising.over = lambda: over.append(space.at)
    space.raising.begin(["api-id", "ui-id"], 0.1)
    space.go(4)
    assert not space.live() and space.raising.busy()
    space.raising.came(["ui-id"])
    space.go(0.6)
    assert space.live() == {"ui-id"} and not over
    space.go(spaceraise.WAITS)
    assert not space.raising.busy() and len(over) == 1 and not space.raising.hides(space.raising.node("api-id"))
    space.reading("ui-id", "api-id")  # much later: as ever
    assert space.fx == ["api-id"]


def test_without_tabmancer_they_come_back_at_once_and_all_the_same(space):
    at = [STAFF]
    space.raising.begin(["api-id"], 5.0, lambda: at[0])
    space.go(0.2)
    at[0] = None  # taken away before its staff came down
    space.raising.came(["api-id"])
    space.go(1.4)
    assert space.live() == {"api-id"}


def test_more_opened_meanwhile_come_along_and_twice_the_same_is_once(space):
    space.raising.begin(["api-id"], 0.3)
    space.go(0.5)
    assert space.raising.can(["api-id", "ui-id"]) == ["ui-id"]
    space.raising.begin(["ui-id"], 0.0)
    space.raising.came(["api-id", "ui-id"])
    space.go(2.5)
    assert space.live() == {"api-id", "ui-id"} and not space.raising.busy()


@pytest.mark.parametrize("how", ["hidden", "calm", "gone"])
def test_what_comes_in_between_ends_it_and_shows_things_as_they_are(space, how):
    over = []
    space.raising.over = lambda: over.append(1)
    space.raising.begin(["api-id"], 0.2)
    space.go(0.6)
    space.reading("api-id")
    if how == "hidden":
        space.space.hide()
    elif how == "calm":
        space.moves = "calm"
        space.space.set_motion("calm")
    else:
        space.members = [m for m in space.members if m.session != "api-id"]
        space.space.set_members(space.members)
        space.go(2.0)
    assert not space.raising.busy() and over == [1]
    assert space.live() == (set() if how == "gone" else {"api-id"})


def test_calm_and_off_have_none_of_it(qapp, monkeypatch):
    for way in ("calm", "off"):
        made = Space(qapp, monkeypatch)
        made.moves = way
        made.space.set_motion(way)
        assert made.raising.can(IDS) == []
        made.space.close()


def test_thirty_at_once_are_back_in_a_few_seconds(qapp, monkeypatch):
    made = Space(qapp, monkeypatch, many=30, size=(1500, 900))
    ids = [m.session for m in made.members]
    here = made.raising.can(ids)
    assert len(here) > 20
    made.raising.begin(here, 0.9)
    made.raising.came(ids)
    made.go(4.6)
    assert made.live() == set(here) and not made.raising.busy()
    made.space.close()


def test_every_frame_of_it_can_be_drawn_and_leaves_the_faces_as_they_were(space, monkeypatch):
    before = space.space.grab().toImage()
    space.raising.begin(IDS, 0.3, lambda: (QPointF(224, 380), QPointF(200, 420)))
    seen = set()
    for _ in range(12):
        space.go(0.1)
        seen.add(space.space.grab().toImage().pixelColor(200, 418).name())
    assert len(seen) > 1  # what its staff strikes out of the floor
    space.go(spaceraise.WAITS + 4)
    assert not space.raising.busy()
    after = space.space.grab().toImage()
    off = sum(before.pixelColor(x, y) != after.pixelColor(x, y) for x in range(0, 900, 6) for y in range(0, 560, 6))
    assert off < 60  # the stars move; the heads are there again


def test_what_the_staff_sends_comes_from_its_flame_and_nothing_of_it_stays(space):
    light = space.raising.light
    space.raising.begin(IDS, 0.2, lambda: STAFF)
    ways = {}
    for _ in range(150):
        space.go(1 / 60)
        ways |= light.ways
    assert set(ways) == set(IDS)
    for session, way in ways.items():
        n = space.raising.node(session)
        assert math.dist(space.space.to_screen(*way.spots[0]).toTuple(), STAFF[0].toTuple()) < 2
        assert abs(way.spots[-1][0] - n.x) < 1 and n.radius < way.spots[-1][1] - n.y < 1.5 * n.radius  # under its face, over its name
        assert way.there == pytest.approx(space.raising.rising[session].sets_off, abs=0.01)
        assert way.times == sorted(way.times)
    space.go(1.0)
    assert not light.ways and not light.busy(space.at)


def test_a_blow_is_drawn_and_gone(qapp):
    def lit(t):
        picture = QImage(300, 120, QImage.Format.Format_RGB32)
        picture.fill(0)
        p = QPainter(picture)
        stafflight.Thrown().draw(p, 150, 90, t)
        p.end()
        return {x for x in range(300) for y in range(120) if picture.pixel(x, y) & 0xFFFFFF}
    at_once, later = lit(0.0), lit(0.2)
    assert at_once and max(abs(x - 150) for x in at_once) < 14  # from the staff's foot
    assert min(later) < 90 and max(later) > 210 and not lit(stafflight.HIT)
    assert len(lit(0.45)) < 20  # and it does not lie there



def test_a_few_have_a_line_of_code_each_and_are_no_later_for_it(space):
    space.raising.begin(IDS[:1], 0.0, lambda: STAFF)
    one = space.raising.rising[IDS[0]]
    assert one.writes and one.sets_off + one.gathers == pytest.approx(space.at + spaceraise.TRAVELS + spaceraise.GATHERS)
    space.go(1 / 30)
    way = space.raising.light.ways[IDS[0]]
    assert way.code in stafflight.LINES and len(way.letters) == len(way.lit) == len(way.code)
    assert way.lit == sorted(way.lit) and way.lit[-1] < way.there  # from left to right, while its cursor passes
    assert [x for x, _ in way.letters] == sorted(x for x, _ in way.letters)


def test_every_line_has_its_letters_and_none_takes_anything_away():
    for line in stafflight.LINES:
        assert stafflight.code_cells(line, stafflight.code_spots(line, 100, 50))
        assert not {"rm", "reset", "drop", "clean", "kill"} & set(line.replace("(", " ").split())
    assert set("abcdefghijklmnopqrstuvwxyz0123456789 ()\":+_.") <= stafflight.GLYPHS.keys()
    assert all(row < 1 << wide for wide, *rows in stafflight.GLYPHS.values() for row in rows)


def test_a_line_of_code_comes_apart_and_is_gone(qapp):
    text, spots = "resume()", stafflight.code_spots("resume()", 100, 30)

    def drawn(t, to=None):
        picture = QImage(200, 120, QImage.Format.Format_RGB32)
        picture.fill(0)
        p = QPainter(picture)
        stafflight.draw_code(p, text, spots, t, to)
        p.end()
        return {(x, y) for x in range(200) for y in range(120) if picture.pixel(x, y) & 0xFFFFFF}
    assert 0 < len(drawn(0.03)) < len(drawn(0.3)) == 4 * len(stafflight.code_cells(text, spots))
    late = stafflight.code_long(text) - 0.1
    assert max(y for _, y in drawn(late, (100, 100))) > 85  # there, where it is to go
    assert not drawn(stafflight.code_long(text)) and not drawn(stafflight.code_long(text), (100, 100))


# --- the desk --------------------------------------------------------------------------------------------------------


class FakePet:
    def __init__(self, after=0.5):
        self.after, self.calls = after, []

    def may_raise(self):
        return self.after is not None

    def raise_up(self, ids):
        self.calls.append(tuple(ids))
        return self.after

    def conjure(self):
        self.calls.append("conjure")
        return True

    def staff_at(self, space):
        return STAFF

    def raised(self):
        self.calls.append("raised")


def snap(**status):
    return SimpleNamespace(sessions={sid.replace("_", "-"): SimpleNamespace(status=s, cli="claude") for sid, s in status.items()})


def desk_of(space, pet, in_space=True, reads=None):
    owner = QObject()
    made = raisedesk.RaiseDesk(owner, space.space, pet, lambda: in_space, reads or (lambda others=False: True))
    made.owner = owner
    return made


def test_the_disk_is_read_on_a_thread_of_its_own_and_only_till_they_are_there(space, qapp, monkeypatch):
    threads, reads = [], []

    def registry():
        threads.append(threading.current_thread())
        return [{"sessionId": "api-id"}] if len(threads) >= 3 else []

    monkeypatch.setattr(sessions, "_registry_sessions", registry)
    monkeypatch.setattr(raisedesk, "LOOK_S", 0.01)
    pet = FakePet()
    desk = desk_of(space, pet, reads=lambda others: reads.append(1) or len(reads) > 1)
    desk.begin({"api-id", "ui-id", "not-known"}, snap(api_id=Status.DONE, ui_id=Status.RUNNING))
    assert pet.calls == [("api-id",)] and space.raising.busy()
    till = time.monotonic() + 10
    while (len(reads) < 2 or desk.looks[0][0].is_alive()) and time.monotonic() < till:
        qapp.processEvents()
        time.sleep(0.005)
    assert len(threads) == 3 and threading.main_thread() not in threads and len(reads) == 2
    space.go(2.5)
    assert space.live() == {"api-id"} and pet.calls[-1] == "raised"
    desk.settle(1)


def test_out_of_space_only_the_staff_goes_up_and_nobody_new_is_no_matter(space, monkeypatch):
    monkeypatch.setattr(sessions, "_registry_sessions", list)
    pet = FakePet()
    desk = desk_of(space, pet, in_space=False)
    desk.begin({"not-known"}, snap(api_id=Status.DONE))
    assert not pet.calls and not desk.looks
    desk.begin({"api-id"}, snap(api_id=Status.DONE))
    assert pet.calls == ["conjure"] and not space.raising.busy()
    desk.settle(5)


def test_calm_or_away_they_open_as_they_always_did(space, monkeypatch):
    monkeypatch.setattr(sessions, "_registry_sessions", list)
    pet = FakePet(None)
    desk = desk_of(space, pet)
    desk.begin({"api-id"}, snap(api_id=Status.DONE))
    space.reading("api-id")
    assert not pet.calls and not space.raising.busy() and space.fx == ["api-id"]
    desk.settle(5)


def test_closing_stops_the_looking_at_once(space, monkeypatch):
    monkeypatch.setattr(sessions, "_registry_sessions", list)
    desk = desk_of(space, FakePet())
    desk.begin({"api-id"}, snap(api_id=Status.DONE))
    begun = time.monotonic()
    desk.settle(5)
    assert not desk.looks[0][0].is_alive() and time.monotonic() - begun < 2


# --- Tabmancer's part ------------------------------------------------------------------------------------------------


def life():
    made = bitpet.Life(random.Random(3))
    made.set_ledges([bitpet.Ledge(bitpet.WINDOW_FLOOR, 200.0, 0.0, 400.0)])
    made.put_on(bitpet.WINDOW_FLOOR, 0.1)
    made.rest()
    return made


def fly(b, seconds):
    for _ in range(round(seconds * 60)):
        if b.action in bitpet.FLYING:
            b.advance(400.0, 200.0, 1 / 60)


def test_it_flies_there_raises_its_staff_and_comes_down_when_all_is_done():
    b = life()
    after = b.start_rite(400.0, 200.0, (250.0, 60.0), 1)
    assert 0.8 < after < 1.5 and b.at_rite()
    fly(b, after - 0.1)
    assert b.now.act == "raise" and b.x == 250.0 and 0 < 60.0 - b.y < bitpet.REARS and b.direction == 1
    fly(b, 0.4)
    assert b.now.act == "stand" and b.jetpack_state() is None and math.dist((b.x, b.y), (250.0, 60.0)) < 1  # on what it struck
    fly(b, 3)
    assert b.now.act == "wait" and b.jetpack_state() is not None and math.dist((b.x, b.y), (250.0, 60.0)) < 1
    b.end_rite()
    assert not b.at_rite()
    fly(b, 5)
    assert b.action not in bitpet.AIR and b.on == bitpet.WINDOW_FLOOR and b.y == 200.0


def test_its_staff_comes_down_in_a_few_frames_and_is_down_when_they_are_told():
    """The arm's own spring once made a third of a second of it, and nobody saw a blow."""
    b, high = life(), {}
    after = b.start_rite(400.0, 200.0, (250.0, 60.0), 1)
    b.picture(bitpet.bitart.ACCENT)
    for n in range(-30, 12):
        while b.air < after + n / 60 - 1e-6:
            b.advance(400.0, 200.0, 1 / 60)
        pose = b.picture(bitpet.bitart.ACCENT).pose
        flame, foot = bitfine.staff_ends(pose)
        high[n] = flame.y(), pose.squash, foot.y()
    assert high[-5][0] < high[-30][0] - 8  # up before it
    assert high[1][0] - high[-5][0] > 20 and high[1][1] < 0.86 and high[-5][1] > 1.05  # and down in six frames, pressed flat
    assert high[11][1] > 0.95 and abs(high[1][2] - bitfine.BOX[1]) < 4  # up again, its staff's foot at its feet


def test_nobody_ends_it_and_it_comes_down_by_itself():
    b = life()
    b.start_rite(400.0, 200.0, (250.0, 60.0), -1)
    fly(b, bitpet.RITE_S + 8)
    assert b.action not in bitpet.AIR and b.on == bitpet.WINDOW_FLOOR


def test_calm_or_with_its_hands_full_it_does_not_go():
    b = life()
    b.calm = True
    assert b.start_rite(400.0, 200.0, (250.0, 60.0), 1) is None
    b = life()
    b.lift()
    assert b.start_rite(400.0, 200.0, (250.0, 60.0), 1) is None


def test_picked_up_on_its_way_it_is_not_at_it_any_more():
    b = life()
    b.start_rite(400.0, 200.0, (250.0, 60.0), 1)
    fly(b, 0.3)
    b.lift()
    assert not b.at_rite()


# --- in the window ---------------------------------------------------------------------------------------------------


@pytest.fixture
def window(qapp, monkeypatch, tmp_path):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    with frame.made_up_world(True):
        shown = main.MainWindow(start=False, demo=True, workspace="classic")
        shown.resize(1500, 900)
        shown.show()
        shown.apply_workspace("canvas", save=False)
        shown.canvas_scope_changed(True)
        shown.poll()
        until(qapp, lambda: not shown.waiting and shown.snap is not None and shown.teams.space.raising.node("pcb-router") is not None)
        until(qapp, lambda: not shown.pet.at.isNull())
        yield shown
        shown.settle()
        shown.close()
        shown.deleteLater()


def until(qapp, so, seconds=20.0):
    till = time.monotonic() + seconds
    while not so() and time.monotonic() < till:
        qapp.processEvents()
        time.sleep(0.005)
    assert so(), "it never came"


def test_the_tab_is_asked_for_before_anything_moves(qapp, window, monkeypatch):
    raising, asked = window.teams.space.raising, []
    monkeypatch.setattr(opening, "open_tabs", lambda launches: asked.append(
        ([one.session_id for one in launches], raising.busy(), window.pet.life.at_rite())) or [])
    window.opener.open([window.snap.sessions["pcb-router"]], window.snap)
    until(qapp, lambda: raising.busy())
    assert asked == [(["pcb-router"], False, False)]
    window.opener.open([window.snap.sessions["pcb-router"]], window.snap)  # Enter again: opened once
    window.opener.settle()
    qapp.processEvents()
    assert len(asked) <= 2 and list(raising.rising) == ["pcb-router"]
    until(qapp, lambda: not window.waiting)
    window.raisedesk.settle(5)
    window.raisedesk.came.emit({"pcb-router"})
    assert window.waiting  # read again at once
    until(qapp, lambda: not raising.busy())
    assert raising.node("pcb-router").live and not window.pet.life.at_rite()


def test_a_tab_that_does_not_open_raises_nobody(qapp, window, monkeypatch):
    def refuses(launches):
        raise OSError("no terminal")

    monkeypatch.setattr(opening, "open_tabs", refuses)
    window.opener.open([window.snap.sessions["pcb-router"]], window.snap)
    window.opener.settle()
    qapp.processEvents()
    assert not window.teams.space.raising.busy() and window.pet.life.action not in ("rite", "conjure")


@pytest.mark.parametrize("how", ["picked up", "another page", "minimised"])
def test_in_the_window_what_comes_in_between_leaves_nothing_behind(qapp, window, monkeypatch, how):
    raising = window.teams.space.raising
    monkeypatch.setattr(opening, "open_tabs", lambda launches: [])
    window.opener.open([window.snap.sessions["pcb-router"]], window.snap)
    until(qapp, lambda: raising.busy())
    if how == "picked up":
        window.pet.life.lift()
        raising.came(["pcb-router"])
        until(qapp, lambda: not raising.busy())
        assert raising.node("pcb-router").live
    elif how == "another page":
        window.canvas.set_mode("list")
        until(qapp, lambda: not raising.busy(), 3)
    else:
        window.showMinimized()
        until(qapp, lambda: not raising.busy(), 3)
        window.showNormal()
    assert not window.pet.life.at_rite()


def test_on_the_table_only_its_staff_goes_up(qapp, window, monkeypatch):
    monkeypatch.setattr(opening, "open_tabs", lambda launches: [])
    window.canvas.set_mode("list")
    qapp.processEvents()
    window.pet.life.rest()
    window.opener.open([window.snap.sessions["pcb-router"]], window.snap)
    until(qapp, lambda: window.pet.life.action == "conjure", 5)
    assert not window.teams.space.raising.busy()


def test_esc_ends_it_before_it_closes_the_window(qapp, window, monkeypatch):
    raising, closed = window.teams.space.raising, []
    monkeypatch.setattr(opening, "open_tabs", lambda launches: [])
    window.opener.open([window.snap.sessions["pcb-router"]], window.snap)
    until(qapp, lambda: raising.busy())
    with monkeypatch.context() as patched:  # the window itself is to be closed after the test
        patched.setattr(window, "close", lambda: closed.append(1))
        for _ in range(6):  # a preview or a focus first
            if not raising.busy():
                break
            window.back()
        assert not raising.busy() and not closed and not window.pet.life.at_rite()
        window.back()
    assert closed == [1]


def test_with_a_card_to_read_it_stays_where_it_is(qapp, window, monkeypatch):
    monkeypatch.setattr(window.pet, "nothing_over", lambda: False)
    window.pet.life.rest()
    assert window.pet.raise_up(["pcb-router"]) == bitacts.CONJURE_S and window.pet.life.action == "conjure"


def test_members_started_in_the_background_come_back_once_they_are_up(qapp, window, monkeypatch):
    raising, ran = window.teams.space.raising, []

    def run(one):
        ran.append((one.session_id, raising.busy()))
        if one.session_id == "docs":
            raise OSError("no")
        return "started"

    monkeypatch.setattr(launch, "run_in_background", run)
    monkeypatch.setattr(teams, "background_start", lambda team, one: one)
    made = [SimpleNamespace(session_id=sid, title=f"shop: {sid}") for sid in ("pcb-router", "docs")]
    window.front.start_in_background(SimpleNamespace(name="shop"), made, [])
    until(qapp, lambda: raising.busy())
    assert ran == [("pcb-router", False), ("docs", False)] and list(raising.rising) == ["pcb-router"]
    until(qapp, lambda: not raising.busy())
    assert raising.node("pcb-router").live


def test_the_words_under_it_change_with_its_face(space):
    raising = space.raising
    space.members = [replace(m, model="closed", mark="▲") for m in space.members]
    space.space.set_members(space.members)
    raising.begin(["api-id", "ui-id"], 0.1)
    space.members = [replace(m, live=True, model="opus 5.6", mark="") if m.session == "api-id" else m for m in space.members]
    space.space.set_members(space.members)  # a reading has it open, its squares are not in yet
    assert raising.node("api-id").model == "closed"
    raising.came(["ui-id"])
    space.go(2.5)
    api, ui = raising.node("api-id"), raising.node("ui-id")
    assert api.live and api.model == "opus 5.6"
    assert ui.live and (ui.model, ui.mark) == (spaceraise.OPEN, "")  # no reading yet: not "closed" with its eyes open


def test_antigravitys_are_seen_open_by_their_commands_and_codexs_wake_as_ever(space, qapp, monkeypatch):
    reads = []
    monkeypatch.setattr(raisedesk.sys, "platform", "win32")
    monkeypatch.setattr(sessions, "_registry_sessions", list)
    monkeypatch.setattr(raisedesk.agy, "_running_agys", lambda: ["", "api-id"])
    monkeypatch.setattr(raisedesk, "LOOK_S", 0.01)
    owner = QObject()
    desk = raisedesk.RaiseDesk(owner, space.space, FakePet(), lambda: True, lambda others: reads.append(others) or True, agy=True)
    known = snap(api_id=Status.DONE, ui_id=Status.DONE)
    known.sessions["api-id"].cli, known.sessions["ui-id"].cli = "agy", "codex"
    desk.begin({"api-id", "ui-id"}, known)
    assert list(space.raising.rising) == ["api-id"]
    until(qapp, lambda: reads)
    assert reads == [True] and not desk.others  # the other CLIs' sessions are listed again
    desk.settle(5)


def test_one_of_another_accounts_folder_is_seen_too(tmp_path, monkeypatch):
    monkeypatch.setattr(sessions, "_alive", lambda info: True)
    monkeypatch.setattr(sessions, "claude_dirs", lambda: [(tmp_path / "a", "Home"), (tmp_path / "b", "Work")])
    (tmp_path / "b" / "sessions").mkdir(parents=True)
    (tmp_path / "b" / "sessions" / "1.json").write_text('{"sessionId": "api-id", "pid": 1}', encoding="utf-8")
    assert [one["sessionId"] for one in sessions._registry_sessions()] == ["api-id"]


def test_thrown_from_its_place_it_is_not_at_it_and_lands():
    b = life()
    b.start_rite(400.0, 200.0, (250.0, 60.0), 1)
    fly(b, 1.5)
    b.lift()
    b.fling(6.0, -4.0)
    assert not b.at_rite()
    fly(b, 8)
    assert b.action != "rite"
