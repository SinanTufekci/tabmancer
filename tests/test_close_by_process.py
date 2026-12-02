"""An agy tab closed by its process where its title finds none (an agy a person opened by hand, or two that
share a title), and the agy waited for until it has exited: x twice on a team (actions.close_tabs) and a
handover (handover.close). The tab itself is never touched here: focus is stood in."""

from __future__ import annotations

import os

import pytest

from tabmancer import actions, agy, focus, handover, teambus
from tabmancer.sessions import Exit, Session


def open_one(sid: str, title: str, cli: str = "agy") -> Session:
    return Session(session_id=sid, path=None, title=title, exit=Exit.RUNNING, live_state="idle", cli=cli)


@pytest.fixture
def windows(monkeypatch):
    """On Windows, the tabs and the processes stood in: `tabs` the titles a tab has, `pids` each conversation's
    agy, `running` the pids not exited yet; `done` what was asked, in order."""
    world = {"tabs": set(), "pids": {}, "running": set(), "done": []}
    monkeypatch.setattr(handover.sys, "platform", "win32")

    def close_tab(title: str) -> bool:
        world["done"].append(("title", title))
        return title in world["tabs"]

    def pid_for(session_id: str) -> int | None:
        world["done"].append(("pid", session_id))
        return world["pids"].get(session_id)

    def close_process(pid: int, timeout: float = 10) -> bool:
        world["done"].append(("process", pid))
        return pid in world["pids"].values()

    monkeypatch.setattr(focus, "close_tab", close_tab)
    monkeypatch.setattr(focus, "close_process", close_process)
    monkeypatch.setattr(agy, "pid_for", pid_for)
    monkeypatch.setattr(teambus, "process_info", lambda pid: {"pid": pid, "procStart": "7"})
    monkeypatch.setattr(teambus, "runs", lambda info: info["pid"] in world["running"])
    monkeypatch.setattr(handover.time, "sleep", lambda seconds: world["running"].clear())  # gone a moment later
    return world


def test_only_an_agy_on_windows_is_told_by_its_process(monkeypatch):
    twin_a, twin_b = open_one("a", "Antigravity"), open_one("b", "Antigravity")
    monkeypatch.setattr(handover.sys, "platform", "win32")
    assert handover.cannot_close(twin_a, [twin_a, twin_b]) is None  # its process tells it apart
    assert handover.cannot_close(open_one("c", ""), []) is None  # no title: its process too
    claude_a, claude_b = open_one("a", "Checkout", "claude"), open_one("b", "Checkout", "claude")
    assert "same title" in handover.cannot_close(claude_a, [claude_a, claude_b])  # Claude's: by title only
    monkeypatch.setattr(handover.sys, "platform", "linux")
    assert "same title" in handover.cannot_close(twin_a, [twin_a, twin_b])  # no process to look for
    assert handover.agy_process(twin_a) is None


def test_a_hand_opened_agy_is_closed_by_its_process_and_waited_for(windows):
    session = open_one("conv-1", "Fix the login")
    windows["pids"]["conv-1"] = 4242
    windows["running"].add(4242)
    handover.close(session, [session])
    assert windows["done"][0] == ("pid", "conv-1")  # its process found before its tab closes
    assert ("title", "Fix the login") in windows["done"] and windows["done"][-1] == ("process", 4242)
    assert not windows["running"]  # it returned once that agy had exited


def test_an_agy_tab_found_by_its_title_is_waited_for_too(windows):
    session = open_one("conv-1", "Fix the login")
    windows["tabs"].add("Fix the login")
    windows["pids"]["conv-1"] = 4242
    windows["running"].add(4242)
    handover.close(session, [session])
    assert ("process", 4242) not in windows["done"] and not windows["running"]


def test_an_agy_still_running_after_its_tab_closed_is_said(windows, monkeypatch):
    session = open_one("conv-1", "Fix the login")
    windows["pids"]["conv-1"] = 4242
    windows["running"].add(4242)
    monkeypatch.setattr(handover.time, "sleep", lambda seconds: None)  # it never exits
    monkeypatch.setattr(handover, "AGY_EXIT_SECONDS", 0)
    with pytest.raises(handover.HandoverError, match="still running"):  # the next must not resume it meanwhile
        handover.close(session, [session])


def test_two_agys_of_one_title_close_by_process_alone_never_a_namesakes_tab(windows):
    mine, other = open_one("conv-1", "Antigravity"), open_one("conv-2", "Antigravity")
    windows["tabs"].add("Antigravity")  # one tab of that name: it may be the other's
    windows["pids"]["conv-1"] = 4242
    handover.close(mine, [mine, other])
    assert ("title", "Antigravity") not in windows["done"] and ("process", 4242) in windows["done"]
    del windows["pids"]["conv-1"]  # not certain which agy holds it: nothing closed, and said
    windows["done"].clear()
    with pytest.raises(handover.HandoverError, match="same title"):
        handover.close(mine, [mine, other])
    assert not any(step[0] in ("title", "process") for step in windows["done"])


def test_an_agy_with_no_title_closes_by_process_alone_and_claudes_is_refused(windows):
    untitled = open_one("conv-1", "")
    windows["pids"]["conv-1"] = 4242
    handover.close(untitled, [untitled])
    assert ("title", "") not in windows["done"] and ("process", 4242) in windows["done"]  # no tab looked for by ""
    claude = open_one("c", "", "claude")
    assert "same title" in handover.cannot_close(claude, [claude])


def test_an_agy_whose_process_is_not_certain_is_not_found(windows):
    session = open_one("conv-1", "Fix the login")
    with pytest.raises(handover.HandoverError, match="not found"):
        handover.close(session, [session])


def test_x_closes_a_members_agy_by_its_process_and_waits_for_it(windows):
    members = {"shop-lead": open_one("L", "shop-lead", "claude"), "shop-api": open_one("conv-1", "Antigravity")}
    windows["tabs"].add("shop-lead")
    windows["pids"]["conv-1"] = 4242
    windows["running"].add(4242)
    said, severity = actions.close_tabs(members)
    assert (said, severity) == ("The team's members: closed 2 tabs.", "information")
    # its tab looked for by the member's name (the title tabmancer gave it), then by its process
    assert windows["done"].index(("pid", "conv-1")) < windows["done"].index(("title", "shop-api"))
    assert ("process", 4242) in windows["done"] and not windows["running"]
    assert ("pid", "L") not in windows["done"]  # Claude's: no process looked for


def test_x_says_an_agy_still_running_after_its_tab_closed(windows, monkeypatch):
    members = {"shop-api": open_one("conv-1", "shop-api")}
    windows["tabs"].add("shop-api")
    windows["pids"]["conv-1"] = 4242
    windows["running"].add(4242)
    monkeypatch.setattr(handover.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(handover, "AGY_EXIT_SECONDS", 0)
    said, severity = actions.close_tabs(members)
    assert severity == "warning" and "shop-api" in said and "still running" in said


def test_a_process_is_told_by_its_start_time():
    me = teambus.process_info(os.getpid())
    assert teambus.runs(me) and handover.still_running({"me": me}, 0) == ["me"]
    assert not teambus.runs({"pid": 999_999_999, "procStart": "1"})
    assert handover.still_running({"gone": {"pid": 999_999_999, "procStart": "1"}}) == []
