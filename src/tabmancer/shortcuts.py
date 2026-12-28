"""Shortcuts: the desktop one to the dashboard's window, one per workspace (Windows; macOS' and Linux' entry in the
applications menu is appmenu's), and start at login: a Startup folder shortcut on Windows, a LaunchAgent on macOS,
an XDG autostart entry on Linux. A Windows shortcut shows Bit's head (bithead's .ico, in the config folder); the
window's also carries the window's taskbar ID, so pinned, it and the open window are one taskbar button."""

from __future__ import annotations

import ctypes
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

from . import bithead

PROG = "tabmancer"
PICKER_TITLE = "tabmancer"
# The Windows Terminal window tabmancer's own launchers start the dashboard in (wt -w <name> names it),
# told to the dashboard with --tabs-window: what opens by itself later (a session whose limit lifted,
# a queued handover's fresh one) goes there by name, not to the window used last.
DASHBOARD_WINDOW = "tabmancer"
# The terminal dashboard, from the terminal extra: `tabmancer --terminal` (also with --demo, live and team
# watch), and what the terminal dashboard and monitor start of themselves. Bare `tabmancer` runs it too where
# Qt is not (cli.window_or_install).
TERMINAL = "--terminal"
STARTUP_NAME = "tabmancer at login"
ABOUT = "Open tabmancer: your Claude Code, Antigravity and Codex sessions"  # a desktop shortcut's tooltip
LAUNCH_AGENT = "com.tabmancer.startup"  # macOS: ~/Library/LaunchAgents/<this>.plist
# Linux terminals that open a window running a command, the first found wins, and how each is told
# what to run.
LINUX_TERMINALS = [("x-terminal-emulator", ["-e"]), ("gnome-terminal", ["--"]), ("konsole", ["-e"]),
                   ("xfce4-terminal", ["-x"]), ("kitty", []), ("wezterm", ["start", "--"]),
                   ("alacritty", ["-e"]), ("xterm", ["-e"])]


def _windows_terminal() -> str | None:
    """wt.exe as a shortcut should call it: by its app alias, which outlives updates.

    Inside Windows Terminal, PATH also lists the app's own package folder, whose name
    carries the version (Microsoft.WindowsTerminal_1.24...): a shortcut to that breaks
    with the next update.
    """
    wt = shutil.which("wt")
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    alias = local / "Microsoft" / "WindowsApps" / "wt.exe"
    packaged = wt and "/windowsapps/microsoft.windowsterminal" in wt.lower().replace("\\", "/")
    if packaged and os.path.lexists(alias):
        return str(alias)
    return wt


def picker_argv(extra: list[str], title: str = PICKER_TITLE) -> list[str]:
    """Command that opens tabmancer (with extra arguments) in a new terminal window. The terminal
    dashboard itself is extra [TERMINAL] (or [], as before the window took over).

    In Windows Terminal it runs inside PowerShell 7 when that is installed, so the
    tab is a PowerShell tab with your profile loaded rather than a bare console.
    """
    exe = shutil.which(PROG)
    # Under the windowless login launcher sys.executable is pythonw; the picker needs a console.
    python = str(Path(sys.executable).with_name("python.exe")) if sys.platform == "win32" else sys.executable
    command = [exe, *extra] if exe else [python, "-m", PROG, *extra]
    wt = _windows_terminal()
    if not wt:
        return _terminal_window(command)
    window = "new"
    if extra in ([], [TERMINAL]) and title == PICKER_TITLE:  # the dashboard itself: in its named window
        window = DASHBOARD_WINDOW
        command = [*command, "--tabs-window", DASHBOARD_WINDOW]
    pwsh = shutil.which("pwsh")
    if pwsh:
        from .launch import _ps_quote

        script = "& " + " ".join(_ps_quote(arg) for arg in command)  # & runs a quoted path
        command = [pwsh, "-NoLogo", "-Command", script]
    return [wt, "-w", window, "new-tab", "--title", title, *command]


