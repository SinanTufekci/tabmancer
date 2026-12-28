"""The small windows' one frame: its rows, picks and fields by keys and clicks, its height on a small screen, the dark
over the window behind it, and Bit standing still where motion is off."""

from __future__ import annotations

import os
from itertools import pairwise

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QSize, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QWidget

from tabmancer.desktop import house, look, teamgraph
from tabmancer.desktop.house import Card, Cell, Col, Face, Field, House, Line, Pick, Rows, entry

look.fonts_for_offscreen()


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    app = QApplication.instance() or QApplication([])
    made = QWidget()
    made.resize(1130, 680)
    made.show()
    app.processEvents()
    yield made
    made.close()
    made.deleteLater()
    app.processEvents()


def lines(count: int, **kept) -> list[Line]:
    return [Line(f"k{i}", (Cell(f"project {i}", bold=True), "what it does", "3"), on=i == 0, **kept) for i in range(count)]


def rows_in(window: QWidget, count: int = 4, **how) -> tuple[House, Rows]:
    dialog = House(window, "Sessions", "what they are", bit="idle", wide=700)
    rows = dialog.add(Card("Sessions")).rows(
        Rows((Col("project", 120), Col("doing"), Col("tabs", 40, True)), look.ACCENT, **how), house.TICK_WIDE)
    rows.fill(lines(count))
    dialog.tell("Opens 3 tabs.", keys="↑↓ pick")
    dialog.open()
    rows.setFocus()
    QApplication.processEvents()
    return dialog, rows


def test_a_window_is_as_high_as_it_needs_the_first_time_it_is_seen(window) -> None:
    dialog = House(window, "Accounts", "whose they are", bit="idle", wide=700)
    card = dialog.add(Card("Sign in with"))
    card.add(Field("Its page opens in", Pick([("", "default browser"), ("a", "Chrome · Personal"), ("b", "Chrome · Work")], "a")))
    dialog.tell("Opens the sign-in.")
    dialog.open()
    first = dialog.height()
    QApplication.processEvents()
    dialog.fit()
    assert first == dialog.height()
    dialog.reject()


def test_a_choice_without_a_key_is_picked_by_a_click_like_any_other(window) -> None:
    pick = Pick([("", "the default browser"), ("b", "Chrome")], "b")
    pick.setParent(window)
    pick.resize(600, Pick.HIGH)
    pick.show()
    assert pick.hot is None  # nothing under the pointer: neither is lit for it
    changed: list[str] = []
    pick.changed.connect(changed.append)
    QTest.mouseClick(pick, Qt.MouseButton.LeftButton, pos=pick.places()[0][2].center().toPoint())
    QTest.mouseClick(pick, Qt.MouseButton.LeftButton, pos=QPoint(590, 10))  # beside them: nothing
    assert changed == [""] and pick.value == ""


def test_keys_pick_tick_and_choose_and_the_rest_are_the_windows(window) -> None:
    dialog, rows = rows_in(window)
    said: list[tuple[str, str]] = []
    rows.picked.connect(lambda key: said.append(("picked", key)))
    rows.ticked.connect(lambda key: said.append(("ticked", key)))
    rows.chosen.connect(lambda key: said.append(("chosen", key)))
    QTest.keyClick(rows, Qt.Key.Key_Down)
    QTest.keyClick(rows, Qt.Key.Key_Space)
    QTest.keyClick(rows, Qt.Key.Key_Return)
    assert said == [("picked", "k1"), ("ticked", "k1"), ("chosen", "k1")]
    QTest.keyClick(rows, Qt.Key.Key_Escape)
    assert not dialog.isVisible()


def test_a_click_ticks_on_the_tick_only_or_anywhere_with_round_ones(window) -> None:
    _, rows = rows_in(window)
    ticked: list[str] = []
    rows.ticked.connect(ticked.append)
    middle = rows.visualRect(rows.model().index(2, 0)).center().y()
    QTest.mouseClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(300, middle))
    assert ticked == [] and rows.line().key == "k2"
    QTest.mouseClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(rows.INSET + 6, middle))
    assert ticked == ["k2"]
    rows.one = True
    QTest.mouseClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(300, middle))
    assert ticked == ["k2", "k2"]


