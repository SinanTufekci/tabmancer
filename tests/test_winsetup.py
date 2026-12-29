"""The Windows setup's half in Python (winsetup.py), without Windows: a registry and shortcuts that only remember. The
setup itself (packaging/windows/setup.nsi) is tried in CI on a clean machine."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tabmancer import cli, doctor, extras, shortcuts, updates, updating, winsetup

LONG = ";".join(f"C:\\Program Files\\Some Maker\\Tool {n}\\bin" for n in range(60))  # over 2,000 letters: NSIS would cut it


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """tabmancer as the setup leaves it."""
    made = tmp_path / "Programs" / "tabmancer"
    for one in ("tools/tabmancer/Scripts", "bin"):
        (made / one).mkdir(parents=True)
    for one in ("uv.exe", "tools/tabmancer/uv-receipt.toml", "bin/tabmancer.exe"):
        (made / one).write_text("", encoding="utf-8")
    monkeypatch.setattr(winsetup, "WINDOWS", True)
    monkeypatch.setattr(sys, "prefix", str(made / "tools" / "tabmancer"))
    return made


@pytest.fixture
def registry(monkeypatch):
    """HKEY_CURRENT_USER with one value in each key."""
    kept: dict = {}

    class Key:
        def __init__(self, name):
            self.name = name

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

    def query(key, name):
        if (key.name, name) not in kept:
            raise FileNotFoundError(name)
        return kept[key.name, name]

    monkeypatch.setitem(sys.modules, "winreg", SimpleNamespace(
        HKEY_CURRENT_USER=1, KEY_READ=1, KEY_WRITE=2, REG_SZ=1, REG_EXPAND_SZ=2, CreateKeyEx=lambda _root, name, *_: Key(name),
        QueryValueEx=query, SetValueEx=lambda key, name, _0, kind, value: kept.update({(key.name, name): (value, kind)})))
    monkeypatch.setattr(winsetup, "_tell_windows", lambda: kept.update(told=kept.get("told", 0) + 1))
    monkeypatch.delenv("TABMANCER_SETUP_KEY", raising=False)
    return kept


def test_only_the_setups_own_folder_is_one(folder, monkeypatch):
    assert winsetup.home() == folder
    assert set(winsetup.env(folder)) >= {"UV_TOOL_DIR", "UV_TOOL_BIN_DIR", "UV_PYTHON_INSTALL_DIR", "UV_CACHE_DIR"}
    (folder / "uv.exe").unlink()
    assert winsetup.home() is None  # a uv tool of yours: its uv is on your PATH
    monkeypatch.setattr(winsetup, "WINDOWS", False)
    (folder / "uv.exe").write_text("", encoding="utf-8")
    assert winsetup.home() is None


def test_you_are_told_of_the_setup_not_of_a_uv_that_is_not_on_your_path(folder, monkeypatch, capsys):
    monkeypatch.setattr(updates.metadata, "distribution", lambda name: SimpleNamespace(read_text=lambda file: None))
    monkeypatch.setattr(updates, "ask_pypi", lambda timeout=5: "9.0.0")
    cli.manage_updates(None)
    told = [capsys.readouterr().out, doctor.update_check()[1], updates.news()[1], updates.check_now()[1],
            extras.install(extras.TERMINAL)]
    assert all(winsetup.SETUP_URL in words and "uv tool" not in words for words in told), told
    assert updates.upgrade_argv() == [str(folder / "uv.exe"), "tool", "upgrade", "tabmancer"]  # the window's Update, as before
    (folder / "uv.exe").unlink()
    assert updates.news()[1] == "uv tool upgrade tabmancer"  # a uv tool of yours


def test_a_path_keeps_every_letter_of_yours():
    ours = r"C:\Users\me\AppData\Local\Programs\tabmancer\bin"
    for yours in (LONG, r'%USERPROFILE%\bin;"C:\with;out"', r"C:\a;;C:\b", r"C:\a"):
        with_it = winsetup.with_folder(yours, ours)
        assert with_it == f"{yours};{ours}" and winsetup.without_folder(with_it, ours) == yours
        assert winsetup.with_folder(with_it, ours) == with_it
    assert winsetup.with_folder("", ours) == ours and winsetup.without_folder(ours, ours) == ""
    for ends in (";", ";;"):  # as GitHub's Windows has it: found by the setup's own try there
        with_it = winsetup.with_folder(rf"C:\a{ends}", ours)
        assert with_it == rf"C:\a;{ours}{ends}" and winsetup.without_folder(with_it, ours) == rf"C:\a{ends}"
    assert winsetup.without_folder(rf"C:\a;{ours.upper()}\;C:\b", ours) == r"C:\a;C:\b"


def test_your_path_in_the_registry(folder, registry):
    key = ("Environment", "Path")
    registry[key] = (LONG, 1)
    assert winsetup.change_path(folder / "bin", there=True) and registry[key] == (f"{LONG};{folder / 'bin'}", 1)
    assert not winsetup.change_path(folder / "bin", there=True) and registry["told"] == 1  # there already
    assert winsetup.change_path(folder / "bin", there=False) and registry[key] == (LONG, 1)
    registry.pop(key)
    assert winsetup.change_path(folder / "bin", there=True) and registry[key] == (str(folder / "bin"), 2)
    registry[key] = (["a", "b"], 7)  # not a PATH
    assert not winsetup.change_path(folder / "bin", there=True) and registry[key] == (["a", "b"], 7)


@pytest.fixture
def links(tmp_path, monkeypatch):
    """Shortcuts as small files with their target in them."""
    def write(at, name, argv, _about):
        at.mkdir(exist_ok=True)
        (at / f"{name}.lnk").write_text(argv[0], encoding="utf-8")
        return at / f"{name}.lnk"

    monkeypatch.setattr(shortcuts, "special_folder", lambda name: tmp_path / name)
    monkeypatch.setattr(shortcuts, "write_shortcut", write)
    monkeypatch.setattr(shortcuts, "set_link_app_id", lambda *_: True)
    monkeypatch.setattr(shortcuts, "read_shortcut", lambda at: (at.read_text(encoding="utf-8"), "") if at.is_file() else None)
    return write


def test_it_comes_and_goes_without_a_trace(folder, registry, links, tmp_path, monkeypatch):
    registry["Environment", "Path"] = (LONG, 2)
    monkeypatch.setattr(winsetup, "_another", lambda _folder: True)
    link = winsetup.made(folder)
    assert link == tmp_path / "Programs" / "tabmancer.lnk" and link.read_text(encoding="utf-8").endswith("tabmancer-desktop.exe")
    links(tmp_path / "Desktop", "tabmancer", ["C:\\elsewhere\\tabmancer-desktop.exe"], "")  # another tabmancer's
    links(tmp_path / "Startup", "tabmancer at login", [str(folder / "bin" / "tabmancer-startup.exe")], "")
    assert winsetup.leaving(folder) == ["PATH", "Programs", "Startup"]
    assert registry["Environment", "Path"] == (LONG, 2)
    assert not link.exists() and (tmp_path / "Desktop" / "tabmancer.lnk").exists()


def test_what_it_put_into_the_other_clis_goes_with_the_last_tabmancer(folder, registry, links, monkeypatch):
    from tabmancer import agyplugin, agystatus, codexhooks

    taken = []
    for part, state in ((codexhooks, "installed"), (agyplugin, "missing"), (agystatus, "installed")):
        monkeypatch.setattr(part, "status", lambda state=state: state)
        monkeypatch.setattr(part, "remove", lambda part=part: taken.append(part) or (True, ""))
    monkeypatch.setattr(winsetup.shutil, "which", lambda name, path=None: "C:\\other\\tabmancer.exe")
    winsetup.leaving(folder)
    assert not taken  # another one runs them
    seen = []
    monkeypatch.setenv("PATH", os.pathsep.join(["one", "two"]) if os.name == "nt" else f"one;{folder / 'bin'}")
    monkeypatch.setattr(winsetup.shutil, "which", lambda name, path=None: seen.append(path))
    assert winsetup.leaving(folder)[-2:] == ["Codex", "agy's status line"] and taken == [codexhooks, agystatus]
    assert str(folder / "bin") not in seen[0]
    taken.clear()
    monkeypatch.setenv("TABMANCER_SETUP_KEY", "Software\\a try")
    winsetup.leaving(folder)
    assert not taken  # a try touches nothing of yours


def test_the_window_updates_it_with_the_setups_uv(folder, monkeypatch):
    monkeypatch.setattr(updates.shutil, "which", lambda _name: None)  # no uv of yours
    monkeypatch.setattr(updates.metadata, "distribution", lambda _name: SimpleNamespace(read_text=lambda _file: None))
    assert updates.upgrade_argv() == [str(folder / "uv.exe"), "tool", "upgrade", "tabmancer"] and updating.aside()
    assert updates.uv_env()["UV_TOOL_DIR"] == str(folder / "tools")
    assert updates.by_hand() == winsetup.SETUP_URL  # nothing to type
    (folder / "uv.exe").unlink()
    assert updates.uv() is None and not updating.aside() and "UV_TOOL_DIR" not in set(updates.uv_env()) - set(os.environ)


def test_it_is_for_the_setup_alone(capsys, monkeypatch):
    monkeypatch.setattr(winsetup, "home", lambda: None)
    assert winsetup.main(["leaving"]) == 2 and "setup" in capsys.readouterr().err
    monkeypatch.setattr(winsetup, "home", lambda: Path("here"))
    assert winsetup.main(["something"]) == 2


def test_the_setup_and_the_window_agree_where_uv_keeps_its_things():
    said = (Path(__file__).parents[1] / "packaging" / "windows" / "setup.nsi").read_text(encoding="utf-8")
    inside = dict(re.findall(r'!insertmacro SayIn (UV_\w+) "([^"]*)"', said))
    ours = {name: value.replace("X:\\it", "$INSTDIR").replace("X:/it", "$INSTDIR").replace("/", "\\")
            for name, value in winsetup.env(Path("X:/it")).items()}
    assert inside == ours
    for gone in winsetup.FOLDERS:
        assert f'RMDir /r "$INSTDIR\\{gone}"' in said
    assert not re.search(r'RMDir /r "\$INSTDIR"', said)  # never the folder with whatever else is in it
