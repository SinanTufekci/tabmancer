"""Allowing or refusing from the window, as a whole: the hook as Claude Code runs it, its files, the window, the mouse, and what
the session is told. Off: nothing of it is seen anywhere, nor held up. On: what may be allowed, and no more. No session is
started. Skipped without the desktop extra."""

from __future__ import annotations

import importlib
import json
import os
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import test_asking
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from test_asking import LS, Tab, offered, started, told
from test_desktop_permitcard import needy, qapp  # noqa: F401
from test_desktop_permitcard import window as made_window  # noqa: F401
from test_desktop_permitswitch import the_question

from tabmancer import asking, sessions
from tabmancer.config import config_dir
from tabmancer.desktop import listdraw, listrows

LEFT = Qt.MouseButton.LeftButton
LONG = {"command": "\n".join(f"echo step {n}" for n in range(60))}


@pytest.fixture
def hooks():
    """In place of the card's tests' own: here the files are the hook's."""


@pytest.fixture
def world(made_window, tmp_path, monkeypatch):  # noqa: F811
    """The window with one session that needs your OK, and that session's tab."""
    with monkeypatch.context() as patched:  # undone while the demo's world is up, or its stand-in outlives it (conftest)
        window, node = made_window, needy(made_window)
        patched.setattr(test_asking, "SID", node.session)
        tab = Tab(tmp_path / "claude-home")
        tab.window, tab.node = window, node
        patched.setattr(sessions, "_registry_sessions", lambda: [json.loads(tab.file.read_text(encoding="utf-8"))])
        real = listrows.state_of
        patched.setattr(listrows, "state_of", lambda session: "needs" if session.session_id == node.session else real(session))
        tab.says("waiting")
        yield tab
        for run in tab.ran:
            run.kill()
            run.communicate()


def switch(window, on: bool) -> None:
    """As you do it: in Settings, and in the window that tells the risk."""
    window.set_permitting(on)
    if on:
        the_question(window).turn.click()
    assert asking.permits_on() is on and window.permitting.isChecked() is on


def seen(tab) -> dict:
    """What of it can be seen: the session's row in the List, its bubble in Space, a card."""
    window, node = tab.window, tab.node
    card = window.permit_card.isVisible()
    window.canvas.set_mode("list")
    window.table.show_key(node.session)
    window.table.show_rows()
    at = window.table.keys.index(node.session)
    row = window.table.drawn[at]
    buttons = [words for words, _ in listdraw.answers(row, window.table.box(at), window.table.places)]
    window.canvas.set_mode("space")
    window.teams.set(window.snap)
    window.teams.space.grab()
    return {"second": row.second, "high": row.height, "buttons": buttons, "bubble": node.key in window.teams.space.bubbles,
            "card": card, "opens": window.look_permit(node.session)}


def press(tab, words: str) -> None:
    """The mouse on a button in its row, once the List takes a click."""
    table = tab.window.table
    tab.window.canvas.set_mode("list")
    table.show_key(tab.node.session)
    table.show_rows()
    end = time.monotonic() + 5
    while (table.glide is not None or table.clock() < max(table.settled, table.stood)) and time.monotonic() < end:
        QTest.qWait(20)
    at = table.keys.index(tab.node.session)
    boxes = dict(listdraw.answers(table.drawn[at], table.box(at), table.places))
    QTest.mouseClick(table.viewport(), LEFT, pos=boxes[words].center().toPoint())


def card_ready(card) -> None:
    end = time.monotonic() + 5
    while not card.ready() and time.monotonic() < end:
        QTest.qWait(20)


def left_there() -> list[str]:
    folder = config_dir() / asking.FOLDER
    return [path.name for path in folder.iterdir() if path.name != asking.SWITCH] if folder.exists() else []


