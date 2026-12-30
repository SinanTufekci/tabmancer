"""W in the window (desktop/wrapped.py) and what is taken from it (desktop/shows/pictures.py): the film goes from stop to
stop by clicks and keys; what is new plays, the week and then the month, and the page when nothing is; names; words where there is no show; the picture, the film
and the places it is shared at. A tiny show stands in for the real ones. Offscreen, with a clock and a teller of its own;
nothing is opened, posted or saved outside tmp, and the clipboard is the offscreen platform's. Skipped without the desktop
extra (pip install "tabmancer[desktop]")."""

from __future__ import annotations

import importlib
import os
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import date
from io import BytesIO
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QScreen
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog
from shiboken6 import isValid

from tabmancer import card, cli, share, wrapdays, wrapstory, wraptell
from tabmancer.desktop import look, wrapped
from tabmancer.desktop.shows import POST, STAGE, TALL, demo, pictures, waiting
from tabmancer.wrapstory import MONTH, SHOWS, WEEK, Story

TODAY = date(2026, 12, 25)
Key = Qt.Key


class Tiny:
    """Three scenes, each one colour; its picture is green, red with names in it."""

    stops = (0.3, 0.6, 0.9)
    colours = ("#ff0000", "#00ff00", "#0000ff")

    def __init__(self, story: Story) -> None:
        self.story, self.keys, self.readied = story, [], []

    def paint(self, p: QPainter, at: float, now: float) -> None:
        p.fillRect(0, 0, *STAGE, QColor(self.colours[min(2, sum(at > stop for stop in self.stops))]))
        p.fillRect(0, 0, 100 + round(now * 100) % 1000, 40, QColor("#ffffff"))

    def post(self, p: QPainter) -> None:
        p.fillRect(0, 0, *POST, QColor("#ff0000" if self.story.names else "#00ff00"))

    def tall(self, p: QPainter) -> None:
        p.fillRect(0, 0, *TALL, QColor("#ff0000" if self.story.names else "#00ff00"))


class Jumps(Tiny):
    def key(self, name: str, now: float) -> None:
        self.keys.append(name)

    def ahead(self, scene: int) -> None:
        self.readied.append(scene)


class Later:
    """Work that is done when the test says so."""

    def __init__(self) -> None:
        self.waits: list[tuple[Callable, Callable]] = []

    def run(self, work: Callable, then: Callable) -> None:
        self.waits.append((work, then))

    def go(self, which: int = 0) -> None:
        work, then = self.waits.pop(which)
        then(work())


class Window:
    """The dialog, its clock and its teller."""

    def __init__(self, show: type[Tiny] = Tiny, stories: dict[str, Story | Exception] | None = None, **more: object) -> None:
        self.clock, self.made, self.told, self.worker = 0.0, [], [], Later()
        self.stories = stories or {WEEK: demo.week(), MONTH: demo.month()}

        def tell(last: date, period: str) -> Story:
            self.told.append((last, period))
            if isinstance(story := self.stories[period], Exception):
                raise story
            return story

        def made(key: str) -> Callable[[Story], Tiny]:
            self.made.append(key)
            return show

        self.dialog = wrapped.WrappedDialog(None, tell, "#4db6ac", today=TODAY, worker=self.worker, made=made, **more)
        self.stage = self.dialog.stage
        self.stage.clock = lambda: self.clock
        self.stage.last = 0.0

    def open(self) -> Window:
        self.dialog.show()
        self.worker.go()
        return self

    def runs(self, seconds: float) -> None:
        for _ in range(round(seconds / 0.02)):
            self.clock += 0.02
            self.stage.tick()

    def rest(self) -> None:
        self.runs(0.4)
        assert self.stage.rests()

    def key(self, key: Qt.Key | str) -> None:
        QTest.keyClick(self.dialog, key)

    def click(self) -> None:
        QTest.mouseClick(self.stage, Qt.MouseButton.LeftButton)


@pytest.fixture(scope="module", autouse=True)
def app() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    look.fonts_for_offscreen()
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture(autouse=True)
def alone(tmp_path: Path, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """Nothing told or watched before; Downloads is tmp, and nothing else is kept there; the pages and folders that would be opened, in a list."""
    opened: list[object] = []
    monkeypatch.setattr(wrapped, "SAID", {})
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path_factory.mktemp("config")))
    monkeypatch.setattr(card, "downloads", lambda: tmp_path)
    monkeypatch.setattr(share, "open_page", opened.append)
    monkeypatch.setattr(share, "reveal", opened.append)
    return opened


