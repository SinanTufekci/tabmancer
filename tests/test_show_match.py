"""The Match (desktop/shows/match.py, matchkit.py): it draws every story there can be, comes to rest at its stops and
plays on while it waits; a goal has a day only where the story knows it; and it says no name while names are off."""

from __future__ import annotations

import itertools
import os
from dataclasses import replace
from datetime import timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    import PySide6  # noqa: F401
else:
    pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import QApplication

from tabmancer import card as pixels
from tabmancer import wraptell
from tabmancer.desktop import look
from tabmancer.desktop.shows import POST, STAGE, TALL, cardkit, demo, made, match, matchkit
from tabmancer.desktop.shows.match import Match
from tabmancer.desktop.shows.pictures import painter

pytestmark = pytest.mark.usefixtures("qapp")


@pytest.fixture(scope="module")
def qapp():
    look.fonts_for_offscreen()
    return QGuiApplication.instance() or QApplication([])


def drawn(paint, size=STAGE, scale: float = 0.4) -> QImage:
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
    spots = [(x, y) for x in range(0, a.width(), 4) for y in range(0, a.height(), 4)]
    far = sum(max(abs(m - n) for m, n in zip(a.pixelColor(*at).getRgb(), b.pixelColor(*at).getRgb(), strict=True)) > 40 for at in spots)
    return far / len(spots)


def at(show: Match, moment: float, now: float = 50.0) -> QImage:
    return drawn(lambda p: show.paint(p, moment, now))


def short():
    return replace(demo.week(), before=71_700_000)


def first():
    return replace(demo.week(), before=None, number=1, album=())


def quiet():
    """A week without a restart, without a message."""
    return replace(demo.week(), back=0, back_at=None, restart=False, between=0, pair=None, cast=tuple(replace(one, back=False) for one in demo.week().cast))


def reopened():
    return replace(demo.week(), restart=False, back=3)


STORIES = {**demo.STORIES, "short": short, "first": first, "quiet": quiet, "reopened": reopened}


def scenes(story) -> list[str]:
    return [scene.name for scene in Match(story).scenes]


def heard(story, monkeypatch) -> list[str]:
    """Every word of it: at its stops, on the way, and on its pictures."""
    words: list[str] = []

    def listening(real):
        def told(*args, **more):
            words.append(args[3])
            return real(*args, **more)
        return told

    for module in (match, matchkit):
        for name in ("say", "pix"):
            monkeypatch.setattr(module, name, listening(getattr(module, name)))
    show = Match(story)
    for a, b in itertools.pairwise((0.0, *show.stops)):
        for moment in ((a + b) / 2, b):
            at(show, moment)
    drawn(show.post, POST, 0.2)
    drawn(show.tall, TALL, 0.2)
    return words


@pytest.mark.parametrize("name", STORIES)
def test_every_story_is_drawn_from_edge_to_edge(name):
    show = made("match")(STORIES[name]())
    assert list(show.stops) == sorted(set(show.stops)) and show.stops[0] > 0
    for a, b in itertools.pairwise((0.0, *show.stops)):
        for moment in (a + 0.05, a + 0.3, a + 0.4, (a + b) / 2, b):
            assert covered(at(show, moment)), (name, moment)
    assert covered(drawn(show.post, POST)) and covered(drawn(show.tall, TALL))


@pytest.mark.parametrize("name", ["week", "poor", "month"])
def test_nothing_jumps_at_a_click_and_they_go_on_while_it_waits(name):
    show = Match(STORIES[name]())
    for stop in show.stops[:-1]:
        assert unlike(at(show, stop), at(show, stop + 0.01)) < 0.01, (name, stop)
    for stop in show.stops:
        assert at(show, stop) == at(show, stop) != at(show, stop, 50.3)


def test_the_bars_cover_the_picture_when_the_scene_changes():
    show = Match(demo.week())
    for stop in show.stops[:-1]:
        assert unlike(at(show, stop + match.CUT - 0.004), at(show, stop + match.CUT + 0.004)) < 0.12, stop


def test_what_is_not_known_has_no_scene():
    assert scenes(demo.week()) == ["kick-off", "line-up", "passes", "back", "run", "days", "replay", "full time"]
    assert scenes(demo.poor()) == ["kick-off", "line-up", "run", "days", "replay", "full time"]
    assert scenes(quiet()) == ["kick-off", "line-up", "run", "days", "replay", "full time"]
    assert scenes(short()) == ["kick-off", "line-up", "passes", "back", "run", "days", "full time"]  # no goal, nothing to show again
    gone = replace(demo.week(), cast=(), crews=(), pair=None, longest_by=None)
    assert scenes(gone) == ["kick-off", "back", "days", "full time"]
    nothing = replace(demo.poor(), tokens=0, steps=tuple(replace(step, tokens=0, parts=()) for step in demo.poor().steps))
    assert scenes(nothing) == ["kick-off", "line-up", "run", "full time"]


