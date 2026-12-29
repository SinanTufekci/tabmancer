"""config.merge_json: a key saved beside the others, never over a file that could not be read."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tabmancer import config


def test_a_key_joins_the_rest():
    assert config.merge_json("config.json", split="off")  # no file yet: made
    config.write_json("config.json", {"theme": "dusk", "split": "off"})
    assert config.merge_json("config.json", split="auto")
    assert config.read_json("config.json") == {"theme": "dusk", "split": "auto"}


@pytest.mark.parametrize("text", ['{"theme": "dusk", ', "[1, 2]"])
def test_a_file_that_cannot_be_read_is_left_alone(text):
    path = config.config_dir() / "config.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    assert not config.merge_json("config.json", split="off")
    assert path.read_text(encoding="utf-8") == text


WRITER = """
import sys, time
from tabmancer import marks, teamtints
from tabmancer.config import merge_json
who, start, what = sys.argv[1], float(sys.argv[2]), sys.argv[3]
CHANGE = {
    "setting": lambda mine: merge_json("config.json", **{mine: True}),
    "pin": lambda mine: not isinstance(marks.change(lambda all_: all_.pinned.add(mine)), marks.Refused),
    "tint": lambda mine: teamtints._change(mine, {"tint": next(iter(teamtints.COLOURS)), "made": "today"}),
}
while time.time() < start:
    pass
for n in range(40):
    till = time.time() + 20
    while not CHANGE[what](f"{who}{n}"):  # refused, and said so: again
        assert time.time() < till
"""


def two_change(what: str) -> set[str]:
    """Two processes that change one file at once, each its own things in it: what must be there after."""
    source = str(Path(config.__file__).parent.parent)
    env = os.environ | {"PYTHONPATH": os.pathsep.join([source, *filter(None, [os.environ.get("PYTHONPATH")])])}
    start = str(time.time() + 1.5)  # both are there by then, and begin at once
    writers = [subprocess.Popen([sys.executable, "-c", WRITER, who, start, what], env=env) for who in "ab"]
    assert [one.wait(timeout=60) for one in writers] == [0, 0]
    assert not list(config.config_dir().glob("*.lock"))
    return {f"{who}{n}" for who in "ab" for n in range(40)}


def test_two_processes_that_change_a_setting_each_keep_both():
    """What is said to be saved is there: each read the file, and wrote back its own without the other's."""
    config.write_json("config.json", {"theme": "dusk"})
    all_there = {"theme": "dusk"} | dict.fromkeys(two_change("setting"), True)
    assert config.read_json("config.json") == all_there


def test_two_processes_that_pin_or_colour_keep_both():
    from tabmancer import marks, teamtints

    assert two_change("pin") == marks.Marks.load().pinned
    assert two_change("tint") == set(config.read_json(teamtints.FILE)["teams"])


def test_a_pin_and_a_colour_another_one_holds_up_are_not_said_to_be_kept(monkeypatch):
    from tabmancer import marks, teamtints

    monkeypatch.setattr(config.time, "sleep", lambda seconds: None)
    for name in (marks.FILE, teamtints.FILE):
        path = config.config_dir() / f"{name}.lock"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    assert marks.change(lambda all_: all_.pinned.add("a")) == marks.UNSAVED
    assert not teamtints._change("shop", {"tint": next(iter(teamtints.COLOURS)), "made": "today"})


def test_a_file_another_one_is_changing_is_not_said_to_be_saved(monkeypatch):
    config.write_json("config.json", {"theme": "dusk"})
    (config.config_dir() / "config.json.lock").write_text("")  # another process holds it
    waits, said = [], []
    monkeypatch.setattr(config.time, "sleep", waits.append)
    assert not config.merge_json("config.json", split="off")
    assert sum(waits) < 0.1  # the main thread, a window's: no wait to be felt
    del waits[:]
    other = threading.Thread(target=lambda: said.append(config.merge_json("config.json", split="off")))
    other.start()
    other.join()
    assert said == [False] and len(waits) == config.BUSY_TRIES - 1  # a thread of its own has the time
    assert config.read_json("config.json") == {"theme": "dusk"}


def test_who_holds_the_lock_changes_the_file_within_it(monkeypatch):
    monkeypatch.setattr(config.time, "sleep", lambda seconds: pytest.fail("it waited for itself"))
    lock = config.config_dir() / "config.json.lock"
    with config.locked("config.json"):
        assert config.merge_json("config.json", split="off") and lock.exists()  # still held
        assert config.merge_json("other.json", split="on")
    assert not lock.exists() and config.read_json("config.json") == {"split": "off"}


def test_another_thread_does_not_change_it_within_a_lock_that_is_not_its_own(monkeypatch):
    monkeypatch.setattr(config, "BUSY_TRIES", 2)
    said = []
    with config.locked("config.json"):
        other = threading.Thread(target=lambda: said.append(config.merge_json("config.json", split="off")))
        other.start()
        other.join()
    assert said == [False] and config.merge_json("config.json", split="off")
