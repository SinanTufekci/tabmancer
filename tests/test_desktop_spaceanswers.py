"""What you answered the sessions (desktop/spaceanswers.py), read from their own files: told once, not at the first
look, not of a question turned down or a session closed. Skipped without the desktop extra."""

import importlib
import json
import os
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tabmancer.desktop import graphspace as G
from tabmancer.desktop import spaceanswers as A
from tabmancer.sessions import Exit

NOW = 1_800_000_000.0


def iso(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z")


def claude(at, *, answers=None, error="", text="", sidechain=False):
    block = {"type": "tool_result", "tool_use_id": "t1", "content": error or text or "Your questions have been answered"}
    if error:
        block["is_error"] = True
    record = {"type": "user", "timestamp": iso(at), "isSidechain": sidechain, "message": {"role": "user", "content": [block]}}
    if answers is not None:
        record["toolUseResult"] = {"questions": [{"question": q} for q in answers], "answers": answers}
    return record


def codex(at, output):
    return [{"timestamp": iso(at - 30), "type": "response_item",
             "payload": {"type": "function_call", "name": "request_user_input", "call_id": "c1", "arguments": "{}"}},
            {"timestamp": iso(at), "type": "response_item",
             "payload": {"type": "function_call_output", "call_id": "c1", "output": output}}]


def agy(at, *lines, began=600.0):
    return [{"type": "GENERIC", "status": "DONE", "created_at": iso(at - began),
             "content": f"Created At: {iso(at - began)}\nCompleted At: {iso(at)}\n" + "\n".join(lines)}]


class World:
    def __init__(self, tmp_path, cli="claude"):
        self.path, self.cli, self.answers, self.exit = tmp_path / "s1.jsonl", cli, A.Answers(), Exit.RUNNING
        self.path.write_text("", encoding="utf-8")

    def write(self, *records):
        with self.path.open("a", encoding="utf-8") as file:
            for record in records:
                file.write(json.dumps(record) + "\n")

    def look(self, state, at, asks="", live=True):
        snap = SimpleNamespace(sessions={"s1": SimpleNamespace(path=self.path, exit=self.exit)})
        member = G.Member("shop", "api", state=state, cli=self.cli, session="s1", asks=asks, live=live)
        return self.answers.new(snap, [member], now=at)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def test_an_answer_is_told_once_with_its_words(world):
    assert world.look("asks", NOW, "Colour") == []
    world.write(claude(NOW + 9, answers={"Which blue?": "The dark one (Recommended)", "How many?": "Two"}))
    assert world.look("working", NOW + 10) == [("shop/api", "answer", "The dark one")]
    assert world.look("working", NOW + 12) == [] == world.look("idle", NOW + 14)


def test_one_answered_before_the_window_opened_is_not_told(world):
    world.write(claude(NOW - 60, answers={"Which blue?": "Dark"}))
    assert world.look("working", NOW) == [] == world.look("idle", NOW + 2)
    world.look("asks", NOW + 4)  # another question: the old answer is not this one's
    assert world.look("working", NOW + 8) == []


@pytest.mark.parametrize("state", ["idle", "working"])
def test_a_question_turned_down_tells_nothing(world, state):
    world.look("asks", NOW, "Colour")
    world.write(claude(NOW + 5, error=A.REFUSED + " with this tool use. The tool use was rejected"))
    assert world.look(state, NOW + 6) == [] == world.look(state, NOW + 8)


def test_a_closed_session_tells_nothing(world):
    world.look("asks", NOW, "Colour")
    assert world.look("idle", NOW + 2, live=False) == []
    world.write(claude(NOW + 3, answers={"Which blue?": "Dark"}))
    assert world.look("working", NOW + 4) == []


def test_an_answer_written_a_little_later_is_told_then_and_not_long_after(world):
    world.look("asks", NOW, "Colour")
    assert world.look("working", NOW + 2) == []
    world.write(claude(NOW + 3, answers={"Which blue?": "Dark"}))
    assert [said.kind for said in world.look("working", NOW + 4)] == ["answer"]
    world.look("asks", NOW + 100, "Size")
    assert world.look("working", NOW + 102) == [] == world.look("working", NOW + 102 + A.LATE)
    world.write(claude(NOW + 130, answers={"Which size?": "Big"}))
    assert world.look("working", NOW + 131) == []


def test_one_question_after_another_tells_of_the_first(world):
    world.look("asks", NOW, "Colour")
    world.write(claude(NOW + 5, answers={"Which blue?": "Dark"}))
    assert [said.words for said in world.look("asks", NOW + 6, "Size")] == ["Dark"]
    world.write(claude(NOW + 9, error=A.REFUSED))
    assert world.look("idle", NOW + 10) == []


def test_a_plans_ok_is_an_answer(world):
    world.look("asks", NOW, "plan ready")
    world.write(claude(NOW + 5, text=A.PLAN_OK + ". You can now start coding."))
    assert world.look("working", NOW + 6) == [("shop/api", "answer", "OK")]


def test_another_calls_result_or_a_subagents_is_no_answer(world):
    world.look("asks", NOW, "Colour")
    world.write(claude(NOW + 4, text="total 3"), claude(NOW + 5, answers={"Its own?": "Yes"}, sidechain=True))
    assert world.look("working", NOW + 6) == []


def test_a_permission_given_or_refused(world):
    world.look("needs", NOW)
    assert world.look("working", NOW + 2) == [("shop/api", "given", "")]
    world.look("needs", NOW + 50)
    world.write(claude(NOW + 55, error=A.REFUSED + " with this tool use."))
    assert world.look("idle", NOW + 56) == [("shop/api", "refused", "")]
    world.look("needs", NOW + 90)
    assert world.look("idle", NOW + 92) == []  # no word of it: not said


@pytest.mark.parametrize("output, told", [
    (json.dumps({"answers": {"q1": {"answers": ["Dark"]}}}), [("shop/api", "answer", "Dark")]),
    (json.dumps({"answers": {"q1": {"answers": []}}}), []),
    ("request_user_input was cancelled", [])])
def test_codex_says_it_in_the_calls_output(tmp_path, output, told):
    world = World(tmp_path, "codex")
    world.look("asks", NOW, "Colour")
    world.write(*codex(NOW + 5, output))
    assert world.look("working", NOW + 6) == told


def test_codex_stopped_with_esc_tells_nothing_of_a_question_and_a_cross_of_a_permission(tmp_path):
    world = World(tmp_path, "codex")
    for state, told in (("asks", []), ("needs", [("shop/api", "refused", "")])):
        world.look(state, NOW)
        world.write({"timestamp": iso(NOW + 5), "type": "event_msg", "payload": {"type": "turn_aborted"}})
        assert world.look("idle", NOW + 6) == told


@pytest.mark.parametrize("lines, told", [
    (["A1: (Recommended) Both of them", "A2: User Skipped"], [("shop/api", "answer", "Both of them")]),
    (["A1: User Skipped"], [])])
def test_agy_says_it_in_answer_lines_by_when_they_were_done(tmp_path, monkeypatch, lines, told):
    world = World(tmp_path, "agy")
    monkeypatch.setattr("tabmancer.agy.transcript_path", lambda session: world.path)
    world.look("asks", NOW, "Colour")
    world.write(*agy(NOW + 5, *lines))  # its call began long before
    assert world.look("working", NOW + 6) == told


def test_agys_refusal(tmp_path, monkeypatch):
    world = World(tmp_path, "agy")
    monkeypatch.setattr("tabmancer.agy.transcript_path", lambda session: world.path)
    world.look("needs", NOW)
    world.write(*agy(NOW + 5, '"run": user denied permission to run command:'))
    assert world.look("working", NOW + 6) == [("shop/api", "refused", "")]


def test_only_the_end_of_a_long_file_is_read(world, monkeypatch):
    world.write(*({"type": "assistant", "timestamp": iso(NOW - 500), "message": {"content": "x" * 900}} for _ in range(600)))
    world.look("asks", NOW, "Colour")
    world.write(claude(NOW + 5, answers={"Which blue?": "Dark"}))
    read = []
    tail = A.tail
    monkeypatch.setattr(A, "tail", lambda path, much: read.append(much) or tail(path, much))
    assert len(world.look("working", NOW + 6)) == 1 and read == [A.PARTS[0]]
    world.path.unlink()  # gone: nothing told, nothing broken
    world.look("asks", NOW + 50, "Size")
    assert world.look("working", NOW + 52) == []


def test_a_permission_given_here_is_not_told_again_and_the_next_one_is_seen_at_once():
    at, later = datetime(2026, 1, 1, 9), datetime(2026, 1, 1, 10)
    m = G.Member("shop", "api", state="needs", session="s", since=at)
    answers = A.Answers()
    answers.mine_permit("s", at, stops=False, now=100.0)
    assert [one.state for one in answers.shown([m], 101.0)] == ["working"]
    assert [one.state for one in answers.shown([replace(m, since=later)], 101.0)] == ["needs"]
    assert [one.state for one in answers.shown([m], 106.0)] == ["needs"]  # it did not take it
    answers.mine_permit("s", at, stops=True, now=100.0)
    assert [one.state for one in answers.shown([m], 101.0)] == ["idle"]
    answers.new(None, [replace(m, since=later)], 102.0)
    assert not answers.waits["s"].told  # what comes of the next one is told