@pytest.fixture
def window() -> Iterator[Callable[..., Window]]:
    made: list[Window] = []

    def one(*a: object, **k: object) -> Window:
        made.append(Window(*a, **k))
        return made[-1]
    yield one
    for each in made:
        if isValid(each.dialog):  # closed by the test, and events run since: gone
            each.dialog.close()


def says(dialog: wrapped.WrappedDialog) -> str:
    """What it says, beside the buttons or over the show's foot: as there is room."""
    return dialog.note.text() + dialog.strip.text()


def colour(image: QImage, x: int, y: int) -> str:
    return image.pixelColor(x, y).name()


# --- the film --------------------------------------------------------------------------------------------------------


def test_it_plays_to_a_stop_and_a_click_moves_it_on(window: Callable[..., Window]) -> None:
    w = window().open()
    stage, hint = w.stage, w.dialog.hint
    assert stage.scene == 0 and not stage.rests() and wrapped.GO_ON not in hint.text()
    w.runs(2.0)
    assert stage.at == 0.3 and stage.scene == 0 and stage.now > 1.9  # it stands, and lives on
    assert wrapped.GO_ON in hint.text()
    w.click()
    assert stage.scene == 1 and not stage.rests()
    w.rest()
    w.click()
    w.rest()
    assert stage.ended() and stage.at == 0.9 and "The end" in hint.text()
    w.click()
    assert stage.scene == 2 and stage.ended()


@pytest.mark.parametrize("key", [Key.Key_Space, Key.Key_Return, Key.Key_Enter, Key.Key_Right])
def test_keys_move_it_on_too(window: Callable[..., Window], key: Qt.Key) -> None:
    w = window().open()
    w.rest()
    w.key(key)
    assert w.stage.scene == 1


def test_a_click_while_it_plays_hurries_it_to_its_stop(window: Callable[..., Window]) -> None:
    w = window().open()
    w.click()
    assert w.stage.rush and w.stage.scene == 0
    w.runs(0.06)
    assert w.stage.rests() and not w.stage.rush and w.stage.scene == 0
    w.click()
    w.runs(0.06)
    assert not w.stage.rests()  # the next one at its own pace


def test_back_and_again(window: Callable[..., Window]) -> None:
    w = window().open()
    w.rest()
    w.click()
    w.rest()
    w.key(Key.Key_Left)
    assert (w.stage.scene, w.stage.at) == (0, 0.0)
    w.key(Key.Key_Left)
    assert w.stage.scene == 0
    w.stage.go(2)
    assert w.stage.at == 0.6
    w.key("r")
    assert (w.stage.scene, w.stage.at) == (0, 0.0)


def test_a_thread_held_up_does_not_make_it_leap(window: Callable[..., Window]) -> None:
    w = window().open()
    w.clock += 9.0
    w.stage.tick()
    assert w.stage.at == pytest.approx(wrapped.LONGEST)


def test_a_show_with_a_key_gets_space_while_it_plays(window: Callable[..., Window]) -> None:
    w = window(Jumps).open()
    w.key(Key.Key_Space)
    assert w.stage.play.keys == ["space"] and not w.stage.rush
    w.rest()
    w.key(Key.Key_Space)
    assert w.stage.play.keys == ["space"] and w.stage.scene == 1


def test_what_the_next_scene_needs_is_asked_for_at_rest(window: Callable[..., Window]) -> None:
    w = window(Jumps).open()
    w.rest()
    for _ in range(100):  # 120 ms after it rests; a busy machine is later
        if w.stage.play.readied:
            break
        QTest.qWait(50)
    assert w.stage.play.readied == [1]


def test_the_bars_fill_up_and_take_you_to_a_scene(window: Callable[..., Window]) -> None:
    w = window().open()
    bars = w.dialog.scenes
    assert bars.isVisible() and bars.count() == 3
    w.rest()
    w.click()
    w.runs(0.14)
    seen, step = bars.grab().toImage(), bars.WIDE + bars.GAP
    lit = [colour(seen, x, 7) == QColor(look.TEXT).name() for x in (bars.WIDE - 2, step + 3, step + bars.WIDE - 2, 2 * step + 3)]
    assert lit == [True, True, False, False]
    QTest.mouseClick(bars, Qt.MouseButton.LeftButton, pos=QPoint(2 * step + 4, 7))
    assert w.stage.scene == 2


def test_the_show_is_drawn_whole_in_a_window_of_another_shape(window: Callable[..., Window]) -> None:
    w = window().open()
    w.stage.resize(1000, 900)
    seen = w.stage.grab().toImage()
    assert colour(seen, 500, 450) == "#ff0000"
    assert colour(seen, 500, 5) == colour(seen, 500, 895) == QColor(look.GROUND).name()