def test_a_click_under_the_last_row_does_nothing(window) -> None:
    _, rows = rows_in(window, 2, one=True)
    rows.setFixedHeight(200)
    said: list[str] = []
    rows.ticked.connect(said.append)
    rows.chosen.connect(said.append)
    QTest.mouseClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(60, 180))
    QTest.mouseDClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(60, 180))
    assert said == []


def test_a_row_that_is_off_is_neither_ticked_nor_chosen(window) -> None:
    _, rows = rows_in(window)
    rows.fill(lines(2, off=True))
    said: list[str] = []
    rows.ticked.connect(said.append)
    rows.chosen.connect(said.append)
    for key in (Qt.Key.Key_Space, Qt.Key.Key_Return):
        QTest.keyClick(rows, key)
    QTest.mouseDClick(rows.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(200, 10))
    assert said == []


def test_filled_again_the_same_one_stays_picked_wherever_it_went(window) -> None:
    _, rows = rows_in(window)
    rows.go_to("k2")
    said: list[str] = []
    rows.picked.connect(said.append)
    rows.fill(reversed(lines(4)))
    assert rows.line().key == "k2" and said == []
    rows.fill([line for line in lines(4) if line.key != "k2"])  # gone: the one in its place, and it is said
    assert rows.line().key == "k1" and said == ["k1"]
    rows.fill([])
    assert rows.line() is None


def test_every_row_says_all_of_itself_to_a_screen_reader(window) -> None:
    _, rows = rows_in(window)
    rows.fill([Line("a", (Cell("web-app"), "checkout"), "since 10:00", on=True, face=Face())])
    assert rows.model().index(0, 0).data() == "web-app, checkout, since 10:00, ticked"


def test_columns_stand_beside_each_other_inside_the_row(window) -> None:
    _, rows = rows_in(window)
    places = rows.places(rows.INSET + house.TICK_WIDE)
    for (left, wide), (after, _) in pairwise(places):
        assert left + wide < after
    assert places[-1][0] + places[-1][1] <= rows.viewport().width()


def test_pick_goes_round_by_the_arrows_and_on_to_a_second_line(window) -> None:
    pick = Pick([("a", "the default browser"), ("b", "Chrome"), ("c", "Edge, a private window")], "a")
    pick.setParent(window)
    pick.resize(600, 28)
    pick.show()
    changed: list[str] = []
    pick.changed.connect(changed.append)
    QTest.keyClick(pick, Qt.Key.Key_Left)
    QTest.keyClick(pick, Qt.Key.Key_Right)
    assert changed == ["c", "a"] and pick.height() == Pick.HIGH
    pick.resize(240, 28)
    QApplication.processEvents()
    assert pick.height() > Pick.HIGH
    assert all(r.right() <= 240 for _, _, r in pick.places())
    QTest.mouseClick(pick, Qt.MouseButton.LeftButton, pos=pick.places()[1][2].center().toPoint())
    assert pick.value == "b"


def test_a_field_says_what_is_wrong_under_itself(window) -> None:
    line = entry("x")
    field = Field("Its colour", line, about="six digits")
    field.setParent(window)
    field.show()
    assert field.about.isVisible() and line.accessibleName() == "Its colour"
    field.wrong("That is not a colour.")
    assert field.about.text() == "That is not a colour." and look.RED in field.about.styleSheet()
    field.say("")
    assert not field.about.isVisible()


