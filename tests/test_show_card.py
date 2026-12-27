"""The card (desktop/shows/card.py): it draws every story there can be, comes to rest at its stops, and leaves out what
is not known."""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import timedelta
from itertools import pairwise
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    import PySide6  # noqa: F401
else:
    pytest.importorskip("PySide6")

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer import wraptell
from tabmancer.desktop import look
from tabmancer.desktop.shows import POST, STAGE, TALL, cardpics, demo, made
from tabmancer.desktop.shows import card as cards
from tabmancer.desktop.shows.card import Card, fact, look_of, nth
from tabmancer.desktop.shows.hues import of_space
from tabmancer.desktop.statslook import TINTS
from tabmancer.sessions import folder_key
from tabmancer.tokens import Report
from tabmancer.wrapstory import MONTH, WEEK, Past

pytestmark = pytest.mark.usefixtures("qapp")


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    look.fonts_for_offscreen()
    return QGuiApplication.instance() or QApplication([])


def drawn(paint, size=STAGE, scale: float = 0.5) -> QImage:
    image = QImage(round(size[0] * scale), round(size[1] * scale), QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.magenta)  # whatever is left of it was not covered
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    p.scale(scale, scale)
    paint(p)
    assert p.end()
    return image


def covered(image: QImage) -> bool:
    w, h = image.width(), image.height()
    return all(image.pixelColor(x, y).name() != "#ff00ff" for x in range(0, w, 7) for y in range(0, h, 7)) and \
        image.pixelColor(w - 1, h - 1).name() != "#ff00ff"


def unlike(a: QImage, b: QImage) -> float:
    """How much of two pictures is plainly not the same (an edge a hair further is)."""
    spots = [(x, y) for x in range(0, a.width(), 5) for y in range(0, a.height(), 5)]

    def far(one, other) -> bool:
        return max(abs(x - y) for x, y in zip(one.getRgb(), other.getRgb(), strict=True)) > 40

    return sum(far(a.pixelColor(*spot), b.pixelColor(*spot)) for spot in spots) / len(spots)


def at(card: Card, moment: float, now: float = 50.0) -> QImage:
    return drawn(lambda p: card.paint(p, moment, now))


@pytest.mark.parametrize("name", list(demo.STORIES))
def test_every_story_is_drawn_whole_at_its_stops_and_on_the_way(name):
    card = made("card")(demo.STORIES[name]())
    assert list(card.stops) == sorted(set(card.stops)) and card.stops[0] > 0
    for a, b in zip((0.0, *card.stops), card.stops):
        for moment in (a + 0.05, (a + b) / 2, b):
            assert covered(at(card, moment)), (name, moment)
    assert covered(drawn(card.post, POST, 0.4)) and covered(drawn(card.tall, TALL, 0.4))


def test_a_scene_sets_off_from_where_the_one_before_stood_still():
    """Nothing jumps at a click: just after a stop the picture is nearly the one of the stop."""
    for name in demo.STORIES:
        card = Card(demo.STORIES[name]())
        for stop in card.stops[:-1]:
            assert unlike(at(card, stop), at(card, stop + 0.01)) < 0.02, (name, stop)


def test_the_same_clocks_give_the_same_picture_and_it_lives_on_at_a_stop():
    card = Card(demo.week())
    for stop in card.stops:
        assert at(card, stop) == at(card, stop)
        assert at(card, stop, 50.0) != at(card, stop, 50.4)


def test_what_did_not_happen_has_no_scene_and_no_row():
    poor, week = Card(demo.poor()), Card(demo.week())
    assert [one.name for one in poor.strengths] == ["At work", "Long haul"]  # nobody side by side, nothing said
    assert [name for name, _, _ in poor.look.rows] == ["At work", "Long haul"]
    assert poor.rival is None and week.rival is not None
    assert len(poor.stops) == 3 + 2 + 1 and len(week.stops) == 3 + 4 + 1 + 1


def test_what_the_title_told_is_not_told_twice():
    assert "Side by side" not in [one.name for one in Card(demo.huge()).strengths]  # The Conductor
    assert "Long haul" not in [one.name for one in Card(demo.month()).strengths]  # The Marathoner


