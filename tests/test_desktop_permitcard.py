"""The permission card: a session's request read whole and allowed or refused from the window. The requests' files are the
hook's own shape (asking.py); no session is asked anything. Skipped without the desktop extra."""

from __future__ import annotations

import importlib
import json
import os
import time
import uuid
from dataclasses import replace
from datetime import datetime

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import asking, sessions
from tabmancer.config import config_dir
from tabmancer.desktop import frame, graphspace, look, permitcard, spacebubble
from tabmancer.desktop import main as desktop_main

look.fonts_for_offscreen()
K = Qt.Key
HEAD, SKY = QRect(400, 300, 30, 30), QRect(10, 50, 1180, 740)
LONG = "\n".join(f"echo step {n}" for n in range(60))


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-permit-tests"])


class Hooks:
    def __init__(self, folder) -> None:
        self.folder, self.registry = folder, []

    def asks(self, session, tool="Bash", **given) -> asking.Permit:
        token, stamp = uuid.uuid4().hex, time.time() * 1000
        (self.folder / f"{token}.json").write_text(json.dumps({
            "token": token, "session": session, "at": time.time(), "stamp": stamp, "input": given or {"command": "npm test"},
            "tool": tool, "cwd": "C:/demo/shop"}), encoding="utf-8")
        self.registry[:] = [{"sessionId": session, "status": "waiting", "statusUpdatedAt": stamp}]
        return asking.permits_waiting()[session]

    def said(self, permit) -> dict | None:
        path = self.folder / f"{permit.token}.answer"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def takes(self, permit) -> None:
        (self.folder / f"{permit.token}.answer").rename(self.folder / f"{permit.token}.sent")
        (self.folder / f"{permit.token}.json").unlink()
        self.registry.clear()


