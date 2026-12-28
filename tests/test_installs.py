"""Which tabmancers are on a computer, and the setup's move into the place of one uv or pipx installed (winsetup.moved):
small folders that look like theirs. No uv, pipx, agy, Codex, registry or shortcut of this machine is touched."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest

from tabmancer import agyplugin, agystatus, codexhooks, doctor, installs, updates, winsetup

installs_check = doctor.installs_check  # every test has a stand-in for it (conftest)
EXE = ".exe" if os.name == "nt" else ""
BIN = "Scripts" if os.name == "nt" else "bin"
NAMES = ("tabmancer", "tabmancer-desktop", "tabmancer-startup")


def launcher(at: Path, env: Path) -> Path:
    at.parent.mkdir(parents=True, exist_ok=True)
    at.write_bytes(b"#!" + str(env / BIN / f"python{EXE}").encode() + b"\nrun")
    return at


def environment(env: Path, bin_: Path) -> list[Path]:
    for name in NAMES:
        launcher(env / BIN / f"{name}{EXE}", env)
    (env / BIN / f"python{EXE}").write_bytes(b"python")
    (env / "Lib").mkdir()
    (env / "Lib" / "some.dll").write_bytes(b"dll")
    return [launcher(bin_ / f"{name}{EXE}", env) for name in NAMES]


@pytest.fixture
def places(tmp_path, monkeypatch):
    """A home with nothing in it: every place a tabmancer is looked for lies in there."""
    for name, at in {"APPDATA": "roaming", "LOCALAPPDATA": "local", "XDG_DATA_HOME": "data", "PIPX_HOME": "pipx",
                     "PIPX_BIN_DIR": "bin", "UV_TOOL_DIR": "uvtools"}.items():
        monkeypatch.setenv(name, str(tmp_path / at))
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "some-venv"))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    return tmp_path


def by_uv(places: Path, bin_: str = "bin", editable: str = "") -> Path:
    env = places / "uvtools" / "tabmancer"
    points = "\n".join(f'    {{ name = "{at.stem}", install-path = "{at.as_posix()}", from = "tabmancer" }},'
                       for at in environment(env, places / bin_))
    (env / "uv-receipt.toml").write_text('[tool]\nrequirements = [{ name = "tabmancer", extras = ["desktop"]' + editable
                                         + f" }}]\nentrypoints = [\n{points}\n]\n", encoding="utf-8")
    return env


def by_pipx(places: Path, *args: str) -> Path:
    env = places / "pipx" / "venvs" / "tabmancer"
    apps = [at.name for at in environment(env, places / "bin")]
    (env / "pipx_metadata.json").write_text(json.dumps(
        {"main_package": {"package": "tabmancer", "pip_args": list(args), "apps": [*apps, "../../x.exe"]}}), encoding="utf-8")
    return env


def test_none_and_one(places):
    assert installs.found() == [] and installs_check() is None
    env = by_uv(places)
    (one,) = installs.found()
    assert (one.how, one.env, one.source) == ("uv", env, False)
    assert [at.name for at in one.commands] == [f"{name}{EXE}" for name in NAMES]
    assert installs_check() is None


def test_one_from_its_source_is_known_by_every_note(places):
    assert installs.read(by_uv(places, editable=', editable = "C:/work/tabmancer"')).source
    assert installs.read(by_pipx(places, "--editable")).source
    plain = places / "pipx" / "venvs" / "tabmancer"
    note = json.loads((plain / "pipx_metadata.json").read_text(encoding="utf-8"))
    note["main_package"]["pip_args"] = []
    (plain / "pipx_metadata.json").write_text(json.dumps(note), encoding="utf-8")
    assert not installs.read(plain).source
    said = plain / "Lib" / "site-packages" / "tabmancer-1.0.dist-info" / "direct_url.json"
    said.parent.mkdir(parents=True)
    said.write_text('{"dir_info": {"editable": true}}', encoding="utf-8")
    assert installs.read(plain).source  # whatever pipx says


def test_what_is_no_tabmancer(places):
    other = places / "pipx" / "venvs" / "tabmancer"
    environment(other, places / "bin")
    assert installs.read(other) is None  # no note of anybody's
    (other / "pipx_metadata.json").write_text('{"main_package": {"package": "ruff"}}', encoding="utf-8")
    assert installs.read(other) is None
    (other / "pipx_metadata.json").write_text("half", encoding="utf-8")
    assert installs.read(other) is None


def test_the_launchers_are_the_last_ones(places):
    """uv and pipx both keep them in ~/.local/bin."""
    uv, pipx = by_uv(places), by_pipx(places)
    assert installs.read(uv).commands == () and len(installs.read(pipx).commands) == 3
    assert [one.how for one in installs.found()] == ["pipx", "uv"]  # the one the command starts first


def test_doctor_names_two_and_how_to_be_rid_of_either(places, monkeypatch):
    by_uv(places, bin_="bin2")
    by_pipx(places)
    monkeypatch.setenv("PATH", os.pathsep.join([str(places / "nowhere"), str(places / "bin2"), str(places / "bin")]))
    level, said = installs_check()
    first, second = said.splitlines()[1:]
    assert level == "warn" and said.startswith("2 tabmancers")
    assert "installed with uv" in first and "the one `tabmancer` starts" in first and "uv tool uninstall tabmancer" in first
    assert "installed with pipx" in second and "starts" not in second and "pipx uninstall tabmancer" in second


def test_doctor_knows_pips_and_leaves_a_virtual_environment_out(places, monkeypatch):
    by_uv(places, bin_="bin2")
    python = places / "Python313"
    launcher(places / "bin" / f"tabmancer{EXE}", python)
    monkeypatch.setenv("PATH", os.pathsep.join([str(places / "bin"), str(places / "bin2")]))
    said = installs_check()[1]
    assert "installed with pip " in said.splitlines()[1] and "pip uninstall tabmancer" in said
    python.mkdir()
    (python / "pyvenv.cfg").write_text("", encoding="utf-8")
    assert installs_check() is None


# --- the move ---


@pytest.fixture
def new(places, monkeypatch):
    """The setup's tabmancer, just installed: it starts, and is to take the place of the others."""
    made = places / "Programs" / "tabmancer"
    (made / "tools" / "tabmancer").mkdir(parents=True)
    (made / "bin").mkdir()
    (made / "uv.exe").write_text("", encoding="utf-8")
    monkeypatch.setattr(winsetup, "WINDOWS", True)
    monkeypatch.setattr(sys, "prefix", str(made / "tools" / "tabmancer"))
    monkeypatch.delenv("TABMANCER_SETUP_KEY", raising=False)
    monkeypatch.setattr(updates, "starts", lambda: ("9.9.9", ""))
    monkeypatch.setattr(winsetup.time, "sleep", lambda _s: None)
    monkeypatch.setattr(winsetup, "_links", list)
    monkeypatch.setattr(winsetup, "_written", list)
    return made


