"""The bubble that answers: a session's question opened over Space, and what comes of your answer. The question's files
are the hook's own shape (asking.py); no session is asked anything. Skipped without the desktop extra."""

from __future__ import annotations

import importlib
import json
import os
import time
import uuid
from dataclasses import replace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import asking, sessions
from tabmancer.config import config_dir
from tabmancer.desktop import frame, graphspace, look, spacebubble
from tabmancer.desktop import main as desktop_main

look.fonts_for_offscreen()
K = Qt.Key
HEAD, SKY = QRect(400, 300, 30, 30), QRect(10, 50, 1180, 740)
ONE = {"question": "Which colour?", "header": "Colour", "multiSelect": False,
       "options": [{"label": "Red (Recommended)", "description": "warm"}, {"label": "Blue", "description": "cool"}]}
MANY = {"question": "Which extras?", "header": "Extras", "multiSelect": True,
        "options": [{"label": "Icon"}, {"label": "Border"}, {"label": "Shadow"}]}


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-bubble-tests"])


class Hooks:
    """The questions as the hook leaves them, and what the sessions say of themselves."""

    def __init__(self, folder) -> None:
        self.folder, self.registry = folder, []
        folder.mkdir(parents=True)

    def asks(self, session, *questions, plan="") -> asking.Asking:
        token, stamp = uuid.uuid4().hex, time.time() * 1000
        given = {"plan": plan} if plan else {"questions": list(questions)}
        (self.folder / f"{token}.json").write_text(json.dumps({
            "token": token, "session": session, "at": time.time(), "stamp": stamp, "input": given,
            "tool": "ExitPlanMode" if plan else "AskUserQuestion"}), encoding="utf-8")
        self.registry.append({"sessionId": session, "status": "waiting", "statusUpdatedAt": stamp})
        return asking.waiting()[session]

    def said(self, asked) -> dict | None:
        path = self.folder / f"{asked.token}.answer"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def takes(self, asked, *, sent=False) -> None:
        """The hook carries the answer; the session goes on, unless it is only sent."""
        (self.folder / f"{asked.token}.answer").rename(self.folder / f"{asked.token}.sent")
        (self.folder / f"{asked.token}.json").unlink()
        if not sent:
            self.registry.clear()