@pytest.fixture
def hooks(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    assert asking.switch_permits(True)
    made = Hooks(config_dir() / asking.FOLDER)
    monkeypatch.setattr(sessions, "_registry_sessions", lambda: list(made.registry))
    monkeypatch.setattr(asking, "_folder", lambda: made.folder)
    monkeypatch.setattr(spacebubble, "DEAF", 0.0)
    return made


@pytest.fixture
def card(qapp, hooks):
    over = QWidget()
    over.resize(1200, 800)
    over.show()
    made = permitcard.PermitCard("#d97757", over)
    made.told = []
    made.settled.connect(lambda *what: made.told.append(what))
    yield made
    made.looks.stop()
    over.close()
    over.deleteLater()


def shown(card, permit, bounds=SKY):
    card.show_for(permit, "shop", permit.session_id, "tests · shop", "#8bd450", HEAD, bounds, lively=False)
    return card


def click(button):
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def test_allowed_with_the_mouse_and_told_once_the_session_has_it(card, hooks):
    permit = hooks.asks("s")
    click(shown(card, permit).yes)
    assert hooks.said(permit) == {"permit": "allow"} and card.isVisible() and card.told == []
    assert not card.yes.isEnabled() and not card.no.isEnabled()
    hooks.takes(permit)
    card.look_again()
    assert not card.isVisible() and card.told == [("shop", "s", True, "")]


def marked(text) -> list[str]:
    """The rows as they are painted: a side's sign, its words, and ↵ with its colour where a line end is drawn."""
    image, out = text.viewport().grab().toImage(), []
    for k, row in enumerate(text.rows):
        words = "".join(run for run, _ in row.runs)
        x = text.left + (text.metrics.horizontalAdvance(permitcard.AS_IT_IS + words) if words else 0.0)
        y = text.pad + (k + 0.5) * text.step + 1
        ground = image.pixelColor(image.width() - 4, round(y))
        seen = [image.pixelColor(round(x + dx), round(y - 2)) for dx in (12, 13, 14)]
        ink = max(seen, key=lambda c: abs(c.red() - ground.red()) + abs(c.green() - ground.green()) + abs(c.blue() - ground.blue()))
        kind = "" if ink == ground else "red" if ink.red() > ink.green() + 40 else "green" if ink.green() > ink.red() + 40 else "grey"
        out.append(row.side + words + (f"↵{kind}" if kind else ""))
    return out


@pytest.mark.parametrize("tool, given, rows", [
    ("Edit", ("pears", "cherries"), ["-pears", "+cherries"]),
    ("Edit", ("pears", "cherries\n"), ["-pears", "+cherries↵grey", "+"]),
    ("Edit", ("pears\n", "cherries"), ["-pears↵grey", "-", "+cherries"]),
    ("Edit", ("pears\n", "cherries\n"), ["-pears↵grey", "+cherries↵grey", " "]),
    ("Edit", ("pears", "pears\nplums"), [" pears↵green", "+plums"]),
    ("Edit", ("pears\nplums", "pears"), [" pears↵red", "-plums"]),
    ("Write", "pears\nplums", ["+pears↵grey", "+plums"]),
    ("Write", "pears\nplums\n", ["+pears↵grey", "+plums↵grey", "+"]),
    ("Bash", "pears\nplums", ["pears↵grey", "plums"])])
def test_a_line_end_is_drawn_only_where_the_text_has_one(card, hooks, tool, given, rows):
    asked = {"Edit": lambda: {"file_path": "C:/demo/a.txt", "old_string": given[0], "new_string": given[1]},
             "Write": lambda: {"file_path": "C:/demo/a.txt", "content": given}, "Bash": lambda: {"command": given}}[tool]()
    assert marked(shown(card, hooks.asks("s", tool, **asked)).text) == rows


def test_no_key_allows(card, hooks, qapp):
    permit = hooks.asks("s", command=LONG)
    shown(card, permit)
    card.text.verticalScrollBar().setValue(99999)
    assert card.yes.isEnabled() and card.yes.focusPolicy() == Qt.FocusPolicy.NoFocus
    for target in (card, card.yes, card.box):
        for key in (K.Key_Space, K.Key_Y, K.Key_1, K.Key_A):
            QTest.keyClick(target, key)
            QTest.keyClick(target, key, Qt.KeyboardModifier.AltModifier)
        card.box.clear()
        card.typed("")
    QTest.keyClick(card.yes, K.Key_Return)
    assert hooks.said(permit) is None


def test_enter_refuses_and_its_turn_stops(card, hooks):
    permit = hooks.asks("s")
    QTest.keyClick(shown(card, permit).no, K.Key_Return)
    assert hooks.said(permit) == {"permit": "refuse", "words": ""}


def test_refused_with_words_and_no_allowing_while_there_are_any(card, hooks):
    permit = hooks.asks("s")
    shown(card, permit)
    QTest.keyClicks(card.box, "ask first")
    assert not card.yes.isEnabled() and card.no.text() == "Refuse with this"
    card.box.selectAll()
    QTest.keyClick(card.box, K.Key_Delete)
    assert card.yes.isEnabled()
    QTest.keyClicks(card.box, "ask first")
    QTest.keyClick(card.box, K.Key_Return)
    assert hooks.said(permit) == {"permit": "refuse", "words": "ask first"}


def test_allow_sleeps_till_the_end_was_in_sight(card, hooks):
    permit = hooks.asks("s", command=LONG)
    shown(card, permit)
    assert not card.yes.isEnabled() and "below" in card.line.text() and card.text.under() > 0
    click(card.yes)
    card.pressed = permit.token
    card.allow()  # not even so
    assert hooks.said(permit) is None
    card.text.verticalScrollBar().setValue(card.text.verticalScrollBar().maximum())
    assert card.yes.isEnabled() and card.line.text() == ""
    card.text.verticalScrollBar().setValue(0)
    assert card.yes.isEnabled()  # it was read
    shown(card, other := hooks.asks("s", command=LONG + "\nrm x"))
    assert not card.yes.isEnabled() and card.permit == other  # another one is read anew


def test_a_very_long_files_name_is_read_to_its_end_too(card, hooks):
    permit = hooks.asks("s", "Write", file_path="C:/demo/" + "/".join(["folder with a long name"] * 40) + "/run.py", content="x")
    shown(card, permit)
    assert card.text.seen and not card.yes.isEnabled()
    card.where.verticalScrollBar().setValue(99999)
    assert card.yes.isEnabled()


def test_what_was_pressed_is_what_is_allowed(card, hooks):
    first = hooks.asks("s")
    shown(card, first)
    QTest.mousePress(card.yes, Qt.MouseButton.LeftButton)
    second = hooks.asks("s", command="npm publish")
    shown(card, second)  # another one under the finger
    card.yes.clicked.emit()
    assert hooks.said(first) is None and hooks.said(second) is None


def test_deaf_for_a_moment_after_it_opens_and_after_it_moves(card, hooks, monkeypatch):
    monkeypatch.setattr(spacebubble, "DEAF", 0.4)
    permit = hooks.asks("s")
    shown(card, permit)
    click(card.yes)
    click(card.no)
    assert hooks.said(permit) is None
    card.since -= 1.0
    card.follow(HEAD.translated(200, 60), SKY)
    click(card.yes)
    assert hooks.said(permit) is None
    card.since -= 1.0
    click(card.yes)
    assert hooks.said(permit) == {"permit": "allow"}


def test_answered_in_its_tab_it_says_so_and_cannot_be_allowed(card, hooks):
    permit = hooks.asks("s")
    shown(card, permit)
    (hooks.folder / f"{permit.token}.json").unlink()
    hooks.registry.clear()
    card.look_again()
    assert card.isVisible() and card.line.text() == "It is not waiting any more." and not card.yes.isVisible() and not card.no.isVisible()
    assert card.told == [] and card.leaves.isActive()


def test_with_the_switch_off_meanwhile_nothing_is_sent(card, hooks):
    permit = hooks.asks("s")
    shown(card, permit)
    asking.switch_permits(False)
    click(card.yes)
    assert hooks.said(permit) is None and card.line.text() == asking.OFF


def test_esc_only_closes_and_your_words_are_kept(card, hooks):
    permit = hooks.asks("s")
    shown(card, permit)
    QTest.keyClicks(card.box, "not now")
    QTest.keyClick(card.box, K.Key_Escape)
    assert not card.isVisible() and hooks.said(permit) is None
    assert shown(card, permit).box.text() == "not now"


@pytest.mark.parametrize("bounds", [SKY, QRect(10, 50, 460, 330)])
@pytest.mark.parametrize("tool, given", [
    ("Bash", {"command": LONG, "description": "words " * 400}),
    ("Edit", {"file_path": "C:/demo/a.py", "old_string": LONG, "new_string": LONG.replace("7", "8"), "replace_all": True}),
    ("Bash", {"command": "x" * 3000})])
def test_all_of_it_wraps_and_the_card_stays_in_its_place(card, hooks, bounds, tool, given):
    shown(card, hooks.asks("s", tool, **given), bounds)
    assert bounds.adjusted(-1, -1, 1, 1).contains(card.geometry())
    said = "".join(text for row in card.text.rows for text, _ in row.runs)
    assert said == "".join(text for line in card.written.lines for text, _ in line.runs)
    room = card.text.width() - 10
    for row in card.text.rows:
        assert card.text.left + sum(card.text.plate(t) + 2 if m else card.text.metrics.horizontalAdvance(t) for t, m in row.runs) <= room


@pytest.mark.parametrize("bounds", [SKY, QRect(10, 50, 460, 330)])
@pytest.mark.parametrize("command, marks", [
    ("echo ok" + " " * 3000 + "; next", 1), ("echo ok" + "\t" * 400 + "; next", 400), ("echo ok" + "\n" * 300 + "next", 0),
    ("first\recho ok", 1), ("a\x00b\x1b[2Kc", 2), ("echo \u202e x ; txt.a\u202c b", 2), ("e" + "\u0301" * 900 + "; next", 900),
    ("echo " + "\u6f22\u5b57" * 500 + "; next", None), ("echo " + "\ufdfd" * 200 + "; next", None)],
    ids=["spaces", "tabs", "lines", "return", "escape", "turned", "accents", "wide letters", "widest letter"])
def test_nothing_of_it_can_be_put_out_of_sight(card, hooks, command, marks, bounds):
    """What pushes the end away, writes over the beginning or turns the order round is drawn, or keeps Allow asleep."""
    shown(card, hooks.asks("s", command=command), bounds)
    text = card.text
    assert "".join(t for row in text.rows for t, _ in row.runs) == "".join(t for line in card.written.lines for t, _ in line.runs)
    for row in text.rows:
        wide = sum(text.plate(t) + 2 if m else text.metrics.horizontalAdvance(permitcard.AS_IT_IS + t) for t, m in row.runs)
        assert text.left + wide <= text.viewport().width()
    if marks is not None:
        assert sum(m for row in text.rows for _, m in row.runs) == marks
    assert card.yes.isEnabled() is (text.under() == 0)
    assert bounds.contains(card.geometry()) and card.rect().contains(QRect(text.mapTo(card, QPoint(0, 0)), text.size()))


def test_of_two_at_once_the_one_you_read_is_allowed(card, hooks):
    first = hooks.asks("s")
    time.sleep(0.02)
    second = hooks.asks("s", command="npm publish")
    shown(card, first)
    assert asking.permits_waiting()["s"] == second
    click(card.yes)
    assert hooks.said(first) == {"permit": "allow"} and hooks.said(second) is None


def test_a_late_yes_is_not_written_where_nobody_waits_any_more(card, hooks):
    permit = hooks.asks("s")
    shown(card, permit)
    os.utime(hooks.folder / f"{permit.token}.json", (1, 1))  # its hook is gone, its session closed
    click(card.yes)
    assert hooks.said(permit) is None and card.state == "gone" and not card.yes.isVisible() and card.told == []


def test_a_session_closed_after_your_yes_is_not_told_as_allowed(card, hooks):
    permit = hooks.asks("s")
    click(shown(card, permit).yes)
    hooks.registry.clear()
    for suffix in (".json", ".answer"):
        (hooks.folder / f"{permit.token}{suffix}").unlink()
    card.look_again()
    assert card.state == "gone" and card.told == []


def test_with_less_room_it_stays_in_sight(card, hooks):
    shown(card, hooks.asks("s", command=LONG))
    room = QRect(10, 50, 460, 330)
    card.follow(HEAD, room)
    assert room.contains(card.geometry())


def test_laid_out_for_another_room_it_has_your_words_and_what_was_read_and_no_press_goes_over(card, hooks, monkeypatch):
    permit = hooks.asks("s", command=LONG)
    shown(card, permit)
    bar = card.text.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    small, wide = QRect(10, 50, 460, 330), SKY
    card.follow(HEAD, small)
    assert not card.yes.isEnabled() and "below" in card.line.text() and 0 < card.text.verticalScrollBar().value()  # not read to its end
    card.text.verticalScrollBar().setValue(card.text.verticalScrollBar().maximum())
    assert card.yes.isEnabled()
    QTest.mousePress(card.yes, Qt.MouseButton.LeftButton)
    monkeypatch.setattr(spacebubble, "DEAF", 0.4)
    card.follow(HEAD, wide)
    assert card.yes.isEnabled() and card.pressed == "" and wide.contains(card.geometry())  # read is read
    QTest.mouseRelease(card.yes, Qt.MouseButton.LeftButton)
    click(card.yes)  # deaf: it stands elsewhere
    assert hooks.said(permit) is None
    card.box.setFocus()
    QTest.keyClicks(card.box, "use the test key")
    card.box.setCursorPosition(3)
    card.follow(HEAD, small)
    assert card.words == card.box.text() == "use the test key" and card.box.cursorPosition() == 3
    assert not card.yes.isEnabled() and small.contains(card.geometry())


def test_a_command_that_stood_there_whole_is_at_its_beginning_in_a_smaller_room(card, hooks):
    shown(card, hooks.asks("s", command="\n".join(f"echo step {n}" for n in range(16))))
    assert card.text.verticalScrollBar().maximum() == 0
    card.follow(HEAD, QRect(10, 50, 460, 330))
    assert card.text.verticalScrollBar().maximum() > 0 == card.text.verticalScrollBar().value()


def test_it_says_that_the_files_name_goes_on(card, hooks):
    shown(card, hooks.asks("s", "Write", file_path="C:/demo/" + "/".join(["folder with a long name"] * 40) + "/run.py", content="x"))
    assert not card.yes.isEnabled() and "name" in card.line.text()
    card.where.verticalScrollBar().setValue(card.where.verticalScrollBar().maximum())
    assert card.yes.isEnabled() and card.line.text() == ""


# --- in the window ---------------------------------------------------------------------------------------

@pytest.fixture
def window(qapp, hooks, monkeypatch):
    real = graphspace.members_of

    def one_needs(snap, **more):
        members, links = real(snap, **more)
        at = next(i for i, m in enumerate(members) if m.team and m.live and m.session)
        for i, m in enumerate(members):
            if m.state in ("needs", "asks"):
                members[i] = replace(m, state="working", asks="")
        members[at] = replace(members[at], state="needs", asks="")
        return members, links

    monkeypatch.setattr(graphspace, "members_of", one_needs)
    with frame.made_up_world(True):
        win = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            win.resize(1500, 880)
            win.show()
            win.poll()
            end = time.monotonic() + 15.0
            while win.waiting and time.monotonic() < end:
                qapp.processEvents()
                time.sleep(0.01)
            win.heard = []
            win.canvas_node_action = lambda *what: win.heard.append(what)
            yield win
        finally:
            win.settle()
            win.close()
            win.deleteLater()
            qapp.processEvents()


def needy(window):
    return next(n for n in window.teams.space.space.alive() if n.live and n.state == "needs")


def test_a_head_that_needs_your_ok_has_a_bubble_only_where_it_can_be_given_here(window, hooks):
    space, node = window.teams.space, needy(window)
    space.grab()
    assert node.key not in space.bubbles
    hooks.asks(node.session, command="npm run build")
    window.teams.set(window.snap)
    space.grab()
    assert node.key in space.bubbles and space.permits == {node.session: "npm run build"}
    hooks.asks(node.session, "Edit", file_path="C:\\demo\\src\\retry.py", old_string="a", new_string="b")
    window.teams.set(window.snap)
    assert space.permits == {node.session: "change retry.py"}
    asking.switch_permits(False)
    window.teams.set(window.snap)
    space.grab()
    assert node.key not in space.bubbles


def test_its_card_open_bits_words_about_it_go_and_others_stay(window, hooks):
    node = needy(window)
    other = next(n.session for n in window.teams.space.space.alive() if n.session and n.session != node.session)
    for spoken_of, stays in ((node.session, False), (other, True)):
        window.pet.say("news", spoken=window.spoken_of((spoken_of,)))
        window.permit_card.opened.emit(node.session)
        assert (window.pet.speech is not None) is stays


@pytest.mark.parametrize("how, state", [("allow", "working"), ("refuse", "idle"), ("words", "working")])
def test_answered_in_space_its_picture_flies_once(window, hooks, how, state):
    space, card, node = window.teams.space, window.permit_card, needy(window)
    space.gathered_till = 0.0
    permit = hooks.asks(node.session)
    window.teams.set(window.snap)
    space.grab()
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=space.bubbles[node.key].box.center().toPoint())
    assert card.isVisible() and card.permit == permit and space.opened == node.session and window.heard == []
    until = time.monotonic() + 3.0
    while not card.yes.isEnabled() and time.monotonic() < until:
        QTest.qWait(20)  # it opens
    if how == "words":
        QTest.keyClicks(card.box, "ask first")
    click(card.yes if how == "allow" else card.no)
    hooks.takes(permit)
    card.look_again()
    assert not card.isVisible() and space.opened == "" and node.state == state

    def flew():  # your OK as a body of squares, a refusal as its cross
        return [shot.kind for shot in space.user_shots] + [going.special for going in space.flows.going if going.b == node.key and going.special == "own.ok"]

    assert flew() == ["own.ok" if how == "allow" else "refused"]
    window.teams.set(window.snap)  # a reading from before the answer
    assert node.state == state and len(flew()) == 1
    hooks.asks(node.session, command="npm publish")
    real = graphspace.members_of
    try:  # the next one, a moment later: it needs you again
        graphspace.members_of = lambda snap, **more: ([replace(m, since=datetime.now()) if m.state == "needs" else m for m in real(snap, **more)[0]], real(snap, **more)[1])
        window.teams.set(window.snap)
    finally:
        graphspace.members_of = real
    space.grab()
    assert node.state == "needs" and space.permits == {node.session: "npm publish"} and node.key in space.bubbles


