"""An update from the window, step by step (updating.py), and what is new in a version (whatsnew.py). uv here is a small
program that says and makes what uv does; the real one was tried by hand."""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tabmancer import __version__, updates, updating, whatsnew
from tabmancer.config import config_dir, read_json, write_json

UV = '''
import os, sys, time
from pathlib import Path
say = lambda line: print(line, file=sys.stderr, flush=True)
say("Resolved 6 packages in 200ms")
say("Downloading pyside6-essentials (78.1MiB)")
say("Downloading tabmancer (900.0KiB)")
time.sleep({slow})
say(" Downloaded tabmancer")
say(" Downloaded pyside6-essentials")
if {fails}:
    say("error: Failed to fetch"); say("  Caused by: no network"); sys.exit(1)
home = Path(os.environ["UV_TOOL_DIR"]) / "tabmancer" / "Lib" / "site-packages" / "tabmancer"
home.mkdir(parents=True)
(home / "whatsnew.md").write_text("## 9.9.9\\n- Teams keep their places.\\n\\n## 9.9.8\\n- Older.\\n", encoding="utf-8")
'''


class World:
    def __init__(self, monkeypatch) -> None:
        self.fails, self.slow = False, 0
        self.starts = ("9.9.9", "")
        self.upgrade = updates.Upgraded(True, "9.9.9")
        self.upgraded: list[str] = []
        self.said: list[updating.Progress] = []
        self.new = threading.Condition()
        real = subprocess.Popen

        def uv(argv, **more):
            assert argv[:4] == ["uv", "tool", "install", "--force"] and argv[-1] == "tabmancer[desktop]==9.9.9"
            assert Path(more["env"]["UV_TOOL_DIR"]).is_relative_to(config_dir())  # aside, not the one installed
            return real([sys.executable, "-c", UV.format(fails=self.fails, slow=self.slow)], **more)

        monkeypatch.setattr(updating.subprocess, "Popen", uv)
        monkeypatch.setattr(updates, "upgrade_command", lambda: "uv tool upgrade tabmancer")
        monkeypatch.setattr(updating.shutil, "which", lambda name: name)
        monkeypatch.setattr(updates, "starts", lambda python=None: self.starts)
        monkeypatch.setattr(updates, "upgrade", lambda version: self.upgraded.append(version) or self.upgrade)
        from tabmancer import extras

        monkeypatch.setattr(extras, "installed", lambda extra: extra == extras.DESKTOP)
        self.updater = updating.Updater("9.9.9", self.tell)

    def tell(self, now: updating.Progress) -> None:
        with self.new:
            self.said.append(now)
            self.new.notify_all()

    def until(self, stage: str) -> updating.Progress:
        with self.new:
            assert self.new.wait_for(lambda: self.said and self.said[-1].stage == stage, 20), [p.stage for p in self.said]
            return self.said[-1]

    def stages(self) -> list[str]:
        return list(dict.fromkeys(p.stage for p in self.said))


@pytest.fixture
def world(monkeypatch):
    return World(monkeypatch)


def test_the_new_version_waits_aside_until_you_restart(world):
    world.updater.start()
    ready = world.until("ready")
    assert world.stages() == ["preparing", "trying", "ready"] and world.upgraded == []  # nothing installed is touched
    assert ready.news == ("Teams keep their places.",) and ready.can_cancel
    parts = {p.name: p for p in ready.parts}
    assert parts["pyside6-essentials"] == updating.Part("pyside6-essentials", 78.1, True) and parts["tabmancer"].mb == 0.9
    first = next(p for p in world.said if p.parts)
    assert not first.parts[0].done and first.can_cancel
    closed = threading.Event()
    world.updater.restart(closed.set)
    assert closed.wait(20)
    assert world.stages()[-2:] == ["swapping", "restarting"] and world.upgraded == ["9.9.9"]
    assert not (config_dir() / updating.FOLDER).exists()


def test_a_window_that_stays_open_can_restart_later(world):
    world.updater.start()
    world.until("ready")
    closed = threading.Event()
    world.updater.restart(closed.set)
    assert closed.wait(20)
    world.updater.stayed()
    assert world.until("restart_waits").version == "9.9.9"
    closed.clear()
    world.updater.restart(closed.set)
    assert closed.wait(20) and world.upgraded == ["9.9.9"]  # put in place once


@pytest.mark.parametrize("at", ["preparing", "ready"])
def test_it_can_be_called_off_while_aside(world, at):
    world.slow = 30 if at == "preparing" else 0
    world.updater.start()
    began = time.time()
    with world.new:
        assert world.new.wait_for(lambda: world.said and world.said[-1].stage == at and world.said[-1].parts, 20)
    world.updater.cancel()
    world.until("cancelled")
    world.updater.restart(lambda: pytest.fail("restarted"))
    assert time.time() - began < 20 and world.upgraded == [] and not (config_dir() / updating.FOLDER).exists()
    world.slow = 0
    world.updater.start()  # and asked for again
    world.until("ready")