def test_motion_off_goes_from_stop_to_stop(window: Callable[..., Window]) -> None:
    w = window(still=True).open()
    assert w.stage.at == 0.3 and w.stage.rests() and not w.stage.timer.isActive()
    w.click()
    assert (w.stage.scene, w.stage.at) == (1, 0.6) and not w.stage.timer.isActive()
    w.key(Key.Key_Left)
    assert w.stage.at == 0.3


def test_hidden_it_costs_nothing(window: Callable[..., Window]) -> None:
    w = window().open()
    assert w.stage.timer.isActive()
    w.dialog.hide()
    assert not w.stage.timer.isActive()


# --- what is told ----------------------------------------------------------------------------------------------------


LAST = date(2026, 12, 24)
MONTHLY = date(2026, 11, 28)  # chosen then, the week that ended on LAST is the fourth


def to_the_end(w: Window) -> None:
    w.rest()
    for _ in Tiny.stops[1:]:
        w.click()
        w.rest()
    assert w.stage.ended()


def test_the_week_plays_and_whose_turn_it_is(window: Callable[..., Window]) -> None:
    w = window().open()
    assert w.told == [(LAST, WEEK)] and w.dialog.show_key == wrapstory.turn(LAST) == w.made[-1]
    assert "18 – 24 December 2026" in w.dialog.heading.text()
    for key in "12t":  # nothing chooses the show, or the time
        w.key(key)
    assert len(w.made) == len(w.told) == 1
    assert wrapdays.show_of(LAST) == w.made[0]
    following = SHOWS[(SHOWS.index(w.made[0]) + 1) % len(SHOWS)]
    assert wrapdays.show_of(date(2026, 12, 31)) == following


def test_seen_to_its_last_scene_but_one_it_is_watched_and_closed_earlier_it_is_new(window: Callable[..., Window]) -> None:
    w = window().open()
    w.rest()
    w.dialog.close()
    assert wrapdays.fresh(TODAY) == [WEEK]
    w = window()  # told before
    w.dialog.show()
    w.rest()
    w.click()
    assert wrapdays.fresh(TODAY) == [WEEK]
    w.rest()  # at the end of the last but one
    assert wrapdays.fresh(TODAY) == [] and wrapdays.seen(LAST) == TODAY


def test_nothing_new_is_said_and_the_last_one_plays_again_in_the_same_show(window: Callable[..., Window]) -> None:
    w = window().open()
    to_the_end(w)
    w.dialog.close()
    w = window()
    w.dialog.show()
    assert w.stage.play is None and w.stage.mood == waiting.WATCHED and w.stage.words == "No new Wrapped"
    assert w.stage.more == "You watched your week today. The next one comes on Friday, 1 January."
    assert w.stage.sign == "IN 7 DAYS" and not w.worker.waits
    assert w.dialog.page.isVisible() and not w.dialog.foot.isVisible() and not w.dialog.month_again_button.isVisible()
    size = w.stage.size()
    for key in ("s", "c", "v", "p", "n"):
        w.key(key)
    assert w.dialog.filming is None and not w.dialog.names
    w.dialog.again_button.click()
    assert w.stage.play is not None and w.made == [wrapstory.turn(LAST)] and w.stage.size() == size
    assert w.dialog.foot.isVisible() and not w.dialog.page.isVisible()


def test_the_month_comes_after_its_fourth_week_and_can_be_seen_again(window: Callable[..., Window]) -> None:
    wrapdays.choose(4, MONTHLY)
    w = window().open()
    assert w.told == [(LAST, WEEK)] and not w.dialog.month_button.isVisible()
    to_the_end(w)
    assert w.dialog.month_button.isVisible() and wrapdays.fresh(TODAY) == [MONTH]
    assert w.dialog.share_button.styleSheet() == look.button_qss()  # one filled button: the month
    w.click()  # on from the week's end
    assert w.stage.words == wrapped.READING[MONTH]
    w.worker.go()
    assert w.told[-1] == (LAST, MONTH) and w.stage.play.story.period == MONTH and w.made[0] != w.made[1]
    to_the_end(w)
    assert not w.dialog.month_button.isVisible() and wrapdays.fresh(TODAY) == []
    assert w.dialog.share_button.styleSheet() == look.button_qss("primary", w.dialog.accent)
    w.click()  # nothing after it
    assert w.stage.ended() and len(w.told) == 2
    shown = w.made[1]
    w.dialog.close()
    w = window()
    w.dialog.show()
    w.dialog.month_again_button.click()
    assert w.stage.play.story.period == MONTH and w.made == [shown]