def test_it_stands_dark_over_its_window_and_leaves_it_as_it_was(window) -> None:
    dialog, _ = rows_in(window)
    veil = window.findChild(house.Veil)
    assert veil is not None and veil.isVisible() and veil.geometry() == window.rect()
    window.resize(1000, 600)
    QApplication.processEvents()
    assert veil.geometry() == window.rect()
    assert abs(dialog.geometry().center().x() - window.frameGeometry().center().x()) < 80
    dialog.reject()
    QTest.qWait(1)
    assert dialog.veil is None and window.findChild(house.Veil) is None


@pytest.mark.parametrize("high", [420, 560])
def test_on_a_small_screen_the_list_scrolls_and_the_foot_stands(window, monkeypatch, high) -> None:
    monkeypatch.setattr(house, "screen_room", lambda _widget: QSize(640, high))
    dialog, rows = rows_in(window, 30, most=20)
    start = dialog.act("Open", "Enter", "start")
    dialog.fit()
    QApplication.processEvents()
    assert dialog.height() <= high and dialog.width() <= 640
    assert dialog.rect().contains(start.geometry()) and dialog.rect().contains(dialog.now.geometry())
    assert rows.height() < 30 * rows.tall and rows.verticalScrollBar().maximum() > 0
    QTest.keyClick(rows, Qt.Key.Key_End)
    assert rows.viewport().rect().intersects(rows.visualRect(rows.currentIndex()))


def test_no_words_are_cut_at_its_foot(window) -> None:
    dialog, _ = rows_in(window)
    dialog.tell("Opens 3 tabs: 2 go on where they were, 1 starts new, and the others stay as they are " * 2)
    for key in ("One", "Two", "Three"):
        dialog.act(key, "Enter")
    dialog.fit()
    QApplication.processEvents()
    assert dialog.now.height() >= dialog.now.heightForWidth(dialog.now.width())


def test_the_buttons_say_their_key_and_do_their_work(window) -> None:
    dialog, _ = rows_in(window)
    done: list[bool] = []
    start = dialog.act("Open", "Enter", "start", lambda: done.append(True))
    assert start.accessibleName() == "Open, Enter"
    before = start.sizeHint().width()
    start.setText("Open the three ticked")
    assert start.sizeHint().width() > before
    QApplication.processEvents()
    QTest.mouseClick(start, Qt.MouseButton.LeftButton)
    start.setEnabled(False)
    QTest.mouseClick(start, Qt.MouseButton.LeftButton)
    assert done == [True] and not start.grab().isNull()


def test_bit_moves_only_in_sight_and_with_motion_on(window, monkeypatch) -> None:
    dialog, _ = rows_in(window)
    assert dialog.bit.clock.isActive()
    dialog.hide()
    assert not dialog.bit.clock.isActive()
    monkeypatch.setattr(teamgraph, "motion", lambda: "off")
    dialog.show()
    assert not dialog.bit.clock.isActive() and not dialog.bit.grab().isNull()


@pytest.mark.parametrize("higher", [0, 5])  # the arrows' line on a Mac: from another font, higher than the rest
def test_its_height_stays_when_the_foot_has_more_to_say(window, monkeypatch, higher) -> None:
    class Keys(QLabel):
        def sizeHint(self) -> QSize:
            return super().sizeHint() + QSize(0, higher * ("↑" in self.text()))

        def heightForWidth(self, wide: int) -> int:
            return super().heightForWidth(wide) + higher * ("↑" in self.text())

    monkeypatch.setattr(house, "QLabel", Keys)
    dialog, _ = rows_in(window)
    before = dialog.height()
    dialog.tell("Takes the place of the Morning you have, which opens 3 tabs, " + "and more " * 8)
    QApplication.processEvents()
    dialog.fit()
    assert dialog.height() == before
    assert dialog.now.height() >= dialog.now.heightForWidth(dialog.now.width())


