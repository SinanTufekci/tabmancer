"""The cassette (desktop/shows/cassette.py, tapekit.py): it plays every story there can be, plays on while it waits at a
stop, and has no scene for what is not known."""

from __future__ import annotations

import os
from dataclasses import replace
from datetime import timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    import PySide6  # noqa: F401
else:
    pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import QApplication

from tabmancer import card as pixels
from tabmancer import wraptell
from tabmancer.desktop import look
from tabmancer.desktop.shows import POST, STAGE, TALL, demo, made, tapekit
from tabmancer.desktop.shows.cassette import Cassette, length
from tabmancer.desktop.shows.pictures import painter

pytestmark = pytest.mark.usefixtures("qapp")


@pytest.fixture(scope="module")
def qapp():
    look.fonts_for_offscreen()
    return QGuiApplication.instance() or QApplication([])


def drawn(paint, size=STAGE, scale: float = 0.5) -> QImage:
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
    """How much of two pictures is plainly not the same, seen from a little away: thin stripes that go on by less than a
    pixel are."""
    a, b = (one.scaled(256, 144, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation) for one in (a, b))
    spots = [(x, y) for x in range(0, a.width(), 2) for y in range(0, a.height(), 2)]
    far = sum(max(abs(m - n) for m, n in zip(a.pixelColor(*at).getRgb(), b.pixelColor(*at).getRgb(), strict=True)) > 40 for at in spots)
    return far / len(spots)


def at(show: Cassette, moment: float, now: float = 50.0) -> QImage:
    return drawn(lambda p: show.paint(p, moment, now))


def quiet():
    """A week without a restart, without a message."""
    return replace(demo.week(), back=0, back_at=None, restart=False, between=0, pair=None, title="The Builder",
                   why="16.5M tokens on Wednesday alone", cast=tuple(replace(one, back=False) for one in demo.week().cast))


STORIES = {**demo.STORIES, "quiet": quiet}


def scenes(story) -> list[str]:
    return [scene.name for scene in Cassette(story).scenes]


def says(story) -> list[str]:
    return [f"{song.words} {song.right}".strip() for song in Cassette(story).songs]


@pytest.mark.parametrize("name", STORIES)
def test_every_story_is_drawn_from_edge_to_edge(name):
    show = made("cassette")(STORIES[name]())
    assert list(show.stops) == sorted(set(show.stops)) and show.stops[0] > 0
    for a, b in zip((0.0, *show.stops), show.stops, strict=False):
        for moment in (a + 0.05, a + 0.4, a + 0.9, (a + b) / 2, b):
            assert covered(at(show, moment)), (name, moment)
    assert covered(drawn(show.post, POST, 0.4)) and covered(drawn(show.tall, TALL, 0.4))


@pytest.mark.parametrize("name", STORIES)
def test_nothing_jumps_at_a_click_and_the_music_plays_while_it_waits(name):
    show = Cassette(STORIES[name]())
    for stop in show.stops[:-1]:
        for now in (41.3, 57.9):
            assert unlike(at(show, stop, now), at(show, stop + 0.01, now)) < 0.04, (name, stop, now)
    for stop in show.stops:
        assert at(show, stop, 50.0) == at(show, stop, 50.0) != at(show, stop, 50.3)


def test_the_same_clocks_give_the_same_picture_whatever_was_seen_before():
    one, two = Cassette(demo.week()), Cassette(demo.week())
    first = at(one, 13.0)
    for moment in (24.0, 2.0, 20.0):
        at(two, moment)
    assert at(two, 13.0) == first


def test_what_did_not_happen_has_no_scene():
    assert scenes(demo.week()) == ["label", "side a", "side b", "choir", "days", "pencil", "case"]
    assert "choir" not in scenes(demo.poor())
    bare = replace(quiet(), yours=None, at_once=1, longest=0.0, longest_by=None)
    assert scenes(bare) == ["label", "side a", "side b", "days", "case"]
    alone = replace(bare, cast=bare.cast[:1], sessions=1, tokens=0, steps=tuple(replace(one, tokens=0) for one in bare.steps))
    assert scenes(alone) == ["label", "side a", "case"]  # one track: there is no other side


def test_a_restart_eats_the_tape_and_only_a_restart():
    said = says(demo.week())
    assert "TAPE EATEN RESTART" in said and "4 ARE BACK 08:40" in said
    assert "TAPE EATEN" in says(replace(demo.week(), restart=False))  # they were only closed
    assert "ALL 14 ARE BACK 08:40" in says(replace(demo.week(), back=14))
    calm = says(quiet())  # then Bit winds it back for what you asked for
    assert not any("EATEN" in one or "BACK" in one for one in calm) and calm[-2:] == ["REWIND", "41 REQUESTS FROM YOU"]
    assert says(replace(quiet(), yours=1))[-1] == "1 REQUEST FROM YOU"


def test_names_are_only_there_when_they_are_wanted(monkeypatch):
    seen = []
    monkeypatch.setattr(tapekit, "noted", lambda p, x, y, text, *rest, **more: seen.append(text))
    hidden, open_ = demo.week(), replace(demo.week(), names=True)
    names = {one.name.upper() for one in hidden.cast} | {crew.name.upper() for crew in hidden.crews}
    assert not any(name in one.replace("TRACK", "").split() for one in says(hidden) for name in names)
    drawn(Cassette(hidden).post, POST, 0.3)
    drawn(Cassette(hidden).tall, TALL, 0.3)
    assert not seen
    assert "LEAD + UI 38 MESSAGES" in says(open_) and "A1, A2 API-SERVER + CLI-TOOL 2H 05M" in says(open_)
    drawn(Cassette(open_).post, POST, 0.3)
    assert {"api-server", "lead"} <= set(seen)