def move(new: Path, *envs: Path) -> tuple[int, str]:
    said: list[str] = []
    return winsetup.moved(new, list(envs), said.append), "\n".join(said)


def whole(places: Path, env: Path) -> bool:
    return (env / "Lib" / "some.dll").exists() and all((places / "bin" / f"{name}{EXE}").exists() for name in NAMES)


@pytest.mark.parametrize("make", [by_uv, by_pipx])
def test_the_new_one_takes_its_place(places, new, make):
    env = make(places)
    (places / "bin" / f"tabmancer{EXE}.old-0").write_text("an update's", encoding="utf-8")
    (places / "bin" / f"ruff{EXE}").write_text("yours", encoding="utf-8")
    (env / "Lib" / "some.dll").chmod(0o444)
    code, said = move(new, env)
    assert code == winsetup.MOVED and "9.9.9" in said
    assert list(env.parent.iterdir()) == []
    assert [at.name for at in (places / "bin").iterdir()] == [f"ruff{EXE}"]  # so the command is the new one's


def test_both_go_at_once(places, new):
    uv, pipx = by_uv(places, bin_="bin2"), by_pipx(places)
    assert move(new, uv, pipx)[0] == winsetup.MOVED
    assert not uv.exists() and not pipx.exists() and list((places / "bin2").iterdir()) == []