def test_the_month_alone_where_its_week_was_seen(window: Callable[..., Window]) -> None:
    wrapdays.choose(4, MONTHLY)
    wrapdays.watched(LAST, WEEK, TODAY)
    w = window().open()
    assert w.told == [(LAST, MONTH)] and "month" in w.dialog.heading.text()


def test_a_made_up_world_keeps_nothing(window: Callable[..., Window]) -> None:
    w = window(keep=False).open()
    to_the_end(w)
    assert wrapdays.fresh(TODAY) == [WEEK] and w.dialog.month_button.isVisible()


def test_names_are_off_until_you_turn_them_on_and_the_film_stays_where_it_is(window: Callable[..., Window]) -> None:
    w = window(stories={WEEK: replace(demo.week(), names=True), MONTH: demo.month()}).open()
    assert w.stage.play.story.names is False  # whatever the teller said
    w.rest()
    w.click()
    w.key("n")
    assert w.stage.play.story.names is True and w.stage.scene == 1
    w.dialog.names_button.click()
    assert w.stage.play.story.names is False


def test_while_it_reads_a_click_does_nothing_and_nothing_is_told_twice(window: Callable[..., Window]) -> None:
    w = window(first_time=True)
    w.dialog.show()
    assert (w.stage.words, w.stage.more, w.stage.mood) == (wrapped.READING[WEEK], wrapped.FIRST_TIME, waiting.READING)
    w.click()
    for key in (Key.Key_Space, Key.Key_Left, "t", "n", "s", "a", "c", "v", "p"):
        w.key(key)
    assert w.stage.play is None and w.dialog.filming is None and not w.dialog.names and not w.made
    assert not w.dialog.save_button.isEnabled() and not w.dialog.share_button.isEnabled() and not w.dialog.scenes.isVisible()
    w.dialog.take(WEEK)
    assert len(w.worker.waits) == 1
    w.worker.go()
    assert w.stage.play is not None and w.dialog.save_button.isEnabled()


def test_a_week_that_comes_after_the_month_was_asked_for(window: Callable[..., Window]) -> None:
    w = window()
    w.dialog.show()
    w.dialog.take(MONTH)
    w.worker.go(0)
    assert w.stage.play is None and w.stage.words == wrapped.READING[MONTH]
    w.worker.go(0)
    assert w.stage.play.story.period == MONTH
    w.dialog.take(WEEK)
    assert w.stage.play.story.period == WEEK and len(w.told) == 2


def test_nothing_ran_and_not_read(window: Callable[..., Window]) -> None:
    w = window(stories={WEEK: replace(demo.week(), sessions=0, cast=()), MONTH: OSError("no such disk")}).open()
    assert (w.stage.words, w.stage.mood) == (wrapped.EMPTY[WEEK], waiting.EMPTY)
    assert w.stage.more == "The next one comes on Friday, 1 January."
    assert w.stage.play is None and not w.dialog.save_button.isEnabled()
    assert wrapdays.fresh(TODAY) == []  # nothing to come back for
    w.dialog.take(MONTH)
    w.worker.go()
    assert (w.stage.words, w.stage.mood) == (wrapped.FAILED, waiting.FAILED)
    assert w.stage.more == "OSError: no such disk. R tries again."
    w.stories[MONTH] = demo.month()
    w.key("r")
    w.worker.go()
    assert w.stage.play.story.period == MONTH


# --- the picture -----------------------------------------------------------------------------------------------------


def test_saved_pictures_have_no_names_unless_they_are_on(window: Callable[..., Window], tmp_path: Path) -> None:
    w = window().open()
    show = w.dialog.show_key
    w.key("s")
    w.key("a")
    wide, tall = tmp_path / f"tabmancer-wrapped-2026-12-24-{show}.png", tmp_path / f"tabmancer-wrapped-2026-12-24-{show}-tall.png"
    assert wide.name in says(w.dialog) or tall.name in says(w.dialog)
    for path, size in ((wide, POST), (tall, TALL)):
        image = QImage(str(path))
        assert image.size().toTuple() == size and colour(image, 50, 50) == "#00ff00"
    w.key("n")
    w.key("s")
    assert colour(QImage(str(wide)), 50, 50) == "#ff0000"


def test_a_picture_leaves_the_film_where_it_is(window: Callable[..., Window]) -> None:
    w = window().open()
    w.rest()
    w.click()
    play = w.stage.play
    w.key("s")
    assert w.stage.play is play and w.stage.scene == 1


