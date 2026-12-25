"""The sky (desktop/shows/sky.py): it draws every story there can be, comes to rest at its stops and lives on there, and
has no scene for what is not known."""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    import PySide6  # noqa: F401
else:
    pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import look
from tabmancer.desktop.shows import POST, TALL, demo, made, sky
from tabmancer.desktop.shows.pictures import painter
from tabmancer.wrapstory import Crew, Face

look.fonts_for_offscreen()  # without letters every word is as wide as its boxes
pytestmark = pytest.mark.usefixtures("qapp")


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    look.fonts_for_offscreen()
    return QGuiApplication.instance() or QApplication([])


def drawn(paint, size=(1280, 720), scale: float = 0.5) -> QImage:
    image = QImage(round(size[0] * scale), round(size[1] * scale), QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.magenta)  # whatever is left of it was not covered
    p = painter(image)
    p.scale(scale, scale)
    paint(p)
    assert p.end()
    return image


def covered(image: QImage) -> bool:
    w, h = image.width(), image.height()
    return all(image.pixelColor(x, y).name() != "#ff00ff" for x in [*range(0, w, 7), w - 1] for y in [*range(0, h, 7), h - 1])


def unlike(a: QImage, b: QImage) -> float:
    """How much of two pictures is plainly not the same."""
    spots = [(x, y) for x in range(0, a.width(), 4) for y in range(0, a.height(), 4)]
    far = sum(sum(abs(m - n) for m, n in zip(a.pixelColor(*at).getRgb()[:3], b.pixelColor(*at).getRgb()[:3], strict=True)) > 60
              for at in spots)
    return far / len(spots)


def big():
    """Forty faces, most of them in one team, all of them there from the first day."""
    cast = tuple(Face(f"b{k}", "claude", demo.TEAL if k < 30 else demo.PINK, k == 0, 0 if k < 30 else None, f"m{k}", (9000 - k,) * 7,
                      (90,) * 7, 5000.0, k % 4 == 0) for k in range(40))
    return replace(demo.huge(), cast=cast, crews=(Crew("shop", demo.TEAL, tuple(range(30))),), pair=(0, 7, 90), longest_by=3, back=17)


STORIES = {**demo.STORIES, "big": big, "empty": lambda: replace(demo.poor(), cast=(), steps=tuple(
    replace(one, tokens=0, seconds=0.0, calls=0, sessions=0, parts=()) for one in demo.poor().steps), sessions=0, tokens=0, seconds=0.0,
    calls=0, at_once=0, longest=0.0, longest_by=None, yours=0, why="No session at all, and that is fine")}


@pytest.mark.parametrize("name", STORIES)
def test_every_story_is_drawn_from_edge_to_edge(name):
    show = made("sky")(STORIES[name]())
    assert list(show.stops) == sorted(set(show.stops))
    for a, b in zip((0.0, *show.stops), show.stops, strict=False):
        for at in (a + 0.2, (a + b) / 2, b):
            assert covered(drawn(lambda p, at=at: show.paint(p, at, at + 1)))
    assert covered(drawn(show.post, POST)) and covered(drawn(show.tall, TALL))


def test_the_same_clocks_give_the_same_picture_whatever_was_seen_before():
    one, two = made("sky")(demo.week()), made("sky")(demo.week())
    first = drawn(lambda p: one.paint(p, 15.0, 15.2))
    for at in (3.0, 30.0, 21.0):
        drawn(lambda p, at=at: two.paint(p, at, at))
    assert drawn(lambda p: two.paint(p, 15.0, 15.2)) == first


@pytest.mark.parametrize("name", ["week", "poor", "huge", "month", "big"])
def test_nothing_jumps_at_a_click_and_something_lives_while_it_waits(name):
    show = made("sky")(STORIES[name]())
    for stop in show.stops[:-1]:
        now = stop + 7.7  # you have looked at it for a while
        rests = drawn(lambda p, stop=stop, now=now: show.paint(p, stop, now))
        assert unlike(rests, drawn(lambda p, stop=stop, now=now: show.paint(p, stop + 0.0001, now))) == 0
        assert unlike(rests, drawn(lambda p, stop=stop, now=now: show.paint(p, stop + 0.034, now))) < 0.05  # it sets off softly
        assert any(drawn(lambda p, stop=stop, now=now, k=k: show.paint(p, stop, now + 0.4 * k)) != rests for k in range(1, 4))


def test_what_is_not_known_or_did_not_happen_has_no_scene():
    story = demo.week()
    whole = made("sky")(story).film
    said = " ".join(line.text for line in whole.lines)
    assert "messages between these two" in said and "sessions came back." in said and "from you" in said and sky.LONGEST in said
    assert len(whole.stops) == 7
    bare = made("sky")(replace(story, pair=None, between=None, yours=None, back=0, back_at=None, restart=False, longest=0.0, longest_by=None,
                               crews=(), at_once=1, at_once_at=None)).film
    assert not bare.numbers and not bare.talks and len(bare.stops) == 2  # the first session, and the map
    assert [text for kind, _, text in made("sky")(replace(story, between=None))._rows() if kind == "line"] == []


def test_a_restart_is_only_told_where_there_was_one():
    def said(story):
        return [line.text for line in made("sky")(story).film.lines]

    assert "The computer restarts." in said(demo.week())
    assert "The computer restarts." not in said(replace(demo.week(), restart=False))