@pytest.mark.parametrize("fault", ["editable", "broken", "a try", "the setup's"])
def test_what_is_never_taken_away(places, new, monkeypatch, fault):
    env = by_uv(places, editable=', editable = "C:/work"' if fault == "editable" else "")
    if fault == "broken":
        monkeypatch.setattr(updates, "starts", lambda: ("", "no Qt"))
    if fault == "a try":
        monkeypatch.setenv("TABMANCER_SETUP_KEY", "Software\\a try")
    if fault == "the setup's":
        monkeypatch.setattr(installs, "read", lambda env: installs.Install("setup", env))
    code, said = move(new, env)
    assert code == winsetup.STAYS and said and whole(places, env)


def test_it_waits_for_a_running_one(places, new, monkeypatch):
    env, real = by_uv(places), Path.open
    monkeypatch.setattr(Path, "open", lambda self, *a, **k: (_ for _ in ()).throw(PermissionError(13, "in use"))
                        if self.name == "some.dll" else real(self, *a, **k))
    code, said = move(new, env)
    assert code == winsetup.RUNS and "some.dll" in said and whole(places, env)


@pytest.fixture
def links(places, monkeypatch):
    """pipx where Windows lets it make links: its launchers point into the environment. Where this account may make none, a
    launcher is no more to be seen without its environment either."""
    env = by_pipx(places)
    at = [places / "bin" / f"{name}{EXE}" for name in NAMES]
    try:
        for one in at:
            one.unlink()
            one.symlink_to(env / BIN / one.name)
    except OSError:
        for one in at:
            launcher(one, env)
        real = Path.exists
        monkeypatch.setattr(Path, "exists", lambda self, **k: real(self, **k) and (self.parent != places / "bin" or real(env)))
    return env, at


def test_launchers_that_are_links_go_too(places, new, links):
    """GitHub's Windows, 2026-12-28: the environment gone, its three launchers left, pointing at nothing."""
    env, _at = links
    assert len(installs.read(env).commands) == 3
    assert move(new, env)[0] == winsetup.MOVED
    assert not env.exists() and list((places / "bin").iterdir()) == []


@pytest.mark.parametrize("env_first", [True, False])
def test_links_go_aside_and_come_back_in_any_order(places, new, links, env_first):
    env, at = links
    going = winsetup._Aside([env, *at] if env_first else [*at, env])
    assert going.go() == "" and len(going.gone) == 4
    assert not any(os.path.lexists(one) for one in (env, *at))
    going.back()
    assert len(installs.read(env).commands) == 3 and not list(places.rglob("*old-*"))
    assert going.go() == "" and going.delete() == []
    assert not env.exists() and list((places / "bin").iterdir()) == []


@pytest.mark.parametrize("stuck", ["the environment", "a launcher"])
@pytest.mark.parametrize("nth", [1, 2])
def test_what_windows_does_not_let_go_leaves_all_of_it(places, new, monkeypatch, stuck, nth):
    """The first time, before anything is changed, or the second, when what pointed there points to the new one."""
    env, real, asked = by_uv(places), Path.rename, []
    held = env if stuck == "the environment" else places / "bin" / f"tabmancer-startup{EXE}"

    def rename(self, to):
        if self == held:
            asked.append(self)
            if nth == 1 or len(asked) > 1:
                raise PermissionError(13, "in use")
        return real(self, to)

    monkeypatch.setattr(Path, "rename", rename)
    code, said = move(new, env)
    assert code == winsetup.STAYS and f"let go of {held}." in said
    assert whole(places, env) and installs.read(env).commands
    assert not list(places.rglob("*old-*"))