def test_copied(window: Callable[..., Window]) -> None:
    w = window().open()
    QApplication.clipboard().clear()
    w.key("c")
    image = QApplication.clipboard().image()
    assert image.size().toTuple() == POST and colour(image, 9, 9) == "#00ff00" and "Copied" in says(w.dialog)


def test_a_disk_that_takes_nothing_is_said(window: Callable[..., Window], monkeypatch: pytest.MonkeyPatch, alone: list[object]) -> None:
    def full(*_: object) -> Path:
        raise OSError("no room left")
    monkeypatch.setattr(card, "save_data", full)
    w = window().open()
    w.key("s")
    assert "not saved" in says(w.dialog) and "no room left" in says(w.dialog)
    w.dialog.note.setText("")
    w.dialog.share_to("x")
    assert "not saved" in says(w.dialog) and not alone


def test_a_disk_that_is_full_half_way_leaves_the_picture_saved_before(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = card.save_data(b"the first", "a.png", tmp_path)
    write = Path.write_bytes

    def full(self: Path, data: bytes) -> int:
        write(self, data[:3])
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(Path, "write_bytes", full)
    with pytest.raises(OSError, match="No space"):
        card.save_data(b"the second", "a.png", tmp_path)
    assert list(tmp_path.iterdir()) == [before] and before.read_bytes() == b"the first"


def test_the_places_it_is_shared_at(window: Callable[..., Window], alone: list[object], tmp_path: Path) -> None:
    w = window().open()
    menu = w.dialog.share_menu()
    said = " ".join(action.text() for action in menu.actions())
    assert all(place.label in said for place in share.PLACES)
    menu.deleteLater()
    for place in share.PLACES:
        alone.clear()
        w.dialog.share_to(place.key)
        size = TALL if place.shape == "story" else POST
        copied = QApplication.clipboard().image()
        assert copied.size().toTuple() == size and colour(copied, 9, 9) == "#00ff00", place.label
        assert str(alone[0]).startswith(place.page.split("?")[0]) and place.label in says(w.dialog)
    assert len(list(tmp_path.glob("*.png"))) == 2  # one wide, one tall
    alone.clear()
    w.dialog.share_to("w")
    assert QApplication.clipboard().text() == wrapstory.post(demo.week()) and not alone


def test_a_posts_words_are_short_and_name_nobody() -> None:
    for tell in demo.STORIES.values():
        story = tell()
        words = wrapstory.post(replace(story, names=True))
        assert len(words) <= 280
        assert not any(name in words.split() for name in [f.name for f in story.cast] + [c.name for c in story.crews] if name)


def test_the_command_line_saves_it_or_says_why_not(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "xcb")  # as set for a desktop: without a screen Qt would end the program
    monkeypatch.setattr(wraptell, "told", lambda *_, **__: demo.week())
    cli.save_show("card", str(tmp_path / "mine.png"))
    assert QImage(str(tmp_path / "mine.png")).size().toTuple() == POST and os.environ["QT_QPA_PLATFORM"] == "offscreen"
    assert "The Comeback Kid" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="The picture was not saved"):
        cli.save_show("card", str(tmp_path / "no such folder" / "mine.png"))


# --- the film taken with you -----------------------------------------------------------------------------------------


class Ffmpeg:
    """Takes the frames and writes a file."""

    runs: list[Ffmpeg]
    fails = False

    def __init__(self, args: list[str], **_: object) -> None:
        self.args, self.returncode, self.killed, self.bytes = args, None, False, 0
        self.stdin = self
        self.runs.append(self)

    def write(self, data: bytes) -> None:
        self.bytes += len(data)

    def close(self) -> None:
        self.returncode = 1 if self.fails else 0
        Path(self.args[-1]).write_bytes(b"film")

    def wait(self, _: float = 0) -> int | None:
        return self.returncode

    def kill(self) -> None:
        self.killed = True


@pytest.fixture
def ffmpeg(monkeypatch: pytest.MonkeyPatch) -> type[Ffmpeg]:
    kind = type("One", (Ffmpeg,), {"runs": []})
    monkeypatch.setattr(pictures.shutil, "which", lambda _: "ffmpeg")
    monkeypatch.setattr(pictures.subprocess, "Popen", kind)
    monkeypatch.setattr(pictures, "HOLD", 0.1)
    monkeypatch.setattr(pictures, "LAST", 0.2)
    return kind


@pytest.fixture
def held(ffmpeg: type[Ffmpeg], monkeypatch: pytest.MonkeyPatch) -> Iterator[threading.Event]:
    """ffmpeg takes nothing till this is set: for a test that does something while the film is being made. Its film is
    40 frames, and on a slow runner all of it was made within a wait of 20 ms (CI, 2026-12-30)."""
    go = threading.Event()
    monkeypatch.setattr(ffmpeg, "write", lambda self, data: go.wait(30))
    yield go
    go.set()


