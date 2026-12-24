"""The commands agy keeps (tabmancer's Stop hook, the status line): the same words as ever, and for a tabmancer in the
user's own site folder (pip install --user) others, as isolated Python does not look there."""

import json
import os
import shutil
import site
import subprocess
import sys
from pathlib import Path

import pytest

from tabmancer import agyplugin, agystatus, isolated


def stop_hook() -> str:
    return json.loads(agyplugin.files()["hooks.json"])["tabmancer-stop"]["Stop"][0]["command"]


def test_the_commands_are_word_for_word_as_before_unless_it_is_a_user_install():
    assert not isolated.in_user_site()
    python = agyplugin._cmd_word(__import__("tabmancer.teambus", fromlist=["x"]).console_python())
    assert stop_hook() == f"{python} -I -m tabmancer.agyplugin hook"
    assert agystatus.wrapper().endswith(" -I -m tabmancer.agystatus")


@pytest.fixture
def user_install(tmp_path, monkeypatch) -> str:
    """tabmancer copied to a user's site folder with a space in its name, and a Python that does not know it."""
    base = getattr(sys, "_base_executable", "") or sys.executable
    found = "import importlib.util as u, sys; sys.exit(u.find_spec('tabmancer') is not None)"
    if subprocess.run([base, "-I", "-c", found], timeout=60, check=False).returncode:
        pytest.skip("this Python has tabmancer in its own folders")
    folder = (tmp_path / "user site").resolve()
    shutil.copytree(isolated.PACKAGE, folder / "tabmancer", ignore=shutil.ignore_patterns("__pycache__", "desktop"))
    monkeypatch.setattr(site, "getusersitepackages", lambda: str(folder))
    monkeypatch.setattr(isolated, "PACKAGE", folder / "tabmancer")
    monkeypatch.setattr(sys, "executable", base)
    return base


def run(command: str, stdin: dict, cwd: Path, **env: str) -> subprocess.CompletedProcess:
    """As agy runs it: the command as written, through the shell, in a project's folder."""
    (cwd / "json.py").write_text("raise SystemExit('the project was imported')", encoding="utf-8")
    line = f'cmd.exe /d /s /c "{command}"' if os.name == "nt" else ["/bin/sh", "-c", command]
    return subprocess.run(line, input=json.dumps(stdin).encode(), capture_output=True, cwd=cwd,
                          env={**os.environ, **env}, timeout=60, check=False)


def test_the_stop_hook_of_a_user_install_hands_over_what_waits(user_install, tmp_path):
    from tabmancer import teambus

    assert isolated.in_user_site()
    command = stop_hook()
    assert " -m " not in command and command.endswith("tabmancer.agyplugin hook")
    teambus.send("shop", "lead", "ui", "next task")
    project = tmp_path / "project"
    project.mkdir()
    done = run(command, {"terminationReason": "END", "executionNum": 0}, project, TABMANCER_TEAM="shop",
               TABMANCER_MEMBER="ui")
    assert done.returncode == 0, done.stderr
    answer = json.loads(done.stdout)
    assert answer["decision"] == "continue" and "next task" in answer["reason"]


def test_the_status_line_of_a_user_install_runs_and_is_still_known_as_ours(user_install, tmp_path):
    command = agystatus.wrapper()
    assert " -m " not in command and agystatus.is_ours(command)
    project = tmp_path / "project"
    project.mkdir()
    sid = "abcdef12-0000-4000-8000-000000000001"
    done = run(command, {"conversation_id": sid, "context_window": {"context_window_size": 1000}}, project)
    assert done.returncode == 0 and b"Error" not in done.stderr, done.stderr
    assert agystatus.context_size(sid) == 1000


def test_only_tabmancers_own_modules_are_run():
    done = subprocess.run([sys.executable, "-I", str(isolated.PACKAGE / "isolated.py"), "this"], capture_output=True,
                          timeout=60, check=False)
    assert (done.returncode, done.stdout) == (0, b"")
