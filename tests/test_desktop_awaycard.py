"""The card of your time away (awaycard), by itself over a plain window, with made-up sessions. Skipped without the desktop
extra."""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable, Iterator
from datetime import datetime
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QKeyEvent, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from tabmancer import awaysum
from tabmancer.awaysum import DONE, STUCK, WAITS, Item, Mark, Summary
from tabmancer.desktop import awaycard, look
from tabmancer.desktop.awaycard import AwayCard, Way
from tabmancer.desktop.panelparts import Face

LEFT = datetime(2026, 5, 4, 23, 0).timestamp()
HOUR = 3600.0
NOW = LEFT + 9.2 * HOUR
WAITING = Item(WAITS, ("t1",), "tests", "shop", "shop", "May I run npm test?", NOW - 2 * HOUR)
FINISHED = Item(DONE, ("l1", "a1"), "shop", "shop", "shop", "Checkout takes cards now.", NOW - 5 * HOUR, commits=6)
HALTED = Item(STUCK, ("m1",), "ml-experiments", "ml", "", "At a usage limit until 18:00", NOW - 4 * HOUR)
ALL = Summary(LEFT, NOW, (WAITING, FINISHED, HALTED), 1, 9000.0, NOW)


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def over(qapp: QApplication) -> Iterator[Callable[..., AwayCard]]:
    """The card over a window of this size, open and no longer fresh."""
    windows = []

    def make(told: Summary = ALL, size: tuple[int, int] = (1200, 800), **more) -> AwayCard:
        window = QWidget()
        window.resize(*size)
        window.show()
        windows.append(window)
        more.setdefault("moves", False)
        card = AwayCard(window, told, {item: Face(item.name, tint="#4db6ac") for item in told.items}, {"l1": "#4db6ac"}, "#d97757",
                        now=NOW, **more)
        card.open_up()
        card.since -= 10
        qapp.processEvents()
        return card
    yield make
    for window in windows:
        window.close()
        window.deleteLater()


def strip(*marks: tuple[float, str, str], hours: int = 10) -> SimpleNamespace:
    made = [SimpleNamespace(at=LEFT + at * HOUR, session=sid, name=sid, team="", what=what) for at, sid, what in marks]
    return SimpleNamespace(step=1, columns=tuple(
        SimpleNamespace(start=LEFT + n * HOUR, end=LEFT + (n + 1) * HOUR,
                        marks=tuple(m for m in made if n <= (m.at - LEFT) / HOUR < n + 1)) for n in range(hours)))


def buttons(row: awaycard.Row) -> dict[str, QPushButton]:
    return {one.text(): one for one in row.findChildren(QPushButton) if one.isVisible()}


def test_what_is_said_of_it_in_a_line():
    assert awaycard.under_title(ALL) == "9h 12m · 1 finished · 6 commits"
    assert awaycard.line_of(ALL) == "1 done, 1 waits for you, 1 stuck"
    assert awaycard.line_of(Summary(LEFT, NOW, (WAITING, WAITING), 0, 0.0, NOW)) == "2 wait for you"
    assert [awaycard.length(s) for s in (20, 3600, 9.2 * HOUR, 50 * HOUR)] == ["1m", "1h", "9h 12m", "2d 2h"]


def test_the_rows_stand_in_the_summarys_order(over):
    card = over()
    assert [row.item for row in card.rows] == [WAITING, FINISHED, HALTED]
    tops = [row.mapTo(card, QPoint(0, 0)).y() for row in card.rows]
    assert tops == sorted(tops) and card.at.contains(QPoint(card.at.x() + 5, tops[-1] + card.rows[-1].height() - 1))


def test_a_square_stands_for_each_that_finished_in_its_hour_and_says_whose_it_is(over):
    card = over(strip=strip((1.5, "l1", DONE), (1.7, "a1", DONE), (4.0, "m1", STUCK)))
    drawn = card.strip
    boxes = drawn.boxes(drawn.width())
    assert [mark.session for _, mark in boxes] == ["l1", "a1", "m1"]
    assert boxes[0][0].x() == boxes[1][0].x() < boxes[2][0].x() and boxes[1][0].bottom() <= boxes[0][0].y()
    assert drawn.tip_at(boxes[0][0].center()) == "l1, finished at 00:30"
    assert drawn.tip_at(boxes[2][0].center()) == "m1, stuck at 03:00"
    assert drawn.tip_at(QPointF(2, 2)) == ""