def until(done: Callable[[], bool]) -> None:
    end = time.monotonic() + 20
    while not done() and time.monotonic() < end:
        QTest.qWait(10)
    assert done()


def test_the_films_clocks() -> None:
    frames = list(pictures.clocks(Tiny(demo.week()), 30))
    ats, nows = zip(*frames, strict=True)
    assert list(ats) == sorted(ats) and all(b > a for a, b in pairwise(nows))
    assert [ats.count(stop) for stop in Tiny.stops[:2]] == [round(pictures.HOLD * 30) + 1] * 2
    assert ats[-1] == 0.9 and nows[-1] == pytest.approx(0.9 + 2 * pictures.HOLD + pictures.LAST, abs=0.15)


def test_the_whole_film_with_ffmpeg(window: Callable[..., Window], ffmpeg: type[Ffmpeg], tmp_path: Path, alone: list[object]) -> None:
    w = window().open()
    w.key("v")
    first = w.dialog.filming
    w.key("v")  # one at a time
    assert w.dialog.filming is first and len(first.frames) > 27
    until(lambda: w.dialog.filming is None)
    assert len(ffmpeg.runs) == 1 and ffmpeg.runs[0].bytes == len(first.frames) * STAGE[0] * STAGE[1] * 4
    path = tmp_path / f"tabmancer-wrapped-2026-12-24-{w.dialog.show_key}.mp4"
    assert path.is_file() and alone == [path] and path.name in says(w.dialog)
    assert first.show_.story.names is False
    w.key("v")  # and another after it
    assert w.dialog.filming is not None


def test_a_film_ffmpeg_could_not_write(window: Callable[..., Window], ffmpeg: type[Ffmpeg], tmp_path: Path, alone: list[object]) -> None:
    ffmpeg.fails = True
    w = window().open()
    w.key("v")
    until(lambda: w.dialog.filming is None)
    assert "not made" in says(w.dialog) and not list(tmp_path.iterdir()) and not alone