def test_what_cannot_be_undone_is_asked_once_and_taken_back(window) -> None:
    dialog, rows = rows_in(window)
    done: list[str] = []

    def rest() -> None:
        button.setText("Delete")
        dialog.tell("Opens 3 tabs.")

    button = dialog.act("Delete", "D", "danger")
    twice = house.Twice(dialog, button, lambda: f"Really delete {rows.line().key}?", lambda: "Its tabs stay.",
                        lambda: done.append(rows.line().key), rest)
    rows.picked.connect(lambda _key: twice.back())
    button.click()
    assert button.text() == "Really delete k0?" and dialog.now.text() == "Its tabs stay." and done == []
    rows.go_to("k1")  # another row: the question is taken back
    assert button.text() == "Delete" and not twice.armed and not twice.clock.isActive()
    button.click()
    button.click()
    assert done == ["k1"] and not twice.armed
    button.click()
    twice.clock.timeout.emit()  # its seconds are over
    assert button.text() == "Delete" and done == ["k1"]


def test_a_double_click_on_a_button_is_one_click_and_answers_no_question(window) -> None:
    dialog, _rows = rows_in(window)
    button, done = dialog.act("Delete", "D"), []
    twice = house.Twice(dialog, button, lambda: "Really delete it?", str, lambda: done.append(True), lambda: None)
    at = button.rect().center()
    # as Windows sends it: press, release, double click, release
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
                 QEvent.Type.MouseButtonRelease):
        held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
        QApplication.sendEvent(button, QMouseEvent(kind, at.toPointF(), button.mapToGlobal(at).toPointF(),
                                                   Qt.MouseButton.LeftButton, held, Qt.KeyboardModifier.NoModifier))
    assert twice.armed and done == []
    QTest.mouseClick(button, Qt.MouseButton.LeftButton, pos=at)
    assert done == [True]


def test_what_loses_nothing_is_done_at_once_and_nothing_to_do_asks_nothing(window) -> None:
    dialog, _ = rows_in(window)
    done: list[bool] = []
    stop = dialog.act("Stop", "X")
    house.Twice(dialog, stop, lambda: "Really stop it?", str, lambda: done.append(True), lambda: None, lambda: True)
    stop.click()
    assert done == [True]
    empty = dialog.act("Clean up", "C")
    twice = house.Twice(dialog, empty, lambda: "", str, lambda: done.append(False), lambda: None)
    empty.click()
    assert not twice.armed and done == [True]


def test_the_key_of_a_button_that_is_off_asks_nothing_as_a_click_there(window) -> None:
    dialog, _ = rows_in(window)
    done: list[bool] = []
    button = dialog.act("Delete", "D")
    twice = house.Twice(dialog, button, lambda: "Really delete it?", str, lambda: done.append(True), lambda: None)
    key = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_D, Qt.KeyboardModifier.NoModifier, "d")
    button.setEnabled(False)
    twice.by_key(key)
    assert not twice.armed
    button.setEnabled(True)
    twice.by_key(key)
    twice.by_key(key)
    assert done == [True]


def test_a_key_held_down_on_a_row_is_one_press(window) -> None:
    """Held, Enter chose again and again, and so answered what the first one asked (26 Dec)."""
    _dialog, rows = rows_in(window)
    said: list[str] = []
    rows.chosen.connect(lambda key: said.append(f"chosen {key}"))
    rows.ticked.connect(lambda key: said.append(f"ticked {key}"))
    for key in (Qt.Key.Key_Return, Qt.Key.Key_Space):
        for held in (False, True, True):
            QApplication.sendEvent(rows, QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, "", held))
    assert said == ["chosen k0", "ticked k0"]


def test_a_label_that_takes_the_keys_while_the_form_opens_gives_them_back(window):
    """As Qt gives them to one that happens to lie where a widget with the keys lay before."""
    class Taking(QLabel):
        def showEvent(self, event) -> None:
            super().showEvent(event)
            self.setFocus()

    form = house.House(window, "A form", "with a field")
    field = QLineEdit()
    form.body.addWidget(field)
    form.body.addWidget(Taking("only words"))
    field.setFocus()
    form.open()
    QApplication.processEvents()
    assert form.focusWidget() is field
    form.close()