def test_off_nothing_of_it_is_seen_or_held(world):
    assert not asking.permits_on() and not world.window.permitting.isChecked()  # as it comes
    before = seen(world)
    began = time.monotonic()
    run = world.asks(LS, "Bash")
    assert told(run) is None and time.monotonic() - began < 10  # the tab's alone
    assert seen(world) == before and before["buttons"] == [] and not before["bubble"] and not before["card"] and not before["opens"]
    assert left_there() == []


@pytest.mark.parametrize("words, said", [
    (listdraw.ALLOW, {"behavior": "allow"}),
    (listdraw.REFUSE, {"behavior": "deny", "message": "Refused by the user, from tabmancer.", "interrupt": True})])
def test_on_a_click_in_the_row_reaches_the_session(world, words, said):
    switch(world.window, True)
    run = world.asks(LS, "Bash", permission_suggestions=[{"type": "setMode", "mode": "acceptEdits"}])
    offered(asking.permits_waiting)
    press(world, words)
    assert told(run) == said and asking.strangers() == []
    world.writes(started(LS, "Bash"))
    world.window.list_answers.look()
    assert world.window.list_answers.sent == {} and asking.permits_waiting() == {}


def test_on_what_is_long_is_read_on_its_card_first(world):
    switch(world.window, True)
    run = world.asks(LONG, "Bash")
    permit = offered(asking.permits_waiting)
    now = seen(world)
    assert now["buttons"] == [listdraw.LOOK] and now["bubble"] and now["opens"]
    world.window.permit_card.leave()
    press(world, listdraw.LOOK)
    card = world.window.permit_card
    assert card.isVisible() and card.permit == permit
    card_ready(card)
    QTest.mouseClick(card.yes, LEFT)
    assert asking.state(permit) == "waiting" and run.poll() is None  # its end was not in sight
    bar = card.text.verticalScrollBar()
    bar.setValue(bar.maximum())
    card_ready(card)
    QTest.mouseClick(card.yes, LEFT)
    assert told(run) == {"behavior": "allow"}


@pytest.mark.parametrize("tool, given, more", [
    ("Bash", LS, {"agent_id": "a1"}),
    ("Bash", LS, {"permission_mode": "plan"}),
    ("Bash", LS, {"permission_mode": "bypassPermissions"}),
    ("Bash", {"command": "rm -rf build"}, {}),
    ("Bash", {"command": "git push --force"}, {}),
    ("Edit", {"file_path": ".git/config", "old_string": "a", "new_string": "b"}, {}),
    ("Write", {"file_path": ".claude/settings.json", "content": "{}"}, {}),
    ("WebFetch", {"url": "https://example.com", "prompt": "Read it"}, {}),
    ("mcp__shop__order", {"id": "1"}, {}),
], ids=["helper", "plan", "bypass", "deletes", "force", "git", "claude", "web", "mcp"])
def test_on_what_is_left_to_the_tab_shows_nowhere(world, tool, given, more):
    before = seen(world)
    switch(world.window, True)
    assert told(world.asks(given, tool, **more)) is None
    assert seen(world) == before and left_there() == []


def test_switched_off_in_settings_with_its_card_open_the_tab_has_it_again(world):
    before = seen(world)
    switch(world.window, True)
    run = world.asks(LS, "Bash")
    permit = offered(asking.permits_waiting)
    assert seen(world)["opens"] and world.window.permit_card.isVisible()
    switch(world.window, False)
    assert not world.window.permit_card.isVisible()
    assert asking.allow(permit) == asking.refuse(permit) == asking.OFF and run.poll() is None
    assert seen(world) == before
    world.says("busy")  # answered in its tab
    assert told(run) is None and left_there() == []


def test_a_question_is_answered_from_here_with_the_switch_off_as_before(world):
    run = world.asks(test_asking.TWO)
    asked = offered()
    assert asking.permits_waiting() == {} and asking.answer(asked, test_asking.BOTH) == ""
    assert told(run)["updatedInput"]["answers"] == test_asking.BOTH