def test_an_ffmpeg_that_dies_on_the_way(window: Callable[..., Window], ffmpeg: type[Ffmpeg], monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(self: Ffmpeg, data: bytes) -> None:
        raise BrokenPipeError("gone")
    monkeypatch.setattr(ffmpeg, "write", broken)
    w = window().open()
    w.key("v")
    until(lambda: w.dialog.filming is None)
    assert ffmpeg.runs[0].killed and "ffmpeg could not write it" in says(w.dialog) and "gone" not in says(w.dialog)


def test_a_full_disk_is_named(window: Callable[..., Window], ffmpeg: type[Ffmpeg], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ffmpeg.fails = True
    monkeypatch.setattr(pictures.shutil, "disk_usage", lambda _: SimpleNamespace(free=4096))
    w = window().open()
    w.key("v")
    until(lambda: w.dialog.filming is None)
    assert "the disk is full" in says(w.dialog) and not list(tmp_path.iterdir())


def test_a_slow_ffmpeg_does_not_keep_the_window_at_work(window: Callable[..., Window], held: threading.Event, monkeypatch: pytest.MonkeyPatch) -> None:
    w = window().open()
    turns, words, draw, say = [], [], pictures.Filming.draw, w.dialog.say
    monkeypatch.setattr(pictures.Filming, "draw", lambda self: (turns.append(1), draw(self)))
    monkeypatch.setattr(w.dialog, "say", lambda note: (words.append(note.words), say(note)))
    w.key("v")
    QTest.qWait(700)
    until(lambda: w.dialog.filming.ready.qsize() > 6)  # its turns may come late
    assert len(turns) < 100  # it ran 25,000 times a second
    assert len(words) == len(set(words))  # each percent once


def test_a_frame_that_cannot_be_drawn_is_said_and_ends_the_film_alone(
        window: Callable[..., Window], ffmpeg: type[Ffmpeg], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    w = window().open()

    def broken(self: Tiny, p: QPainter, at: float, now: float) -> None:
        raise KeyError("a colour")  # its painter still at work: Qt ended the whole program here
    w.key("v")
    monkeypatch.setattr(Tiny, "paint", broken)
    until(lambda: w.dialog.filming is None)
    assert "KeyError" in says(w.dialog) and not list(tmp_path.glob("*.mp4"))
    with pytest.raises(KeyError):
        pictures.still(Tiny(demo.week()), 0.1, 0.1)


def test_a_picture_that_cannot_be_drawn_is_said_and_the_film_stays(window: Callable[..., Window], monkeypatch: pytest.MonkeyPatch) -> None:
    w = window().open()
    monkeypatch.setattr(wrapped.errorlog, "log_error", lambda where, error: None)

    def broken(*_: object) -> None:
        raise ValueError("no colour")
    monkeypatch.setattr(Tiny, "post", broken)
    for key in "sc":
        w.key(key)
        assert "no colour" in says(w.dialog)
    assert w.stage.play is not None


@pytest.mark.parametrize("where", ["__init__", "paint"])
def test_a_show_that_cannot_be_drawn_leaves_it_to_the_next_one(
        window: Callable[..., Window], monkeypatch: pytest.MonkeyPatch, where: str) -> None:
    logged: list[str] = []
    monkeypatch.setattr(wrapped.errorlog, "log_error", lambda where, error: logged.append(where))
    real, falls = getattr(Tiny, where), [1]

    def broken(self: Tiny, *a: object) -> None:
        if falls[0] > 0:
            if where == "__init__":
                falls[0] -= 1
            self.bad = True
        if getattr(self, "bad", False):
            falls[0] = 0
            raise ValueError("no colour")
        real(self, *a)
    monkeypatch.setattr(Tiny, where, broken)
    w = window().open()
    QTest.qWait(60)
    until(lambda: isinstance(w.stage.play, Tiny) and logged)  # the next one is put up on a later turn
    assert w.stage.words == "" and len(logged) == 1
    assert w.dialog.show_key == SHOWS[(SHOWS.index(wrapstory.turn(LAST)) + 1) % len(SHOWS)] == wrapdays.show_of(LAST)
    w.dialog.close()

    def never(*_: object) -> None:
        raise ValueError("no colour")
    monkeypatch.setattr(Tiny, where, never)
    w = window()
    w.dialog.show()
    QTest.qWait(100)
    until(lambda: w.stage.words == wrapped.UNSHOWN)  # each show is tried on a turn of its own
    assert (w.stage.words, w.stage.more) == (wrapped.UNSHOWN, "ValueError: no colour")
    assert len(logged) == 1 + len(SHOWS)  # each once, not every frame


def test_tabmancer_ending_in_the_middle_of_a_film_leaves_nothing_of_it(ffmpeg: type[Ffmpeg], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    held = threading.Event()

    def hangs(self: Ffmpeg, data: bytes) -> None:
        Path(self.args[-1]).write_bytes(b"half")
        held.wait(10)
        raise BrokenPipeError("killed")
    monkeypatch.setattr(ffmpeg, "write", hangs)
    monkeypatch.setattr(ffmpeg, "kill", lambda self: held.set())
    ends: list[Callable[[], None]] = []
    monkeypatch.setattr(pictures.atexit, "register", ends.append)
    monkeypatch.setattr(pictures.atexit, "unregister", ends.remove)
    film = pictures.Filming(Tiny(demo.week()), demo.week(), "sky", folder=tmp_path)
    film.start()
    until(lambda: bool(list(tmp_path.iterdir())))
    ends[0](0.3)
    assert not film.thread_.is_alive() and not list(tmp_path.iterdir()) and not ends  # and nothing holds the film any more


def test_a_film_made_before_stays_till_the_new_one_is_there(window: Callable[..., Window], held: threading.Event, tmp_path: Path) -> None:
    w = window().open()
    before = tmp_path / f"tabmancer-wrapped-2026-12-24-{w.dialog.show_key}.mp4"
    before.write_bytes(b"the first")
    w.key("v")
    film = w.dialog.filming
    QTest.qWait(20)
    w.dialog.close()
    held.set()
    film.thread_.join(5)
    assert not film.thread_.is_alive() and list(tmp_path.iterdir()) == [before] and before.read_bytes() == b"the first"


def test_a_film_that_is_open_in_a_player_is_left_and_the_new_one_put_beside_it(
        window: Callable[..., Window], ffmpeg: type[Ffmpeg], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, alone: list[object]) -> None:
    w = window().open()
    before, move = tmp_path / f"tabmancer-wrapped-2026-12-24-{w.dialog.show_key}.mp4", Path.replace

    def held(self: Path, target: Path) -> Path:
        if target == before:
            raise PermissionError("open in a player")
        return move(self, target)
    monkeypatch.setattr(Path, "replace", held)
    w.key("v")
    until(lambda: w.dialog.filming is None)
    assert [path.read_bytes() for path in alone] == [b"film"] and alone != [before] and len(list(tmp_path.iterdir())) == 1


def test_whatever_goes_wrong_with_the_film_is_said(window: Callable[..., Window], ffmpeg: type[Ffmpeg], monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(self: Ffmpeg, data: bytes) -> None:
        raise ValueError("no such thing")
    monkeypatch.setattr(ffmpeg, "write", broken)
    w = window().open()
    w.key("v")
    until(lambda: w.dialog.filming is None)
    assert "no such thing" in w.dialog.note.text()


def test_without_ffmpeg_a_gif_of_how_it_ends(window: Callable[..., Window], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pictures.shutil, "which", lambda _: None)
    monkeypatch.setattr(pictures, "LAST", 0.2)
    monkeypatch.setattr(pictures, "GIF_SCALE", 0.1)
    w = window().open()
    assert any("GIF" in action.text() for action in w.dialog.save_menu().actions())
    w.key("v")
    assert {at > 0.59 for at, _ in w.dialog.filming.frames} == {True}
    until(lambda: w.dialog.filming is None)
    data = (tmp_path / f"tabmancer-wrapped-2026-12-24-{w.dialog.show_key}.gif").read_bytes()
    assert data[:6] == b"GIF89a"
    image = QImage.fromData(data)
    assert image.size().toTuple() == (128, 72)
    assert max(abs(a - b) for a, b in zip(image.pixelColor(100, 60).getRgb()[:3], (0, 255, 0), strict=True)) <= 8  # it sets off from the scene before


def test_a_png_and_its_colours() -> None:
    image = QImage(40, 30, QImage.Format.Format_RGB32)
    image.fill(QColor("#336699"))
    p = QPainter(image)
    p.fillRect(QRect(0, 0, 10, 30), QColor("#ffcc00"))
    p.end()
    assert QImage.fromData(pictures.png(image)).pixelColor(20, 20).name() == "#336699"
    assert BytesIO(pictures.png(image)).read(4) == b"\x89PNG"
    table = pictures.colours([image])
    assert len(table) <= 256 and max(abs(a - b) for a, b in zip(table[0], (0x33, 0x66, 0x99), strict=True)) <= 8


# --- closing ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("key", [Key.Key_Escape, "W", "q"])
def test_closing_gives_the_film_up(window: Callable[..., Window], held: threading.Event, tmp_path: Path, key: Qt.Key | str) -> None:
    w = window().open()
    w.key("v")
    film = w.dialog.filming
    QTest.qWait(20)
    w.key(key)
    assert w.dialog.result() == QDialog.DialogCode.Rejected and film.over.is_set()
    held.set()
    film.thread_.join(5)
    assert not film.thread_.is_alive() and not list(tmp_path.iterdir()) and not w.stage.timer.isActive()


def test_a_long_note_stands_over_the_shows_foot_and_never_widens_the_window(window: Callable[..., Window]) -> None:
    it = window().open()
    dialog = it.dialog
    QApplication.processEvents()
    dialog.resize(dialog.minimumSizeHint().width() + 60, 480)
    wide = dialog.width()
    dialog.say(wrapped.Note("Hm"))
    assert "Hm" in dialog.note.text() and not dialog.strip.isVisible()
    words = "Instagram has no link for a new post: " + "the story card is saved and its folder is open. " * 4
    dialog.say(wrapped.Note(words))
    QApplication.processEvents()
    assert dialog.strip.isVisible() and not dialog.note.text()
    assert dialog.width() == wide and dialog.minimumSizeHint().width() <= wide
    box, strip = dialog.stage.box().toRect(), dialog.strip.geometry()
    assert box.contains(strip) and strip.bottom() == box.bottom()
    dialog.resize(wide + 200, 600)
    assert dialog.strip.width() == dialog.stage.box().toRect().width()
    QTest.mouseClick(dialog.strip, Qt.MouseButton.LeftButton)
    assert not dialog.strip.isVisible() and dialog.stage.scene == 0  # put away, and the film has not gone on
    dialog.say(wrapped.Note(words))
    dialog.stage.go(1)
    assert not dialog.strip.isVisible()


@pytest.mark.parametrize("room", [(1366, 720), (1092, 576), (910, 480), (1920, 1032)])
def test_the_window_opens_inside_the_screen(window: Callable[..., Window], monkeypatch: pytest.MonkeyPatch, room: tuple[int, int]) -> None:
    monkeypatch.setattr(QScreen, "availableSize", lambda self: QSize(*room))
    size = window().dialog.fitting()
    assert size.width() <= room[0] - 16 and size.height() <= room[1] - 40  # its title bar and edges too
    assert size.width() - 28 == 1280 or size.height() > room[1] - 60  # and no smaller than it must be
