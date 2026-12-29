"""The newspaper (desktop/shows/paper.py, paperwords.py): it draws every story there can be and comes to rest at its
stops; it says nothing that is not known; and the next issue does not read like this one."""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import timedelta
from itertools import pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    import PySide6  # noqa: F401
else:
    pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontInfo, QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer import wraptell
from tabmancer.desktop import look
from tabmancer.desktop.shows import POST, STAGE, TALL, demo, made
from tabmancer.desktop.shows import paper as papers
from tabmancer.desktop.shows import paperwords as PW
from tabmancer.desktop.shows.cardkit import font, said_wide
from tabmancer.wrapstory import Story

pytestmark = pytest.mark.usefixtures("qapp")
WHY = {"The Night Owl": "41% of the work after ten at night", "The Early Bird": "33% of the work before nine",
       "The Weekend Warrior": "48% of the work at the weekend", "The Builder": "212 files edited"}
BARE = {"before": None, "back": 0, "back_at": None, "restart": False, "between": None, "pair": None, "at_once": 0, "at_once_at": None,
        "longest": 0.0, "longest_by": None, "yours": None, "your_words": None, "their_words": None, "questions": None, "calls": 0,
        "album": (), "number": 1}


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    look.fonts_for_offscreen()
    return QGuiApplication.instance() or QApplication([])


def drawn(paint, size=STAGE, scale: float = 0.4) -> QImage:
    image = QImage(round(size[0] * scale), round(size[1] * scale), QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.magenta)  # whatever is left of it was not covered
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    p.scale(scale, scale)
    paint(p)
    assert p.end()
    return image


def covered(image: QImage) -> bool:
    return all(image.pixelColor(x, y).name() != "#ff00ff" for x in range(0, image.width(), 7) for y in range(0, image.height(), 7))


def unlike(a: QImage, b: QImage) -> float:
    spots = [(x, y) for x in range(0, a.width(), 5) for y in range(0, a.height(), 5)]
    return sum(max(abs(m - n) for m, n in zip(a.pixelColor(*at).getRgb(), b.pixelColor(*at).getRgb(), strict=True)) > 40
               for at in spots) / len(spots)


def at(show, moment: float, now: float = 50.0) -> QImage:
    return drawn(lambda p: show.paint(p, moment, now))


def later(story: Story, weeks: int, **more) -> Story:
    by = timedelta(days=7 * weeks)
    return replace(story, number=story.number + weeks, steps=tuple(replace(s, first=s.first + by, last=s.last + by) for s in story.steps),
                   **more)


def every_word(words: PW.Words) -> list[str]:
    return [words.deck, words.caption, words.sky_says, words.price, *(one for row in words.rows for one in row),
            *(says for _, says in words.ads)]


@pytest.mark.parametrize("name", list(demo.STORIES))
def test_every_story_is_drawn_whole_at_its_stops_and_on_the_way(name):
    show = made("paper")(demo.STORIES[name]())
    assert list(show.stops) == sorted(set(show.stops)) and show.stops[0] > 0
    for a, b in pairwise((0.0, *show.stops)):
        for moment in (a + 0.05, a + 0.5, (a + b) / 2, b):
            assert covered(at(show, moment)), (name, moment)
    assert covered(drawn(show.post, POST)) and covered(drawn(show.tall, TALL))


@pytest.mark.parametrize("name", list(demo.STORIES))
def test_nothing_jumps_at_a_click_and_it_lives_on_at_a_stop(name):
    show = made("paper")(demo.STORIES[name]())
    for stop in show.stops:
        assert at(show, stop) == at(show, stop)
        assert at(show, stop, 50.0) != at(show, stop, 50.4)
    for stop in show.stops[:-1]:
        assert unlike(at(show, stop), at(show, stop + 0.01)) < 0.02, (name, stop)


@pytest.mark.parametrize("title", wraptell.TITLES)
def test_every_title_has_words_and_a_place_of_its_own(title):
    show = made("paper")(replace(demo.week(), title=title, why=WHY.get(title, "")))
    assert title in PW.DECKS and title in papers.PLACES
    for moment in (5.75, 6.4, show.stops[1]):  # the flash, the dots, awake
        assert covered(at(show, moment)), (title, moment)


def test_titles_places_and_words_are_the_same_ones():
    assert set(PW.DECKS) == set(papers.PLACES) == set(wraptell.TITLES)
    known = PW.facts(demo.week()) | PW.facts(demo.poor()) | dict.fromkeys(("share", "files", "opened", "less", "all_days", "n", "step"), "")
    for one in (*(deck for those in PW.DECKS.values() for deck in those), *PW.ANY, *(says for ad in PW.SMALL for says in ad.says),
                *(says for those in PW.CAPTIONS.values() for says in those), *PW.SKIES_SAY):
        assert PW.fits(one, known), one  # a hole that nothing ever fills is a slip of the pen


