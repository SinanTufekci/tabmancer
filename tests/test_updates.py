"""A newer tabmancer: PyPI asked once a day at most, the command that upgrades it the way it was
installed, said in the dashboard once, and never asked for when turned off, run from the source,
in the demo or in tests."""

from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta

import pytest

from tabmancer import cli, doctor, updates


def test_only_a_higher_release_is_newer():
    assert updates.newer("0.2.0", "0.1.0") and updates.newer("0.10.0", "0.9.1") and updates.newer("1.0", "0.9.9")
    assert not updates.newer("0.1.0", "0.1.0") and not updates.newer("0.0.9", "0.1.0")
    assert not updates.newer("0.2.0rc1", "0.1.0")  # a pre-release is never offered


def test_pypi_is_asked_once_a_day_and_a_failure_is_not_remembered():
    asked = []

    def ask(answer):
        def asking():
            asked.append(answer)
            return answer
        return asking

    morning = datetime(2026, 11, 2, 9, 0)
    assert updates.latest(morning, ask(None)) is None  # offline: nothing known yet
    assert updates.latest(morning + timedelta(minutes=5), ask("0.2.0")) == "0.2.0"  # asked again
    assert updates.latest(morning + timedelta(hours=20), ask("0.3.0")) == "0.2.0"  # remembered for a day
    assert len(asked) == 2
    assert updates.latest(morning + timedelta(days=1, minutes=6), ask(None)) == "0.2.0"  # offline: the last answer
    assert updates.latest(morning + timedelta(days=1, minutes=7), ask("0.3.0")) == "0.3.0"


def test_the_upgrade_command_follows_how_it_was_installed(monkeypatch):
    from tabmancer import extras

    monkeypatch.setattr(extras, "installed", lambda extra: False)  # the core alone (uvx names what is there)

    class Installed:
        def __init__(self, direct):
            self.direct = direct

        def read_text(self, name):
            return self.direct

    monkeypatch.setattr(updates.metadata, "distribution", lambda name: Installed(None))
    for prefix, command in (("C:\\Users\\a\\AppData\\Roaming\\uv\\tools\\tabmancer", "uv tool upgrade tabmancer"),
                            ("/home/a/.local/share/uv/tools/tabmancer", "uv tool upgrade tabmancer"),
                            ("/home/a/.local/share/pipx/venvs/tabmancer", "pipx upgrade tabmancer"),
                            ("C:\\Users\\a\\AppData\\Local\\uv\\cache\\archive-v0\\x1", "uvx tabmancer@latest"),
                            ("/home/a/venv", "pip install --upgrade tabmancer")):
        monkeypatch.setattr(updates.sys, "prefix", prefix)
        assert updates.upgrade_command() == command, prefix
    monkeypatch.setattr(extras, "installed", lambda extra: extra == extras.DESKTOP)
    assert updates.upgrade_command() == 'pip install --upgrade tabmancer'  # pip upgrades keep extras
    monkeypatch.setattr(updates.sys, "prefix", "C:\\Users\\a\\AppData\\Local\\uv\\cache\\archive-v0\\x1")
    assert updates.upgrade_command() == 'uvx --from "tabmancer[desktop]@latest" tabmancer'  # not bare: no window
    monkeypatch.setattr(extras, "installed", lambda extra: True)
    assert updates.upgrade_command() == 'uvx --from "tabmancer[desktop,terminal]@latest" tabmancer'
    editable = json.dumps({"url": "file:///C:/src/tabmancer", "dir_info": {"editable": True}})
    monkeypatch.setattr(updates.metadata, "distribution", lambda name: Installed(editable))
    assert updates.upgrade_command() is None  # its source: git pull, not a note