def test_what_points_to_the_old_one_points_to_the_new(places, new, monkeypatch):
    env, bin_ = by_uv(places), places / "bin"
    links = {Path("Desktop/tabmancer.lnk"): (str(bin_ / "tabmancer-desktop.exe"), ""),
             Path("Desktop/in a terminal.lnk"): ("wt.exe", f"-w tabmancer pwsh -Command \"& '{bin_ / 'tabmancer.EXE'}' --terminal\""),
             Path("Startup/tabmancer at login.lnk"): (str(env / "Scripts" / "pythonw.exe"), "-m tabmancer startup-run"),
             Path("Desktop/yours.lnk"): (str(bin_ / "tabmancer-desktop.exe.txt"), str(places / "uvtools" / "tabmancer2"))}
    if os.name != "nt":
        links.pop(Path("Desktop/in a terminal.lnk"))
    commands = tuple(bin_ / f"{name}.exe" for name in NAMES)
    monkeypatch.setattr(installs, "read", lambda env: installs.Install("uv", env, commands))
    monkeypatch.setattr(winsetup, "_links", lambda: [(at, *what) for at, what in links.items()])
    monkeypatch.setattr(winsetup, "_point", lambda at, target, args: links.update({at: (target, args)}))
    yours = links[Path("Desktop/yours.lnk")]
    hooks, fresh = places / "hooks.json", []
    hooks.write_text(json.dumps({"command": f"{env / 'Scripts' / 'python.exe'} -I -m tabmancer.codexhooks"}), encoding="utf-8")
    other = places / "settings.json"
    other.write_text('{"command": "tabmancer mcp"}', encoding="utf-8")  # no path: nothing to do
    monkeypatch.setattr(winsetup, "_written", lambda: [
        (winsetup.CODEX, [hooks], lambda: fresh.append(hooks.write_text("{}", encoding="utf-8")) or (True, "")),
        ("a team's settings", [other, places / "none.json"], lambda: pytest.fail("written for nothing"))])
    code, said = move(new, env)
    assert code == winsetup.ASK_CODEX and len(fresh) == 1 and "Codex's hooks" in said
    assert links[Path("Desktop/tabmancer.lnk")] == (str(new / "bin" / "tabmancer-desktop.exe"), "")
    assert links[Path("Startup/tabmancer at login.lnk")][0] == str(new / "tools" / "tabmancer" / "Scripts" / "pythonw.exe")
    if os.name == "nt":
        assert f"'{new / 'bin' / 'tabmancer.exe'}' --terminal" in links[Path("Desktop/in a terminal.lnk")][1]
    assert links[Path("Desktop/yours.lnk")] == yours


@pytest.mark.parametrize("fault", ["says no", "raises", "writes the same"])
def test_with_something_left_pointing_there_it_stays(places, new, monkeypatch, fault):
    env, file = by_uv(places), places / "hooks.json"
    file.write_text(str(env / BIN), encoding="utf-8")

    def write():
        if fault == "raises":
            raise ValueError("no JSON")
        return (False, "no JSON") if fault == "says no" else None

    monkeypatch.setattr(winsetup, "_written", lambda: [("Codex's hooks", [file], write)])
    code, said = move(new, env)
    assert code == winsetup.STAYS and "Codex's hooks" in said and whole(places, env)
    assert fault == "writes the same" or "no JSON" in said


def test_without_agy_its_plugin_holds_nothing_up(places, new, monkeypatch):
    env, file = by_uv(places), places / "mcp_config.json"
    file.write_text(str(env / BIN), encoding="utf-8")
    monkeypatch.setattr(winsetup, "_written", lambda: [(winsetup.AGY_PLUGIN, [file], lambda: (False, "agy is not on PATH"))])
    code, said = move(new, env)
    assert code == winsetup.MOVED and "tabmancer agy-plugin install" in said and not env.exists()


