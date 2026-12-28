"""What two said to each other, on the space (desktop/spacetalk.py): the note over a link or a head that has just talked,
and the talk in the Preview after a click. Skipped without the desktop extra."""

import importlib
import os
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from test_desktop_main import (
    qapp,  # noqa: F401  (a fixture)
    read,
    window,  # noqa: F401  (a fixture)
    world,  # noqa: F401  (a fixture)
)

from tabmancer import teams
from tabmancer.desktop import drawer, look, spacetalk
from tabmancer.desktop import graphspace as G
from tabmancer.desktop.spacetalk import Line, Said, TalkList, Who, between, gist, key_of_talk, note_spot

look.fonts_for_offscreen()
NOW = datetime(2026, 3, 4, 12, 0)
LONG = "The first half is in. Please look at the webhook part.\n\n- It reads the signature first.\n" + "More words. " * 200


def message(text, sender="api", receiver="lead", minutes=5.0, **more):
    return teams.Message(NOW - timedelta(minutes=minutes), sender, receiver, text, **more)


# --- the words -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("text", "summary", "said"), [
    (LONG, "Half is in", "Half is in"),
    (LONG, "", "The first half is in."),
    ("Done. The branch is rebased. More.", "", "Done. The branch is rebased."),  # one word alone says nothing
    ("## Result\n\n**All** `green`: 212 passed. Next?", "", "Result All green: 212 passed."),
    ("See src/app.py and v1.2.3 first, e.g. the top. Then go.", "", "See src/app.py and v1.2.3 first, e.g. the top."),
    ("", "", ""),
    ("Run tests/*.py and a*b*c with __init__.py. Then x.", "", "Run tests/*.py and a*b*c with __init__.py."),
    ("f(*args, **kwargs) and __init__ are __very good__, *so it is*!", "", "f(*args, **kwargs) and __init__ are very good, so it is!"),
    ("\x1b[31mFailed\x1b[0m: three\u202e of ten here.", "", "Failed: three of ten here."),
])
def test_a_gist_is_the_summary_else_the_first_sentence(text, summary, said):
    assert gist(message(text, summary=summary)) == said


def test_an_unended_title_code_takes_no_more_than_its_line():
    assert spacetalk.clean("before\x1b]0;my title\nThe report.\nLine 3") == "before\nThe report.\nLine 3"
    assert spacetalk.clean("\x1b]0;title\x07All of it") == "All of it"


def test_a_very_long_line_is_not_looked_at_to_its_end(monkeypatch):
    seen = []
    monkeypatch.setattr(spacetalk, "_UNDER", SimpleNamespace(sub=lambda _new, line: seen.append(len(line)) or line))
    assert len(gist(message("__a " * 20_000))) <= spacetalk.GIST and max(seen) <= spacetalk.LOOKED


def test_a_long_first_sentence_is_cut_at_a_word():
    said = gist(message("word " * 100))
    assert len(said) <= spacetalk.GIST and said.endswith("word…")
    assert len(gist(message("x" * 900))) == spacetalk.GIST  # nowhere to cut


def snap_of(**said):
    states = {}
    for team, (names, words) in said.items():
        mates = [SimpleNamespace(name=n) for n in names]
        states[team] = SimpleNamespace(team=SimpleNamespace(members=mates), sessions={}, said=words)
    return SimpleNamespace(team_states=states, sessions={}, lone_said=None)


def crew(team, *names):
    return [G.Member(team, n, n == "lead", "idle", session=f"{team}-{n}-id") for n in names]


def test_a_talk_is_what_those_two_said_newest_first():
    snap = snap_of(shop=(("lead", "api", "ui"), [message("one", minutes=9), message("to ui", "lead", "ui", 8), message("two", "lead", "api", 7),
                                                 message("all of you", "lead", "all", 6)]))
    said = between(snap, crew("shop", "lead", "api", "ui"), [("shop/api", "shop/lead")])
    assert [(one.by, one.to, one.message.text) for one in said] == [
        ("shop/lead", "shop/api", "all of you"), ("shop/lead", "shop/api", "two"), ("shop/api", "shop/lead", "one")]
    assert said[0].all and not said[1].all


def test_a_message_between_two_teams_is_told_once_and_read_if_either_list_has_it_read():
    out, come = message("price?", "lead", "docs-lead", delivered=False), message("price?", "shop-lead", "lead")
    snap = snap_of(shop=(("lead",), [out]), docs=(("lead",), [come]))
    said = between(snap, [*crew("shop", "lead"), *crew("docs", "lead")], [("docs/lead", "shop/lead")])
    assert [(one.by, one.to, one.message.delivered) for one in said] == [("shop/lead", "docs/lead", True)]


