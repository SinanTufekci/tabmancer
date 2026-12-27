"""Bit's game (desktop/shows/game.py): each story paints every stop, its words fit, and what did not happen has no scene."""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable
from dataclasses import replace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import look
from tabmancer.desktop.shows import POST, STAGE, TALL, demo, game, grounds, pixels


@pytest.fixture(scope="module", autouse=True)
def app() -> object:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    look.fonts_for_offscreen()
    return QApplication.instance() or QApplication([])


def drawn(size: tuple[int, int], paint: Callable[[QPainter], None]) -> QImage:
    out = QImage(*size, QImage.Format.Format_RGB32)
    out.fill(0xFF00FF)
    p = QPainter(out)
    paint(p)
    p.end()
    return out


def names(show: game.Game) -> list[str]:
    return [type(scene).__name__ for scene in show.scenes]


def covered(image: QImage) -> bool:
    w, h = image.width(), image.height()
    return all(image.pixel(x, y) & 0xFFFFFF != 0xFF00FF for x in (0, w // 3, w - 1) for y in (0, h // 2, h - 1))


@pytest.mark.parametrize("name", list(demo.STORIES))
def test_every_stop_and_both_pictures(name: str) -> None:
    show = game.Game(demo.STORIES[name]())
    assert len(show.stops) == len(show.scenes) and list(show.stops) == sorted(set(show.stops))
    for at in show.stops:
        assert covered(drawn(STAGE, lambda p, at=at: show.paint(p, at, at + 0.7)))
    for between in (0.0, show.stops[0] + 0.7, show.stops[-1] - 3.0, show.stops[-1] + 50):  # on its way, and long after
        assert covered(drawn(STAGE, lambda p, at=between: show.paint(p, at, at)))
    assert covered(drawn(POST, show.post)) and covered(drawn(TALL, show.tall))


def test_the_same_clocks_are_the_same_picture() -> None:
    one, two = game.Game(demo.week()), game.Game(demo.week())
    at = one.stops[6]
    first = drawn(STAGE, lambda p: one.paint(p, at, at + 1))
    drawn(STAGE, lambda p: one.paint(p, 3.0, 90.0))
    assert drawn(STAGE, lambda p: one.paint(p, at, at + 1)) == first == drawn(STAGE, lambda p: two.paint(p, at, at + 1))


def test_what_did_not_happen_has_no_scene() -> None:
    week = demo.week()
    assert names(game.Game(week)) == ["Open", "Come", "Quiet", "Bridge", "Pair", "Gate", "Rescue", "Longest", "Top", "End"]
    for facts, gone in (({"between": None}, "Bridge"), ({"between": 0}, "Bridge"), ({"pair": None}, "Pair"), ({"questions": 0}, "Gate"),
                        ({"questions": None}, "Gate"), ({"back": 0}, "Rescue"), ({"longest_by": None}, "Longest")):
        assert gone not in names(game.Game(replace(week, **facts))), facts
    assert names(game.Game(demo.poor())) == ["Open", "Come", "Longest", "Top", "End"]
    bare = game.Game(replace(week, cast=(), crews=(), sessions=0, pair=None, back=0, longest_by=None))
    assert names(bare) == ["Open"]
    assert covered(drawn(STAGE, lambda p: bare.paint(p, 1.2, 2.0))) and covered(drawn(TALL, bare.tall))


def test_a_restart_only_when_there_was_one() -> None:
    week = demo.week()
    fell, not_ = game.Game(week), game.Game(replace(week, restart=False))
    assert fell.world.hole and not not_.world.hole
    rescue = [next(s for s in show.scenes if isinstance(s, game.Rescue)) for show in (fell, not_)]
    assert [s.dark for s in rescue] == [True, False]
    drawn(STAGE, lambda p: not_.paint(p, not_.stops[6], 40.0))


def test_a_week_with_empty_days_is_an_island() -> None:
    assert game.Game(demo.week()).world.sea is None
    poor = game.Game(demo.poor())
    assert poor.sea and [high > poor.sea for high in poor.hills] == [bool(step.tokens) for step in poor.story.steps]


@pytest.mark.parametrize("name", list(demo.STORIES))
def test_words_fit(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """All that is written while a scene stands is inside the picture."""
    story = demo.STORIES[name]()
    story = replace(story, names=True, cast=tuple(replace(f, name="a-rather-long-name-" + f.name) for f in story.cast),
                    crews=tuple(replace(c, name="some-long-team-" + c.name) for c in story.crews))
    show, wide, out = game.Game(story), [320], []

    def write(p: QPainter, x: float, y: float, words: str, s: int = 1, *_: object, **__: object) -> None:
        if x < 0 or x + pixels.wide(words, s) > wide[0]:
            out.append((round(x), words))
    monkeypatch.setattr(game, "write", write)
    monkeypatch.setattr(pixels, "board", lambda *a, **k: None)
    for at in show.stops:
        drawn(STAGE, lambda p, at=at: show.paint(p, at, at + 0.7))
    drawn(POST, show.post)
    wide[0] = 216
    drawn(TALL, show.tall)
    assert not out


def test_space_makes_bit_jump() -> None:
    show = game.Game(demo.week())
    at = show.stops[1]
    still = drawn(STAGE, lambda p: show.paint(p, at, at + 5.3))
    assert not show.key("n", at + 5)
    assert show.key("space", at + 5)
    assert drawn(STAGE, lambda p: show.paint(p, at, at + 5.3)) != still
    after = game.Game(demo.week())
    assert drawn(STAGE, lambda p: show.paint(p, at, at + 9)) == drawn(STAGE, lambda p: after.paint(p, at, at + 9))


def test_letters() -> None:
    assert pixels.plain("Ünlü – Şöhret…") == "Unlu - Sohret..."
    assert pixels.plain("日本") == ""
    assert pixels.cut("a very long name", 40) and pixels.wide(pixels.cut("a very long name", 40)) <= 40
    assert [game.short(n) for n in (0, 950, 1400, 62_400_000, 900e6, 1.2e9)] == ["0", "950", "1k", "62.4M", "900M", "1.2B"]


@pytest.mark.parametrize("name", list(demo.STORIES))
def test_the_light_stays_on_from_scene_to_scene(name: str) -> None:
    """The picture runs on to the next scene: never dark, no jump where it begins or ends, and one Bit all the way."""
    show = game.Game(demo.STORIES[name]())
    bits = []
    real = game.bit.draw

    def small(at: float) -> QImage:
        return drawn(STAGE, lambda p: show.paint(p, at, at + 2)).scaled(80, 45)

    def unlike(a: QImage, b: QImage) -> float:
        far = sum(abs(a.pixelColor(x, y).lightness() - b.pixelColor(x, y).lightness()) > 60 for x in range(80) for y in range(45))
        return far / 3600
    game.bit.draw = lambda *args, **more: (bits.append(args[1]), real(*args, **more))
    try:
        for scene, start, after in zip(show.scenes, show.starts[1:], show.scenes[1:]):
            if after.joins:
                continue
            for u in (0.2, 0.5, 0.8):
                bits.clear()
                image = small(start - game.CHANGE * (1 - u))
                dark = sum(image.pixelColor(x, y).name() == pixels.DARK for x in range(80) for y in range(45)) / 3600
                assert dark < 0.12 and len(bits) == 1 and 0 < bits[0] < game.W, (type(scene).__name__, u)
            assert unlike(small(start - 0.002), small(start + 0.002)) < 0.02, type(after).__name__
            assert unlike(small(start - game.CHANGE - 0.002), small(start - game.CHANGE + 0.002)) < 0.02, type(scene).__name__
    finally:
        game.bit.draw = real


def test_each_day_has_a_ground_of_its_own() -> None:
    show = game.Game(demo.week())
    assert len(set(show.kinds)) == 7 and show.kinds[2] == "meadow"  # Sunday, the quietest
    assert len(set(game.Game(demo.month()).kinds)) == 4
    assert grounds.kinds([0, 5, 0]) == ["blossom", "meadow", "sand"] and grounds.kinds([]) == []
    tops = [bytes(grounds.top(kind).constBits()) for kind in grounds.TOPS]
    assert len(set(tops)) == len(tops) == len(grounds.KINDS)  # the bricks keep the edge they had
    grains = [bytes(grounds.grain(kind).constBits()) for kind in ("meadow", *grounds.KINDS)]
    assert len(set(grains)) == 7 and all(any(one) for one in grains)


def test_what_grows_can_be_drawn_and_none_floats_over_the_hole() -> None:
    assert set(grounds.GROWS) == {"meadow", *grounds.KINDS}
    for names in grounds.GROWS.values():
        for name in names:
            assert set("".join(grounds.THINGS[name])) <= {".", *grounds.INKS} and len({len(row) for row in grounds.THINGS[name]}) == 1, name
    world = game.Game(demo.week()).world
    assert world.hole and world.things
    assert not [x for x, _ in world.things if world.hole[0] - 9 < x < world.hole[1] + 9]


def test_what_a_number_means_is_written_large(monkeypatch: pytest.MonkeyPatch) -> None:
    said = []
    real = game.write
    monkeypatch.setattr(game, "write", lambda p, x, y, words, s=1, *more, **named: (said.append((words, s)), real(p, x, y, words, s, *more, **named)))
    show = game.Game(demo.week())
    for stop in show.stops:
        drawn(STAGE, lambda p, stop=stop: show.paint(p, stop, stop))
    for words in ("sessions", "messages to each other", "between just these two", "questions you", "at once."):
        assert any(words in one and s == 2 for one, s in said), words