def test_more_than_fit_over_one_another_are_told_by_the_top_square(over):
    card = over(strip=strip(*((2 + n / 20, f"s{n}", DONE) for n in range(8))))
    boxes = card.strip.boxes(card.strip.width())
    assert len(boxes) == awaycard.MOST_HIGH
    assert card.strip.tip_at(boxes[-1][0].center()).count("\n") == 8 - awaycard.MOST_HIGH


def test_without_anything_finished_there_is_no_strip(over):
    assert over(strip=strip()).strip is None and over().strip is None


def test_an_answer_goes_out_with_the_question_that_was_seen(over):
    card, given = over(), []
    card.answered.connect(lambda *what: given.append(what))
    row, asked = card.rows[0], object()
    way = Way(awaycard.OPTIONS, "Which one?", options=("This", "That"), asked=asked)
    row.set_way(way)
    card.laid_again()
    QTest.mouseClick(buttons(row)["That"], Qt.MouseButton.LeftButton)
    assert given == [(WAITING, way, 1)] and given[0][1].asked is asked
    row.set_way(Way(awaycard.OPTIONS, "Which one?", options=("This", "That"), asked=asked, picked=1))
    assert not any(buttons(row)[name].isEnabled() for name in ("This", "That"))  # on its way: not a second time
    row.set_way(Way(over="Answered: That", tab=False))
    assert not buttons(row) and row in card.rows and row.isVisible()  # it stays, dealt with


def test_a_click_in_the_first_moment_answers_nothing_and_closes_nothing(over):
    card, given = over(), []
    card.answered.connect(lambda *what: given.append(what))
    card.rows[0].set_way(Way(awaycard.PERMIT, "npm test", code=True, options=("Allow once", "Refuse"), asked=object()))
    card.laid_again()
    card.since += 10
    QTest.mouseClick(buttons(card.rows[0])["Allow once"], Qt.MouseButton.LeftButton)
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    assert not given and not card.going


def test_what_is_scrolled_out_is_not_allowed_before_it_was_read(over):
    card, given = over(size=(900, 420)), []
    card.answered.connect(lambda *what: given.append(what))
    row = card.rows[0]
    row.set_way(Way(awaycard.PERMIT, " ".join(["remove-this-one"] * 50), code=True, options=("Allow once", "Refuse"), asked=object()))
    card.laid_again()
    QApplication.processEvents()
    bar = card.scroll.verticalScrollBar()
    bar.setValue(row.words.mapTo(card.list, QPoint(0, 0)).y() + row.words.height() - 6)
    assert not row.seen_whole()
    row.press(0)
    assert not given
    row.press(1)  # no needs no reading
    assert len(given) == 1


def test_words_being_written_stay_while_the_sessions_are_read_again(over):
    card, sent = over(), []
    card.written.connect(lambda *what: sent.append(what))
    row = card.rows[0]
    row.set_way(Way(awaycard.WRITE, asked="n1"))
    card.laid_again()
    row.box.line.setText("Use the test key")
    box = row.box
    row.set_way(Way(awaycard.WRITE, asked="n1", tab=False))
    assert row.box is box and box.line.text() == "Use the test key"
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    assert not card.going  # a click beside it does not throw them away
    box.send()
    assert sent[0][2] == "Use the test key"


def test_a_click_on_a_row_goes_there_and_one_beside_the_card_closes_it(over):
    card, gone, shut = over(), [], []
    card.opened.connect(gone.append)
    card.closed.connect(lambda: shut.append(1))
    QTest.mouseClick(card.rows[1], Qt.MouseButton.LeftButton, pos=QPoint(120, 12))
    assert gone == [FINISHED]
    QTest.mouseClick(card.panel, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
    assert not shut  # the card's own ground
    QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(5, 5))
    assert shut == [1]