def test_names_are_only_there_when_they_are_wanted():
    lines = [line.text for line in made("sky")(demo.week()).film.lines]
    assert "A team moves in." in lines and not any(name in " ".join(lines) for name in ("shop", "lead"))
    lines = [line.text for line in made("sky")(replace(demo.week(), names=True)).film.lines]
    assert "Team shop moves in." in lines and "messages, lead and ui" in lines


@pytest.mark.parametrize("name", STORIES)
def test_the_words_fit_and_bit_stands_on_the_numbers(name):
    show = made("sky")(STORIES[name]())
    said = [line.text for line in show.film.lines] + [text for _, text in show.film.names]
    assert all(sky.wide(text, sky.size_of(text)) < 760 and sky.size_of(text) >= 36 for text in said)  # whatever the font
    for number, (land, leave, _) in zip(show.film.numbers, show.film.perches, strict=True):
        x, y, _ = sky.flown(show.film.bit, (land + leave) / 2)
        _, columns = sky.squares(number.text)
        cell = show._cell(number)
        assert sky.LEFT < x < sky.LEFT + columns * cell <= sky.LEFT + 401 and y == pytest.approx(331 + 7 * (sky.CELL - cell))
        assert land < number.end <= leave and number.end in show.stops


def test_faces_of_a_large_team_stand_apart_and_all_are_on_the_map():
    for story in (big(), demo.huge(), demo.month()):
        ones = made("sky")(story).world.ones
        for k, a in enumerate(ones):
            assert (a.x ** 2 + a.y ** 2) ** 0.5 + a.r < sky.R
            assert all(((a.x - b.x) ** 2 + (a.y - b.y) ** 2) ** 0.5 > 0.95 * (a.r + b.r) for b in ones[k + 1:])


def test_as_many_faces_as_were_at_work_at_once_are_lit():
    film = made("sky")(big()).film
    assert max(len(who) for _, _, who in film.about) >= 20
    crowd = next(number for number in film.numbers if number.text == "20")
    assert len(crowd.of) == 20 and len({one.who.tint for one in crowd.of}) == 2


@pytest.mark.parametrize("name", ["week", "huge", "month"])
def test_no_star_is_cut_by_the_box_the_words_stand_in(name):
    show = sky.Sky(demo.STORIES[name]())
    cut = 0
    for at in show.stops[:-1]:
        view = sky.travelled(show.film.camera, at)
        for box, _ in show._zones(at):
            box = QRectF(box.adjusted(-8, -4, 8, 4).toAlignedRect())
            hush = show._hush(view, at, box)
            for born, rects in show._ready.values():
                for when, star in zip(born, rects, strict=True):
                    seen = QRectF(QPointF(*view(star.x(), star.y())), star.size() * view.z)
                    if when <= at and seen.intersects(box):
                        assert hush.contains(seen)
                        cut += not box.contains(seen)
    assert cut or name != "huge"  # there it was seen


def test_a_line_too_long_for_its_room_is_written_smaller():
    short, long = "Friday", "one session, without a long pause, ever"
    assert sky.size_of(short) == sky.SAID > sky.size_of(long) and sky.wide(long, sky.size_of(long)) <= sky.ROOM
    seen = []
    show = made("sky")(demo.week())
    show.film.lines[:] = [sky.Line(1.0, 9.0, long)]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sky, "words", lambda p, x, y, text, px, *a, **k: seen.append((text, px)) or 0.0)
        drawn(lambda p: show.paint(p, 3.0, 3.0))
    assert (long, sky.size_of(long)) in seen


def test_whoever_gets_a_letter_of_yours_smiles(monkeypatch):
    show = made("sky")(replace(demo.week(), back=0))  # nobody restarted: then the glad ones rest their smile now and then
    (start, end, ones), = show.film.mail
    assert all(one.dark == float("inf") for one in ones)
    seen = []
    monkeypatch.setattr(show, "_face", lambda p, x, y, r, who, state, now, glad=0.0, *more: seen.append((who, now, glad)))
    image = QImage(sky.W, sky.H, QImage.Format.Format_RGB32)  # kept: the painter does not hold it
    p = painter(image)
    at = (start + end) / 2
    for n in range(120):
        show._faces(p, sky.travelled(show.film.camera, at), at, n / 10, ())
    p.end()
    met = {(one.who, n / 10) for one in ones for n in range(120) if show._hop(one, at, n / 10)[1]}
    assert met and all(glad == 1.0 for who, now, glad in seen if (who, now) in met)


def test_the_small_world_leaves_the_words_free():
    """It turns under the empty sky, beside the longest line there, whatever the font; after the first click it is gone."""
    show = made("sky")(demo.week())
    longest = max(sky.LEFT + sky.wide(line.text, sky.size_of(line.text)) for line in show.film.lines if line.end <= show.stops[0])

    def world(at: float) -> list[int]:
        image = QImage(sky.W, sky.H, QImage.Format.Format_RGB32)
        image.fill(0)
        p = painter(image)
        show._ground(p, at, 1.0, show.stops[0])
        p.end()
        return [x for x in range(0, sky.W, 4) for y in range(sky.LOW - 40, sky.LOW + 14, 6) if image.pixelColor(x, y).blue()]

    assert min(world(3.0)) > longest + 20
    assert not world(show.stops[0] + 0.9)