def test_a_bubble_whose_request_is_gone_leads_to_its_tab(window, hooks):
    node = needy(window)
    hooks.asks(node.session)
    window.teams.set(window.snap)
    asking.switch_permits(False)
    window.canvas_answer(node.team, node.session)
    assert not window.permit_card.isVisible() and window.heard == [("focus", node.team, node.session)]


def test_from_a_row_it_opens_beside_it_and_goes_with_the_view(window, hooks):
    node = needy(window)
    window.canvas.set_mode("table")
    permit = hooks.asks(node.session)
    row = QRect(window.canvas.mapToGlobal(QPoint(700, 200)), HEAD.size())
    assert window.look_permit(node.session, row) and window.permit_card.isVisible() and window.permit_card.permit == permit
    window.canvas_answer_follow()
    assert window.permit_card.isVisible()
    window.canvas.set_mode("space")
    assert not window.permit_card.isVisible()


def test_the_tip_says_what_it_wants(window, hooks):
    space, node = window.teams.space, needy(window)
    hooks.asks(node.session, command="npm run build")
    window.teams.set(window.snap)
    space.grab()
    at = space.bubbles[node.key].box.center()
    space.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, at, QPointF(space.mapToGlobal(at.toPoint())), Qt.MouseButton.NoButton,
                                     Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    assert "npm run build" in space.toolTip() and "allow or refuse" in space.toolTip()


