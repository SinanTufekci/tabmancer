"""A message that comes while the Preview shows its team (lanemail): it runs along its row once and leaves its arrow, and
what is read there is never covered nor late. Skipped without the desktop extra."""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QScrollArea

from tabmancer import teams
from tabmancer.desktop import history, lanemail, look, teamgraph

look.fonts_for_offscreen()
T0 = datetime(2026, 12, 27, 14, 0)
COLOURS = {"lead": "#4db6ac", "api": "#5aa9e6", "ui": "#c08cf0", "docs": "#e07a9a", teams.YOU: look.TEXT}
WORDS = {"plain": "Write down how it is used", "question": "Which colour for the button?", "done": "Done: it is ready",
         "trouble": "2 tests failed, the page is broken"}


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


def told(minute: int, a: str, b: str, words: str = "On it", **more) -> teams.Message:
    return teams.Message(T0 + timedelta(minutes=minute), a, b, words, **more)


OLD = [told(0, "lead", "api", "Take the page"), told(1, "api", "lead")]


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def shown(qapp: QApplication) -> Iterator[Callable[..., history.History]]:
    made = []

    def make(said: list[teams.Message] = OLD, me: str | None = None) -> history.History:
        one = history.History()
        one.lanes.mail.now = one.clock = Clock()
        one.resize(420, 500)
        one.show()
        made.append(one)
        qapp.processEvents()
        one.set("shop", said, COLOURS, T0, me=me)
        qapp.processEvents()
        return one
    yield make
    for one in made:
        one.close()
        one.deleteLater()
    qapp.processEvents()


def picture(one: history.History) -> QImage:
    return one.lanes.grab().toImage()


def run(one: history.History, seconds: float) -> None:
    for _ in range(round(seconds * 60)):
        one.clock.at += 1 / 60
        one.lanes.mail.step()


def test_what_was_said_before_stands_and_a_new_one_goes_once(shown):
    one = shown()
    assert not one.lanes.mail.going and not one.lanes.mail.frames.isActive()
    said = [*OLD, told(2, "lead", "docs", WORDS["plain"])]
    one.set("shop", said, COLOURS, T0)
    assert [c.message for c in one.lanes.mail.going] == [said[-1]] and one.lanes.mail.frames.isActive()
    one.set("shop", said, COLOURS, T0)  # read again
    assert len(one.lanes.mail.going) == 1
    run(one, 4)
    assert not one.lanes.mail.going and not one.lanes.mail.frames.isActive()
    still = shown(said)
    assert picture(one) == picture(still)  # as if it had always stood there


@pytest.mark.parametrize("words", list(WORDS.values()))
def test_its_arrow_grows_behind_it_and_never_back(shown, words):
    one = shown()
    said = [*OLD, told(2, "docs", "lead", words)]
    one.set("shop", said, COLOURS, T0)
    x, (to,), _ = one.lanes.ends_of(said[-1])
    far = [x]
    for _ in range(200):
        run(one, 1 / 60)
        part = one.lanes.mail.drawn(said[-1])
        if part is None:
            break
        far.append(part.get(False, x))
    assert one.lanes.mail.drawn(said[-1]) is None
    assert far == sorted(far, reverse=True) and to <= far[-1] < x


@pytest.mark.parametrize("b", ["docs", "*"])
def test_the_words_are_there_at_once_and_nothing_is_over_them(shown, monkeypatch, b):
    one = shown()
    order = []
    draw, words = one.lanes.mail.draw, QPainter.drawText
    monkeypatch.setattr(one.lanes.mail, "draw", lambda p: order.append("squares") or draw(p))
    monkeypatch.setattr(QPainter, "drawText", lambda p, *args: order.append(args[-1]) or words(p, *args))
    one.set("shop", [*OLD, told(2, "lead", b, WORDS["plain"])], COLOURS, T0)
    for _ in range(12):
        run(one, 0.1)
        order.clear()
        picture(one)
        assert order[0] == "squares" and order.count("squares") == 1 and WORDS["plain"] in order and "docs" in order