def test_a_week_nothing_was_kept_of_and_one_without_work():
    bare = replace(demo.week(), seconds=0, at_once=0, longest=0, longest_by=None, between=None, pair=None, title="The Builder",
                   why="16.5M tokens on Wednesday alone")
    empty = replace(bare, cast=(), crews=(), sessions=0, tokens=0, title="The Quiet One", why="No session at all, and that is fine")
    for story in (bare, empty):
        card = Card(story)
        assert not card.strengths and not card.look.rows
        assert all(covered(at(card, moment)) for moment in (*card.stops, card.out_at + 0.4, card.end_at + 0.3))
    assert Card(empty).rival is None  # nothing to hold against nothing


def test_the_squares_measure_a_week_against_your_own_weeks():
    one = Past(demo.FIRST, 3, "The Builder", tokens=10, seconds=36_000, at_once=2)
    best = replace(one, number=2, seconds=72_000, at_once=8)
    assert look_of(one, (one, best)).rows == (("At work", "10h 00m", 3), ("Side by side", "2", 2))
    assert look_of(one, ()).rows[0] == ("At work", "10h 00m", 0)  # nothing to measure against: no squares


def test_every_title_has_a_picture_and_an_unknown_one_too():
    assert set(wraptell.TITLES) == set(cardpics.PICTURES)
    who = tuple(cards.Who("claude", "#4db6a8", k == 0, str(k)) for k in range(5))
    for title in (*wraptell.TITLES, "The Unheard Of"):
        scene = cardpics.of(title)
        for cast in ((), who[:1], who):
            for t in (0.0, scene.long / 2, scene.long):
                assert covered(drawn(lambda p, t=t, cast=cast, scene=scene: scene.draw(p, t, 9.0, cast))), (title, t)


def test_a_picture_stays_in_its_frame():
    image = drawn(lambda p: cards.picture(p, "The Marathoner", 1.0, 1.0, (), QRectF(300, 200, 320, 180)))
    assert image.pixelColor(140, 95).name() == "#ff00ff" and image.pixelColor(200, 130).name() != "#ff00ff"


def test_the_number_of_a_fact():
    assert fact("20 sessions at work at once") == ("20", "sessions at work at once")
    assert fact("3,297 messages between sessions")[0] == "3,297" and fact("62% of the work before nine")[0] == "62%"
    assert fact("One session at work for 3h 01m") == ("3h 01m", "one session at work")
    assert fact("One session at work for 3h 01m without a long pause") == ("3h 01m", "one session at work without a long pause")
    assert fact("At work on all seven days") == ("", "At work on all seven days")
    assert [nth(n) for n in (1, 2, 3, 4, 11, 22)] == ["first", "2nd", "3rd", "4th", "11th", "22nd"]


def test_names_are_said_only_when_they_may_be():
    def more(story):
        return " ".join(one.more for one in Card(story).strengths)

    assert "lead" not in more(demo.week()) and "these two" in more(demo.week())
    assert "lead and ui" in more(replace(demo.week(), names=True))


def test_a_smaller_week_loses_to_the_one_before():
    album = demo.album()
    story = replace(demo.week(), album=(*album[:-1], replace(album[-1], tokens=900_000_000)))
    card = Card(story)
    (x1, _, _), (x2, _, _) = card._pair(1.8)
    (rest1, _, _), (rest2, _, _) = card._pair(1.4)
    assert x1 > rest1 + 50 and x2 >= rest2 and covered(at(card, card.duel_at + 1.8))


def test_a_month_lays_its_weeks_beside_it():
    story = demo.month()
    assert story.period == MONTH and Card(story).rival is None
    known = tuple(Past(step.last, k + 1, "The Builder", tokens=step.tokens) for k, step in enumerate(story.steps))
    card = Card(replace(story, album=known))
    assert covered(at(card, card.stops[-1])) and at(card, card.stops[-1]) != at(Card(story), card.stops[-1])