def test_the_heads_that_move_do_not_keep_it_deaf(window, hooks, monkeypatch):
    monkeypatch.setattr(spacebubble, "DEAF", 0.4)  # as it is: a card that moves takes nothing for so long
    space, card, node = window.teams.space, window.permit_card, needy(window)
    permit = hooks.asks(node.session)
    window.teams.set(window.snap)
    assert space.lively()
    window.canvas_answer(node.team, node.session)
    until = time.monotonic() + 8.0
    while not (card.ready() and card.yes.isEnabled()) and time.monotonic() < until:
        QTest.qWait(20)
    click(card.yes)
    assert hooks.said(permit) == {"permit": "allow"}


def test_look_in_a_row_opens_its_card_and_a_click_elsewhere_or_another_view_closes_it(window, hooks):
    node = needy(window)
    window.canvas.set_mode("list")
    permit = hooks.asks(node.session, command=LONG)
    button = QRect(window.canvas.mapToGlobal(QPoint(700, 200)), HEAD.size())
    for away in (lambda: window.table.pressed.emit(window.table.currentIndex()), lambda: window.set_view("board")):
        window.table.look_asked.emit(node.session, button)
        assert window.permit_card.isVisible() and window.permit_card.permit == permit
        away()
        assert not window.permit_card.isVisible()
    window.set_view("table")
    asking.switch_permits(False)
    window.permits_switched()
    window.table.look_asked.emit(node.session, button)
    assert not window.permit_card.isVisible()


