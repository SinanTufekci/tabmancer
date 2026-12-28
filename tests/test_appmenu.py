"""tabmancer in the applications menu of Linux and macOS (appmenu; `tabmancer shortcut` and `shortcut off`), what it starts
finding your programs all the same (loginshell), and `shortcut off` on Windows. Every folder is the test's own: HOME and
XDG_DATA_HOME are in tmp, on every system."""

import os
import plistlib
import shlex
import struct
import subprocess
import sys
import time
import types

import pytest

from tabmancer import appmenu, bithead, cli, desktop, extras, loginshell, shortcuts

ASK = loginshell.ask  # the real one: every other test has a stand-in (conftest)
posix = pytest.mark.skipif(sys.platform == "win32", reason="a login shell is macOS' and Linux'")
LAUNCHER = "/opt/my $tools/bin/tabmancer-desktop"


@pytest.fixture
def home(tmp_path, monkeypatch):
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(desktop, "available", lambda: True)
    monkeypatch.setattr(shortcuts.shutil, "which", lambda name: LAUNCHER if name == "tabmancer-desktop" else None)
    return tmp_path


@pytest.fixture(params=["linux", "darwin"])
def unix(request, home, monkeypatch):
    monkeypatch.setattr(sys, "platform", request.param)
    return home


def files(folder) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


def entry(home) -> dict[str, str]:
    text = (home / "data" / "applications" / "tabmancer.desktop").read_text(encoding="utf-8")
    first, *lines = text.splitlines()
    assert first == "[Desktop Entry]"
    return dict(line.split("=", 1) for line in lines)


# --- made, made again, taken away ----------------------------------------------------------------------------


def test_twice_is_one_and_off_takes_all_of_it(unix, capsys):
    (unix / "data" / "applications").mkdir(parents=True)
    (unix / "data" / "applications" / "other.desktop").write_text("[Desktop Entry]\n")
    before = files(unix)
    cli.main(["shortcut"])
    once = files(unix)
    assert len(once) > len(before) and f"Created {appmenu.place()}" in capsys.readouterr().out
    cli.main(["shortcut"])
    assert files(unix) == once
    cli.main(["shortcut", "off"])
    assert files(unix) == before and not appmenu.place().exists()
    assert "Removed" in capsys.readouterr().out
    cli.main(["shortcut", "off"])
    assert "nothing to remove" in capsys.readouterr().out


def test_one_that_is_not_ours_is_left_alone(unix):
    path = appmenu.place()
    held = path / "Contents" / "Info.plist" if sys.platform == "darwin" else path
    held.parent.mkdir(parents=True)
    held.write_bytes(plistlib.dumps({"CFBundleIdentifier": "org.example.other"}) if sys.platform == "darwin"
                     else b"[Desktop Entry]\nName=tabmancer\nExec=mine\n")
    before = files(unix)
    for words in (["shortcut"], ["shortcut", "off"]):
        with pytest.raises(SystemExit) as out:
            cli.main(words)
        assert "tabmancer" in str(out.value.code) and files(unix) == before


def test_without_qt_it_says_what_to_add(unix, monkeypatch):
    monkeypatch.setattr(desktop, "available", lambda: False)
    with pytest.raises(SystemExit) as out:
        cli.main(["shortcut"])
    assert extras.install(extras.DESKTOP) in out.value.code and files(unix) == {}


def test_a_workspaces_is_still_windows_own(unix):
    for words in (["shortcut", "--workspace", "x"], ["shortcut", "off", "--workspace", "x"]):
        with pytest.raises(SystemExit, match="only available on Windows"):
            cli.main(words)


# --- Linux ---------------------------------------------------------------------------------------------------