@pytest.fixture
def hooks(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    made = Hooks(config_dir() / asking.FOLDER)
    monkeypatch.setattr(sessions, "_registry_sessions", lambda: list(made.registry))
    monkeypatch.setattr(spacebubble, "DEAF", 0.0)
    return made


@pytest.fixture
def card(qapp, hooks):
    host = QWidget()
    host.resize(1200, 800)
    host.show()
    out = spacebubble.AnswerCard("#d97757", host)
    out.heard = []
    out.answered.connect(lambda *what: out.heard.append(("answered", *what)))
    out.tab_asked.connect(lambda *what: out.heard.append(("tab", *what)))
    out.failed.connect(lambda *what: out.heard.append(("failed", *what)))
    yield out
    out.looks.stop()
    out.leaves.stop()
    host.close()
    host.deleteLater()


def show(card, asked, head=HEAD, sky=SKY):
    card.show_for(asked, "shop", "api", "api · shop", "#4db6ac", head, sky, lively=False)


def test_a_click_on_an_option_is_the_answer(card, hooks):
    asked = hooks.asks("api", ONE)
    show(card, asked)
    assert [(r.label, r.best, r.description) for r in card.rows] == [("Red", True, "warm"), ("Blue", False, "cool")]
    QTest.mouseClick(card.rows[0], Qt.MouseButton.LeftButton)
    assert hooks.said(asked) == {"answers": {"Which colour?": "Red (Recommended)"}}  # the label as it was given
    assert card.isVisible() and card.line.text() == "Sending…" and not any(r.isEnabled() for r in card.rows)
    QTest.mouseClick(card.rows[1], Qt.MouseButton.LeftButton)
    assert card.heard == []
    hooks.takes(asked)
    card.look_again()
    assert card.heard == [("answered", "shop", "api", "Red")] and not card.isVisible() and not card.looks.isActive()


def test_the_second_click_of_a_double_one_answers_nothing(card, hooks, monkeypatch):
    monkeypatch.setattr(spacebubble, "DEAF", 60.0)
    asked = hooks.asks("api", ONE)
    show(card, asked)
    QTest.mouseClick(card.rows[0], Qt.MouseButton.LeftButton)
    assert hooks.said(asked) is None and not card.rows[0].isChecked() and card.state == "waiting"


def test_several_questions_go_together_and_own_words_stand_beside_the_options(card, hooks):
    asked = hooks.asks("api", ONE, MANY)
    show(card, asked)
    assert not card.go.isEnabled()
    QTest.keyClick(card, K.Key_2)  # its number picks it, and the next one comes
    assert card.step == 1 and hooks.said(asked) is None and not card.go.isEnabled()
    QTest.keyClick(card, K.Key_3)
    QTest.keyClick(card, K.Key_1)
    QTest.keyClick(card, K.Key_2)
    QTest.keyClick(card, K.Key_2)  # ticked, and not again
    QTest.keyClicks(card.box, "a ribbon")
    card.back.click()
    assert card.step == 0 and [r.isChecked() for r in card.rows] == [False, True]
    QTest.keyClicks(card.box, "dark green")  # your own words in the option's place
    assert not any(r.isChecked() for r in card.rows)
    QTest.keyClick(card.box, K.Key_Return)
    assert card.step == 1 and card.box.text() == "a ribbon"
    QTest.keyClick(card.box, K.Key_Return)
    assert hooks.said(asked) == {"answers": {"Which colour?": "dark green", "Which extras?": ["Icon", "Shadow", "a ribbon"]}}


def test_with_less_room_the_card_stays_in_sight_with_what_you_did(card, hooks):
    room = QRect(10, 50, 460, 330)
    card.show_for(hooks.asks("api", plan="# Search\n\n" + "\n".join(f"- step {i}" for i in range(200))), "shop", "api", "api", "#9ccc65", HEAD, SKY, lively=False)
    card.plan.verticalScrollBar().setValue(card.plan.verticalScrollBar().maximum())
    QTest.keyClicks(card.box, "smaller steps")
    card.follow(HEAD, room)
    assert room.contains(card.geometry()) and card.box.text() == "smaller steps" and card.back.isEnabled()
    assert card.plan.verticalScrollBar().value() == card.plan.verticalScrollBar().maximum() > 0
    card.follow(HEAD, SKY)
    assert SKY.contains(card.geometry()) and card.plan.height() > 200
    card.leave()
    card.show_for(hooks.asks("api", ONE, MANY), "shop", "api", "api", "#9ccc65", HEAD, SKY, lively=False)
    card.pick("Blue")  # and on to the second
    card.pick("Border")
    card.follow(HEAD, room)
    assert card.step == 1 and [row.isChecked() for row in card.rows] == [False, True, False] and card.answers()["Which colour?"] == "Blue"


def test_a_plan_is_there_whole_and_its_words_are_not_lost_in_an_ok(card, hooks):
    plan = "# Search\n\n" + "\n".join(f"- step {i}" for i in range(200)) + "\n\nThe last line."
    asked = hooks.asks("api", plan=plan)
    show(card, asked)
    assert "step 0" in card.plan.toPlainText() and card.plan.toPlainText().endswith("The last line.")
    assert card.plan.verticalScrollBar().maximum() > 0 and SKY.contains(card.geometry())
    assert card.go.isEnabled() and not card.back.isEnabled()
    QTest.keyClick(card, K.Key_Return)  # a plan is approved by its button alone
    assert hooks.said(asked) is None
    QTest.keyClicks(card.box, "smaller steps")
    assert not card.go.isEnabled() and card.back.isEnabled()
    card.back.click()
    assert hooks.said(asked) == {"plan": "back", "words": "smaller steps"}
    other = hooks.asks("web", plan="Do it")
    show(card, other)
    card.go.click()
    assert hooks.said(other) == {"plan": "ok"}


@pytest.mark.parametrize(("end", "words"), [("gone", "not waiting any more"), ("elsewhere", "elsewhere")])
def test_answered_where_you_did_not_look_it_says_so_and_keeps_your_words(card, hooks, end, words):
    asked = hooks.asks("api", ONE)
    show(card, asked)
    QTest.keyClicks(card.box, "purple")
    path = hooks.folder / f"{asked.token}.json"
    if end == "gone":
        path.unlink()
    else:
        path.with_suffix(".answer").write_text("{}", encoding="utf-8")
    QTest.keyClick(card.box, K.Key_Return)  # sent into nothing: said, never taken for an answer
    assert card.isVisible() and card.rows == [] and words in card.line.text() and card.box.text() == "purple"
    assert card.go is None and card.heard == [] and not card.leaves.isActive()  # your words stay till you close it


def test_one_answered_in_its_tab_closes_by_itself_when_you_typed_nothing(card, hooks):
    asked = hooks.asks("api", ONE)
    show(card, asked)
    (hooks.folder / f"{asked.token}.json").unlink()
    card.look_again()
    assert card.isVisible() and card.leaves.isActive()
    card.leaves.timeout.emit()
    assert not card.isVisible()


@pytest.mark.parametrize("shut", [False, True])
def test_an_answer_not_taken_is_said_even_when_the_card_is_closed(card, hooks, monkeypatch, shut):
    monkeypatch.setattr(asking, "TAKEN_WITHIN", -1.0)
    asked = hooks.asks("api", ONE)
    show(card, asked)
    card.rows[1].click()
    if shut:
        QTest.keyClick(card, K.Key_Escape)
        assert card.looks.isActive()
    hooks.takes(asked, sent=True)
    card.look_again()
    if shut:
        assert card.heard == [("failed", "shop", "api")]
    else:
        assert "did not take" in card.line.text() and card.heard == []
        card.tab.click()
        assert card.heard == [("tab", "shop", "api")] and not card.isVisible()


def test_what_you_typed_is_there_when_you_open_it_again(card, hooks):
    asked, other = hooks.asks("api", MANY), hooks.asks("web", ONE)
    show(card, asked)
    card.rows[1].click()
    QTest.keyClicks(card.box, "and a bow")
    QTest.keyClick(card.box, K.Key_Escape)
    assert not card.isVisible() and hooks.said(asked) is None
    show(card, other)
    show(card, asked)
    assert [r.isChecked() for r in card.rows] == [False, True, False] and card.box.text() == "and a bow"


@pytest.mark.parametrize("head", [HEAD, QRect(400, 60, 30, 30), QRect(400, 740, 30, 30), QRect(1150, 400, 30, 30), QRect(20, 400, 30, 30)])
@pytest.mark.parametrize("plan", ["", "\n\n".join(f"Line {i}" for i in range(80))])
def test_it_stays_in_the_open_sky_and_off_its_head(card, hooks, head, plan):
    show(card, hooks.asks("api", plan=plan) if plan else hooks.asks("api", ONE, MANY), head)
    first = card.geometry()
    assert SKY.contains(first) and not first.intersects(head)
    if not plan:
        card.rows[0].click()  # the taller question does not move it to another side
        assert SKY.contains(card.geometry()) and not card.geometry().intersects(head) and card.x() == first.x()


# --- in the window ---------------------------------------------------------------------------------------

@pytest.fixture
def window(qapp, hooks, monkeypatch):
    real = graphspace.members_of

    def one_asks(snap, **more):
        members, links = real(snap, **more)
        at = next((i for i, m in enumerate(members) if m.team and m.live and m.session), None)
        if at is not None:
            members[at] = replace(members[at], state="asks", asks="Colour")
        return members, links

    monkeypatch.setattr(graphspace, "members_of", one_asks)
    monkeypatch.setattr(asking, "_folder", lambda: hooks.folder)  # the made-up world has a folder of its own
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


def test_a_question_is_answered_in_space_and_its_tick_flies_once(qapp, window, hooks):
    space, card = window.teams.space, window.answer_card
    space.gathered_till = 0.0
    node = next(n for n in space.space.alive() if n.session and n.live and n.state == "asks")
    space.grab()
    asked = hooks.asks(node.session, ONE)
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=space.bubbles[node.key].box.center().toPoint())
    assert card.isVisible() and card.asking == asked and window.heard == [] and space.opened == node.session
    card.rows[1].click()
    hooks.takes(asked)
    card.look_again()
    assert not card.isVisible() and space.opened == ""
    assert node.state == "working" and space.answered[node.key].words == "Blue"
    assert [g.special for g in space.flows.going] == ["own.answer"] and space.user_shots == []
    window.teams.set(window.snap)  # a reading from before the answer: still asking there, answered here
    assert node.state == "working" and len(space.flows.going) == 1