@pytest.mark.parametrize("key, text", [(Qt.Key.Key_Escape, ""), (Qt.Key.Key_Y, "y")])
def test_esc_and_its_own_key_close_it_and_the_windows_other_keys_wait(over, key, text):
    card, shut = over(), []
    card.closed.connect(lambda: shut.append(1))
    override = QKeyEvent(QEvent.Type.ShortcutOverride, Qt.Key.Key_X, Qt.KeyboardModifier.NoModifier, "x")
    override.ignore()
    QApplication.sendEvent(card, override)
    assert override.isAccepted()  # x would hide the row behind it
    QApplication.sendEvent(card, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_X, Qt.KeyboardModifier.NoModifier, "x"))
    assert not shut
    QApplication.sendEvent(card, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text))
    assert shut == [1]


@pytest.mark.parametrize("size", [(1500, 900), (900, 600), (420, 360)])
def test_with_many_rows_it_stays_in_the_window_and_scrolls(over, size):
    many = tuple(Item(DONE, (f"s{n}",), f"project-{n}", "p", "", "A sentence about what was done here.", NOW - n, commits=n) for n in range(19))
    card = over(Summary(LEFT, NOW, many, 19, 0.0, NOW), size=size)
    assert card.rect().contains(card.at) and card.scroll.verticalScrollBar().maximum() > 0
    assert card.list.width() <= card.scroll.viewport().width()  # nothing goes out at the side
    assert card.foot.geometry().bottom() <= card.panel.height()


def test_few_rows_make_a_small_card(over):
    assert over(Summary(LEFT, NOW, (WAITING,), 0, 0.0, NOW)).at.height() < over().at.height()


@pytest.mark.parametrize("back, words", [(0.0, awaycard.NOT_AWAY), (NOW, awaycard.NOTHING)])
def test_with_nothing_to_tell_it_says_so_in_a_sentence(over, back, words):
    card = over(Summary(LEFT, NOW, (), 0, 0.0, back))
    assert not card.rows and words in [one.text() for one in card.list.findChildren(awaycard.CutLabel)]


def test_turn_off_says_where_it_is_turned_on_again(over):
    card, asked = over(), []
    card.switched.connect(asked.append)
    QTest.mouseClick(card.switch, Qt.MouseButton.LeftButton)
    assert asked == [False]
    card.set_by_itself(False)
    assert card.rule_said.text() == awaycard.KEY_ONLY and not card.switch.isVisible()
    card.set_by_itself(True, failed=True)
    assert card.rule_said.text() == awaycard.NOT_SAVED


def test_it_rises_with_motion_and_stands_at_once_without(over):
    still, moving = over(), over(moves=True)
    assert still.panel.geometry() == still.at and moving.panel.y() > moving.at.y()
    QTest.qWait(awaycard.RISES_MS + 200)
    assert moving.panel.geometry() == moving.at


@pytest.mark.parametrize("ratio", [1.0, 1.25, 1.5, 2.0])
def test_what_got_stuck_is_an_open_square_and_what_is_done_a_full_one(ratio):
    marks = Mark(100.0, "a", "one", "", STUCK), Mark(100.0, "b", "two", "", DONE)
    strip = awaycard.Strip(awaysum.Strip(1, (awaysum.Column(0.0, HOUR, marks[:1]), awaysum.Column(HOUR, 2 * HOUR, marks[1:]))), {"b": "#4db6ac"})
    image = QImage(round(200 * ratio), round(60 * ratio), QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(ratio)
    image.fill(0)
    p = QPainter(image)
    strip.draw(p, 200)
    p.end()

    def at(box, dx, dy):
        return image.pixelColor(int((box.x() + dx) * ratio), int((box.y() + dy) * ratio))

    (stuck, _), (done, _) = strip.boxes(200)
    middle = awaycard.SQUARE / 2
    amber = QColor(look.AMBER).name()
    assert [at(stuck, *spot).name() for spot in ((1, middle), (10, middle), (middle, 1), (middle, 10))] == [amber] * 4
    assert at(stuck, middle, middle).alpha() == 0  # the card shows through
    assert at(stuck, 3.5, 3.5).alpha() == 0 and at(stuck, 7.4, 7.4).alpha() == 0
    assert at(done, middle, middle).name() == "#4db6ac"