@pytest.mark.parametrize("name", ["日本語", "\U0001f680", "مشروع", "caf\udce9", "a" * 60])
def test_the_display_says_no_name_it_has_no_letters_for(name):
    story = replace(demo.week(), names=True, cast=tuple(replace(one, name=name) for one in demo.week().cast))
    for song in Cassette(story).songs:
        assert all(c in pixels.FONT for c in song.words + song.right), song


def test_it_has_a_letter_for_all_it_says():
    for story in STORIES.values():
        for song in Cassette(story()).songs:
            assert all(c in pixels.FONT for c in song.words + song.right + (song.count(1.0) if song.count else "")), song
    assert all(tapekit.writable(title.upper()) for title in wraptell.TITLES)


def test_every_track_is_on_one_side_and_the_days_are_the_storys_own():
    show = Cassette(demo.week())
    a, b = show.sides
    assert not set(a) & set(b) and len(a) == len(b) == 4 and show.told == ("Fri to Mon", "Tue to Thu")
    moved = replace(demo.week(), steps=tuple(replace(one, first=one.first + timedelta(days=3), last=one.last + timedelta(days=3))
                                             for one in demo.week().steps))
    assert Cassette(moved).told == ("Mon to Thu", "Fri to Sun")
    assert Cassette(demo.month()).told == ("Weeks 1, 2", "Weeks 3, 4")
    early = replace(demo.week(), cast=tuple(replace(one, steps=(9, 0, 0, 0, 0, 0, 0)) for one in demo.week().cast[:5]))
    dealt = Cassette(early)  # all of it on Friday: then no days are said of a side
    assert dealt.told == ("", "") and sorted(dealt.sides[0] + dealt.sides[1]) == [0, 1, 2, 3, 4]


def test_one_alone_sings_out_of_both_speakers():
    song = next(song for song in Cassette(demo.week()).songs if song.words == "NON-STOP")
    assert len(song.who) == 2 and song.who[0] == song.who[1]


def test_minutes_are_not_taken_for_millions():
    assert length(3_300) == "55 MIN" and length(10_860) == "3H 01M"
    assert ("55 MIN", "played") in Cassette(demo.poor())._facts()


def test_the_pen_writes_from_the_first_stroke_to_the_last():
    image = QImage(400, 80, QImage.Format.Format_RGB32)

    def ink(u: float) -> int:
        image.fill(Qt.GlobalColor.white)
        p = painter(image)
        pen.append(tapekit.hand(p, 10, 10, "THE BUILDER", 5, "#000000", u))
        p.end()
        return sum(image.pixelColor(x, y).lightness() < 128 for x in range(0, 400, 2) for y in range(0, 80, 2))

    pen: list[tuple[float, float]] = []
    much = [ink(u) for u in (0, 0.25, 0.5, 0.75, 1.0)]
    assert much[0] == 0 and much == sorted(set(much))
    assert pen[0] == (10, 10) and pen[1][0] < pen[2][0] < pen[3][0] < pen[4][0]


def test_a_title_that_cannot_be_written_is_not_half_written():
    with pytest.raises(ValueError, match="no letters"):
        Cassette(replace(demo.week(), title="The 日本"))


def test_red_on_the_card_is_the_longest_there_was():
    cast = demo.huge().cast
    last = replace(cast[-1], seconds=50 * 3600.0)
    show = Cassette(replace(demo.huge(), cast=(*cast[:-1], last)))
    assert len(cast) - 1 in show.sides[0] + show.sides[1] and all(len(side) <= 4 for side in show.sides)


def test_one_who_never_paused_is_not_told_twice():
    one = replace(demo.poor().cast[0], seconds=2400.0)
    alone = replace(quiet(), cast=(one,), sessions=1, longest=2400.0, longest_by=0, at_once=1)
    assert "side b" not in scenes(alone)
    assert "NON-STOP 20 MIN" in says(replace(alone, longest=1200.0))


def test_where_their_files_are_gone_the_days_are_the_tracks(monkeypatch):
    seen = []
    real = tapekit.hand
    monkeypatch.setattr(tapekit, "hand", lambda p, x, y, text, *rest, **more: (seen.append(text), real(p, x, y, text, *rest, **more))[1])
    gone = Cassette(replace(demo.week(), cast=(), crews=(), pair=None, longest_by=None))
    assert covered(drawn(gone.post, POST, 0.4)) and gone.told == ("Fri to Mon", "Tue to Thu")
    assert [one for one in seen if len(one) == 3] == ["FRI", "SAT", "SUN", "MON", "TUE", "WED", "THU"]


def test_a_long_name_is_cut_before_it_is_too_small_to_read():
    def wide(one: str) -> float:
        return 10.0 * len(one)

    assert tapekit.cut("short", wide, 60) == "short"
    assert tapekit.cut("customer-portal-frontend", wide, 120) == "customer-p.."
    assert tapekit.cut("customer-portal", wide, 110) == "customer.."
