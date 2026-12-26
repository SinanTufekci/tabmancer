"""The New window's card for a session (desktop/crewsession.py): its rows picked by click and by key, and whom it makes."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import picks
from tabmancer.desktop import crewsession, look
from tabmancer.desktop.crewsession import MORE, Segments, SessionCard

look.fonts_for_offscreen()

K = Qt.Key


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def window(qapp):
    made = QWidget()
    made.resize(860, 420)
    made.show()
    made.activateWindow()
    qapp.processEvents()
    yield made
    made.close()
    made.deleteLater()


def segments(window, words, value, wide=600, **more):
    made = Segments(words, value, look.accent(), parent=window, **more)
    made.setGeometry(0, 0, wide, 48)
    made.show()
    made.heard = []
    made.changed.connect(made.heard.append)
    made.grab()
    return made


def click(widget, key):
    widget.grab()
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=widget.spots[key].center().toPoint())


def test_it_picks_as_a_choice_does(window):
    row = segments(window, ["default", *picks.MODELS], "default")
    click(row, "at=sonnet")
    assert row.value == "sonnet" and row.heard == ["sonnet"] and row.hasFocus()
    QTest.keyClick(row, K.Key_Right)
    QTest.keyClick(row, K.Key_Left)
    QTest.keyClick(row, K.Key_Left)
    assert row.heard == ["sonnet", "haiku", "sonnet", "opus"]
    row.pick("nothing")
    row.pick("opus")
    assert len(row.heard) == 4
    row.set_options(["a", "b"], "b", {"a": "Aa"})
    assert row.words == ["a", "b"] and row.value == "b" and row.shown("a") == "Aa" and len(row.heard) == 4
    assert Segments(["200k"], "500k", look.accent()).words == ["500k", "200k"]  # a cap of its own stays


def test_what_has_no_room_is_in_a_list(window):
    names = [f"line-up number {i}" for i in range(9)]
    row = segments(window, names, names[7], wide=420)
    there = row.in_row()
    assert 1 < len(there) < 9 and names[7] in there and MORE in row.spots
    assert all(r.right() <= 420 for r in row.spots.values())
    click(row, MORE)
    click(row.listed, names[8])
    assert row.value == names[8] and names[8] in row.in_row()


def test_the_effort_in_steps(window):
    row = segments(window, [picks.DEFAULT, *picks.EFFORTS], picks.DEFAULT, kind=crewsession.STEPS)
    click(row, "step=high")
    assert row.value == "high"
    click(row, "step=high")  # the step it is on: the default again
    assert row.value == picks.DEFAULT
    row.set_options([picks.DEFAULT], picks.DEFAULT)
    row.grab()


def test_one_that_cannot_be_picked(window):
    row = segments(window, ["tabs", "background"], "tabs")
    row.off = {"background"}
    click(row, "at=background")
    QTest.keyClick(row, K.Key_Right)
    assert row.value == "tabs" and not row.heard


def test_the_card_keeps_its_rows_apart(window):
    card = SessionCard(look.accent())
    card.setParent(window)
    for name, words in (("cli", ["claude", "codex"]), ("model", ["default", "opus"]), ("effort", ["default", "low"])):
        card.put(name, name.title(), Segments(words, words[0], look.accent()))
        card.rows[name].say_about("a", "word")
    card.setGeometry(0, 0, 850, 386)
    card.show_rows(["cli", "model"])
    card.show_what("codex", ["web-app", "api-server"], "Fix the flaky test")
    card.show()
    assert card.shown_rows() == ["cli", "model"] and card.rows["effort"].isHidden()
    one, two = card.rows["cli"].geometry(), card.rows["model"].geometry()
    assert not one.intersects(two) and two.right() < card.width()
    card.grab()
    assert {"face=web-app", "face=api-server"} <= set(card.spots)
    assert card.accessibleName() == "web-app, api-server: Fix the flaky test"