def window_argv() -> list[str]:
    """The dashboard's window with no console behind it, as the desktop shortcut starts it: the
    tabmancer-desktop gui-script launcher, else pythonw -m tabmancer desktop (python.exe where there is
    no pythonw; the interpreter itself off Windows, where nothing opens a console)."""
    launcher = _launcher(f"{PROG}-desktop")
    if launcher:
        return [launcher]
    python = Path(sys.executable)
    if sys.platform == "win32":
        quiet = python.with_name("pythonw.exe")
        python = quiet if quiet.exists() else python.with_name("python.exe")
    return [str(python), "-m", PROG, "desktop"]


def _launcher(name: str) -> str | None:
    """One of tabmancer's own programs by its whole path; off Windows the one beside this Python too, where PATH has
    none (tabmancer called by its path, its folder not in PATH yet)."""
    found = shutil.which(name)
    beside = Path(sys.executable).with_name(name)
    if found is None and sys.platform != "win32" and beside.is_file():
        return str(beside)
    return found


def _terminal_window(command: list[str]) -> list[str]:
    """Off Windows: a new terminal window running the command. Terminal on macOS; on Linux the first
    terminal found, when there is a display to show it on. Else the command itself."""
    if sys.platform == "darwin":
        line = shlex.join(command).replace("\\", "\\\\").replace('"', '\\"')  # an AppleScript string
        return ["osascript", "-e", 'tell application "Terminal" to activate', "-e",
                f'tell application "Terminal" to do script "{line}"']
    if sys.platform != "win32" and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        for name, run in LINUX_TERMINALS:
            found = shutil.which(name)
            if found:
                return [found, *run, *command]
    return command


def startup_file() -> Path:
    """Where start at login lives on this OS."""
    if sys.platform == "win32":
        return startup_shortcut()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "LaunchAgents" / f"{LAUNCH_AGENT}.plist"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / f"{PROG}.desktop"


def enable_startup(argv: list[str]) -> Path:
    """Run argv at login: a Startup shortcut, a LaunchAgent or an autostart entry."""
    path = startup_file()
    about = "Open the tabmancer dashboard if sessions were left open"
    if sys.platform == "win32":
        return write_shortcut(path.parent, path.stem, argv, about)
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        path.write_bytes(plistlib.dumps({"Label": LAUNCH_AGENT, "ProgramArguments": argv, "RunAtLoad": True,
                                         "ProcessType": "Interactive"}))
    else:
        path.write_text("[Desktop Entry]\nType=Application\n"
                        f"Name={STARTUP_NAME}\nComment={about}\nExec={desktop_value(argv)}\n"
                        "NoDisplay=true\nX-GNOME-Autostart-enabled=true\n", encoding="utf-8")
    return path


def desktop_exec(argv: list[str]) -> str:
    """argv as a desktop entry's Exec line: an argument with a reserved character goes in double
    quotes, with " ` $ \\ escaped, and % doubled (the spec's field codes)."""
    reserved = set(" \t\n\"'\\><~|&;$*?#()`")
    out = []
    for arg in argv:
        arg = arg.replace("%", "%%")
        if reserved & set(arg) or not arg:
            arg = '"' + "".join("\\" + char if char in '"`$\\' else char for char in arg) + '"'
        out.append(arg)
    return " ".join(out)


def desktop_value(argv: list[str]) -> str:
    """desktop_exec as it stands in the file, where a string's own \\ is doubled once more."""
    return desktop_exec(argv).replace("\\", "\\\\")


def _powershell(script: str, **values: str) -> str:
    # Values travel in the environment, so no quoting can leak into the script.
    env = dict(os.environ, **{f"SC_{key.upper()}": value for key, value in values.items()})
    # PowerShell writes to a pipe in the console's OEM code page, Python read it in the ANSI one: a
    # folder such as OneDrive\Masaüstü came back mangled or raised UnicodeDecodeError. UTF-8 both ways.
    script = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; " + script
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                            check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode != 0:
        raise OSError(result.stderr.strip() or "PowerShell failed")
    return result.stdout.strip()