def test_the_goal_is_on_the_day_it_went_past():
    show = Match(demo.week())  # 4.6 11.1 12.5 21.3 33.7 50.2: past 41 on Wednesday
    assert show.won == 5 and show._told() == "Past last week on Wednesday"
    assert Match(replace(demo.week(), before=4_000_000)).won == 0
    assert Match(replace(demo.week(), before=62_400_000)).won is None  # as much is not more
    assert Match(short()).won is None and Match(short())._told() == "9.3M tokens short of last week. There is a rematch"
    assert Match(demo.month())._told() == "Past last month in the week of 18 Dec"


def test_a_first_week_plays_against_the_clock_and_scores_on_its_best_day():
    show = Match(first())
    assert show.sides == ("THIS WEEK", "THE CLOCK") and all(isinstance(one, matchkit.Clock) for one in show.rivals)
    assert show.won == 5 and show._told() == "The best day: Wednesday, 16.5M tokens" and show._result() == "Next week plays against this"


def test_the_longest_run_has_a_day_only_where_it_is_known():
    assert Match(demo.week())._ran_on() == ""  # it worked on three days
    assert Match(demo.poor())._ran_on() == "SAT"
    assert Match(replace(demo.week(), longest_by=None))._ran_on() == ""


def test_the_week_may_begin_on_any_day():
    story = demo.week()
    by = replace(story, steps=tuple(replace(step, first=step.first + timedelta(days=3), last=step.last + timedelta(days=3)) for step in story.steps))
    show = Match(by)
    assert [show._day(k) for k in range(7)] == ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
    assert show._told() == "Past last week on Saturday"


def test_the_days_stars_did_most_on_them_and_none_stands_on_another():
    for name, make in STORIES.items():
        story, show = make(), Match(make())
        for k, star in enumerate(show.stars):
            assert star is None or story.cast[star].steps[k] == max(one.steps[k] for one in story.cast) > 0
        spots = [show._at(k) for k in range(len(story.steps)) if story.steps[k].tokens]
        assert all(abs(a[1] - b[1]) >= 50 or abs(a[0] - b[0]) >= 60 for a, b in itertools.combinations(spots, 2)), name
        assert all(match.FIELD.contains(x - 34, y) for x, y in spots)


def test_a_draw_and_a_week_far_ahead():
    assert Match(replace(demo.week(), before=62_410_000))._result() == "A draw with last week"
    assert Match(replace(demo.week(), before=1_000))._result() == "62.4M tokens ahead of last week"


def test_the_cup_is_only_where_it_was_won(monkeypatch):
    lifted = []
    real = matchkit.cup
    monkeypatch.setattr(matchkit, "cup", lambda *args: lifted.append(args) or real(*args))
    for story, won in ((demo.week(), True), (first(), True), (short(), False), (replace(demo.week(), before=62_410_000), False)):
        lifted.clear()
        show = Match(story)
        at(show, show.stops[-1])
        drawn(show.post, POST, 0.2)
        drawn(show.tall, TALL, 0.2)
        assert len(lifted) == (3 if won else 0) and show.cup is won


def test_no_name_is_said_while_names_are_off_and_none_too_long(monkeypatch):
    long = "the-quick-brown-fox-jumps-over-the-lazy-dog"
    story = replace(demo.week(), cast=tuple(replace(one, name=long) for one in demo.week().cast))
    assert not [words for words in heard(story, monkeypatch) if "quick" in words]
    named = [words for words in heard(replace(story, names=True), monkeypatch) if "quick" in words]
    assert named and not [words for words in named if long in words]


@pytest.mark.parametrize("name", STORIES)
def test_no_letter_is_smaller_than_can_be_read(name, monkeypatch):
    """On the stage's 1280, the post's 1600 and the tall one's 1080, with the longest names."""
    story = STORIES[name]()
    sizes = []
    real = cardkit.font
    monkeypatch.setattr(cardkit, "font", lambda size, light=False: sizes.append(size) or real(size, light))
    cardkit.said_wide.cache_clear()
    named = replace(story, names=True, cast=tuple(replace(one, name="the-quick-brown-fox-jumps-over") for one in story.cast))
    show = Match(named)
    for stop in show.stops:
        at(show, stop)
    drawn(show.post, POST, 0.2)
    drawn(show.tall, TALL, 0.2)
    assert min(sizes) >= 15


def test_every_title_there_is_has_its_letters():
    for title in wraptell.TITLES:
        assert set(title.upper()) <= set(pixels.FONT)


def test_the_line_up_is_as_many_as_there_are():
    assert [sum(matchkit.rows_of(n)) for n in range(14)] == [*range(12), 11, 11]
    for n in range(1, 12):
        spots = matchkit.places(matchkit.rows_of(n), QRectF(270, 116, 930, 540))
        assert len(set(spots)) == n and spots[0][0] == max(x for x, _ in spots)


def test_minutes_are_not_taken_for_tokens():
    assert match.lasted(2_400) == "40 MIN" and match.lasted(10_860) == "3H 01M" and match.lasted(3_599) == "1H 00M"