@pytest.mark.parametrize("title", wraptell.TITLES)
@pytest.mark.parametrize("name", list(demo.STORIES))
def test_there_is_always_something_to_say_and_room_for_it(name, title):
    least = 21 if "DejaVu" in QFontInfo(font(29)).family() else 25  # pixels of 29: the line under the headline is drawn smaller where it is too wide
    for k in range(12):
        for more in ({}, BARE):
            words = PW.words_of(later(demo.STORIES[name](), k, title=title, why=WHY.get(title, "")) if not more else
                                replace(later(demo.STORIES[name](), k), title=title, why=WHY.get(title, ""), **more), 3)
            assert words.deck and len(words.ads) == PW.ADS and len({ad.name for ad, _ in words.ads}) == PW.ADS
            assert not [one for one in every_word(words) if "{" in one or "None" in one or "  " in one]
            assert 29 * 920 / said_wide(words.deck, 29) >= least, words.deck
            for _, says in words.ads:
                size, rows = papers.said(says, 192)
                assert says.split() == " ".join(rows).replace("\u00a0", " ").split(), says  # not a word was cut
                assert 50 + size + (size + 4) * (len(rows) - 1) <= 140, says


def test_what_is_not_known_is_not_said():
    told = ("restart", "came back", "opened again", "messages", "answered", "at once", "pause", "in one go", "words from", "before",
            "tool call", "Issues", "Ran for")
    for title in wraptell.TITLES:
        for k in range(16):
            words = PW.words_of(replace(later(demo.week(), k), title=title, why="", **BARE), 3)
            said = " | ".join(every_word(words)[1:])
            assert not [one for one in told if one in said], (title, said)
            assert words.rows[0][1:] == ("tokens", "")  # nothing before it: neither more nor less
    opened = PW.facts(replace(demo.week(), restart=False))
    assert not [says for ad in PW.SMALL for says in ad.says if "restart" in says and PW.fits(says, opened)]


def test_one_is_one_and_three_times_is_not_a_percentage():
    one = PW.facts(replace(demo.week(), back=1, sessions=1, calls=1, questions=1))
    assert (one["back"], one["sessions"], one["calls"], one["questions"]) == ("1 session", "1 session", "1 tool call", "1 question")
    assert PW.facts(replace(demo.week(), before=10_000_000))["grown"] == "6 times the tokens of"
    assert PW.facts(demo.week())["grown"] == "52% more tokens than"
    assert PW.facts(replace(demo.week(), tokens=100, before=10_000_000))["less"] == "99%"
    assert PW.facts(replace(demo.week(), back=1))["them"] == "it"
    fell = replace(demo.week(), before=100_000_000)
    assert PW.facts(fell)["less"] == "38%" and "grown" not in PW.facts(fell)
    much_the_same = PW.words_of(replace(demo.week(), before=62_000_000), 3).rows[0]
    assert much_the_same == ("62.4M", "tokens, much as", "the week before")


@pytest.mark.parametrize("title", wraptell.TITLES)
def test_the_fourth_newspaper_does_not_read_like_the_first(title):
    """The very same week again and again: the worst there can be."""
    for first in range(12):
        four = [PW.words_of(later(demo.week(), first + k, title=title, why=WHY.get(title, "")), 4) for k in range(4)]
        assert len({one.deck for one in four}) == 4, title
        assert len({one.caption for one in four}) == len({one.kicker for one in four}) == len({one.cry for one in four}) == 4
        ads = [says for one in four for _, says in one.ads]
        assert len(ads) == len(set(ads)), (title, first)
        for a, b in pairwise(four):  # nor is it the same ad in other words
            assert not {ad.name for ad, _ in a.ads} & {ad.name for ad, _ in b.ads}


def test_ads_stay_apart_whatever_is_known_from_week_to_week():
    ones = [demo.week(), replace(demo.week(), number=3), replace(demo.week(), title="The Marathoner"), replace(demo.week(), between=None, pair=None),
            demo.huge(), replace(demo.week(), before=100_000_000, questions=None)]
    for k in range(60):
        a, b = (PW.ads_of(PW.facts(one), one.title, k + j) for j, one in enumerate((ones[k * 7 % 6], ones[(k * 11 + 1) % 6])))
        assert not {says for _, says in a} & {says for _, says in b}, k


def flat(first: int, most: float = 1.0) -> Story:
    """All days alike but one, that had a little more."""
    return replace(demo.week(), steps=tuple(replace(step, tokens=round(1e6 * (most if k == first else 0.97))) for k, step in enumerate(demo.week().steps)))