def test_one_that_cannot_be_answered_here_goes_to_its_tab_and_says_why(window, monkeypatch):
    said = []
    monkeypatch.setattr(window, "say", lambda words, *more: said.append(words))
    monkeypatch.setattr(asking, "why_not", lambda session: "Answer in its tab.")
    node = next(n for n in window.teams.space.space.alive() if n.session and n.live and n.state == "asks")
    window.canvas_answer(node.team, node.session)
    assert window.heard == [("focus", node.team, node.session)] and said == ["Answer in its tab."]
    assert not window.answer_card.isVisible()


def test_bits_place_by_a_head_is_off_the_open_question_and_the_panels(window, hooks):
    node = next(n for n in window.teams.space.space.alive() if n.session and n.live and n.state == "asks")
    window.teams.space.grab()
    hooks.asks(node.session, ONE)
    window.canvas_answer(node.team, node.session)
    spot, panels = window.canvas_spot_beside(node.session, QSize(52, 52)), window.canvas.panels()
    card = QRect(window.answer_card.mapToGlobal(QPoint(0, 0)), window.answer_card.size())
    assert spot is not None and card in panels and not any(spot.intersects(panel) for panel in panels)
    window.canvas.set_mode("list")
    assert window.canvas_spot_beside(node.session, QSize(52, 52)) is None


def test_it_goes_with_its_head_and_closes_with_the_space(qapp, window, hooks):
    space, card = window.teams.space, window.answer_card
    node = next(n for n in space.space.alive() if n.session and n.live)
    hooks.asks(node.session, ONE)
    window.canvas_answer(node.team, node.session)
    was = QPoint(card.anchor.center())
    space.cam.x += 60 / space.cam.s
    window.canvas_answer_follow()
    assert card.anchor.center() != was
    window.canvas.set_mode("list")
    assert not card.isVisible()
