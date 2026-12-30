"""The questions' bubbles in Space keep still: whatever comes by, and under the pointer above all; a click goes to the one
that was pressed, and the card it opens stays where it opened. Skipped without the desktop extra."""

import importlib
import math
import os
from itertools import pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, QRect, Qt
from PySide6.QtWidgets import QLabel, QWidget
from test_desktop_spaceasks import crowd, lone, made, motion, pointer, qapp, settle, team  # noqa: F401  (fixtures)

from tabmancer.desktop import graphspace as G
from tabmancer.desktop import spacebubble

FRAME = 1 / 30
LEFT = Qt.MouseButton.LeftButton


def two(size=(1000, 700)):
    space, clock = made([lone("a", "Per key or per user?"), lone("quiet")], size)
    return space, clock, space.space.nodes["/a"], space.space.nodes["/quiet"]


def off_head(space, key):
    n, box = space.space.nodes[key], space.drawn_box(key, space.now())
    head = space.to_screen(n.x, n.y)
    return box.center().x() - head.x(), box.center().y() - head.y()


def draw(space, clock, seconds=FRAME):
    clock.at += seconds
    space.redraw()
    space.grab()


def put_on_bubble(space, other, key="/a"):
    other.x, other.y = space.to_world(space.bubbles[key].box.center())


