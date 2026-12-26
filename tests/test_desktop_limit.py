"""c in the window (desktop/limit.py): the stopped sessions and the ways on, in the terminal's words
(limitwords); a window that does not act offers no "when the limit lifts" and says why; Space and Tab tick and
move as the terminal's dialog does; Enter chooses the picked way for the ticked ones, once; none ticked: it says
to tick one first; the plan as bars. Offscreen. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from tabmancer import limitwords
from tabmancer.desktop import house, look
from tabmancer.desktop.house import Rows
from tabmancer.desktop.limit import LimitDialog, Plans
from tabmancer.sessions import Exit, Session, Status

SOON = datetime.now() + timedelta(hours=2)


@pytest.fixture(scope="module")
def qapp():
    look.fonts_for_offscreen()
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def stopped(sid: str, context: int, project: str) -> Session:
    return Session(session_id=sid, path=None, cwd=f"C:/work/{project}", exit=Exit.CLEAN, status=Status.LIMIT,
                   resets=SOON, context=context, title=f"Fix {sid}")


def asked(away: bool = False, armed: bool = True, room: bool = False) -> limitwords.Ask:
    small, big = stopped("small", 20_000, "docs"), stopped("big", 612_000, "shop")
    return limitwords.Ask([small, big], "at 16:00", armed, "Your plan now: session 100% · week 70%\nb@example.com: 12%",
                          room, {"big": ["Gmail"]} if away else {}, "the Example Labs organisation")


def words(dialog) -> str:
    """What it says, as read: its labels, and its rows with their ticks and second lines."""
    labels = [label.text() for label in dialog.findChildren(QLabel) if not label.isHidden()]
    rows = [f"{'[x]' if line.on else '[ ]'} {line.words()}"
            for shown in (dialog.session_rows, dialog.way_rows) for line in shown.lines()]
    return " | ".join(labels + rows)


def chosen_of(dialog) -> list:
    got: list = []
    dialog.chosen.connect(lambda way, ids: got.append((way, ids)))
    return got


def press(dialog, *keys: Qt.Key) -> None:
    """Keys as they come to an open window: to what has its focus."""
    for key in keys:
        QTest.keyClick(dialog.focusWidget() or dialog, key)


def click(rows: Rows, at: int, x: int = 300, twice: bool = False) -> None:
    where = QPoint(x, rows.visualRect(rows.model().index(at, 0)).center().y())
    (QTest.mouseDClick if twice else QTest.mouseClick)(rows.viewport(), Qt.MouseButton.LeftButton, pos=where)


def opened(qapp, parent, ask, **how) -> LimitDialog:
    dialog = LimitDialog(parent, ask, look.ACCENT, **how)
    dialog.open()
    qapp.processEvents()
    return dialog


def test_a_window_that_does_not_act_offers_now_and_the_handover_and_says_why(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked())
    said = words(dialog)
    assert "Stopped at a usage limit" in said and "2 sessions · it lifts at 16:00" in said
    assert said.index("Fix big") < said.index("Fix small")  # the biggest context first
    assert "[x] shop" in said and "612k" in said
    assert dialog.ways == ["now", "handover"] == [line.key for line in dialog.way_rows.lines()]
    assert limitwords.NOT_HERE in said and dialog.not_here.isVisible()
    assert "Do not continue them by themselves" not in said
    assert "632k tokens" in said  # what going on on another account costs, for the ticked
    assert "prompt goes on the clipboard" in said and "gets the prompt in its tab" not in said  # it types into none
    parent.deleteLater()


def test_given_acts_every_way_is_offered_as_in_the_terminal(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked(), acts=True, types=True)
    assert dialog.ways == ["lift", "now", "handover", "off"] and not dialog.not_here.isVisible()
    press(dialog, Qt.Key.Key_Down)
    assert "gets the prompt in its tab" in dialog.now.text()  # given it types into tabs, as the terminal says it
    parent.deleteLater()


def test_the_plan_is_drawn_as_bars_and_can_be_read_whole(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked())
    (plans,) = dialog.findChildren(Plans)
    assert plans.lines == [("Your plan now", ["session 100%", "week 70%"]), ("b@example.com", ["12%"])]
    assert plans.toolTip() == asked().plan == plans.accessibleName()
    picture = plans.grab().toImage()
    inks = {picture.pixelColor(x, y).name() for x in range(picture.width()) for y in (12, 36) if y < picture.height()}
    assert {look.RED.lower(), look.AMBER.lower(), look.GREEN.lower()} <= inks
    odd = Plans("Not read yet")  # words that are no limits: said as they are
    assert odd.lines == [("Not read yet", [])] and not odd.grab().isNull()
    parent.deleteLater()


def test_space_and_tab_tick_and_enter_chooses_the_picked_way_once(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked())
    got = chosen_of(dialog)
    press(dialog, Qt.Key.Key_Tab)  # to the sessions
    assert dialog.focusWidget() is dialog.session_rows
    press(dialog, Qt.Key.Key_Space)  # big unticked: small alone costs little
    assert dialog.ticked == ["small"] and "632k" not in words(dialog) and "20k tokens" in dialog.cost.text()
    press(dialog, Qt.Key.Key_Tab)  # back to the ways
    assert dialog.focusWidget() is dialog.way_rows
    press(dialog, Qt.Key.Key_Down)  # the handover
    press(dialog, Qt.Key.Key_Return, Qt.Key.Key_Return)
    assert got == [("handover", ["small"])] and not dialog.isVisible()
    parent.deleteLater()


def test_enter_among_the_sessions_chooses_too(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked())
    got = chosen_of(dialog)
    press(dialog, Qt.Key.Key_Tab, Qt.Key.Key_Return)
    assert got == [("now", ["big", "small"])]
    parent.deleteLater()


def test_with_none_ticked_it_says_so_and_stays(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked())
    got = chosen_of(dialog)
    click(dialog.session_rows, 0)
    click(dialog.session_rows, 1)
    assert dialog.ticked == []
    press(dialog, Qt.Key.Key_Return)
    assert got == [] and dialog.isVisible() and dialog.now.text() == limitwords.TICK_FIRST.words
    assert look.AMBER in dialog.now.styleSheet()
    click(dialog.session_rows, 1)  # ticked again: the note goes
    assert limitwords.TICK_FIRST.words not in words(dialog)
    click(dialog.way_rows, 0, twice=True)  # a double click on a way
    assert got == [("now", ["small"])]
    parent.deleteLater()


def test_a_double_click_on_a_session_never_chooses(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked())
    got = chosen_of(dialog)
    click(dialog.session_rows, 0, twice=True)
    assert got == [] and dialog.isVisible()
    parent.deleteLater()


def test_a_conversation_from_another_organisation_picks_the_handover_first_and_says_where(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked(away=True, room=True))
    assert dialog.way == "handover" == dialog.way_rows.line().key
    said = words(dialog)
    assert "One of the ticked ran on another organisation" in said and "the Example Labs organisation" in said
    assert "Gmail content" in said and "Only a digest goes" in dialog.now.text() and look.AMBER in dialog.now.styleSheet()
    click(dialog.session_rows, 0)  # that one left out: nothing to warn of
    assert not dialog.away.isVisible()
    got = chosen_of(dialog)
    press(dialog, Qt.Key.Key_Escape)
    assert got == [] and not dialog.isVisible()
    parent.deleteLater()


def test_clickable_confirm_and_cancel_buttons_keep_keyboard_focus(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked())
    got = chosen_of(dialog)
    assert dialog.confirm_btn.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert dialog.cancel_btn.focusPolicy() == Qt.FocusPolicy.NoFocus
    click(dialog.way_rows, 1)  # handover
    QTest.mouseClick(dialog.confirm_btn, Qt.MouseButton.LeftButton)
    assert got == [("handover", ["big", "small"])] and not dialog.isVisible()

    second = opened(qapp, parent, asked())
    got2 = chosen_of(second)
    QTest.mouseClick(second.cancel_btn, Qt.MouseButton.LeftButton)
    assert got2 == [] and not second.isVisible()
    parent.deleteLater()


def test_many_stopped_sessions_scroll_and_the_foot_stays_on_the_screen(qapp, monkeypatch):
    room = QSize(1264, 632)
    monkeypatch.setattr(house, "screen_room", lambda widget: room)
    parent = QWidget()
    many = asked()
    many.stopped[:] = [replace(many.stopped[0], session_id=f"s{at}") for at in range(14)]
    dialog = opened(qapp, parent, many, acts=True, types=True)
    assert dialog.height() <= room.height() and dialog.session_rows.verticalScrollBar().maximum() > 0
    assert dialog.rect().contains(dialog.confirm_btn.geometry())
    press(dialog, Qt.Key.Key_Tab, Qt.Key.Key_Up)  # round to the last: brought into sight
    assert dialog.session_rows.currentIndex().row() == 13
    shown = dialog.session_rows.visualRect(dialog.session_rows.currentIndex())
    assert dialog.session_rows.viewport().rect().contains(shown)
    dialog.reject()
    parent.deleteLater()


def test_the_button_names_what_the_picked_way_does_to_how_many(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked(), acts=True, types=True)
    seen = []
    for _ in dialog.ways:
        seen.append((dialog.way, dialog.confirm_btn.text()))
        press(dialog, Qt.Key.Key_Down)
    assert seen == [("lift", "Continue 2 when it lifts"), ("now", "Continue 2 now"),
                    ("handover", "Hand 2 over"), ("off", "Leave 2 waiting")]
    assert dialog.way == "lift"  # round the list
    click(dialog.way_rows, 2)
    click(dialog.session_rows, 0)
    assert dialog.confirm_btn.text() == "Hand 1 over"
    click(dialog.session_rows, 1)
    assert dialog.confirm_btn.text() == "Hand over"
    parent.deleteLater()


def test_each_session_has_the_face_it_is_given(qapp):
    parent = QWidget()
    dialog = opened(qapp, parent, asked(), face=lambda s: house.Face(tint="#ff66aa", key=f"crew/{s.session_id}"))
    assert [line.face.key for line in dialog.session_rows.lines()] == ["crew/big", "crew/small"]
    plain = opened(qapp, parent, asked())
    assert [line.face.key for line in plain.session_rows.lines()] == ["big", "small"]
    parent.deleteLater()
