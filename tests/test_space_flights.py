"""Messages in flight over the Space (desktop/spaceflights.py) and what Bit does about them (bitpet.Pet.mail):
between teams no link is made; the same two within a moment are one comet; your prompt flies once; mail not read
stays as a letter; calm travels not; Bit reacts, seldom, and never over the news. Skipped without the desktop
extra."""

import importlib
import itertools
import math
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QDockWidget, QMainWindow, QWidget

from tabmancer.config import merge_json
from tabmancer.desktop import bitpet, look
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import spaceflights as F
from tabmancer.desktop import spacepixels as P

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


@pytest.fixture(autouse=True)
def comets(monkeypatch):
    """The flights of before the bodies of squares (test_desktop_flowing), while they can still be had."""
    monkeypatch.setenv("TABMANCER_FLOW", "0")


@pytest.fixture
def space(qapp):
    clock = Clock()
    made = G.GraphSpace(clock)
    made.resize(900, 560)
    made.show()
    made.set_members([
        G.Member("shop", "lead", True, "idle", session="s1"), G.Member("shop", "api", session="s2"),
        G.Member("shop", "gone", live=False, session="s3"),
        G.Member("blog", "lead", True, "idle", session="b1"), G.Member("blog", "post", session="b2"),
        G.Member("", "tidy the notes", session="n1", project="notes")])
    made.clock = clock
    run(made)
    yield made
    made.close()
    made.deleteLater()


def run(space, most: int = 4000) -> None:
    for _ in range(most):
        if not space.frames.isActive():
            return
        space.clock.at += 0.016
        space.on_frame()
    raise AssertionError("still moving")


def fly(space, seconds: float) -> None:
    end = space.clock.at + seconds
    while space.clock.at < end:
        space.clock.at += 0.016
        space.on_frame()


@pytest.mark.parametrize("a, b", [("shop/api", "blog/lead"), ("shop/lead", "/n1"), ("/n1", "blog/post")])
def test_a_message_between_teams_flies_as_a_letter_and_ties_nothing(space, a, b):
    places = {k: (n.x, n.y) for k, n in space.space.nodes.items()}
    space.send(a, b)
    (flight,) = space.flights
    assert flight.letter and flight.to == space.colour_of(space.space.nodes[b])
    assert G.pair(a, b) not in space.space.links
    fly(space, 0.4)
    assert 0.0 < flight.head < 1.0 and space.bridge_left(flight, space.clock.at) > 0.0
    assert not space.grab().isNull()
    run(space)
    assert space.flights == [] and space.ripples == [] and G.pair(a, b) not in space.space.links
    assert {k: (n.x, n.y) for k, n in space.space.nodes.items()} == places  # nobody was pulled


def test_a_letter_goes_along_the_link_that_stands_between_the_two(space):
    space.tie("shop/api", "blog/lead", "cross", 1.0)
    link = space.space.links[G.pair("shop/api", "blog/lead")]
    space.send("shop/api", "blog/lead")
    flight = space.flights[0]
    fly(space, flight.lands - space.clock.at + 0.05)
    assert space.bridge_left(flight, space.clock.at) == 0.0  # no second way over it
    assert link.lit_at == flight.lands


def test_the_same_two_within_a_moment_are_one_comet_and_a_flood_only_lights(space):
    for _ in range(3):
        space.send("shop/lead", "shop/api")
    assert [f.weight for f in space.flights] == [3] and space.flights[0].size > 1.0
    space.clock.at += F.JOIN + 0.01
    space.send("shop/lead", "shop/api")
    assert len(space.flights) == 2
    space.flights = [F.Flight("shop/lead", "shop/api", "#fff", space.clock.at, 1.0) for _ in range(F.IN_AIR)]
    space.send("shop/api", "blog/lead")
    assert len(space.flights) == F.IN_AIR and space.ripples[-1][0] == "blog/lead"


def test_your_prompt_sent_here_is_not_flown_again_when_its_session_tells_of_it(space):
    assert space.shoot_to_session("s2", "#d97757")
    run(space)
    space.clock.at += 60
    space.send(G.YOU, "shop/api")
    assert space.user_shots == []
    space.send(G.YOU, "shop/api")  # the next one was typed in its tab
    assert len(space.user_shots) == 1
    run(space)
    # Once SHOT_ECHO expires, a new prompt from the session is no longer swallowed as an echo.
    assert space.shoot_to_session("s2", "#d97757")
    run(space)
    space.clock.at += F.SHOT_ECHO + 1.0
    space.send(G.YOU, "shop/api")
    assert len(space.user_shots) == 1


