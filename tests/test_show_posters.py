"""The posters (desktop/shows/posters.py): each story draws at every stop and half way to it, what did not happen has no
page, and no two pages after one another have one colour."""

from __future__ import annotations

import importlib
import os
import re
from collections.abc import Callable
from dataclasses import replace
from itertools import combinations_with_replacement, pairwise
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import look
from tabmancer.desktop.shows import POST, STAGE, TALL, demo, posters
from tabmancer.wrapstory import Story

ALL = ["opening", "tokens", "together", "talk", "pingpong", "longest", "returned", "summary"]
NOTHING = {"at_once": 0, "between": None, "yours": None, "pair": None, "longest": 0.0, "longest_by": None, "back": 0}


@pytest.fixture(scope="module", autouse=True)
def app() -> object:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    look.fonts_for_offscreen()
    return QApplication.instance() or QApplication([])


def drawn(size: tuple[int, int], paint: Callable[[QPainter], None]) -> QImage:
    out = QImage(*size, QImage.Format.Format_RGB32)
    out.fill(0xFF00FF)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint(p)
    p.end()
    return out


def same(one: QImage, other: QImage) -> bool:
    """To the eye: drawn in a clip, a face's shading may be one step of 255 off in a pixel or two of an edge."""
    a, b = bytes(one.constBits()), bytes(other.constBits())
    return a == b or max(abs(x - y) for x, y in zip(a, b, strict=True) if x != y) <= 1


