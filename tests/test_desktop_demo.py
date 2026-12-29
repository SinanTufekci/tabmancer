"""`tabmancer --demo` in the window: every way to a tab is found, the forms know its projects, and nothing real starts."""

from __future__ import annotations

import importlib
import os
import subprocess
import time
import urllib.request

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from tabmancer import demo, inbox, teams
from tabmancer import viewmodel as VM
from tabmancer.desktop import frame, look, main
from tabmancer.sessions import Exit, Status

look.fonts_for_offscreen()
FRONT = "Nothing opens in the demo. For real, this brings the tab of {} to the front."


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-demo-tests"])


@pytest.fixture
def window(qapp, monkeypatch):
    """The demo's window with every door out shut: what goes through one fails the test."""
    real = []

    def shut(*args, **_kwargs):
        real.append(args)
        raise OSError("something real was started")

    monkeypatch.setattr(subprocess, "Popen", shut)
    monkeypatch.setattr(subprocess, "run", shut)
    monkeypatch.setattr(urllib.request, "urlopen", shut)
    QApplication.clipboard().setText("yours")
    told = []
    with frame.made_up_world(True, told.append):
        win = main.MainWindow(start=False, demo=True)
        win.told, win.words_said = told, []
        say = win.say
        win.say = lambda words, *args, **kwargs: (win.words_said.append(words), say(words, *args, **kwargs))[1]
        win.resize(1400, 860)
        win.show()
        win.poll()
        until(lambda: win.snap is not None and not win.waiting)
        win.canvas.set_mode("list")
        win.selected.clear()
        yield win
        win.opener.settle()
        win.close()
        win.deleteLater()
    assert not real
    assert QApplication.clipboard().text() == "yours"


def until(so, seconds: float = 15.0) -> None:
    end = time.monotonic() + seconds
    while not so() and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.01)
    QApplication.processEvents()
    assert so(), "it never came"


def press(window, session: str, key: str) -> None:
    assert window.reveal(session)
    del window.words_said[:], window.told[:]
    window.run_key(key)


def dialog(window) -> QDialog:
    until(lambda: any(one.isVisible() for one in window.findChildren(QDialog)))
    return next(one for one in window.findChildren(QDialog) if one.isVisible())


def test_its_title_and_bits_first_words(window, monkeypatch):
    assert window.windowTitle() == "tabmancer demo"
    assert window.words_said[-1] == demo.HELLO and window.words_said.count(demo.HELLO) == 1
    window.poll()
    until(lambda: not window.waiting)
    assert window.words_said.count(demo.HELLO) == 1  # once
    window.engine.state.acts = True
    window.pet.hush()
    tips = []
    monkeypatch.setattr(window.pet, "tip", tips.append)
    window.show_bit()  # at rest: who acts is not said, as nothing acts here
    assert (window.pet.speech or ("",))[0] == "" and tips == [demo.HELLO]


@pytest.mark.parametrize(("session", "key", "name"), [
    ("api-server", "Enter", "api-server"), ("shop-ui-id", "Enter", "shop-ui"), ("cli-tool", "p", "cli-tool"), ("api-server", "j", "")])
def test_every_way_to_a_tab_is_found_and_says_one_line(window, session, key, name):
    press(window, session, key)
    until(lambda: window.words_said)
    window.opener.settle()
    QApplication.processEvents()
    assert len(window.words_said) == 1 and window.words_said[0].startswith(FRONT.split("{}")[0]), window.words_said
    assert not name or window.words_said == [FRONT.format(name)]


def test_enter_on_one_in_the_background_would_attach_to_it(window):
    press(window, "nightly", "Enter")
    until(lambda: window.told)
    window.opener.settle()
    QApplication.processEvents()
    assert "claude attach nightly" in window.told[0] and not window.words_said