def test_two_prompts_sent_here_to_a_busy_session_fly_twice_and_not_a_third_time(space):
    flown = []
    space.on_mail = lambda kind, *_: flown.append(kind)
    space.shoot_to_session("s2")
    space.clock.at += 5
    space.shoot_to_session("s2")
    run(space)
    space.clock.at += 60
    space.send(G.YOU, "shop/api")
    space.send(G.YOU, "shop/api")
    assert flown == ["you", "you"] and space.user_shots == []
    space.send(G.YOU, "shop/api")  # typed in its tab
    assert flown == ["you"] * 3 and len(space.user_shots) == 1


def test_your_prompts_do_not_pile_up_out_of_sight_or_all_at_once(space):
    told = []
    space.on_mail = lambda kind, *_: told.append(kind)
    space.hide()
    for _ in range(50):
        space.clock.at += 60
        space.send(G.YOU, "shop/api")
    assert len(told) == 50 and space.user_shots == [] and space.smoke == []
    space.show()
    for _ in range(50):
        for n in space.space.alive():
            if n.key != G.YOU:
                space._launch_user_shot(n, "#d97757", space.clock.at)
    assert len(space.user_shots) <= F.YOURS_IN_AIR
    assert max(sum(s.b == n.key for s in space.user_shots) for n in space.space.alive()) == 1 + F.YOURS_WAIT


def shot_at(space, seconds: float):
    """Your shot to shop/api, this long after it was sent."""
    if not space.user_shots:
        space.shoot_to_session("s2")
    shot = space.user_shots[0]
    space.clock.at = shot.start + seconds
    space.on_frame()
    space.frames.stop()
    return shot


def test_your_prompt_goes_to_pieces_and_is_a_picture_over_its_receiver(space):
    """Your dot bursts, its squares fly, stand as a picture over the head, and drop into it; no lit link, no rings,
    no sparks; all of it within 2.8 s."""
    n, you = space.space.nodes["shop/api"], space.space.nodes[G.YOU]
    shot = shot_at(space, 0.09)
    count = sum(row.count("#") for row in shot.picture)
    at = space.to_screen(you.x, you.y)
    made = space.squares_of(shot, space.clock.at)
    assert len(made) == count and all(math.dist((sq.x, sq.y), (at.x(), at.y())) < 15 for sq in made)
    assert space.felt(G.YOU, space.clock.at).big < 0.6 and shot.over - shot.start <= 2.8
    shot_at(space, 1.35)
    made, head = space.squares_of(shot, space.clock.at), space.to_screen(n.x, n.y)
    rows = sorted({round(sq.y, 3) for sq in made})
    assert [round(b - a, 3) for a, b in itertools.pairwise(rows)] == [P.CELL] * 4  # the picture, square by square
    assert max(sq.y for sq in made) < head.y() - n.radius * space.cam.s and {sq.size for sq in made} == {P.CELL}
    assert sum(sq.x for sq in made) / count == pytest.approx(head.x(), abs=3)
    assert space.felt(G.YOU, space.clock.at).big == 1.0 and not shot.landed
    shot_at(space, P.LANDS + 0.05)
    assert shot.landed and space.squares_of(shot, space.clock.at) == []
    felt = space.felt("shop/api", space.clock.at)
    assert felt.tall < 0.95 and felt.wide > 1.05  # it takes it in
    assert space.space_rings == [] and space.smoke == [] and space.ripples == []
    assert space.space.links[G.pair(G.YOU, "shop/api")].lit_at == -math.inf
    shot_at(space, 2.8)
    assert space.user_shots == [] and space.sprung == frozenset()
    run(space)
    assert not space.frames.isActive()