def test_a_minute_of_heads_and_words_coming_by_moves_no_bubble(qapp):  # noqa: F811
    space, clock = made(crowd())
    for _ in range(16):  # one with no good place at first takes a better one now; how many do hangs on the fonts
        draw(space, clock, 0.25)
    asking = list(space.bubbles)
    passer = space.space.nodes["/Nightly"]
    ways, moves = {k: (b.way, bool(b.words)) for k, b in space.bubbles.items()}, []
    for i in range(240):  # a head goes from bubble to bubble, half a second on each
        if i % 2 == 0:
            put_on_bubble(space, passer, asking[i // 2 % len(asking)])
        draw(space, clock, 0.25)
        now = {k: (b.way, bool(b.words)) for k, b in space.bubbles.items()}
        # a '?' alone that gets its words is no hop: the passer has left room beside it
        moves += [(i / 4, k, ways[k], now[k]) for k in now if now[k] != ways[k] and (ways[k][1] or not now[k][1])]
        ways = now
    assert not moves, f"changes of place in a minute (second, whose, from, to): {moves}"


def test_one_that_stands_badly_for_long_slides_to_another_place(qapp):  # noqa: F811
    space, clock, _a, quiet = two()
    way = space.bubbles["/a"].way
    put_on_bubble(space, quiet)
    draw(space, clock)
    draw(space, clock, G.STANDS - 0.2)
    assert space.bubbles["/a"].way == way and space.reseat.isActive()
    was = off_head(space, "/a")
    draw(space, clock, 0.25)
    assert space.bubbles["/a"].way != way
    assert math.dist(was, off_head(space, "/a")) < 4.0  # it starts where it stood
    steps, before = [], off_head(space, "/a")
    while clock.at < space.seats["/a"].slid + G.SLIDES:
        clock.at += 0.016
        now = off_head(space, "/a")
        steps.append(math.dist(before, now))
        before = now
    end = space.bubbles["/a"].box.center() - space.to_screen(_a.x, _a.y)
    assert sum(steps) > 20 and max(steps) < 0.25 * sum(steps) and math.dist(before, end.toTuple()) <= G.BOB + 0.5


def test_calm_it_is_there_at_once_and_only_after_as_long(qapp, motion):  # noqa: F811
    motion.now = "calm"
    space, clock, a, quiet = two()
    way = space.bubbles["/a"].way
    put_on_bubble(space, quiet)
    draw(space, clock)
    assert space.bubbles["/a"].way == way
    draw(space, clock, G.STANDS + 0.01)
    here = space.bubbles["/a"]
    assert here.way != way and space.drawn_box("/a", clock.at) == here.box and not space.popping(clock.at)
    assert a.key == "/a"


def test_the_pointer_near_it_holds_it_still_wherever_its_head_walks(qapp):  # noqa: F811
    space, clock, a, quiet = two()
    space.fitting = False
    box = space.drawn_box("/a", clock.at)
    pointer(space, QPointF(box.right() + 40.0, box.center().y()))
    held = space.drawn_box("/a", clock.at)
    assert held == box  # nothing jumps as it comes
    for _ in range(90):  # three seconds: its head walks off, another one stands on the bubble
        a.x += 0.8
        quiet.x, quiet.y = space.to_world(box.center())
        draw(space, clock)
        assert space.drawn_box("/a", clock.at) == held
    pointer(space, QPointF(5.0, 690.0))
    draw(space, clock, 0.0)
    assert math.dist(space.drawn_box("/a", clock.at).center().toTuple(), held.center().toTuple()) < 1.0  # let go: it slides after
    quiet.x += 900.0
    for _ in range(20):
        draw(space, clock)
    at = space.bubbles["/a"].box.center() - space.to_screen(a.x, a.y)
    assert space.seats["/a"].held is None and math.hypot(at.x(), at.y()) < 110


@pytest.mark.parametrize("way", ["full", "calm"])
def test_the_view_you_move_takes_it_along_the_pointer_at_it_or_not(qapp, motion, way):  # noqa: F811
    motion.now = way
    space, clock, *_ = two()
    pointer(space, space.bubbles["/a"].box.center())
    assert space.seats["/a"].held is not None
    before = off_head(space, "/a")
    space.zoom_by(1.3)
    settle(space, clock)
    after = off_head(space, "/a")
    assert abs(after[0] - before[0]) < 40 and abs(after[1] - before[1]) < 30
    middle = space.bubbles["/a"].box.center()
    pointer(space, QPointF(20.0, 640.0), QEvent.Type.MouseButtonPress, LEFT)
    pointer(space, QPointF(60.0, 640.0), QEvent.Type.MouseMove, LEFT)
    space.grab()
    assert abs(space.bubbles["/a"].box.center().x() - middle.x() - 40.0) < 1.5
    pointer(space, QPointF(60.0, 640.0), QEvent.Type.MouseButtonRelease, LEFT)


@pytest.mark.parametrize("way", ["full", "calm"])
@pytest.mark.parametrize("act", [lambda s: s.resize(1200, 800), lambda s: s.resize(1700, 1000), lambda s: s.focus("shop"),
                                 lambda s: s.spotlight_project("shop")], ids=["smaller", "larger", "team", "project"])
def test_the_view_that_goes_for_another_reason_takes_it_along_too(qapp, motion, way, act):  # noqa: F811
    motion.now = way
    space, clock = made([*team("shop", "api", "ui", api="Which currency first?"), *team("docs", "a", "b"), lone("quiet")], (1400, 900))
    key = "shop/api"
    for i in range(2):  # and the pointer where it stands then
        pointer(space, space.bubbles[key].box.center())
        assert space.seats[key].held is not None
        if i == 0:
            act(space)
            settle(space, clock)
    n, box = space.space.nodes[key], space.bubbles[key].box
    assert G.off_box(space.to_screen(n.x, n.y), box) < 3.5 * n.radius * space.cam.s and space.rect().contains(box.center().toPoint())


@pytest.mark.parametrize("way", ["full", "off"])
def test_the_bubble_pressed_is_the_one_clicked_though_it_goes_meanwhile(qapp, motion, way):  # noqa: F811
    motion.now = way
    space, clock, a, _quiet = two()
    told = []
    space.answer_asked.connect(lambda team, session: told.append(session))
    middle = space.bubbles["/a"].box.center()
    pointer(space, middle, QEvent.Type.MouseButtonPress, LEFT)
    a.x += 300.0
    space.seats["/a"].way = (4, 2)
    space.by_hand = True  # even then
    draw(space, clock, 2.0)
    pointer(space, middle + QPointF(5.0, 3.0), QEvent.Type.MouseMove, LEFT)
    pointer(space, middle + QPointF(5.0, 3.0), QEvent.Type.MouseButtonRelease, LEFT)
    assert told == ["a"]


def test_a_hand_that_shakes_off_its_edge_still_clicks_and_one_that_goes_away_does_not(qapp):  # noqa: F811
    space, clock, *_ = two()
    told = []
    space.answer_asked.connect(lambda team, session: told.append(session))
    box = space.drawn_box("/a", clock.at)
    edge = QPointF(box.right() - 1.0, box.center().y())
    for off, many in ((18.0, 1), (60.0, 1)):
        pointer(space, edge, QEvent.Type.MouseButtonPress, LEFT)
        pointer(space, edge + QPointF(off, 0.0), QEvent.Type.MouseButtonRelease, LEFT)
        assert len(told) == many, off


def test_a_click_a_little_beside_it_is_on_it_but_a_nearer_head_comes_first(qapp):  # noqa: F811
    space, clock, _a, quiet = two()
    box = space.drawn_box("/a", clock.at)
    beside = QPointF(box.right() + G.ROUND_IT - 1.0, box.center().y())
    assert space.bubble_at(beside).key == "/a"
    assert space.bubble_at(QPointF(box.right() + G.ROUND_IT + 2.0, box.center().y())) is None
    quiet.x, quiet.y = space.to_world(beside + QPointF(quiet.radius * space.cam.s, 0.0))
    assert space.bubble_at(beside) is None and space.node_at(beside) == "/quiet"
    assert space.bubble_at(box.center()).key == "/a"


def test_its_sign_and_its_words_do_not_take_turns(qapp):  # noqa: F811
    """With hardly any room, what comes and goes changes nothing for a good while."""
    space, clock, a, _quiet = two()
    seen = []
    for i in range(120):
        words = [space.bubble_box(space.to_screen(a.x, a.y), 20.0, 160.0, way, lift) for way in G.BUBBLE_WAYS
                 for lift in G.BUBBLE_LIFTS] if i % 3 else []  # words everywhere, gone again each third time
        clock.at += 0.25
        space.place_bubbles(words)
        seen.append(bool(space.bubbles["/a"].words))
    assert sum(a != b for a, b in pairwise(seen)) <= 1


# --- the card -------------------------------------------------------------------------------------------------


@pytest.fixture
def card(qapp):  # noqa: F811
    host = QWidget()
    host.resize(1200, 800)
    host.show()
    made_one = spacebubble.BesideCard("a-card", "#e5a54b", host)
    made_one.new_body()
    made_one.body.setFixedWidth(300)
    made_one.body.layout().addSpacing(160)
    yield made_one
    host.close()
    host.deleteLater()


def test_an_open_card_stays_while_its_head_walks_and_goes_with_the_view(card):
    sky, head = QRect(0, 0, 1200, 800), QRect(500, 400, 30, 30)
    card.anchor, card.bounds = head, sky
    card.come(False)
    first = card.geometry()
    assert spacebubble.gap_of(first, head) <= spacebubble.GAP + 1
    for step in range(1, 9):
        card.follow(head.translated(10 * step, 4 * step), sky, along=False)
        assert card.geometry() == first
    card.follow(head.translated(105, 32), sky)  # you move the view: it goes along
    assert card.pos() - first.topLeft() == QRect(head).translated(25, 0).topLeft() - head.topLeft()
    away = head.translated(400, 300)
    card.follow(away, sky, along=False)  # it left: the card goes after it
    assert spacebubble.gap_of(card.geometry(), away) <= spacebubble.UNDER + 1


def test_an_open_card_keeps_its_side_where_another_would_do_too(card):
    sky, head = QRect(0, 0, 1200, 800), QRect(500, 100, 30, 30)
    card.anchor, card.bounds = head, sky
    card.come(False)
    assert card.side == "below"
    for down in range(0, 300, 20):
        card.follow(head.translated(0, down), sky)
        assert card.side == "below"


@pytest.mark.parametrize("head", [QRect(700, 300, 36, 36), QRect(330, 420, 36, 36), QRect(900, 300, 36, 36), QRect(600, 40, 36, 36)])
@pytest.mark.parametrize("over", [(20, -34), (-180, -34), (44, 8)], ids=["right over", "left over", "beside"])
def test_the_note_opens_out_of_its_bubble_off_the_panels_and_its_head(card, head, over):
    sky, panels = QRect(0, 0, 1200, 800), [QRect(10, 60, 260, 640), QRect(1130, 60, 60, 640)]
    bubble = QRect(head.x() + over[0], max(0, head.y() + over[1]), 170, 20)
    note = spacebubble.NoteCard("#e5a54b", card.parentWidget())
    note.show()
    note.col = note.new_body()  # its place, without a note to say
    words = QLabel("x")
    words.setFixedHeight(190)
    note.col.addWidget(words)
    note.body.setFixedWidth(spacebubble.NOTE_WIDE)
    note.anchor, note.bounds, note.by, note.panels = head, sky, bubble, panels
    note.place()
    box = note.geometry()
    assert sky.contains(box) and not box.intersects(head)
    assert spacebubble.gap_of(box, bubble) <= 18  # at it, or as near as its head lets it
    assert not any(box.intersects(panel) for panel in panels)
    note.taken = [sky.adjusted(270, 0, -70, 0)]  # heads wherever no panel is: rather on them
    note.place()
    assert not any(note.geometry().intersects(panel) for panel in panels)
