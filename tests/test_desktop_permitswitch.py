"""Settings ▸ Allow or refuse from here (permitswitch.py): off till you said so in the window that tells its risk."""

from __future__ import annotations

import os
import time

import pytest

pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import asking
from tabmancer.desktop import frame, main, permitswitch, teamgraph


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def shown(qapp, monkeypatch):
    monkeypatch.setattr(teamgraph, "motion", lambda: "off")
    with frame.made_up_world(True):
        made = main.MainWindow(start=False, demo=True)
        made.show()
        made.poll()
        deadline = time.monotonic() + 20
        while (made.waiting or made.loading is not None) and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        yield made
        made.settle()
        made.close()
        made.deleteLater()
        qapp.processEvents()


def the_question(shown) -> permitswitch.PermitSwitch:
    return next(one for one in shown.findChildren(permitswitch.PermitSwitch) if one.isVisible())


def test_it_goes_on_only_by_a_click_in_the_window_that_tells_the_risk(shown):
    assert not asking.permits_on() and not shown.permitting.isChecked()
    shown.permitting.setChecked(True)  # as a click on it does before it is told
    shown.set_permitting(True)
    asked = the_question(shown)
    assert not asking.permits_on() and not shown.permitting.isChecked()
    assert permitswitch.RISK in {label.text() for label in asked.findChildren(type(asked.title))}
    for key in (Qt.Key.Key_Y, Qt.Key.Key_Space, Qt.Key.Key_1):
        QTest.keyClick(asked, key)
        assert asked.isVisible() and not asking.permits_on()
    asked.turn.click()
    assert asking.permits_on() and shown.permitting.isChecked()
    shown.set_permitting(False)  # off needs no question
    assert not asking.permits_on() and not shown.permitting.isChecked()


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape])
def test_enter_and_esc_leave_it_off(shown, key):
    shown.set_permitting(True)
    asked = the_question(shown)
    QTest.keyClick(asked, key)
    assert not asked.isVisible() and not asking.permits_on() and not shown.permitting.isChecked()


def test_what_could_not_be_written_is_not_shown_as_on(shown, monkeypatch):
    said = []
    monkeypatch.setattr(shown, "say", lambda text, *_: said.append(text))
    monkeypatch.setattr(asking, "switch_permits", lambda on: False)
    shown.set_permitting(True)
    the_question(shown).turn.click()
    assert not shown.permitting.isChecked() and said == [main.NOT_SAVED]


def test_the_rows_and_space_follow_at_once(shown, monkeypatch):
    told = []
    monkeypatch.setattr(shown, "permits_switched", lambda: told.append(asking.permits_on()))
    shown.set_permitting(True)
    the_question(shown).turn.click()
    shown.set_permitting(False)
    assert told == [True, False]


def test_the_demo_has_nothing_to_allow(shown):
    assert not shown.permitting.isEnabled() and shown.permitting.toolTip() == permitswitch.DEMO