def test_a_closed_one_is_open_from_then_on(window):
    press(window, "pcb-router", "Enter")
    until(lambda: window.told)
    window.opener.settle()
    assert "claude --resume pcb-router" in window.told[0] and not window.words_said
    until(lambda: window.snap.sessions["pcb-router"].status is Status.RUNNING)
    assert window.opener.openings.due(window.snap.sessions) is None
    press(window, "pcb-router", "Enter")
    until(lambda: window.words_said)
    assert window.words_said == [FRONT.format("pcb-router")]


@pytest.mark.parametrize(("session", "key", "said"), [
    ("api-server", "h", "closes this one and opens a fresh session"), ("pcb-router", "h", "opens a fresh session"),
    ("shop-ui-id", "H", "closes this one"), ("api-server", "r", "Nothing is renamed in the demo.")])
def test_what_would_write_says_so(window, session, key, said):
    press(window, session, key)
    asked = dialog(window)
    box = asked.focusWidget() or asked
    if key == "r":
        QTest.keyClicks(box, " twice")
    QTest.keyClick(box, Qt.Key.Key_Return)
    until(lambda: window.words_said and said in window.words_said[-1])
    assert "in the demo" in window.words_said[-1]
    assert not [words for words in window.words_said if "Closing it" in words or "in the background" in words]


def test_a_new_session_and_a_new_team_with_the_demos_projects(window):
    press(window, "api-server", "n")
    asked = dialog(window)
    assert asked.active_folders() and all(folder.startswith(demo.ROOT) for folder in asked.active_folders())
    asked.prompt.setPlainText("add a dark theme to the settings page")
    asked.improve_text()
    until(lambda: "test" in asked.prompt.toPlainText())
    asked.submit(force=True)
    until(lambda: any(words.startswith("Nothing opens in the demo.") and "claude" in words for words in window.told))
    assert "add a dark theme" in window.told[-1] and "--session-id" not in window.told[-1]  # what you typed is seen
    press(window, "api-server", "n")
    asked = dialog(window)
    asked.prompt.setPlainText("Add a checkout with card payment")
    asked.route()
    until(lambda: asked.mode != "session")
    asked.submit(force=True)
    until(lambda: any("(and 3 more)" in words for words in window.told))
    assert "checkout-flow" in teams.load()

    def up() -> bool:
        """Every member open and at rest: none stands at "opening" for good."""
        state = window.snap.team_states.get("checkout-flow")
        if state is None or not all(one is not None and one.exit is Exit.RUNNING for one in state.sessions.values()):
            window.poll()
            return False
        return True

    until(up)
    sessions = window.snap.team_states["checkout-flow"].sessions
    assert set(sessions) == {"lead", "api", "ui", "tests"}
    assert {one.live_state for one in sessions.values()} <= {"idle", "resting"}
    nodes = [node for node in window.teams.space.space.nodes.values() if node.team == "checkout-flow"]
    assert len(nodes) == 4 and all(node.live for node in nodes)
    press(window, VM.TEAM_CARD + "checkout-flow", "s")
    until(lambda: "is open already" in " ".join(window.words_said))
    assert not [words for words in window.words_said if words.startswith("Opened ")]


def test_a_team_changed_and_closed_and_an_answer(window):
    press(window, VM.TEAM_CARD + "shop", "x")
    window.run_key("x")
    until(lambda: any("Nothing closes in the demo" in words for words in window.words_said))
    press(window, "shop-ui-id", "d")
    window.run_key("d")
    until(lambda: any("its lead is told so" in words for words in window.words_said))
    window.inbox.answer(inbox.notes()[0].id, "Yes, a hundred.")
    assert window.words_said[-1] == "Nothing is typed in the demo. For real, this goes into the tab of api-server."
    window.canvas.right_hud.key = "api-server"
    window.canvas_quick_reply("go on")
    assert window.words_said[-1] == "Nothing is typed in the demo. For real, this goes into the tab of api-server."


def test_updates_are_not_asked_for(window):
    window.check_updates_now()
    assert window._update_checker is None and "PyPI is not asked" in window.words_said[-1]