def test_your_pictures_go_by_turns_and_wait_for_each_other_over_one_head(space):
    space.shoot_to_session("s2")
    space.shoot_to_session("s2")
    space.shoot_to_session("b2")
    one, two, other = space.user_shots
    assert [s.picture for s in space.user_shots] == [P.HEART, P.TICK, P.SMILE]
    assert other.start == one.start and two.start > one.start
    first = two.start + min(p.leaves + p.flies for p in P.pieces(two.picture, two.seed))
    assert first > one.start + P.FALLS  # its first square is there as the picture before drops


def test_bits_eyes_follow_the_squares(space):
    where = []
    space.on_mail = lambda kind, who, to, spot, there: where.append((kind, spot))
    shot = shot_at(space, 0.0)
    shot_at(space, 0.6)
    made, (kind, spot) = space.squares_of(shot, space.clock.at), where[0]
    x, y = (sum(getattr(sq, axis) for sq in made) / len(made) for axis in "xy")
    assert kind == "you" and spot() == space.mapToGlobal(QPoint(round(x), round(y)))
    shot_at(space, P.LANDS)
    assert spot() is None


def test_one_message_to_several_splits_into_a_picture_each(space):
    for sid in ("s1", "s2", "n1"):
        space.shoot_to_session(sid)
    shots = list(space.user_shots)
    assert len({s.start for s in shots}) == 1 and len({s.picture for s in shots}) == 3
    space.clock.at += 1.35
    for shot in shots:
        n, made = space.space.nodes[shot.b], space.squares_of(shot, space.clock.at)
        assert sum(sq.x for sq in made) / len(made) == pytest.approx(space.to_screen(n.x, n.y).x(), abs=30)


def test_your_prompt_with_no_dot_for_you_comes_from_the_bottom(space):
    space.space.nodes.pop(G.YOU)
    space.space.links = {k: v for k, v in space.space.links.items() if G.YOU not in k}
    shot = shot_at(space, 0.05)
    assert all(sq.y > space.view_height() - 100 for sq in space.squares_of(shot, space.clock.at))
    assert G.pair(G.YOU, "shop/api") not in space.space.links


def test_a_receiver_gone_on_the_way_ends_your_prompt(space):
    shot_at(space, 0.3)
    space.space.nodes.pop("shop/api")
    space.clock.at += 0.03
    space.on_frame()
    assert space.user_shots == [] and not space.grab().isNull()


@pytest.mark.parametrize("to", [(0, -5000), (5000, 0), (-5000, 0), (0, 5000)])
def test_a_receiver_out_of_sight_has_its_picture_at_the_edge_of_the_open_sky(space, to):
    n = space.space.nodes["shop/api"]
    n.x, n.y = to
    shot = shot_at(space, 0.0)
    (x, y), into = space.picture_at(shot)
    sky = space.open_sky()
    assert sky.contains(x - 20, y - 20) and sky.contains(x + 20, y + 20)
    assert (into[0] - x) * to[0] >= 0 and (into[1] - y) * to[1] >= 0  # it drops its receiver's way


def test_a_picture_with_no_room_over_its_head_stands_beside_it(space):
    n = space.space.nodes["shop/api"]
    n.x, n.y = space.to_world(space.open_sky().topLeft() + QPoint(200, 12))
    (x, y), _ = space.picture_at(shot_at(space, 0.0))
    at = space.to_screen(n.x, n.y)
    assert abs(x - at.x()) >= n.radius * space.cam.s + 20 and y - 20 >= space.open_sky().top()


def test_calm_brings_the_picture_up_over_the_head_and_off_shows_nothing(space):
    space.set_motion("calm")
    n = space.space.nodes["shop/api"]
    shot = shot_at(space, 0.05)
    you = space.to_screen(space.space.nodes[G.YOU].x, space.space.nodes[G.YOU].y)
    for seconds in (0.05, 0.5, 0.95):  # never on a way from you
        shot_at(space, seconds)
        made, at = space.squares_of(shot, space.clock.at), space.to_screen(n.x, n.y)
        assert made and all(abs(sq.x - at.x()) < 24 and math.dist((sq.x, sq.y), (you.x(), you.y())) > 40 for sq in made)
    assert space.sprung == frozenset() and space.gaze_of("shop/api", space.clock.at) is None
    fly(space, 1.0)
    assert space.user_shots == [] and not space.frames.isActive()
    space.set_motion("off")
    space.send(G.YOU, "shop/api")
    assert space.user_shots == []