def test_it_moves_down_with_its_row(shown):
    one = shown()
    first, then = told(2, "lead", "docs", WORDS["plain"]), told(3, "api", "ui", "And this")
    one.set("shop", [*OLD, first], COLOURS, T0)
    run(one, 0.5)
    mail = one.lanes.mail
    high = mail.squares(mail.going[0], one.clock.at)[0].boxes[0][1]
    one.set("shop", [*OLD, first, then], COLOURS, T0)
    rows = [row.top for row in one.lanes.layout_for(one.lanes.width()).rows]
    assert mail.squares(mail.going[0], one.clock.at)[0].boxes[0][1] - high == pytest.approx(rows[1] - rows[0], abs=1.5)
    assert mail.going[1].start > mail.going[0].start


def test_older_ones_another_team_and_another_member_stand(shown):
    many = [told(k, "lead", "api", f"step {k}") for k in range(50)]
    one = shown(many)
    assert one.more(T0) and not one.lanes.mail.going  # scrolled to: 20 more
    one.set("blog", OLD, COLOURS, T0)
    assert not one.lanes.mail.going
    one.set("blog", OLD, COLOURS, T0, me="api")
    assert not one.lanes.mail.going


def test_the_first_message_of_all_goes_too(shown):
    one = shown([])
    one.set("shop", OLD[:1], COLOURS, T0)
    QApplication.processEvents()
    one.set("shop", OLD, COLOURS, T0)
    assert [c.message for c in one.lanes.mail.going] == [OLD[1]]


def test_of_many_at_once_the_newest_go(shown):
    one = shown()
    new = [told(2 + k, "lead", "api", f"step {k}") for k in range(9)]
    one.set("shop", [*OLD, *new], COLOURS, T0)
    assert [c.message for c in one.lanes.mail.going] == new[-lanemail.MOST:]


@pytest.mark.parametrize("mode", ["calm", "off"])
def test_none_goes_with_motion_reduced(shown, mode):
    one = shown()
    teamgraph.save_motion(mode)
    said = [*OLD, told(2, "lead", "docs")]
    one.set("shop", said, COLOURS, T0)
    assert not one.lanes.mail.going and one.lanes.mail.drawn(said[-1]) is None


def test_none_goes_out_of_sight(shown, qapp):
    one = shown()
    one.hide()
    one.set("shop", [*OLD, told(2, "lead", "docs")], COLOURS, T0)
    assert not one.lanes.mail.going
    one.show()
    one.set("shop", [*OLD, told(2, "lead", "docs"), told(3, "docs", "lead")], COLOURS, T0)
    assert len(one.lanes.mail.going) == 1
    one.hide()
    assert not one.lanes.mail.going and not one.lanes.mail.frames.isActive()


def test_none_goes_in_a_row_scrolled_away(shown, qapp):
    many = [told(k, "lead", "api", f"step {k}") for k in range(20)]
    one = shown(many)
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setWidget(one)
    area.resize(420, 200)
    area.show()
    qapp.processEvents()
    area.verticalScrollBar().setValue(300)
    qapp.processEvents()
    one.set("shop", [*many, told(30, "lead", "docs")], COLOURS, T0)
    run(one, 0.1)
    assert not one.lanes.mail.going
    area.takeWidget()
    area.close()
    area.deleteLater()


def test_to_everyone_it_goes_both_ways_and_marks_each_lane(shown):
    one = shown()
    said = [*OLD, told(2, "api", "*", "The price is in cents")]
    one.set("shop", said, COLOURS, T0)
    run(one, 0.3)
    coming = one.lanes.mail.going[0]
    assert len(coming.flows) == 2 and set(coming.reach) == {True, False}
    run(one, 4)
    assert picture(one) == picture(shown(said))