@pytest.mark.parametrize("worst", [0, 3, 6])
def test_lightning_strikes_once_and_is_over_at_the_stop(worst):
    show = made("paper")(flat(worst))
    p_at = lambda moment, now: drawn(lambda p: show._weather(p, moment, now), (1000, 1420))
    middle = round(0.4 * (40 + 920 / 7 * (worst + 0.5)))
    white = [m for m in range(260) if p_at(m / 100, 1.0).pixelColor(middle - 22, 357).name() == "#ffffff"]
    assert 0 < len(white) <= 12 and white == list(range(white[0], white[-1] + 1))  # one flash, a tenth of a second long
    rest = show.stops[2] - show.SKY
    assert white[-1] / 100 < rest and 0.24 * worst + papers.STRIKES[1] < rest
    for now in (1.0, 1.013, 1.026):  # the face does not shake for as long as you look: at rest only the rain falls
        assert p_at(rest, now).pixelColor(middle - 22, 357).name() == "#59658a"


def test_a_flat_week_has_one_storm():
    show = made("paper")(flat(2))
    image = drawn(lambda p: show._weather(p, 9.0, 1.0), (1000, 1420))
    skies = [image.pixelColor(round(0.4 * (40 + 920 / 7 * (k + 0.5))) - 22, 357).name() for k in range(7)]
    assert skies.count("#59658a") == 1 and skies[2] == "#59658a"


def test_long_names_are_told_so_that_they_can_be_read():
    for name in ("the-quick-brown-fox-jumps-over-the-lazy-dog", "docs"):
        story = replace(demo.week(), names=True, cast=tuple(replace(f, name=name) for f in demo.week().cast))
        caption = made("paper")(story)._caption()
        assert said_wide(caption, 21) <= 1.5 * papers.PHOTO_W and caption.startswith("From the left: ")  # 14 px at the least
    assert caption.count("docs") == 4


def test_a_month_has_no_weeks_number_and_not_one_weekend():
    month = replace(demo.month(), title="The Weekend Warrior", why="48% of the work at the weekend")
    said = [PW.words_of(later(month, k), 4) for k in range(12)]
    assert all(one.number == "Four weeks in one" and "Two days" not in one.deck for one in said)
    assert any("Two days" in PW.words_of(later(replace(demo.week(), title=month.title, why=month.why), k), 4).deck for k in range(4))


def test_what_a_title_says_is_still_understood():
    """The share and the files are read out of its sentence (wraptell.titled): said in other words, they would fall silent."""
    calm = replace(demo.week(), back=0, at_once=1, between=0, longest=0, album=())
    for hours, title, hole in ((wraptell._Hours(night=0.5, timed=1e6), "The Night Owl", "share"), (wraptell._Hours(early=0.5, timed=1e6), "The Early Bird", "share"),
                               (wraptell._Hours(weekend=0.9, timed=1e6), "The Weekend Warrior", "share"), (wraptell._Hours(files=212), "The Builder", "files")):
        story = replace(calm, steps=(replace(calm.steps[0], tokens=0), *calm.steps[1:]))
        told = wraptell.titled(story, hours)
        assert told[0] == title and hole in PW.facts(replace(story, title=told[0], why=told[1])), told


def test_names_are_only_told_when_they_may_be():
    show = made("paper")(demo.week())
    assert show._caption() == show.words.caption
    named = made("paper")(replace(demo.week(), names=True))
    assert named._caption() == "From the left: lead, ui, api, tests. Photo: Tabmancer"
    both = [" ".join(every_word(one.words)) for one in (show, named)]
    assert both[0] == both[1] and not [name for name in ("api-server", "cli-tool", "docs-site", "shop") if name in both[0]]


def test_a_week_without_tokens_has_no_weather():
    none = made("paper")(replace(demo.poor(), tokens=0, steps=tuple(replace(s, tokens=0, parts=()) for s in demo.poor().steps)))
    assert len(none.stops) == 4 and len(made("paper")(demo.poor()).stops) == 5
    assert none.words.price == "Price: one smile" and none.words.rows[0][1] != "tokens"
    assert all(covered(at(none, moment)) for moment in none.stops)


def test_the_first_issue_says_so_and_a_title_that_comes_again_too():
    assert PW.words_of(demo.poor(), 2).kicker == "OUR FIRST ISSUE"
    assert PW.words_of(demo.week(), 4).kicker in PW.KICKERS["again"]  # it is in the album
    assert PW.words_of(replace(demo.week(), title="The Explorer"), 4).kicker in PW.KICKERS["new"]


def test_those_the_title_is_about_are_in_the_photo():
    story = demo.week()
    assert all(story.cast[k].back for k in made("paper")(story).posed)
    assert made("paper")(replace(story, title="The Go-Between")).posed == [0, 1]
    ran = replace(story, title="The Marathoner", longest_by=5)
    assert made("paper")(ran).posed[0] == 5
    assert made("paper")(replace(ran, cast=())).posed == []