def test_the_linux_entry(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    appmenu.put()
    said = entry(home)
    assert said["Type"] == "Application" and said["Name"] == "tabmancer" and said["Terminal"] == "false"
    assert said["Exec"] == '"/opt/my \\\\$tools/bin/tabmancer-desktop"' and said["TryExec"] == LAUNCHER
    for size, icon in appmenu._icons():
        assert icon == home / "data" / "icons" / "hicolor" / f"{size}x{size}" / "apps" / f"{said['Icon']}.png"
        assert struct.unpack(">II", icon.read_bytes()[16:24]) == (size, size)


def test_the_dock_has_the_window_under_the_entry(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    path = appmenu.put()
    assert path.stem == entry(home)["StartupWMClass"] == appmenu.ENTRY
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
    from tabmancer.desktop import icon

    said = {}
    monkeypatch.setattr(icon, "app_icon", lambda: None)  # a picture needs the application made
    icon.use(types.SimpleNamespace(setDesktopFileName=lambda name: said.update(name=name), setWindowIcon=lambda icon: None))
    assert said == {"name": path.stem}


def test_the_data_folder_is_the_specs(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    for given in ("", "not/whole"):  # a path that is not whole is not to be taken
        monkeypatch.setenv("XDG_DATA_HOME", given)
        assert appmenu.place() == home / ".local" / "share" / "applications" / "tabmancer.desktop"


def test_a_backslash_is_doubled_once_more_in_the_file():
    assert shortcuts.desktop_value(["/a $b/tabmancer", "x"]) == '"/a \\\\$b/tabmancer" x'


# --- macOS ---------------------------------------------------------------------------------------------------


def test_the_macos_bundle(home, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    path = appmenu.put()
    assert path == home / "Applications" / "tabmancer.app"
    told = plistlib.loads((path / "Contents" / "Info.plist").read_bytes())
    script = path / "Contents" / "MacOS" / told["CFBundleExecutable"]
    assert script.read_bytes() == f"#!/bin/sh\nexec {shlex.quote(LAUNCHER)}\n".encode()
    if os.name == "posix":
        assert os.access(script, os.X_OK)
    data = (path / "Contents" / "Resources" / f"{told['CFBundleIconFile']}.icns").read_bytes()
    assert data[:4] == b"icns" and struct.unpack(">I", data[4:8])[0] == len(data)
    at, seen = 8, []
    while at < len(data):
        kind, long = data[at:at + 4], struct.unpack(">I", data[at + 4:at + 8])[0]
        picture = data[at + 8:at + long]
        assert picture.startswith(b"\x89PNG")
        seen.append((kind, struct.unpack(">I", picture[16:20])[0]))
        at += long
    assert tuple(seen) == appmenu.ICNS and picture == bithead.png(256)


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS' own tools")
def test_macos_takes_the_bundle(home):
    path = appmenu.put()
    subprocess.run(["plutil", "-lint", str(path / "Contents" / "Info.plist")], check=True, timeout=60)
    subprocess.run(["iconutil", "-c", "iconset", "-o", str(home / "out.iconset"),
                    str(path / "Contents" / "Resources" / "tabmancer.icns")], check=True, timeout=60)
    assert any((home / "out.iconset").iterdir())


# --- its own programs, called by their path --------------------------------------------------------------------


def test_the_program_beside_this_python_where_path_has_none(home, monkeypatch, tmp_path):
    monkeypatch.setattr(shortcuts.shutil, "which", lambda name: None)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))
    monkeypatch.setattr(sys, "platform", "linux")
    for name in ("tabmancer-desktop", "tabmancer-startup"):
        (tmp_path / name).write_text("")
    assert shortcuts.window_argv() == [str(tmp_path / "tabmancer-desktop")]
    assert shortcuts.login_argv() == [str(tmp_path / "tabmancer-startup")]


# --- what your shell would have said ---------------------------------------------------------------------------


def test_the_shells_path_comes_first_and_nothing_is_lost(home):
    (home / ".local" / "bin").mkdir(parents=True)
    now = {"PATH": "/usr/bin:/bin:/snap/bin", "CODEX_HOME": "/mine"}
    said = "Welcome back\nPATH=/first\nPATH=/home/x/.nvm/bin:/usr/bin:relative:/bin\nCODEX_HOME=/shells\nCLAUDE_CONFIG_DIR=/two\nEDITOR=vi\n"
    news = loginshell.news(said, now)
    own = os.path.expanduser("~/.local/bin")
    assert news["PATH"].split(":")[:4] == ["/home/x/.nvm/bin", "/usr/bin", "/bin", "/snap/bin"] and own in news["PATH"]
    assert news["CLAUDE_CONFIG_DIR"] == "/two" and set(news) == {"PATH", "CLAUDE_CONFIG_DIR"}


@pytest.fixture
def menu(home, monkeypatch):
    """This process as the menu starts it: no terminal, a short PATH. shell(text): your login shell is this script."""
    monkeypatch.setattr(loginshell, "_asked", False)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    for name in loginshell.FOLDERS:
        monkeypatch.setenv(name, "")

    def shell(text: str) -> None:
        path = home / "shell"
        path.write_text("#!/bin/sh\n" + text)
        path.chmod(0o755)
        monkeypatch.setenv("SHELL", str(path))
    return shell


@posix
def test_started_from_the_menu_it_has_the_shells_path(menu, home):
    menu('test "$1 $2 $3" = "-i -l -c" || exit 3\necho hello; export PATH=/opt/nvm/bin:$PATH CLAUDE_CONFIG_DIR=/two\n'
         'sleep 30 &\nexec $4\n')  # something its files leave running holds nothing up
    began = time.monotonic()
    loginshell.take(ASK())
    assert os.environ["PATH"].split(":")[:3] == ["/opt/nvm/bin", "/usr/bin", "/bin"] and time.monotonic() - began < 4
    assert os.environ["CLAUDE_CONFIG_DIR"] == "/two" and ASK() is None  # once


@posix
def test_a_shell_that_hangs_is_ended_and_one_that_is_not_there_is_done_without(menu, home, monkeypatch):
    menu(f'echo $$ > "{home}/pid"\nsleep 60\n')
    monkeypatch.setattr(loginshell, "SECONDS", 0.5)
    asked = ASK()
    loginshell.take(asked)
    assert asked.shell.poll() is not None and os.environ["PATH"].startswith("/usr/bin:/bin")
    monkeypatch.setattr(loginshell, "_asked", False)
    monkeypatch.setenv("SHELL", str(home / "none"))
    loginshell.take(ASK())
    assert os.environ["PATH"].startswith("/usr/bin:/bin")


@posix
@pytest.mark.parametrize("name", ["sh", "bash", "zsh", "fish"])
def test_the_shells_there_are_answer(menu, home, monkeypatch, name):
    found = next((path for folder in ("/bin", "/usr/bin", "/opt/homebrew/bin", "/usr/local/bin")
                  if os.access(path := f"{folder}/{name}", os.X_OK)), None)
    if found is None:
        pytest.skip(f"no {name} here")
    (home / ".profile").write_text("export PATH=/from/files:$PATH\n")
    (home / ".zshrc").write_text("export PATH=/from/files:$PATH\n")
    (home / ".config" / "fish").mkdir(parents=True)
    (home / ".config" / "fish" / "config.fish").write_text("set -gx PATH /from/files $PATH\n")
    monkeypatch.setenv("SHELL", found)
    loginshell.take(ASK())
    assert "/from/files" in os.environ["PATH"].split(":")


@pytest.mark.skipif(sys.platform != "linux", reason="on macOS a terminal's bash is a login shell")
@pytest.mark.parametrize("files, first, reads", [
    ({".bash_profile": "export PATH=/login:$PATH\n"}, ["/rc", "/login"], 1),  # it does not come to .bashrc by itself
    ({".bash_profile": "export PATH=/login:$PATH\n. ~/.bashrc\n"}, ["/rc", "/login"], 1),  # it does: read once
    ({".bash_profile": ". ~/.profile\n", ".profile": ". ~/.bashrc\nexport PATH=/login:$PATH\n"}, ["/login", "/rc"], 1),
    ({".bash_login": "export PATH=/login:$PATH\n", ".profile": ". ~/.bashrc\n"}, ["/rc", "/login"], 1),  # .profile not read
    ({}, ["/rc", "/usr/bin"], 1),
    ({".bash_profile": "export PATH=/login:$PATH\n", ".bashrc": "echo x >> ~/reads\nsleep 60\n"}, ["/login"], 1),  # too slow
    ({".bash_profile": "export PATH=/login:$PATH\n", ".bashrc": "echo x >> ~/reads\nexit\n"}, ["/login"], 1)])
def test_bash_says_what_a_terminal_of_linux_knows_too(menu, home, monkeypatch, files, first, reads):
    if not os.access("/bin/bash", os.X_OK):
        pytest.skip("no bash here")
    for name, text in ({".bashrc": "echo x >> ~/reads\nexport PATH=/rc:$PATH\n"} | files).items():
        (home / name).write_text(text)
    monkeypatch.setenv("SHELL", "/bin/bash")
    if "sleep" in files.get(".bashrc", ""):
        monkeypatch.setattr(loginshell, "SECONDS", 1.5)
    loginshell.take(ASK())
    known = os.environ["PATH"].split(":")
    assert [part for part in known if part in ("/rc", "/login", "/usr/bin")][:len(first)] == first
    assert (home / "reads").read_text().count("x") == reads


def test_nothing_is_asked_from_a_terminal_or_on_windows(monkeypatch):
    def none(*args, **named):
        raise AssertionError("a shell was started")

    monkeypatch.setattr(loginshell, "_asked", False)
    monkeypatch.setattr(loginshell.subprocess, "Popen", none)
    monkeypatch.setattr(sys, "platform", "win32")
    assert ASK() is None
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr("tabmancer.launch.has_terminal", lambda: True)
    assert ASK() is None


@pytest.mark.parametrize("own", [False, True])
def test_the_window_asks_before_it_is_made_and_login_before_it_reads(monkeypatch, own):
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
    from tabmancer.desktop import main as window

    done = []
    monkeypatch.setattr(desktop, "available", lambda: True)
    monkeypatch.setattr(loginshell, "ask", lambda: done.append("ask"))
    monkeypatch.setattr(loginshell, "take", lambda asked: done.append("take"))
    monkeypatch.setattr(window, "run", lambda **named: done.append("window") or 0)
    monkeypatch.setattr(cli, "_stay", own)  # started on its own by a terminal's command: it has that terminal's
    assert cli.desktop_window(False, "") == 0
    assert done == (["take", "window"] if own else ["ask", "take", "window"])
    done.clear()
    monkeypatch.setattr(cli, "find_sessions", lambda **named: done.append("sessions") or [])
    monkeypatch.setattr(cli, "recent_shutdowns", list)
    monkeypatch.setattr(cli, "open_at_shutdown", lambda sessions, shutdowns: set())
    cli.startup_main()
    assert done == ["ask", "take", "sessions"]


# --- `shortcut off` on Windows ---------------------------------------------------------------------------------


@pytest.mark.parametrize("target, args, ours", [
    ("C:\\bin\\tabmancer-desktop.exe", "", True), ("C:\\py\\pythonw.exe", "-m tabmancer desktop", True),
    ("C:\\bin\\wt.exe", "-w tabmancer new-tab C:\\bin\\tabmancer.exe --terminal", True),
    ("C:\\Users\\me\\tabmancer", "", False), ("C:\\bin\\wt.exe", "-w tabmancer wsl", False), ("", "", False)])
def test_on_windows_off_removes_only_a_link_that_starts_tabmancer(monkeypatch, tmp_path, capsys, target, args, ours):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("TABMANCER_SHORTCUT_DIR", str(tmp_path))
    monkeypatch.setattr(shortcuts, "read_shortcut", lambda path: (target, args))
    link, other = tmp_path / "tabmancer.lnk", tmp_path / "work (Claude).lnk"
    link.write_bytes(b"x")
    other.write_bytes(b"x")
    if ours:
        cli.main(["shortcut", "off"])
        assert not link.exists() and other.exists()
        cli.main(["shortcut", "off", "--workspace", "work"])
        assert not other.exists()
    else:
        with pytest.raises(SystemExit, match="Nothing was removed"):
            cli.main(["shortcut", "off"])
        assert link.exists() and other.exists()