# --- the note --------------------------------------------------------------------------------------------


def pointer(space, at, kind=QEvent.Type.MouseMove, button=Qt.MouseButton.NoButton):
    held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else button
    QApplication.sendEvent(space, QMouseEvent(kind, at, space.mapToGlobal(at), button, held, Qt.KeyboardModifier.NoModifier))


def click(space, at):
    pointer(space, at, QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton)
    pointer(space, at, QEvent.Type.MouseButtonRelease, Qt.MouseButton.LeftButton)


@pytest.fixture
def space(qapp, monkeypatch):  # noqa: F811
    monkeypatch.setattr(G, "motion", lambda: "none")
    out = G.GraphSpace(now=lambda: 100.0)
    out.clock = NOW.timestamp
    out.resize(900, 640)
    out.show()
    at = (NOW - timedelta(minutes=5)).timestamp()
    out.set_members(crew("shop", "lead", "api", "ui", "tests"), {
        ("shop/api", "shop/lead"): ("lead", 2, at, "shop/api"), ("shop/lead", "shop/ui"): ("lead", 0, 0.0, ""),
        ("shop/api", "shop/tests"): ("bus", 3, at - 7200, "shop/api")})
    out.talk_of = lambda pairs: [Said("shop/api", "shop/lead", message(LONG)), Said("shop/lead", "shop/api", message("Go on.", minutes=9))] \
        if pairs == (("shop/api", "shop/lead"),) else []
    qapp.processEvents()
    out.grab()
    yield out
    out.close()
    out.deleteLater()


def on(space, a, b, share=0.5):
    link = space.space.links[G.pair(a, b)]
    spot = space._link_path(link, space.space.nodes[link.a], space.space.nodes[link.b]).pointAtPercent(share)
    return space.to_screen(spot.x(), spot.y())


def noted(space):
    assert space.noting.isActive()
    space.noting.stop()
    space.show_note()


def test_the_pointer_on_a_link_brings_what_was_last_said_on_it(space):
    pointer(space, on(space, "shop/api", "shop/lead"))
    assert space.note.isHidden() and not space.talk_lit  # not at once: it may only pass over
    noted(space)
    assert space.note.isVisible() and space.note.said().split("\n")[0] == "api → lead  11:55 · 5m ago"
    assert "The first half is in." in space.note.said() and space.note.foot.endswith(" words · the last of 2")
    assert space.cursor().shape() == Qt.CursorShape.PointingHandCursor
    pointer(space, QPointF(5, 5))
    assert space.note.isHidden() and not space.talk_lit


def test_passing_over_a_link_draws_nothing_anew(space):
    space.grab()
    still = space.cache
    pointer(space, on(space, "shop/api", "shop/lead"))
    pointer(space, QPointF(5, 5))
    assert still is not None and space.cache is still


@pytest.mark.parametrize("ends", [("shop/lead", "shop/ui"), ("shop/api", "shop/tests")])
def test_a_link_nothing_was_said_on_or_that_is_out_of_sight_has_none(space, ends):
    assert space.talk_at(on(space, *ends)) == ()


def test_the_note_is_off_the_pointer_the_two_and_bit(space):
    at = on(space, "shop/api", "shop/lead")
    pointer(space, at)
    noted(space)
    first = QRectF(space.note.geometry())
    assert not first.contains(at) and QRectF(space.rect()).contains(first)
    space.guests_now = lambda: [QRect(space.mapToGlobal(first.topLeft().toPoint()), QSize(int(first.width()), int(first.height())))]
    space.show_note()
    now = QRectF(space.note.geometry())
    over = now.intersected(first)
    assert now != first and over.width() * over.height() < 0.5 * first.width() * first.height()
    for key in ("shop/api", "shop/lead"):
        n = space.space.nodes[key]
        assert not now.contains(space.to_screen(n.x, n.y))


@pytest.mark.parametrize("share", [0.35, 0.5, 0.65])
def test_the_note_leaves_the_squares_on_its_link_in_sight(space, share):
    pointer(space, on(space, "shop/api", "shop/lead", share))
    noted(space)
    note = QRectF(space.note.geometry())
    assert not any(note.adjusted(-16, -16, 16, 16).contains(on(space, "shop/api", "shop/lead", i / 40)) for i in range(41))


def wants_ok(space, name):
    """That one stops at a permission that can be given from here: a red bubble at its head."""
    space.set_permits({f"shop-{name}-id": "rm -rf build && npm run build"} if name else {})
    space.set_members([G.Member("shop", n, n == "lead", "needs" if n == name else "idle", session=f"shop-{n}-id") for n in ("lead", "api", "ui", "tests")],
                      {("shop/api", "shop/lead"): ("lead", 2, space.clock() - 60, "shop/api")})
    space.grab()