def test_the_colours_are_spaces_own():
    used, key = SimpleNamespace(total=5), folder_key("C:/work/shop")
    use = SimpleNamespace(teams=[SimpleNamespace(name=name, folder=f"C:/work/{name}", use=used) for name in ("shop", "docs")],
                          project_lanes=[SimpleNamespace(key=key, name="shop", use=used)])
    space = {"shop": "#4db6a8"}
    told = of_space(space)
    space.clear()  # Space goes on: the story is told on another thread
    crews, projects = told(use)
    assert crews["shop"] == "#4db6a8" and crews["docs"] in TINTS and crews["docs"] != crews["shop"]
    assert projects == {key: "#4db6a8"}  # its biggest team's


def test_a_real_telling_makes_a_card():
    """The story of nothing, as wraptell tells it."""
    last = demo.FIRST
    story = wraptell.tell(Report(last - timedelta(days=13), 14), {}, last, WEEK, saved={}, said={}, opened=[], shut=[])
    assert covered(at(Card(story), 3.0))


def test_faces_that_stand_for_a_number_are_not_all_of_one_team():
    story = demo.week()
    big = tuple(replace(one, tint="#4db6a8", steps=(9000 - k,), back=False) for k, one in enumerate(story.cast[:8]))
    few = tuple(replace(one, tint=tint, crew=None, steps=(10,), back=False) for one, tint in zip(big, ("#a08ce0", "#9cc05a", "#d48fc0")))
    story = replace(story, cast=big + few, crews=(), pair=(4, 5, 30), longest_by=6)
    assert len({tint for _, tint, _ in wraptell.past(story).faces}) == 4
    assert len({who.tint for who in Card(replace(story, title="The Conductor")).picture_who[:4]}) == 4
    runner, between = (Card(replace(story, title=title)) for title in ("The Marathoner", "The Go-Between"))
    assert runner.picture_who[0] == runner.who[6]  # but where one is meant it is that one
    assert between.picture_who[:2] == (between.who[4], between.who[5]) and len(between.picture_who) == len(story.cast)


def test_bit_goes_from_one_pose_to_the_next_by_itself():
    from tabmancer.desktop.shows import cardkit

    a, b = cardkit.stand(1.0), cardkit.cheer(1.0)
    assert cardkit.leap(a, b, 1) == b and cardkit.leap(a, b, 0).lift == 0
    steps = [cardkit.leap(a, b, k / 12) for k in range(13)]
    assert max(one.lift for one in steps) > 5 and all(abs(x.lift - y.lift) < 4 for x, y in pairwise(steps))


def test_a_number_goes_into_its_row_before_the_scene_has_said_its_word():
    card = Card(demo.week())
    assert [one.name for one in card.strengths] == [name for name, _, _ in card.look.rows]
    seen = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cards, "front", lambda p, look, now, scene=0.0, filled=None, lit=(-1, 0.0): seen.append((filled, lit)))
        for k, begun in enumerate(card.strength_at):
            seen.clear()
            for moment in (begun + 0.5, begun + cards.LANDS + 0.05, card.stops[3 + k]):
                at(card, moment, 3.0)
            (before, _), (lands, lit), (told, _) = [one for one in seen if one[0] is not None]  # without the album's
            assert before[k] == 0 < lands[k] and told[k] >= 5 and lit == (k, 1.0) and not any(before[k:])


def test_every_strength_has_its_own_light_and_the_evening_comes_back():
    card = Card(demo.week())
    lights = [card._light(card.stops[3 + k]) for k in range(len(card.strengths))]
    assert len(set(lights)) == 4 and cards.EVENING not in lights
    assert card._light(card.scene_at) == cards.EVENING and card._light(card.stops[-1]).wall == cards.EVENING.wall


@pytest.mark.parametrize("name", ["week", "huge"])
def test_the_album_is_drawn_ahead_while_the_camera_rests(name):
    show = Card(demo.STORIES[name]())
    at, made = show.out_at, []
    while at < show.end_at:
        before = len(show._small)
        drawn(lambda p, at=at: show.paint(p, at, at), scale=0.25)
        made.append((at, len(show._small) - before))
        at += 1 / 30
    assert all(n == 0 for t, n in made if t < show.out_at + 0.8)  # it is on its way out of the picture
    assert max(n for _, n in made) == 1 and sum(n for _, n in made) == len(show.weeks) - 1