def special_folder(name: str) -> Path:
    """A Windows known folder such as Desktop or Startup (follows OneDrive redirection)."""
    if os.environ.get("TABMANCER_SHORTCUT_DIR"):  # tests
        return Path(os.environ["TABMANCER_SHORTCUT_DIR"])
    return Path(_powershell("[Environment]::GetFolderPath($env:SC_NAME)", name=name))


def write_shortcut(folder: Path, name: str, argv: list[str], description: str) -> Path:
    path = folder / f"{name}.lnk"
    _powershell(
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SC_PATH);"
        "$s.TargetPath = $env:SC_TARGET; $s.Arguments = $env:SC_ARGS;"
        "$s.WorkingDirectory = $env:USERPROFILE; $s.Description = $env:SC_DESC;"
        "if ($env:SC_ICON) { $s.IconLocation = $env:SC_ICON + ',0' };"
        "$s.Save()",
        path=str(path), target=argv[0], args=subprocess.list2cmdline(argv[1:]), desc=description,
        icon=_icon())
    return path


def _icon() -> str:
    """Bit's head for a shortcut: the .ico written in the config folder ('' where it cannot be: Windows' own)."""
    try:
        return str(bithead.write_ico())
    except OSError:
        return ""


def window_shortcut(folder: Path | None = None) -> Path:
    """The desktop shortcut to the dashboard's window (tabmancer shortcut, and the window's Settings menu): made, or
    made again over one there, with Bit's head, and the window's taskbar ID where Windows takes it. folder: the
    desktop, where it was found already."""
    path = write_shortcut(folder or special_folder("Desktop"), PICKER_TITLE, window_argv(), ABOUT)
    set_link_app_id(path, bithead.APP_ID)
    return path


def drop_shortcut(folder: Path, name: str) -> Path | None:
    """The shortcut of this name gone from the folder, if it starts tabmancer; None when there is none. Raises OSError
    for one that starts something else, or cannot be read."""
    path = folder / f"{name}.lnk"
    if not path.is_file():
        return None
    target, args = read_shortcut(path) or ("", "")
    program = target.replace("\\", "/").rpartition("/")[2].lower()
    if program not in (f"{PROG}.exe", f"{PROG}-desktop.exe") and not re.search(rf"\b{PROG}\.exe\b|-m {PROG}\b", args, re.IGNORECASE):
        raise OSError(f"{path} is not one that tabmancer made: it is left there")
    path.unlink()
    return path


# A shortcut's properties, as Windows' shell keeps them (propkey.h, propsys.h): written through ctypes, with no
# package for it. Its AppUserModel.ID is the taskbar's name for what it starts: a pinned shortcut that names the
# window's own (icon.set_app_id) is the same taskbar button as the window.
GPS_READWRITE = 2
VT_LPWSTR = 31
IID_PROPERTY_STORE = "886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"
APP_USER_MODEL_ID = ("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3", 5)  # PKEY_AppUserModel_ID
GET_VALUE, SET_VALUE, COMMIT, RELEASE = 5, 6, 7, 2  # IPropertyStore's methods, by their place in its table


class _Guid(ctypes.Structure):
    _fields_ = [("data1", ctypes.c_uint32), ("data2", ctypes.c_uint16), ("data3", ctypes.c_uint16),
                ("data4", ctypes.c_ubyte * 8)]

    @classmethod
    def of(cls, text: str) -> _Guid:
        made = uuid.UUID(text)
        return cls(made.time_low, made.time_mid, made.time_hi_version, (ctypes.c_ubyte * 8)(*made.bytes[8:]))


class _PropertyKey(ctypes.Structure):
    _fields_ = [("fmtid", _Guid), ("pid", ctypes.c_uint32)]


class _PropVariant(ctypes.Structure):
    """A PROPVARIANT holding a string: its type, three reserved words, the pointer (the rest of its 16 or 24
    bytes)."""
    _fields_ = [("vt", ctypes.c_uint16), ("reserved1", ctypes.c_uint16), ("reserved2", ctypes.c_uint16),
                ("reserved3", ctypes.c_uint16), ("value", ctypes.c_void_p), ("more", ctypes.c_void_p)]