def full(image: QImage) -> bool:
    """Drawn to its corners, with more than one colour on it."""
    w, h = image.width(), image.height()
    seen = {image.pixel(x * (w - 1) // 24, y * (h - 1) // 24) & 0xFFFFFF for x in range(25) for y in range(25)}
    corners = {image.pixel(x, y) & 0xFFFFFF for x in (0, w - 1) for y in (0, h - 1)}
    return 0xFF00FF not in seen | corners and len(seen) > 1  # the dark before they come back is eyes and nothing else


def pages(story: Story) -> list[str]:
    return [page.__name__ for page, _ in posters.Posters(story).pages]


@pytest.mark.parametrize("name", list(demo.STORIES))
def test_every_stop_half_way_and_both_pictures(name: str) -> None:
    show = posters.Posters(demo.STORIES[name]())
    assert len(show.stops) == len(show.pages) and list(show.stops) == sorted(set(show.stops))
    for before, stop in pairwise((0.0, *show.stops)):
        for at in ((before + stop) / 2, stop):
            assert full(drawn(STAGE, lambda p, at=at: show.paint(p, at, at + 0.4))), (name, at)
    assert full(drawn(POST, show.post)) and full(drawn(TALL, show.tall))


def test_the_same_clocks_are_the_same_picture() -> None:
    show = posters.Posters(demo.week())
    first = drawn(STAGE, lambda p: show.paint(p, 5.0, 9.0))
    drawn(STAGE, lambda p: show.paint(p, 20.0, 70.0))
    assert drawn(STAGE, lambda p: show.paint(p, 5.0, 9.0)) == first


def test_what_did_not_happen_has_no_page() -> None:
    week = demo.week()
    assert pages(week) == ALL
    for facts, gone in (({"at_once": 1}, "together"), ({"between": None}, "talk"), ({"between": 0}, "talk"), ({"yours": None}, "talk"),
                        ({"pair": None}, "pingpong"), ({"longest_by": None}, "longest"), ({"longest": 0.0}, "longest"), ({"back": 0}, "returned")):
        assert pages(replace(week, **facts)) == [page for page in ALL if page != gone], facts
    bare = replace(week, **NOTHING)
    assert pages(bare) == ["opening", "tokens", "summary"]
    assert full(drawn(TALL, posters.Posters(bare).tall))


@pytest.mark.parametrize("name", list(demo.STORIES))
def test_no_two_pages_after_one_another_in_one_colour(name: str) -> None:
    """Whichever of them there are: each fact taken out alone, and each two."""
    story, away = demo.STORIES[name](), {"at_once": 0, "between": None, "pair": None, "longest": 0.0, "back": 0}
    for one, two in combinations_with_replacement(away.items(), 2):
        show = posters.Posters(replace(story, **dict((one, two))))
        colours = [show.first_ground, *(show.grounds[page] for page, _ in show.pages if page in show.grounds)]
        assert all(a != b for a, b in pairwise(colours)), (one, two, colours)


def test_names_only_when_they_are_on(monkeypatch: pytest.MonkeyPatch) -> None:
    said: list[str] = []
    text = posters.text
    monkeypatch.setattr(posters, "text", lambda p, x, y, words, *a, **k: said.append(words) or text(p, x, y, words, *a, **k))
    story = demo.week()
    story = replace(story, cast=tuple(replace(f, name=f"member{n}") for n, f in enumerate(story.cast)),
                    crews=tuple(replace(c, name=f"crew{n}") for n, c in enumerate(story.crews)))

    def named(names: bool) -> bool:
        said.clear()
        show = posters.Posters(replace(story, names=names))
        for stop in show.stops:
            drawn(STAGE, lambda p, at=stop: show.paint(p, at, at))
        drawn(POST, show.post)
        drawn(TALL, show.tall)
        return any("member" in words or "crew" in words for words in said)
    assert not named(False)
    assert named(True)


@pytest.mark.parametrize("name", ["week", "huge"])
def test_a_page_comes_without_a_jump(name: str) -> None:
    """The old page stands as it was when the sheet set off; once the sheet is there, all of it is the new page."""
    show = posters.Posters(demo.STORIES[name]())
    for k, stop in enumerate(show.stops[:-1]):
        assert drawn(STAGE, lambda p, k=k, at=stop: show.stood(p, k, at)) == drawn(STAGE, lambda p, at=stop: show.paint(p, at, at))
        there = stop + posters.WIPE
        page = show.pages[k + 1][0]
        assert same(drawn(STAGE, lambda p, k=k, at=there: show.sheet(p, k + 1, 1.0, at)), drawn(
            STAGE, lambda p, page=page, at=there: page(show, p, posters.WIPE - posters.LATE, at))), (name, page.__name__)


def test_words_come_to_rest_where_plain_words_stand() -> None:
    for since in (0.0, 0.2, 5.0):
        moved = drawn((900, 200), lambda p, since=since: posters.says(p, 30, 150, "at work", 100, since))
        plain = drawn((900, 200), lambda p: posters.text(p, 30, 150, "at work", 100))
        assert (moved == plain) is (since == 5.0)
    letters = drawn((900, 200), lambda p: posters.moved(p, 30, 150, "at work", 100, posters.INK, lambda n: (0.0, 1.0, 1.0)))
    off = sum(letters.pixelColor(x, y).lightness() - plain.pixelColor(x, y).lightness() not in range(-60, 61) for x in range(0, 900, 3) for y in range(0, 200, 3))
    assert off < 60  # each by itself they stand where the word has them


def test_at_work_at_once_stays_in_its_part_whatever_the_font(monkeypatch: pytest.MonkeyPatch) -> None:
    """Linux's letters are wider: beside a number of two digits the words were cut."""
    show, seen = posters.Posters(demo.huge()), []
    long, says = posters.long, posters.says
    monkeypatch.setattr(posters, "long", lambda words, px, *a: 1.4 * long(words, px, *a))
    monkeypatch.setattr(posters, "says", lambda p, x, y, words, px, *a, **k: seen.append((x, words, px)) or says(p, x, y, words, px, *a, **k))
    box = QRectF(0, 0, 330, 300)
    drawn(STAGE, lambda p: show.part_together(p, box, 1.0, 3.0))
    ends = [x + 1.4 * long(words, px) for x, words, px in seen if words.startswith("at ")]
    assert len(ends) == 2 and max(ends) <= box.right() - 15


def test_a_day_of_a_month_is_in_english_whatever_the_system_speaks() -> None:
    """Qt sets the system's language on Linux, and with it that of %b."""
    from tabmancer.desktop import shows
    for file in Path(shows.__file__).parent.glob("*.py"):
        assert not re.search(r"%[aAbB]\b", file.read_text(encoding="utf-8")), file.name


@pytest.mark.parametrize("name", ["week", "huge", "month"])
def test_the_page_never_flashes(name: str) -> None:
    """The light comes back part by part: a whole page that turns bright at once is hard on the eyes."""
    show = posters.Posters(demo.STORIES[name]())
    k = [page.__name__ for page, _ in show.pages].index("returned")
    begin, was = show.stops[k - 1], b""
    for n in range(round((show.stops[k] - begin) * 10)):
        now = begin + n / 10
        image = QImage(160, 90, QImage.Format.Format_RGB32)
        p = QPainter(image)
        p.scale(0.125, 0.125)
        show.paint(p, now, now)
        p.end()
        seen = bytes(image.constBits())
        if was:
            assert sum(abs(a - b) for a, b in zip(was[::5], seen[::5], strict=True)) / len(seen[::5]) < 45, now
        was = seen


@pytest.mark.parametrize("name", ["week", "poor", "month"])  # the huge one has heads in six colours: one page's comes twice
def test_each_page_has_a_colour_of_its_own(name: str) -> None:
    show = posters.Posters(demo.STORIES[name]())
    colours = [show.grounds[page] for page, _ in show.pages if page in show.grounds]
    assert len(set(colours)) == len(colours)


@pytest.mark.parametrize("many", [1, 2, 7, 38, 214, 1_204, 23_518])
def test_the_first_number_leaves_room_for_its_words(monkeypatch: pytest.MonkeyPatch, many: int) -> None:
    """However many there were: the words beside it end on the page, and the caps of those behind it are on it too."""
    ends, tops = [], []
    says, head = posters.says, posters.head
    monkeypatch.setattr(posters, "says", lambda p, x, y, words, px, since, *a, wide=0.0, **k: ends.append(
        x + min(wide or 1e9, posters.long(words, px))) or says(p, x, y, words, px, since, *a, wide=wide, **k))
    monkeypatch.setattr(posters, "head", lambda p, x, y, r, who, *a, **k: tops.append(y - posters.crown(who, r)) or head(p, x, y, r, who, *a, **k))
    show = posters.Posters(replace(demo.week(), sessions=many))
    drawn(STAGE, lambda p: posters.opening(show, p, 9.0, 3.3))
    assert max(ends) <= STAGE[0] - 40 and min(tops) >= 0