def test_in_the_window_of_docks_look_opens_its_card_too(window, hooks):
    node = needy(window)
    window.apply_workspace("classic", save=False)
    hooks.asks(node.session)
    window.look_from_row(node.session, QRect(window.mapToGlobal(QPoint(700, 300)), HEAD.size()))
    assert window.permit_card.isVisible() and window.permit_card.parentWidget() is window.table.window()
    window.apply_workspace("canvas", save=False)
    assert not window.permit_card.isVisible()
    window.canvas.set_mode("space")
    assert window.look_permit(node.session) in (True, False) and (
        not window.permit_card.isVisible() or window.permit_card.parentWidget() is window.canvas)


def test_an_ok_that_another_program_gave_is_told_once(window, hooks, monkeypatch):
    said = []
    monkeypatch.setattr(window, "say", lambda words, *_: said.append(words))
    permit = hooks.asks(needy(window).session)
    (hooks.folder / f"{permit.token}.sent").write_text(json.dumps(
        {"session": permit.session_id, "at": time.time() + 1, "allowed": True}), encoding="utf-8")
    window.tell_strangers()
    window.tell_strangers()
    assert len(said) == 1 and "allowed by another program" in said[0]


@pytest.mark.parametrize("allow", [True, False])
def test_allowed_or_refused_with_the_mouse_in_the_lists_row(window, hooks, qapp, monkeypatch, allow):
    """The whole way: the hook's file, the row, the mouse, the answer's file, the session has it."""
    from tabmancer.desktop import listdraw, listrows

    monkeypatch.setattr(listrows, "state_of", lambda session, real=listrows.state_of: "needs" if session.session_id == node.session else real(session))
    node, table = needy(window), window.table
    told = []
    monkeypatch.setattr(window.teams, "permitted_here", lambda *what: told.append(what))
    window.canvas.set_mode("list")
    permit = hooks.asks(node.session)
    table.show_key(node.session)
    table.show_rows()
    end = time.monotonic() + 5.0
    while (table.glide is not None or table.clock() < max(table.settled, table.stood)) and time.monotonic() < end:
        QTest.qWait(20)
    at = table.keys.index(node.session)
    boxes = dict(listdraw.answers(table.drawn[at], table.box(at), table.places))
    assert list(boxes) == [listdraw.ALLOW, listdraw.REFUSE]
    QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=boxes[listdraw.ALLOW if allow else listdraw.REFUSE].center().toPoint())
    assert hooks.said(permit) == ({"permit": "allow"} if allow else {"permit": "refuse", "words": ""}) and not told
    hooks.takes(permit)
    window.list_answers.look()
    assert told == [(node.session, allow, "")] and not window.list_answers.sent