def test_a_venv_uv_made_without_pip_is_upgraded_by_hand_with_uv_pip(monkeypatch, tmp_path):
    from tabmancer import extras

    class Installed:
        def read_text(self, name):
            return None

    (tmp_path / "pyvenv.cfg").write_text("home = x\nuv = 0.10.6\n", encoding="utf-8")
    monkeypatch.setattr(updates.metadata, "distribution", lambda name: Installed())
    monkeypatch.setattr(updates.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(extras, "installed", lambda extra: extra == extras.DESKTOP)
    pip = [None]
    monkeypatch.setattr(updates.importlib.util, "find_spec", lambda name: pip[0])
    into = f'uv pip install --python "{tmp_path}"'
    assert updates.upgrade_command() == updates.by_hand() == f"{into} --upgrade tabmancer"
    assert updates.upgrade_argv() is None  # the window shows the command to copy, and runs none
    assert extras.install(extras.TERMINAL) == f'{into} "tabmancer[desktop,terminal]"'
    pip[0] = object()  # uv venv --seed puts pip in
    assert updates.upgrade_command() == "pip install --upgrade tabmancer"


@pytest.fixture
def uv_tool(tmp_path, monkeypatch):
    """A made-up uv install of 0.3.3 on Windows: (its launchers on PATH, what a run of uv does, what was run)."""
    prefix, path = tmp_path / "uv" / "tools" / "tabmancer", tmp_path / "bin"
    (prefix / "Scripts").mkdir(parents=True)
    path.mkdir()
    names = ("tabmancer", "tabmancer-desktop", "tabmancer-startup")
    for name in names:
        (prefix / "Scripts" / f"{name}.exe").write_text(name)
        (path / f"{name}.exe").write_text(name)
    (prefix / "uv-receipt.toml").write_text("[tool]\nentrypoints = [\n" + "".join(
        f'    {{ name = "{name}", install-path = "{(path / name).as_posix()}.exe", from = "tabmancer" }},\n'
        for name in names) + "]\n")
    state = {"version": "0.3.3", "exit": 0, "says": "", "starts": True, "loses": (), "seen": []}

    def run(argv, **_):
        state["seen"].append(list(argv))
        if argv[0] == "uv":
            for name in state["loses"]:
                (path / f"{name}.exe").unlink()
            state["version"] = state.get("gets", "0.3.5")
            return subprocess.CompletedProcess(argv, state["exit"], "", state["says"])
        return subprocess.CompletedProcess(argv, 0 if state["starts"] else 1, state["version"] if state["starts"] else "",
                                           "" if state["starts"] else "Traceback\nImportError: no Qt")

    monkeypatch.setattr(updates, "WINDOWS", True)
    monkeypatch.setattr(updates.sys, "prefix", str(prefix))
    monkeypatch.setattr(updates, "upgrade_command", lambda: "uv tool upgrade tabmancer")
    monkeypatch.setattr(updates.subprocess, "run", run)
    from tabmancer import extras
    monkeypatch.setattr(extras, "installed", lambda extra: extra == extras.DESKTOP)
    return path, state


BY_HAND = 'uv tool install --force "tabmancer[desktop]"'
THREE = ["tabmancer-desktop.exe", "tabmancer-startup.exe", "tabmancer.exe"]


def test_an_upgrade_is_told_done_only_when_the_new_version_is_there_and_starts(uv_tool):
    path, state = uv_tool
    assert updates.upgrade("0.3.5") == updates.Upgraded(True, "0.3.5")
    assert state["seen"][0] == ["uv", "tool", "upgrade", "tabmancer"]
    assert sorted(f.name for f in path.iterdir()) == THREE  # nothing left of the ones moved aside
    state["gets"] = "0.3.3"  # uv ends well and upgrades nothing: one fixed version
    done = updates.upgrade("0.3.5")
    assert not done.ok and done.version == "0.3.3" and "one fixed version" in done.why and done.command == BY_HAND
    state.update(exit=1, says="error: Failed to fetch\n  Caused by: no network\n")
    assert updates.upgrade("0.3.5").why == "Still at 0.3.3. no network"
    state.update(gets="0.3.5", starts=False)
    done = updates.upgrade("0.3.5")
    assert not done.ok and "does not start" in done.why and "no Qt" in done.why and done.command == BY_HAND


def test_launchers_uv_lost_are_put_back(uv_tool):
    path, state = uv_tool
    state.update(exit=1, says="failed to copy file", loses=("tabmancer", "tabmancer-startup"))
    assert updates.upgrade("0.3.5").ok  # the new version is there and so is every launcher
    assert sorted(f.name for f in path.iterdir()) == THREE and (path / "tabmancer.exe").read_text() == "tabmancer"
    (path / "tabmancer.exe").unlink()  # an older tabmancer upgraded over itself: put back at the next start
    assert updates.mend_launchers() == ["tabmancer"] and updates.mend_launchers() == []


def test_a_launcher_in_use_is_moved_aside_with_a_copy_in_its_place(uv_tool, monkeypatch):
    path, _ = uv_tool
    updates._step_aside()
    assert sorted(f.name for f in path.iterdir()) == sorted(THREE + [f"{name}.old-0" for name in THREE])
    monkeypatch.setattr(updates.Path, "unlink", lambda self, **_: (_ for _ in ()).throw(PermissionError()))  # all run
    updates._step_aside()
    assert (path / "tabmancer.exe.old-1").exists() and (path / "tabmancer.exe").exists()


def test_launchers_are_only_touched_for_a_uv_tool_on_windows(uv_tool, monkeypatch):
    path, _ = uv_tool
    (path / "tabmancer.exe").unlink()
    for command in (None, "pipx upgrade tabmancer", "pip install --upgrade tabmancer"):  # None: run from its source
        monkeypatch.setattr(updates, "upgrade_command", lambda command=command: command)
        assert updates.launchers() == [] == updates.mend_launchers()
    monkeypatch.setattr(updates, "upgrade_command", lambda: "uv tool upgrade tabmancer")
    monkeypatch.setattr(updates, "WINDOWS", False)
    assert updates.mend_launchers() == [] and not (path / "tabmancer.exe").exists()


def test_uv_and_pipx_are_known_by_their_own_file_in_a_folder_of_any_name(monkeypatch, tmp_path):
    class Installed:
        def read_text(self, name):
            return None

    monkeypatch.setattr(updates.metadata, "distribution", lambda name: Installed())
    monkeypatch.setattr(updates.sys, "prefix", str(tmp_path))
    for file, command in (("pipx_metadata.json", "pipx upgrade tabmancer"), ("uv-receipt.toml", "uv tool upgrade tabmancer")):
        (tmp_path / file).touch()
        assert updates.upgrade_command() == command


def test_pip_is_not_run_over_a_launcher_in_use(monkeypatch, tmp_path):
    """It would take the old version out, fail on the launcher and leave no tabmancer at all."""
    from types import SimpleNamespace

    names = ("tabmancer.exe", "tabmancer-desktop.exe", "METADATA")
    for name in names:
        (tmp_path / name).touch()
    files = [SimpleNamespace(name=name, locate=lambda name=name: tmp_path / name) for name in names]
    monkeypatch.setattr(updates.metadata, "distribution", lambda name: SimpleNamespace(files=files))
    monkeypatch.setattr(updates, "WINDOWS", True)
    monkeypatch.setattr(updates, "upgrade_command", lambda: "pip install --upgrade tabmancer")
    ran = []
    monkeypatch.setattr(updates.subprocess, "run",
                        lambda argv, **_: ran.append(argv) or subprocess.CompletedProcess(argv, 0, "9.0.0", ""))
    assert updates.upgrade("9.0.0") == updates.Upgraded(True, "9.0.0") and "pip" in ran[0]
    assert sorted(f.name for f in tmp_path.iterdir()) == sorted(names)  # moved aside and back
    ran.clear()
    kept = updates.Path.rename

    def rename(self, to):
        if self.name == "tabmancer-desktop.exe":
            raise PermissionError(32, "in use")
        return kept(self, to)

    monkeypatch.setattr(updates.Path, "rename", rename)
    done = updates.upgrade("9.0.0")
    assert not ran and not done.ok and "tabmancer-desktop.exe is running" in done.why
    assert done.command == "pip install --upgrade tabmancer"


def test_there_is_news_only_when_on_installed_and_newer(monkeypatch):
    monkeypatch.setattr(updates, "upgrade_command", lambda: "uv tool upgrade tabmancer")
    assert updates.news(ask=lambda: "9.0.0") == ("9.0.0", "uv tool upgrade tabmancer")
    updates.set_enabled(False)
    assert updates.news(ask=lambda: "9.0.0") is None and not updates.enabled()
    updates.set_enabled(True)
    monkeypatch.setenv("TABMANCER_UPDATE_CHECK", "0")
    assert updates.news(ask=lambda: "9.0.0") is None
    monkeypatch.delenv("TABMANCER_UPDATE_CHECK")
    monkeypatch.setattr(updates, "upgrade_command", lambda: None)
    assert updates.news(ask=lambda: "9.0.0") is None  # run from its source


def test_the_updates_command_and_doctor_say_where_it_stands(monkeypatch, capsys):
    monkeypatch.setattr(updates, "upgrade_command", lambda: "pipx upgrade tabmancer")
    monkeypatch.setattr(updates, "ask_pypi", lambda timeout=5: "9.0.0")
    cli.manage_updates(None)
    assert "9.0.0 is out. To upgrade: pipx upgrade tabmancer" in capsys.readouterr().out
    out = f"tabmancer {updates.__version__}; 9.0.0 is out. To upgrade: pipx upgrade tabmancer"
    assert doctor.update_check() == ("warn", out)
    cli.manage_updates("off")
    assert "The update check is off" in capsys.readouterr().out and not updates.enabled()
    assert "the update check is off" in doctor.update_check()[1]


def test_update_security_validation_release_url_and_allowlisted_argv(monkeypatch):
    assert not updates.newer("0.3.1; rm -rf /", "0.3.0")
    assert updates.release_url("0.3.2") == "https://github.com/SinanTufekci/tabmancer/releases/tag/v0.3.2"
    assert updates.release_url("bad/../../x") == "https://github.com/SinanTufekci/tabmancer/releases"
    monkeypatch.setattr(updates, "upgrade_command", lambda: "uv tool upgrade tabmancer")
    assert updates.upgrade_argv() == ["uv", "tool", "upgrade", "tabmancer"]
    monkeypatch.setattr(updates, "upgrade_command", lambda: "uvx tabmancer@latest")
    assert updates.upgrade_argv() is None
    found, cmd, is_newer = updates.check_now(ask=lambda: "9.9.9")
    assert (found, cmd, is_newer) == ("9.9.9", "uvx tabmancer@latest", True)