@pytest.mark.parametrize("zoom", [0.3, 1.0, 2.5])
@pytest.mark.parametrize("motion", ["full", "calm"])
def test_your_prompt_is_drawn_only_where_it_says_it_is(space, zoom, motion):
    """Only flight_rects is drawn anew each frame: a square out of it would leave a trace."""
    space.set_motion(motion)
    space.cam.s = zoom
    space.shoot_to_session("s2")
    space.cam.s = zoom
    shot, seen = space.user_shots[0], 0
    for step in range(24):
        now = space.clock.at = shot.start + 0.01 + step * 0.07
        image = QImage(space.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        p = QPainter(image)
        space.draw_yours(p, now)
        p.end()
        rects = space.flight_rects()
        for y in range(0, image.height(), 2):
            for x in range(0, image.width(), 2):
                if image.pixelColor(x, y).alpha() > 6:
                    seen += 1
                    assert any(r.contains(x, y) for r in rects), (step, x, y)
    assert seen > 50


def asking(space, asks="Which blue?"):
    """shop/api asks; its bubble is up."""
    members = [G.Member("shop", "lead", True, "idle", session="s1"),
               G.Member("shop", "api", state="asks" if asks else "working", session="s2", asks=asks)]
    space.set_members(members)
    run_still(space)
    space.grab()


def run_still(space):
    for _ in range(400):
        space.clock.at += 0.016
        space.on_frame()


@pytest.mark.parametrize("mode", ["full", "calm", "off"])
def test_an_answer_drops_its_tick_into_the_bubble_which_says_it_and_goes(space, mode):
    space.set_motion(mode)
    asking(space)
    box = QRectF(space.bubbles["shop/api"].box)
    asking_words = space.bubbles["shop/api"].words
    space.set_members([G.Member("shop", "lead", True, "idle", session="s1"),
                       G.Member("shop", "api", state="working", session="s2")])
    space.answer("shop/api", "answer", "The dark one")
    said = space.answered["shop/api"]
    space.grab()
    if mode == "off":
        assert space.user_shots == []
    else:
        (shot,) = space.user_shots
        assert shot.picture == P.TICK and shot.still == (mode == "calm")
        assert space.bubbles["shop/api"].words == asking_words  # the question stands till the tick is in
        (_, y), into = space.picture_at(shot)
        assert y < box.top() and box.contains(*into)
    space.clock.at = said.lands + 0.1
    space.on_frame()
    space.redraw()
    space.grab()
    assert space.bubbles["shop/api"].words == "The dark one" and space.bubble_at(space.bubbles["shop/api"].box.center()) is None
    space.clock.at = said.over + 0.05
    space.on_frame()
    space.redraw()
    space.grab()
    assert space.answered == {} and space.bubbles == {}


def test_a_question_asked_again_takes_the_bubble_of_the_one_answered(space):
    asking(space)
    space.answer("shop/api", "answer", "The dark one")  # it asks still: the next one
    space.grab()
    assert space.answered == {} and space.bubbles["shop/api"].words


def test_a_permission_is_a_small_tick_and_a_refusal_a_small_cross_that_does_not_fly(space):
    space.answer("shop/api", "given")
    space.answer("shop/lead", "refused")
    given, refused = space.user_shots
    assert (given.picture, given.cell, given.still) == (P.TICK, P.SMALL, False)
    assert (refused.picture, refused.cell, refused.still) == (P.CROSS, P.SMALL, True)
    space.clock.at += 0.6
    at = space.to_screen(space.space.nodes["shop/lead"].x, space.space.nodes["shop/lead"].y)
    assert all(abs(sq.x - at.x()) < 20 for sq in space.squares_of(refused, space.clock.at))
    assert space.turn == 0 and space.answered == {}  # your next message is the heart still
    run(space)
    assert space.user_shots == []


@pytest.mark.parametrize("burst", ["_spawn_arrival_fx", "_spawn_departure_fx", "_spawn_needs_ping", "_spawn_team_join_fx"])
def test_a_burst_is_thin_rings_and_sparks_and_lights_no_ground(space, burst):
    """He wants no aura and no cloud behind a dot: of a square round it, most stays as it was all along."""
    n = space.space.nodes["shop/api"]
    start = space.clock.at
    getattr(space, burst)(n, start)
    assert space.smoke and space.space_rings
    for step in range(1, 8):
        space.clock.at = start + step * 0.08
        space.step_flights(space.clock.at, 0.08)
        image = QImage(space.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        p = QPainter(image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        space.world(p)
        space.draw_rings(p, space.clock.at)
        space.draw_flights(p, space.clock.at)
        p.end()
        at, reach = space.to_screen(n.x, n.y), round(30 * space.cam.s)
        spots = [image.pixelColor(x, y).alpha() for x in range(round(at.x()) - reach, round(at.x()) + reach)
                 for y in range(round(at.y()) - reach, round(at.y()) + reach)]
        assert sum(a > 6 for a in spots) < 0.25 * len(spots), step


@pytest.mark.parametrize("who", ["shop/lead", "blog/lead"])
def test_a_head_looks_at_the_message_that_comes_to_it_and_is_glad_of_it(space, who):
    """From a moment before it lands, toward where it is; then a short glad blink; then nothing. A head nothing comes
    to, the sender's, and yours: none."""
    space.send(who, "shop/api")
    (flight,) = space.flights
    a, n = space.space.nodes[who], space.space.nodes["shop/api"]

    def at(moment: float):
        space.clock.at = moment
        space.on_frame()
        space.frames.stop()
        return space.gaze_of("shop/api", moment)
    assert at(flight.lands - F.LOOKS - 0.05) is None
    dx, dy, glad = at(flight.lands - 0.1)
    assert math.hypot(dx, dy) == pytest.approx(1.0) and glad == 0.0
    assert dx * (a.x - n.x) + dy * (a.y - n.y) > 0  # toward it, not away
    assert at(flight.lands + F.GLAD / 2)[2] == pytest.approx(1.0, abs=0.05)
    spot = space.to_screen(n.x, n.y).toPoint()
    assert any(r.contains(spot) for r in space.flight_rects())
    assert space.gaze_of(who, space.clock.at) is None and space.gaze_of("blog/post", space.clock.at) is None
    assert at(flight.lands + F.GLAD + 0.02) is None


def test_a_head_looks_up_at_your_squares_and_is_glad_of_them(space):
    shot = shot_at(space, 0.2)
    assert space.gaze_of("shop/api", space.clock.at) is None
    shot_at(space, 1.2)
    dx, dy, glad = space.gaze_of("shop/api", space.clock.at)
    assert (dx, dy, glad) == (0.0, -1.0, 0.0)
    shot_at(space, P.MEETS + 0.3)
    assert shot.landed and space.gaze_of("shop/api", space.clock.at)[2] == 1.0
    assert space.felt("shop/api", space.clock.at).smile > 0.3
    assert space.gaze_of("blog/post", space.clock.at) is None


@pytest.mark.parametrize("a, b", [("shop/lead", "shop/api"), ("shop/api", "blog/lead")])
def test_what_flies_goes_from_ring_to_ring_and_never_over_a_face(space, a, b):
    """Nothing of a message is drawn on either head, nor any light on them, from its leaving to its last bit."""
    space.send(a, b)
    (f,) = space.flights
    leaves, seen = getattr(f, "leaves", f.start), 0
    for step in range(12):
        space.clock.at = leaves + (f.lands + F.SOAK - leaves) * step / 11
        space.on_frame()
        space.frames.stop()
        image = QImage(space.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        p = QPainter(image)
        space.draw_flights(p, space.clock.at)
        p.end()
        seen += any(image.pixelColor(x, y).alpha() for x in range(0, image.width(), 2) for y in range(0, image.height(), 2))
        for key in (a, b):
            n = space.space.nodes[key]
            spot, r = space.to_screen(n.x, n.y), n.radius * space.cam.s
            for turn in range(48):
                for far in (0.3, 0.7, 1.0):
                    x = round(spot.x() + math.cos(turn * math.pi / 24) * r * far)
                    y = round(spot.y() + math.sin(turn * math.pi / 24) * r * far)
                    assert image.pixelColor(x, y).alpha() < 40, (key, step, turn, far)
    assert seen > 8


def test_no_head_looks_when_nobody_is_in_or_in_calm(space):
    space.send("shop/lead", "shop/gone")
    space.clock.at = space.flights[0].lands
    space.on_frame()
    assert space.gaze_of("shop/gone", space.clock.at) is None
    space.set_motion("calm")
    space.send("shop/lead", "shop/api")
    assert space.gaze_of("shop/api", space.clock.at) is None


def test_a_closed_receiver_has_one_quiet_ring(space):
    space.send("shop/lead", "shop/gone")
    fly(space, space.flights[0].lands - space.clock.at + 0.05)
    assert all(key != "shop/gone" for key, *_ in space.ripples)
    assert any(r.dashed and r.key == "shop/gone" for r in space.space_rings)


def test_mail_not_read_stays_as_a_letter_and_its_reading_moves_no_picture_but_its_own(space):
    space.set_mail({"blog/post": 2})
    assert not space.frames.isActive() and not space.grab().isNull()  # still: nothing runs for it
    asked = []
    space.update = lambda *rect: asked.append(rect)
    space.set_mail({"blog/post": 2})
    assert asked == []
    space.set_mail({})
    assert asked and all(len(r) == 1 for r in asked) and space.frames.isActive()  # opened: a few sparks


def test_calm_lights_the_way_and_travels_not_and_no_motion_shows_nothing(space):
    space.set_motion("calm")
    space.send("shop/api", "blog/lead")
    assert space.flights == [] and [s.b for s in space.stills] == ["blog/lead"] and not space.frames.isActive()
    assert not space.grab().isNull()
    space.set_motion("off")
    space.send("shop/api", "blog/post")
    assert space.flights == [] and all(s.b != "blog/post" for s in space.stills)


def test_whoever_listens_is_told_each_messages_kind_and_where_it_is(space):
    told = []
    space.on_mail = lambda *what: told.append(what)
    for a, b in (("shop/lead", "shop/api"), ("shop/api", "blog/lead"), ("blog/lead", G.YOU), (G.YOU, "blog/post"),
                 ("shop/api", "/n1")):
        space.send(a, b)
    assert [(kind, to) for kind, _, to, *_ in told] == [
        ("team", "api"), ("cross", "blog"), ("back", space.space.nodes[G.YOU].name), ("you", "post"),
        ("cross", "notes")]
    fly(space, 0.5)
    _, _, _, where, there = told[1]
    start, end = space.space.nodes["shop/api"], there()
    at = where()
    assert at is not None and at != end and at != space.mapToGlobal(space.to_screen(start.x, start.y).toPoint())
    run(space)
    assert where() is None  # there: nothing to look at any more


# --- Bit ------------------------------------------------------------------------------------------------------


@pytest.fixture
def pet(qapp, monkeypatch):
    merge_json("config.json", bit_on=["dock-teams", 0.0])
    now = [1000.0]
    monkeypatch.setattr(bitpet.time, "monotonic", lambda: now[0])
    host = QMainWindow()
    middle = QWidget()
    middle.setMaximumSize(0, 0)
    host.setCentralWidget(middle)
    dock = QDockWidget("Teams", host)
    dock.setObjectName("dock-teams")
    dock.setWidget(QWidget())
    host.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)
    bit = bitpet.Pet(look.ACCENT, seed=3, parent=host)
    host.resize(900, 520)
    bit.set_stage(bitpet.Stage(host, lambda: QRect(0, 0, host.width(), host.height()), [dock]))
    host.show()
    qapp.processEvents()
    bit.now = now
    settle(bit)
    monkeypatch.setattr(bitpet, "MAIL_FLY", 0.0)
    yield bit
    host.close()
    host.deleteLater()
    qapp.processEvents()


def settle(pet) -> None:
    for _ in range(3000):
        if not pet.life.moving():
            break
        pet.step()
    pet.hush()


def post(pet, kind: str, sender: str = "shop/api", to: str = "blog", times: int = 1) -> None:
    """Messages of one reading, and the event loop's next turn by hand."""
    spot = pet.stage.window().mapToGlobal(QPoint(40, 40))
    for _ in range(times):
        pet.mail(kind, sender, to, lambda: spot, lambda: spot)
    pet.sorter.stop()
    pet.sort_mail()


def test_bit_is_glad_of_mail_between_teams_once_a_minute_and_its_eyes_go_after_each(pet):
    post(pet, "cross")
    assert pet.life.action == "jump" and "blog" in pet.speech[0] and pet.mail_eyes.isActive()
    settle(pet)
    pet.now[0] += 30
    post(pet, "cross")
    assert pet.life.resting() and pet.speech is None and pet.mail_eyes.isActive()
    pet.watch_mail()
    assert pet.life.gaze != (0.0, 0.0)
    pet.now[0] += bitpet.MAIL_EYES_MOST
    pet.watch_mail()
    assert pet.life.gaze == (0.0, 0.0) and not pet.mail_eyes.isActive()
    pet.now[0] += 40
    post(pet, "cross")
    assert pet.life.action == "jump"


def test_bit_flies_after_some_mail(pet, monkeypatch):
    monkeypatch.setattr(bitpet, "MAIL_FLY", 1.0)
    post(pet, "cross")
    assert pet.life.action == "hover"


def test_in_a_team_only_its_eyes_yours_a_wave_all_a_spin_and_too_many_dizzy(pet):
    post(pet, "team")
    assert pet.life.resting() and pet.speech is None and pet.mail_eyes.isActive()
    post(pet, "you")
    assert pet.life.action == "wave"
    settle(pet)
    pet.now[0] += 20
    post(pet, "team", times=bitpet.MAIL_ALL)
    assert pet.life.action == "spin"
    settle(pet)
    post(pet, "team", times=2)
    assert pet.life.action == "dizzy"


def test_too_many_cut_its_own_word_on_mail_short_but_nobody_elses(pet):
    post(pet, "cross")
    assert "blog" in pet.speech[0]
    post(pet, "cross", times=bitpet.MAIL_RUSH[0] - 1)  # while it still says so
    assert pet.life.action == "dizzy" and pet.speech[0] in bitpet.QUIPS["mail_rush"]


def test_the_news_and_the_hand_come_before_mail(pet):
    pet.life.waiting = 1
    post(pet, "cross")
    assert pet.life.resting() and pet.speech is None and not pet.mail_eyes.isActive()
    pet.life.waiting = 0
    pet.say("shop/api is done")
    post(pet, "cross")
    assert pet.speech[0] == "shop/api is done" and pet.life.resting()
    assert pet.mail_told == {}  # nothing done: nothing spent


def test_calm_bit_only_looks_and_a_bit_away_or_still_does_nothing(pet):
    pet.life.calm = True
    post(pet, "cross")
    assert pet.life.resting() and pet.life.eyes in ("left", "right") and pet.speech is None
    assert not pet.mail_eyes.isActive()
    pet.life.calm = False
    settle(pet)
    pet.set_motion("off")
    post(pet, "cross")
    assert pet.speech is None and pet.mails == [] and not pet.mail_eyes.isActive()


def test_a_window_out_of_sight_keeps_the_count_and_replays_nothing(pet):
    post(pet, "cross")
    settle(pet)
    window = pet.stage.window()
    window.hide()
    for _ in range(4):
        pet.mail("cross", "shop/api", "blog", lambda: None, lambda: None)
    assert pet.mails == [] and not pet.sorter.isActive()
    window.show()
    settle(pet)
    pet.now[0] += 30
    post(pet, "cross")
    assert pet.speech is None and pet.mail_told["cross"] == 1000.0  # still within its minute
    assert math.isinf(pet.mail_told.get("rush", -math.inf))


def test_mail_not_read_yet_stands_in_the_still_picture_and_costs_no_beat(space, monkeypatch):
    """It was a third of what Space painted at rest (43 letters fifteen times a second)."""
    drawn = []
    letter = F._draw_letter
    monkeypatch.setattr(F, "_draw_letter", lambda *a, **k: (drawn.append(1), letter(*a, **k)))
    space.full = False
    space.set_mail({"shop/api": 2})
    space.full = False
    with_it = space.grab().toImage()
    assert len(drawn) == 2
    for _ in range(3):
        space.full = False
        space.repaint(space.mail_rect(space.space.nodes["shop/api"]))
    assert len(drawn) == 2  # a beat beside it
    space.set_mail({})
    space.full = False
    spot = space.to_screen(*space.mail_spot(space.space.nodes["shop/api"])).toPoint()
    assert space.grab().toImage().pixelColor(spot) != with_it.pixelColor(spot)  # read: gone at once
    assert len(drawn) == 2