def test_what_goes_wrong_aside_leaves_the_installed_one_alone(world):
    world.fails = True
    world.updater.start()
    failed = world.until("failed")
    assert not failed.touched and failed.why == "no network" and failed.command == 'uv tool install --force "tabmancer[desktop]"'
    world.fails, world.starts = False, ("", "ImportError: no Qt")
    world.said.clear()
    world.updater.start()
    assert "no Qt" in world.until("failed").why
    assert world.upgraded == [] and not (config_dir() / updating.FOLDER).exists()


def test_a_swap_that_fails_keeps_the_window_open(world):
    world.upgrade = updates.Upgraded(False, "0.3.3", "Still at 0.3.3. denied", "the command")
    world.updater.start()
    world.until("ready")
    world.updater.restart(lambda: pytest.fail("the window was closed"))
    failed = world.until("failed")
    assert (failed.why, failed.command) == ("Still at 0.3.3. denied", "the command")
    assert failed.touched and failed.asked


def test_the_folder_cleared_by_another_tabmancer_is_a_plain_failure(world):
    world.slow = 1
    world.updater.start()
    with world.new:
        assert world.new.wait_for(lambda: world.said and world.said[-1].parts, 20)
    updating.tidy()
    assert world.until("failed").why == updating.TAKEN and world.upgraded == []
    world.updater.start()
    world.until("ready")


def test_one_fixed_version_is_said_before_the_download(world, monkeypatch, tmp_path):
    (tmp_path / "uv-receipt.toml").write_text(
        '[tool]\nrequirements = [{ name = "tabmancer", extras = ["desktop"], specifier = "==0.3.3" }]\n')
    monkeypatch.setattr(updating.sys, "prefix", str(tmp_path))
    world.updater.start()
    assert "fixed version" in world.until("failed").why and not any(p.parts for p in world.said)


def test_pip_upgrades_first_and_then_waits(world, monkeypatch):
    monkeypatch.setattr(updates, "upgrade_command", lambda: "pip install --upgrade tabmancer")
    world.updater.start()
    assert not world.until("ready").can_cancel
    assert world.stages() == ["swapping", "ready"] and world.upgraded == ["9.9.9"]
    world.updater.cancel()  # it is in place: nothing to call off
    closed = threading.Event()
    world.updater.restart(closed.set)
    assert closed.wait(20) and world.upgraded == ["9.9.9"]


def test_an_install_without_a_way_up_says_what_to_run(world, monkeypatch):
    monkeypatch.setattr(updates, "upgrade_command", lambda: 'uvx --from "tabmancer[desktop]@latest" tabmancer')
    world.updater.start()
    assert world.until("failed").command.startswith("uvx")


# --- what is new ------------------------------------------------------------------------------------------------

def test_this_version_says_what_is_new():
    """Written with each release, in src/tabmancer/whatsnew.md."""
    told = whatsnew.lines(__version__)
    assert 1 <= len(told) <= whatsnew.MOST, f"whatsnew.md has no lines for {__version__}"
    assert all(line and len(line) <= 140 and not any(mark in line for mark in ("**", "`", "](", "DRAFT")) for line in told)


def test_a_versions_lines_are_read_from_its_own_part(tmp_path):
    (tmp_path / whatsnew.FILE).write_text(
        "# Title\n\n## 1.2.0\n- One line\n  that goes on\n- Two\n\n## 1.1.0\n" + "- x\n" * 9, encoding="utf-8")
    assert whatsnew.lines("1.2.0", tmp_path) == ("One line that goes on", "Two")
    assert len(whatsnew.lines("1.1.0", tmp_path)) == whatsnew.MOST
    assert whatsnew.lines("1.0.0", tmp_path) == whatsnew.lines("1.2.0", tmp_path / "none") == ()


def test_what_is_new_is_told_once_and_not_to_someone_new(monkeypatch):
    monkeypatch.setattr(whatsnew, "lines", lambda version="", package=None: ("Something.",))
    assert whatsnew.first_start() is None  # new to tabmancer
    assert read_json("config.json")[whatsnew.SEEN] == __version__
    write_json("config.json", {"theme": "x", whatsnew.SEEN: "0.0.1"})
    assert whatsnew.first_start() == (__version__, ("Something.",)) and whatsnew.first_start() is None
    assert read_json("config.json")["theme"] == "x"
    write_json("config.json", {})  # from a version that kept none
    write_json(updates.STATE, {"latest": __version__})
    assert whatsnew.first_start() == (__version__, ("Something.",))