@pytest.mark.parametrize("name", ["lead", "api", "ui", "tests"])
def test_the_note_and_a_permissions_bubble_are_clear_of_each_other_whichever_comes_first(space, name):
    for first in (True, False):
        wants_ok(space, name if first else "")
        pointer(space, on(space, "shop/api", "shop/lead"))
        noted(space)
        if not first:
            wants_ok(space, name)
            noted(space)  # the bubble came: the note makes room
        (bubble,) = space.bubbles.values()
        assert space.note.isVisible() and not QRectF(space.note.geometry()).intersects(bubble.box)
        pointer(space, QPointF(5, 5))


def test_a_bubble_under_the_pointer_brings_no_note_and_has_the_click(space):
    wants_ok(space, "api")
    asked, talks = [], []
    space.answer_asked.connect(lambda *who: asked.append(who))
    space.talk_picked.connect(talks.append)
    at = space.bubbles["shop/api"].box.center()
    pointer(space, at)
    assert not space.talk_over and not space.noting.isActive()
    click(space, at)
    assert asked == [("shop", "shop-api-id")] and not talks


def test_a_note_stays_inside_the_open_sky():
    sky = QRectF(100, 50, 400, 300)
    for point in (QPointF(101, 51), QPointF(499, 349), QPointF(300, 200)):
        assert sky.contains(note_spot(point, (268, 86), sky, []))


def test_a_head_that_has_just_talked_says_what(space):
    n = space.space.nodes["shop/api"]
    pointer(space, space.to_screen(n.x, n.y))
    assert not space.talk_over  # five minutes ago: its links' counts say enough
    space.clock = (NOW - timedelta(minutes=4)).timestamp
    pointer(space, QPointF(5, 5))
    pointer(space, space.to_screen(n.x, n.y))
    noted(space)
    assert space.note.isVisible() and not space.note.click  # a click there picks the head, as ever


def test_a_note_that_is_up_says_what_comes_meanwhile(space):
    pointer(space, on(space, "shop/api", "shop/lead"))
    noted(space)
    space.set_talk(lambda pairs: [Said("shop/lead", "shop/api", message("Stop there.", minutes=0))])
    assert space.note.said().startswith("lead → api") and "Stop there." in space.note.said()
    space.set_talk(lambda pairs: [Said("shop/lead", "shop/api", message("", minutes=0))])
    assert space.note.foot == spacetalk.NO_WORDS and not space.note.click  # nothing to read
    space.set_talk(lambda pairs: [])
    assert space.note.isHidden()


def test_a_click_on_a_link_asks_for_its_talk_and_a_drag_does_not(space):
    asked, ground = [], []
    space.talk_picked.connect(asked.append)
    space.background_clicked.connect(lambda: ground.append(1))
    at = on(space, "shop/api", "shop/lead")
    pointer(space, at)
    noted(space)
    click(space, at)
    assert asked == [(("shop/api", "shop/lead"),)] and not ground and space.note.isHidden()
    pointer(space, at)
    pointer(space, at, QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton)
    pointer(space, at + QPointF(40, 0), button=Qt.MouseButton.LeftButton)
    pointer(space, at + QPointF(40, 0), QEvent.Type.MouseButtonRelease, Qt.MouseButton.LeftButton)
    assert len(asked) == 1
    pointer(space, QPointF(5, 5))
    click(space, QPointF(5, 5))
    assert len(asked) == 1 and ground == [1]


# --- in the Preview --------------------------------------------------------------------------------------


def line(words, when="11:55 · 5m ago", key=""):
    return Line(key or words, None, (Who("you", "#ffffff"), Who("api", "#88aaff")), when, f"{len(words.split())} words", words.split(".")[0], words)


def test_the_newest_is_whole_the_others_open_with_a_click_and_stay_so(qapp):  # noqa: F811
    shown = TalkList()
    shown.resize(340, 600)
    shown.show()
    shown.set("a", [line(LONG), line("Go on. Then rest.")], 2)
    assert [one.opened for one in shown.made] == [True, False] and "It reads the signature first" in shown.plain()
    assert "Then rest" not in shown.plain()
    qapp.processEvents()
    click(shown.made[1], QPointF(4, 6))
    assert [one.opened for one in shown.made] == [True, True] and "Then rest" in shown.plain()
    made = list(shown.made)
    shown.set("a", [line(LONG, "11:55 · 6m ago"), line("Go on. Then rest.")], 2)
    assert shown.made == made and "6m ago" in shown.plain()  # words marked with the mouse stay marked
    shown.set("a", [line("New one. Read."), line(LONG), line("Go on. Then rest.")], 3)
    assert [one.opened for one in shown.made] == [False, True, True]
    shown.set("b", [line("Other. Talk.")], 1)
    assert [one.opened for one in shown.made] == [True]
    shown.close()
    shown.deleteLater()