def test_the_files_it_looks_in_are_those_that_are_written(tmp_path, monkeypatch):
    """Each writer's own test says what it writes; here, that the path of the old one is found in it and then gone."""
    monkeypatch.setattr(agyplugin, "gemini_dir", lambda: tmp_path / "gemini")
    monkeypatch.setattr(codexhooks, "file", lambda: tmp_path / "codex" / "hooks.json")
    monkeypatch.setattr(agystatus, "settings_file", lambda: tmp_path / "gemini" / "settings.json")
    monkeypatch.setattr(agyplugin, "settings_file", agystatus.settings_file)
    env = tmp_path / "uv" / "tools" / "tabmancer"
    old, ours = env / "Scripts" / "python.exe", tmp_path / "new" / "tools" / "tabmancer" / "Scripts" / "python.exe"
    for python in (old, ours):
        python.parent.mkdir(parents=True)
        python.write_text("", encoding="utf-8")
    (tmp_path / "codex").mkdir()
    monkeypatch.setattr(sys, "executable", str(old))
    folder = agyplugin.installed_dir()
    folder.mkdir(parents=True)

    def plugin():  # as agy puts it there
        for name, text in agyplugin.files().items():
            (folder / name).write_text(text, encoding="utf-8")

    written = [(name, files, plugin if name == winsetup.AGY_PLUGIN else write) for name, files, write in winsetup._written()]
    for _, _, write in written:
        write()
    one = [installs.Install("uv", env)]
    assert all(any(winsetup._names(at, tmp_path / "new", one) for at in files) for _, files, _ in written)
    monkeypatch.setattr(sys, "executable", str(ours))
    monkeypatch.setattr(winsetup, "_written", lambda: written)
    monkeypatch.setattr(winsetup, "_links", list)
    done, left = winsetup._pointed(tmp_path / "new", one, lambda _line: None)
    assert left == [] and done == [name for name, _, _ in written]


def test_the_call(new, monkeypatch, capsys):
    assert winsetup.main(["moved"]) == 2 and winsetup.main(["made", "x"]) == 2
    seen = []
    monkeypatch.setattr(winsetup, "moved", lambda folder, envs, say: seen.append((folder, envs)) or winsetup.ASK_CODEX)
    assert winsetup.main(["moved", "C:/a/tabmancer", ""]) == winsetup.ASK_CODEX
    assert seen == [(new, [Path("C:/a/tabmancer")])]
    monkeypatch.setattr(winsetup, "moved", lambda *_: 1 / 0)
    assert winsetup.main(["moved", "C:/a/tabmancer"]) == winsetup.STAYS and "stays" in capsys.readouterr().out


def test_the_setup_reads_the_same_numbers_and_looks_in_the_same_places(monkeypatch):
    said = (Path(__file__).parents[1] / "packaging" / "windows" / "setup.nsi").read_text(encoding="utf-8")
    after = said[said.index("tabmancer.winsetup moved"):said.index("Function LightTick")]
    assert set(re.findall(r"\$0 == (\d+)", after)) == {str(n) for n in (winsetup.MOVED, winsetup.RUNS, winsetup.ASK_CODEX)}
    names = {"$APPDATA": "R:/roaming", "$LOCALAPPDATA": "R:/local", "$PROFILE": "R:/me"}
    theirs = []
    for at in re.findall(r'OldIn \$\w+ "([^"]+)" ', said):
        first, _, rest = at.partition("\\")
        if first != "$0":  # UV_TOOL_DIR, PIPX_HOME
            theirs.append(f"{names[first]}/{rest}".replace("\\", "/"))
    for name in ("UV_TOOL_DIR", "PIPX_HOME"):
        monkeypatch.delenv(name, raising=False)
        assert f"ReadEnvStr $0 {name}" in said
    monkeypatch.setenv("APPDATA", "R:/roaming")
    monkeypatch.setenv("LOCALAPPDATA", "R:/local")
    monkeypatch.setattr(Path, "home", lambda: Path("R:/me"))
    monkeypatch.setattr(installs, "WINDOWS", True)
    ours = [at.as_posix() for at in installs.environments()]
    assert theirs == [at for at in ours if at != "R:/local/Programs/tabmancer/tools/tabmancer"]  # its own