def _link_store(path: Path, write: bool, work):
    """work(store, method) on the shortcut's property store, COM made ready on this thread for it (and put away
    after where it was made here). Raises OSError where Windows refuses."""
    ole32, shell32 = ctypes.OleDLL("ole32"), ctypes.OleDLL("shell32")
    ready = ctypes.windll.ole32.CoInitializeEx(None, 2)  # apartment; S_FALSE: made before; another kind: as is
    try:
        store = ctypes.c_void_p()
        shell32.SHGetPropertyStoreFromParsingName(ctypes.c_wchar_p(str(path)), None,
                                                  GPS_READWRITE if write else 0,
                                                  ctypes.byref(_Guid.of(IID_PROPERTY_STORE)), ctypes.byref(store))
        table = ctypes.cast(store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents

        def method(index: int, *types):
            return ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])

        try:
            return work(store, method)
        finally:
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[RELEASE])(store)
    finally:
        if ready in (0, 1):  # S_OK, S_FALSE: each asks for its own CoUninitialize
            ole32.CoUninitialize()


def set_link_app_id(path: Path, app_id: str) -> bool:
    """The shortcut's AppUserModel.ID set to app_id. False off Windows, with no shortcut there, or where Windows
    refuses (the shortcut then works as before, a taskbar button apart from the window's)."""
    if sys.platform != "win32" or not path.is_file():
        return False
    key = _PropertyKey(_Guid.of(APP_USER_MODEL_ID[0]), APP_USER_MODEL_ID[1])
    words = ctypes.create_unicode_buffer(app_id)
    value = _PropVariant(vt=VT_LPWSTR, value=ctypes.cast(words, ctypes.c_void_p).value)

    def work(store, method) -> None:
        method(SET_VALUE, ctypes.POINTER(_PropertyKey), ctypes.POINTER(_PropVariant))(
            store, ctypes.byref(key), ctypes.byref(value))
        method(COMMIT)(store)

    try:
        _link_store(path, True, work)
    except (AttributeError, OSError):
        return False
    return True


def link_app_id(path: Path) -> str | None:
    """The shortcut's AppUserModel.ID, only read: None off Windows, with no shortcut there, without one or where it
    cannot be read."""
    if sys.platform != "win32" or not path.is_file():
        return None
    key = _PropertyKey(_Guid.of(APP_USER_MODEL_ID[0]), APP_USER_MODEL_ID[1])

    def work(store, method) -> str | None:
        value = _PropVariant()
        method(GET_VALUE, ctypes.POINTER(_PropertyKey), ctypes.POINTER(_PropVariant))(
            store, ctypes.byref(key), ctypes.byref(value))
        try:
            return ctypes.wstring_at(value.value) if value.vt == VT_LPWSTR and value.value else None
        finally:
            ctypes.OleDLL("ole32").PropVariantClear(ctypes.byref(value))

    try:
        return _link_store(path, False, work)
    except (AttributeError, OSError):
        return None


def read_shortcut(path: Path) -> tuple[str, str] | None:
    """A Windows shortcut's target and arguments, only read: CreateShortcut loads one that is there,
    and nothing is saved. None off Windows, when it is not there, or when it cannot be read."""
    if sys.platform != "win32" or not path.is_file():
        return None
    try:
        out = _powershell("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SC_PATH);"
                          "$s.TargetPath; $s.Arguments", path=str(path))
    except OSError:
        return None
    target, _, args = out.partition("\n")
    return target.strip(), args.strip()


def startup_shortcut() -> Path:
    return special_folder("Startup") / f"{STARTUP_NAME}.lnk"


def login_argv() -> list[str] | None:
    """A windowless command for login: the gui-script launcher, or pythonw as a fallback (the
    interpreter itself off Windows, where nothing opens a console)."""
    launcher = _launcher(f"{PROG}-startup")
    if launcher:
        return [launcher]
    if sys.platform != "win32":
        return [sys.executable, "-m", PROG, "startup-run"]
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return [str(pythonw), "-m", PROG, "startup-run"] if pythonw.exists() else None
