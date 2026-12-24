"""winprocs: which processes run an executable, asked cheaply at every poll. No real process is listed here."""

from __future__ import annotations

import sys

import pytest

from tabmancer import winprocs

REAL_HOLDERS = winprocs.holders  # before conftest stands in for it


class Machine:
    """A made-up machine: its processes, and how often each way of reading them was used."""

    def __init__(self) -> None:
        self.running = {1: "explorer.exe", 7: "agy.exe", 8: "python.exe"}
        self.snapshots = 0
        self.asked: list[int] = []
        self.now = 1000.0

    def snapshot(self) -> dict[int, str]:
        self.snapshots += 1
        return dict(self.running)

    def name(self, pid: int) -> str | None:
        self.asked.append(pid)
        return self.running.get(pid)


@pytest.fixture
def machine(monkeypatch) -> Machine:
    made = Machine()
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(winprocs, "_enum", lambda: list(made.running))
    monkeypatch.setattr(winprocs, "_snapshot", made.snapshot)
    monkeypatch.setattr(winprocs, "_name", made.name)
    monkeypatch.setattr(winprocs.time, "monotonic", lambda: made.now)
    monkeypatch.setattr(winprocs, "_names", {})
    monkeypatch.setattr(winprocs, "_all_at", 0.0)
    return made


def test_every_process_is_read_once_then_only_the_new_ones(machine):
    assert winprocs.pids("agy.exe") == [7]
    machine.running[9] = "agy.exe"
    machine.now += 2
    assert winprocs.pids("agy.exe") == [7, 9]
    assert machine.snapshots == 1
    assert machine.asked == [7, 9], "the one about to be named and the new one, not the other two"


def test_one_that_ended_is_gone_and_its_pid_given_to_another_program_is_not_it(machine):
    winprocs.pids("agy.exe")
    # Exiting directly drops the pid from the cache without needing it to be reused first.
    del machine.running[7]
    machine.now += 2
    assert winprocs.pids("agy.exe") == []
    # A live agy pid later reused by another program is no longer reported as agy.
    machine.running[10] = "agy.exe"
    machine.now += 2
    assert winprocs.pids("agy.exe") == [10]
    machine.running[10] = "notepad.exe"
    machine.now += 2
    assert winprocs.pids("agy.exe") == []


def test_a_pid_remembered_as_another_program_is_seen_at_the_next_look_at_all(machine):
    winprocs.pids("agy.exe")
    machine.running[8] = "agy.exe"  # python's pid, taken by an agy between two polls
    machine.now += winprocs.ALL_AGAIN
    assert winprocs.pids("agy.exe") == [7, 8]


def test_one_that_updated_itself_while_it_ran_is_still_that_program(machine):
    winprocs.pids("agy.exe")
    machine.running[7] = "agy.exe.1797923607848820000.old"
    machine.now += 2
    assert winprocs.pids("agy.exe") == [7]
    assert not winprocs.is_named("agy.exe2", "agy.exe")
    assert not winprocs.is_named("myagy.exe", "agy.exe")


def test_one_that_cannot_be_opened_keeps_the_name_the_look_at_all_gave_it(machine, monkeypatch):
    winprocs.pids("agy.exe")
    monkeypatch.setattr(winprocs, "_name", lambda pid: None)  # run as administrator, say
    machine.now += 2
    assert winprocs.pids("agy.exe") == [7]


def test_nothing_is_known_where_they_cannot_be_listed(machine, monkeypatch):
    monkeypatch.setattr(winprocs, "_snapshot", lambda: None)
    assert winprocs.pids("agy.exe") is None
    monkeypatch.setattr(sys, "platform", "linux")
    assert winprocs.pids("agy.exe") is None
    assert REAL_HOLDERS(winprocs.Path("held.db")) is None


def test_enum_failure_falls_back_to_snapshot_and_unreadable_new_pid_is_ignored(machine, monkeypatch):
    assert winprocs.pids("agy.exe") == [7]
    machine.running[11] = "agy.exe"
    # New pid disappears / cannot be opened mid-poll: ignored without error.
    real_name = machine.name
    monkeypatch.setattr(winprocs, "_name", lambda pid: None if pid == 11 else real_name(pid))
    machine.now += 2
    assert winprocs.pids("agy.exe") == [7]
    # EnumProcesses fails: falls back to full Toolhelp snapshot and picks up pid 11.
    monkeypatch.setattr(winprocs, "_enum", lambda: None)
    machine.now += 2
    assert winprocs.pids("agy.exe") == [7, 11]
    assert machine.snapshots == 2


@pytest.mark.parametrize("ui_module", ["PySide6.QtWidgets", "textual.app"])
def test_only_a_drawing_main_thread_may_not_wait(monkeypatch, ui_module):
    import threading

    monkeypatch.delitem(sys.modules, "PySide6.QtWidgets", raising=False)
    monkeypatch.delitem(sys.modules, "textual.app", raising=False)
    assert winprocs.may_wait() is True  # plain CLI on main thread may wait
    monkeypatch.setitem(sys.modules, ui_module, object())
    said = []
    thread = threading.Thread(target=lambda: said.append(winprocs.may_wait()))
    thread.start()
    thread.join()
    assert (winprocs.may_wait(), said) == (False, [True])


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' Restart Manager")
def test_windows_says_who_has_a_file_open(tmp_path):
    import os

    path = tmp_path / "held.db"
    path.write_bytes(b"x")
    initial = REAL_HOLDERS(path)
    if initial is None:
        pytest.skip("Restart Manager unavailable in this environment")
    assert initial == set()
    with path.open("rb"):
        assert os.getpid() in REAL_HOLDERS(path)
