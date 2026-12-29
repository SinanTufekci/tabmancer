"""conftest's guards hold at the core, not only on the terminal dashboard's copies: no test opens a real tab,
starts `claude --bg` or reads the system's shutdown log, whatever reaches launch (the desktop window's openers
look launch.open_tabs up when called) and with tabmancer.app not there at all, as without the terminal
dashboard's modules. Proven in this process, and in one of its own with Textual (and Qt) blocked."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import left_stand_ins

import tabmancer
from tabmancer import actions, cli, doctor, launch, shutdowns

PROBE = "TABMANCER_GUARD_PROBE"
BLOCK = """
import sys

class Blocked:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in ("textual", "PySide6", "shiboken6"):
            raise ModuleNotFoundError("blocked: " + name, name=name)

sys.meta_path.insert(0, Blocked())
import pytest
sys.exit(pytest.main([sys.argv[1], "-q", "-p", "no:cacheprovider", "-k", "probe"]))
"""


def guards_hold(monkeypatch, tmp_path) -> None:
    started: list = []
    for name in ("Popen", "run"):  # were a guard gone, nothing would start: it would be kept here
        monkeypatch.setattr(subprocess, name, lambda *args, **kwargs: started.append(args))
    one = launch.Launch("made-up", str(tmp_path), launch.Mode.RESUME, "made-up-id")
    assert launch.terminal_kind() == "none"
    assert launch.open_tabs([one]) == [launch.shell_line(one)] and not started  # the command, given back
    for start in (launch.run_in_background, actions.run_in_background):
        with pytest.raises(OSError, match="no background sessions in tests"):
            start(one)
    assert not started


def test_the_core_openers_are_guarded(monkeypatch, tmp_path):
    guards_hold(monkeypatch, tmp_path)


def test_fake_home_never_reads_the_shutdown_log(fake_home):
    assert shutdowns.recent_shutdowns() == cli.recent_shutdowns() == doctor.recent_shutdowns() == []


def test_the_guards_hold_without_the_terminal_dashboard(tmp_path):
    env = {**os.environ, PROBE: "1", "PYTHONPATH": str(Path(tabmancer.__file__).parent.parent)}
    done = subprocess.run([sys.executable, "-c", BLOCK, __file__], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, cwd=Path(__file__).parent.parent,
                          timeout=120, stdin=subprocess.DEVNULL, check=False)
    assert done.returncode == 0 and "2 passed" in done.stdout, done.stdout[-3000:] + done.stderr[-3000:]


@pytest.mark.skipif(not os.environ.get(PROBE), reason="run with Textual blocked, by the test above")
def test_probe_the_openers_without_the_terminal_dashboard(monkeypatch, tmp_path):
    assert "textual" not in sys.modules and "tabmancer.app" not in sys.modules
    guards_hold(monkeypatch, tmp_path)


@pytest.mark.skipif(not os.environ.get(PROBE), reason="run with Textual blocked, by the test above")
def test_probe_fake_home_without_the_terminal_dashboard(fake_home):
    assert "tabmancer.app" not in sys.modules
    assert shutdowns.recent_shutdowns() == cli.recent_shutdowns() == doctor.recent_shutdowns() == []


@pytest.mark.parametrize("argv", [["uv", "tool", "upgrade", "tabmancer"], ["C:/some/where/uv.exe", "--version"],
                                  ["pipx", "upgrade", "tabmancer"], [sys.executable, "-m", "pip", "--version"], "uv --version"])
def test_no_test_installs_anything_here(argv):
    from tabmancer import updates

    for start in (subprocess.run, subprocess.Popen, updates.subprocess.run):
        with pytest.raises(AssertionError, match="stand in for it"):
            start(argv)
    assert subprocess.run([sys.executable, "-c", "print(1)"], capture_output=True, check=True).stdout.strip() == b"1"


@pytest.mark.parametrize("extra", ["PySide6", "textual"])
def test_a_file_that_needs_an_extra_steps_aside_without_it(extra):
    """Imported at the top with no importorskip before it, the file is an error, not a skip, wherever that extra is not
    installed: seen by CI alone, as whoever writes one has them. (The *_tui ones conftest leaves out by their name.)"""
    bare = []
    for file in sorted(Path(__file__).parent.glob("test_*.py")):
        if file.stem.endswith("_tui"):
            continue
        for line in file.read_text(encoding="utf-8").splitlines():
            if f'importorskip("{extra}' in line:
                break
            if line.startswith((f"from {extra}", f"import {extra}")):
                bare.append(file.name)
                break
    assert not bare


def test_what_saves_itself_as_the_run_ends_writes_the_runs_own_folders_never_yours(tmp_path):
    """A save at exit comes after every test's own folder is gone: conftest's run-wide folders still stand then."""
    yours = tmp_path / "yours"
    yours.mkdir()
    code = ("import atexit, sys\n"
            "from pathlib import Path\n"
            "def save():\n"
            "    from tabmancer import config\n"
            "    config.config_dir().mkdir(parents=True, exist_ok=True)\n"
            "    (config.config_dir() / 'tokens.json').write_text('{}')\n"
            "    Path(sys.argv[1]).write_text(str(config.config_dir()))\n"
            "import tests.conftest\n"
            "atexit.register(save)\n")
    env = {name: value for name, value in os.environ.items() if not name.startswith("TABMANCER_")}
    env.update(APPDATA=str(yours), XDG_CONFIG_HOME=str(yours))
    said = tmp_path / "said"
    root = Path(tabmancer.__file__).resolve().parents[2]
    subprocess.run([sys.executable, "-c", code, str(said)], cwd=root, env=env, check=True, timeout=120)
    saved = Path(said.read_text())
    assert yours not in saved.parents and not list(yours.iterdir())
    assert not saved.exists()  # and the run's folders are taken away again


def test_a_stand_in_of_the_demo_left_in_place_is_found(monkeypatch, tmp_path):
    """conftest's stand_ins_taken_away: what a world of the demo's would leave behind it."""
    from tabmancer import demo, updates

    assert left_stand_ins() == []
    fake = next(value for module, name, value in demo.stand_ins(tmp_path, [], print)
                if module is updates and name == "check_now")
    monkeypatch.setattr(updates, "check_now", fake)
    assert "tabmancer.updates.check_now" in left_stand_ins()