def test_the_same_words_said_twice_are_two_messages(qapp):  # noqa: F811
    shown = TalkList()
    twice = [line("Go on. Now.", key="2"), line("Go on. Now.", key="1")]
    shown.set("a", twice, 2)
    assert [one.opened for one in shown.made] == [True, False]
    shown.set("a", [line("Third. One.", key="3"), *twice], 3)
    assert [one.opened for one in shown.made] == [False, True, False]
    shown.deleteLater()


def test_a_word_wider_than_the_panel_is_broken_not_cut(qapp):  # noqa: F811
    word = "test_" + "a_long_name_" * 20
    shown = TalkList()
    shown.resize(300, 600)
    shown.show()
    shown.set("a", [line(word)], 1)
    qapp.processEvents()
    whole = shown.made[0].whole
    laid = whole.document()
    assert laid.idealWidth() <= whole.viewport().width() and laid.size().height() <= whole.height() + 1
    assert whole.toPlainText() == word and whole.height() > 3 * whole.fontMetrics().height()  # copied as it was said
    shown.close()
    shown.deleteLater()


@pytest.fixture
def sky(qapp, window):  # noqa: F811
    shown = window(width=1660, view="table", workspace="canvas")
    read(qapp, shown)
    return shown


def talk_in(shown):
    space = shown.teams.space
    return next(((link.a, link.b),) for link in space.space.links.values() if link.kind == "lead" and link.count
                and space.talk_of(((link.a, link.b),)))


def test_a_talk_stays_in_the_preview_till_another_is_picked_or_it_is_closed(sky):
    pairs = talk_in(sky)
    newest = sky.teams.space.talk_of(pairs)[0].message
    sky.teams.space.talk_picked.emit(pairs)
    assert sky.canvas.preview_open and sky.drawer.key == key_of_talk(pairs) == sky.picked_now()
    assert newest.text.split("\n")[0] in sky.drawer.plain() and sky.teams.space.talk_open == pairs
    sky.refilter()
    assert sky.drawer.key == key_of_talk(pairs)
    sky.teams.space.talk_of = lambda pairs: []  # one of them renamed: what they said stays, and says so
    sky.show_pick(sky.drawer.key)
    assert newest.text.split("\n")[0] in sky.drawer.plain() and drawer.NOT_HERE in sky.drawer.plain()
    sky.refilter()
    head = next(n for n in sky.teams.space.space.alive() if n.session)
    sky.pick_member(head.team, head.session)
    assert sky.drawer.key == head.session and not sky.teams.space.talk_open and sky.drawer.talk_list.isHidden()
    sky.pick_talk(pairs)
    sky.canvas.close_preview()
    assert not sky.teams.space.talk_open and not sky.picked_now().startswith(spacetalk.TALK_CARD)


@pytest.mark.parametrize("key", ["s", "h", "d", "x", "g", "Enter"])
def test_no_key_acts_on_a_team_or_a_session_while_a_talk_is_shown(sky, monkeypatch, key):
    did = []
    for name in ("start_team", "handover", "open", "hand_over"):
        if hasattr(sky.front, name):
            monkeypatch.setattr(sky.front, name, lambda *_, name=name, **__: did.append(name))
    monkeypatch.setattr(sky, "say", lambda *_, **__: None)
    pairs = talk_in(sky)
    sky.teams.space.focus(pairs[0][0].split("/")[0])  # its team was in focus: s would start the rest of it
    sky.pick_talk(pairs)
    before = set(sky.selected)
    sky.actions_by_key[key].trigger()
    QApplication.processEvents()
    assert not did and set(sky.selected) == before and sky.drawer.key == key_of_talk(pairs)


def test_bit_is_told_to_the_space_where_it_stands(sky, monkeypatch):
    monkeypatch.setattr(sky.pet, "at", QRect(300, 200, 48, 48))
    bit = QRect(sky.mapToGlobal(QPoint(300, 200)), QSize(48, 48))
    assert sky.teams.space.guests_now() == [bit]
    for card in (sky.answer_card, sky.permit_card):  # an open question's or permission's too
        card.setGeometry(500, 300, 320, 180)
        card.show()
        assert sky.teams.space.guests_now() == [bit, QRect(card.mapToGlobal(QPoint(0, 0)), card.size())]
        card.hide()
