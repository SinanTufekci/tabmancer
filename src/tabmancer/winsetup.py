"""The Windows setup (packaging/windows/setup.nsi): tabmancer in a folder of its own, for whoever has neither uv nor a
Python and types nothing.

The setup carries uv and lets it do the installing, all under one folder (FOLDERS): uv.exe, the tool's environment, its
launchers, a Python and uv's cache. So the update in the window works there as with any uv tool (updates.uv, updates.uv_env), nothing
of a uv you have is touched, and taking tabmancer away is taking the folder away.

What the setup leaves to this module, run by the Python it just installed (python -m tabmancer.winsetup made | moved ... |
leaving): the launchers' folder on your PATH, the Start menu, the place of a tabmancer uv or pipx installed, when you say
so, and before it goes, whatever tabmancer put elsewhere. NSIS cannot do the PATH: its strings end at 1024 letters, and a
longer PATH written back would lose its end."""

from __future__ import annotations

import contextlib
import itertools
import json
import os
import re
import shutil
import stat
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from . import installs

WINDOWS = os.name == "nt"
FOLDERS = ("tools", "bin", "python", "cache")
SETUP_URL = "https://github.com/SinanTufekci/tabmancer/releases/latest/download/tabmancer-setup.exe"
ENVIRONMENT = "Environment"  # HKEY_CURRENT_USER's: your own PATH, not the machine's


def home() -> Path | None:
    """The folder the setup made, when this tabmancer runs from one: its uv.exe beside tools. None for any other install."""
    tool = Path(sys.prefix)
    made = tool.parent.parent
    return made if WINDOWS and tool.parent.name == FOLDERS[0] and (made / "uv.exe").is_file() else None


def env(made: Path) -> dict[str, str]:
    """What keeps uv inside the setup's folder; the setup itself sets the same (setup.nsi)."""
    return {"UV_TOOL_DIR": str(made / "tools"), "UV_TOOL_BIN_DIR": str(made / "bin"),
            "UV_PYTHON_INSTALL_DIR": str(made / "python"), "UV_CACHE_DIR": str(made / "cache"),
            "UV_PYTHON_PREFERENCE": "only-managed", "UV_PYTHON_INSTALL_REGISTRY": "0"}


# --- your PATH ----------------------------------------------------------------------------------------------------------


def with_folder(path: str, folder: str) -> str:
    """A PATH with the folder at its end, as it was when it is there already. A ';' that ends yours still ends it: taking
    the folder away gives back every letter."""
    if _same(folder) in map(_same, path.split(";")):
        return path
    yours = path.rstrip(";")
    return f"{yours};{folder}{path[len(yours):]}" if yours else folder


def without_folder(path: str, folder: str) -> str:
    """A PATH without the folder; everything else in it stays letter by letter."""
    return ";".join(part for part in path.split(";") if _same(part) != _same(folder))


def _same(part: str) -> str:
    return part.strip().strip('"').rstrip("\\/").replace("/", "\\").lower()


def _key() -> str:
    return os.environ.get("TABMANCER_SETUP_KEY", "").strip("\\") or ENVIRONMENT  # set: a try, away from your own


def change_path(folder: Path, *, there: bool) -> bool:
    """The folder on your PATH, or off it. Whether that changed anything. The value keeps its kind (one with %NAMES% in
    it is REG_EXPAND_SZ) and is read unexpanded."""
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _key(), 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            was, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            was, kind = "", winreg.REG_EXPAND_SZ
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            return False  # nothing Windows would read as a PATH: left alone
        now = (with_folder if there else without_folder)(was, str(folder))
        if now == was:
            return False
        winreg.SetValueEx(key, "Path", 0, kind, now)
    if _key() == ENVIRONMENT:
        _tell_windows()
    return True


def _tell_windows() -> None:
    """The desktop reads the environment anew: what is started from now on has it."""
    import ctypes

    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, None, "Environment", 0x0002, 3000, None)  # WM_SETTINGCHANGE


# --- the setup's calls ------------------------------------------------------------------------------------------------


def _menu() -> Path:
    from . import shortcuts

    return shortcuts.special_folder("Programs")


def made(folder: Path) -> Path:
    """Installed: on your PATH, and in the Start menu, with Bit's head and the window's own place in the taskbar."""
    from . import bithead, shortcuts

    change_path(folder / "bin", there=True)
    link = shortcuts.write_shortcut(_menu(), shortcuts.PICKER_TITLE, [str(folder / "bin" / "tabmancer-desktop.exe")],
                                    shortcuts.ABOUT)
    shortcuts.set_link_app_id(link, bithead.APP_ID)
    return link


def leaving(folder: Path) -> list[str]:
    """About to be taken away: off your PATH, out of the Start menu, the desktop and the login; and, where no other
    tabmancer is left to run them, what it put into Codex and Antigravity. What it took away. Your sessions, teams and
    settings stay: they are not the setup's."""
    from . import shortcuts

    gone = ["PATH"] if change_path(folder / "bin", there=False) else []
    for place, name in (("Programs", shortcuts.PICKER_TITLE), ("Desktop", shortcuts.PICKER_TITLE), ("Startup", shortcuts.STARTUP_NAME)):
        link = shortcuts.special_folder(place) / f"{name}.lnk"
        starts = shortcuts.read_shortcut(link)
        if starts and _same(starts[0]).startswith(_same(str(folder)) + "\\"):  # another tabmancer's stays
            link.unlink(missing_ok=True)
            gone.append(place)
    if _key() == ENVIRONMENT and not _another(folder):
        from . import agyplugin, agystatus, codexhooks

        for name, part in (("Codex", codexhooks), ("agy", agyplugin), ("agy's status line", agystatus)):
            try:
                if part.status() != "missing" and part.remove()[0]:
                    gone.append(name)
            except (OSError, ValueError):
                continue
    return gone


# --- the place of one uv or pipx installed ----------------------------------------------------------------------------------

MOVED, RUNS, STAYS, ASK_CODEX = 0, 3, 4, 10  # how `moved` ends, as setup.nsi reads it; ASK_CODEX: moved, with a word on Codex
OLD = "tabmancer-old-"  # and a number: its environment on its way out, by a name uv can read should some of it stay


def moved(folder: Path, environments: Iterable[Path], say: Callable[[str], None] = print) -> int:
    """This tabmancer in the place of the ones in these environments. In this order, so that there is a whole one at
    every moment: this one starts, nothing runs from the old ones and they can be taken away, what tabmancer wrote with
    their paths in it names this one, and only then they go. Whatever fails, they stay and still work."""
    from . import updates

    if _key() != ENVIRONMENT:
        say("A try touches nothing of yours.")
        return STAYS
    old = []
    for env in environments:
        one = installs.read(env)
        if one is None:
            say(f"No tabmancer in {env}.")
        elif one.source or one.how == "setup":
            say(f"{env} runs from its source: it stays." if one.source else f"{env} is a setup's: it stays.")
        else:
            old.append(one)
    if not old:
        return MOVED if not any(env.exists() for env in environments) else STAYS
    version, broken = updates.starts()
    if not version:
        say(f"The new one does not start: {broken}")
        return STAYS
    for one in old:
        if busy := _in_use(one):
            say(f"Still running: {busy}")
            return RUNS
    going = _Aside(part for one in old for part in (*one.commands, one.env))
    if stuck := going.go():
        say(f"Windows does not let go of {stuck}. Nothing was changed.")
        return STAYS
    going.back()  # it can be done: first what points there
    named, left = _pointed(folder, old, say)
    if left:
        say(f"Still set to the old one: {', '.join(left)}. So it stays.")
        return STAYS
    if stuck := going.go():
        say(f"Windows does not let go of {stuck}. The old one stays, whole.")
        return STAYS
    for at in going.delete():
        say(f"Not all of it could be deleted. Nothing needs it, you can delete it yourself: {at}")
    say(f"Taken away: the one {' and the one '.join(installs.CAME[one.how] for one in old)}. This is {version}.")
    if first := shutil.which(installs.NAME, path=without_folder(os.environ.get("PATH", ""), str(folder / "bin"))):
        say(f"Yet another tabmancer is on your PATH ({first}): tabmancer doctor says more.")
    return ASK_CODEX if CODEX in named else MOVED


def _in_use(one: installs.Install) -> str:
    """A program or a library of its environment that is running, "" for none: Windows opens those for nobody to write in."""
    kinds = {".exe": 0, ".dll": 1, ".pyd": 1}
    files = [*one.commands, *(at for at in one.env.rglob("*") if at.suffix.lower() in kinds)]
    for at in sorted(files, key=lambda at: kinds.get(at.suffix.lower(), 0)):
        try:
            if at.stat().st_mode & stat.S_IWRITE:
                with at.open("r+b"):
                    pass
        except FileNotFoundError:
            continue
        except OSError:
            return str(at)
    return ""


class _Aside:
    """Files and folders out of the way, each under another name where it is: all of them, or none. A launcher may be a link
    (pipx makes links where Windows lets it): it is there even when what it points at is not (lexists)."""

    def __init__(self, parts: Iterable[Path]) -> None:
        self.parts, self.gone = list(parts), []

    def go(self) -> str:
        """All of them aside. Else none, and the one that would not go."""
        for part in self.parts:
            if not os.path.lexists(part):
                continue
            names = (f"{OLD}{n}" if part.is_dir() else f"{part.name}.old-{n}" for n in itertools.count(1))
            there = next(at for at in map(part.with_name, names) if not os.path.lexists(at))
            for wait in (0.3, 1, 2, 0):  # a virus scanner has its hands on it for a moment
                try:
                    part.rename(there)
                    break
                except OSError:
                    time.sleep(wait)
            else:
                self.back()
                return str(part)
            self.gone.append((part, there))
        return ""

    def back(self) -> None:
        while self.gone:
            part, there = self.gone.pop()
            there.rename(part)

    def delete(self) -> list[Path]:
        """What is aside, gone for good; what of it could not be."""
        for part, there in self.gone:
            if there.is_dir():
                shutil.rmtree(there, ignore_errors=True)
                for at in there.rglob("*") if there.exists() else ():  # Windows deletes no read-only file
                    with contextlib.suppress(OSError):
                        at.chmod(stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
                shutil.rmtree(there, ignore_errors=True)
                continue
            for launcher in part.parent.glob(f"{part.name}.old-*"):  # and those an update left (updates.ASIDE)
                with contextlib.suppress(OSError):
                    launcher.unlink()
        return [there for _, there in self.gone if os.path.lexists(there)]


# --- what has a path of it in it ---


CODEX = "Codex's hooks"


def _pointed(folder: Path, old: list[installs.Install], say: Callable[[str], None]) -> tuple[list[str], list[str]]:
    """Whatever tabmancer wrote with a path of the old ones in it, written anew: (what was, what still names them)."""
    done, left = [], []
    for at, target, args in _links():
        new = [_ours(text, folder, old) for text in (target, args)]
        if new != [target, args]:
            try:
                _point(at, *new)
                done.append(f"the shortcut {at.stem}")
            except OSError as error:
                left.append(f"the shortcut {at} ({error})")
    for name, files, write in _written():
        if not any(_names(at, folder, old) for at in files):
            continue
        why = ""
        try:
            said = write()
            why = "" if not isinstance(said, tuple) or said[0] else said[1]
        except Exception as error:  # noqa: BLE001  (whatever it is, the old one stays then)
            why = str(error) or type(error).__name__
        if not any(_names(at, folder, old) for at in files):
            done.append(name)
        elif name == AGY_PLUGIN and shutil.which("agy") is None:
            say(f"{name} is for the old one, but agy is not here to take the new: later, tabmancer agy-plugin install")
        else:
            left.append(f"{name} ({why or files[0]})")
    if done:
        say(f"Now for this one: {', '.join(done)}.")
    return done, left


def _ours(text: str, folder: Path, old: list[installs.Install]) -> str:
    """A text with every path into the old ones made one into this one, however it is written (C:\\\\a, c:/a)."""
    def anywhere(path: Path) -> str:
        return r"[\\/]+".join(re.escape(part) for part in re.split(r"[\\/]+", str(path)))

    for one in old:
        for at in one.commands:
            text = re.sub(rf"{anywhere(at)}(?![\w.-])", lambda _, at=at: str(folder / "bin" / at.name), text, flags=re.IGNORECASE)
        text = re.sub(rf"{anywhere(one.env)}(?![\w.-])", lambda _: str(folder / "tools" / installs.NAME), text, flags=re.IGNORECASE)
    return text


def _names(file: Path, folder: Path, old: list[installs.Install]) -> bool:
    try:
        text = file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return _ours(text, folder, old) != text


AGY_PLUGIN = "Antigravity's plugin"


def _written() -> list[tuple[str, list[Path], Callable[[], object]]]:
    """What tabmancer writes with its own path in it: (its name, its files, what writes it anew)."""
    from . import agyplugin, agystatus, asking, codexhooks, teams
    from .config import config_dir

    return [(CODEX, [codexhooks.file()], codexhooks.install),
            (AGY_PLUGIN, [agyplugin.installed_dir() / name for name in agyplugin.files()], agyplugin.install),
            ("Antigravity's status line", [agystatus.settings_file()], agystatus.install),
            ("the settings of the sessions it opens", [config_dir() / asking.SETTINGS], asking.settings_file),
            ("the settings of its teams", [config_dir() / teams.SETTINGS_FILE], teams.settings_file)]


def _links() -> list[tuple[Path, str, str]]:
    """The shortcuts on your desktop, at login, in the Start menu and on the taskbar: (where, what each starts, with what)."""
    from . import shortcuts

    folders = {shortcuts.special_folder(name) for name in ("Desktop", "Startup", "Programs")}
    if not os.environ.get("TABMANCER_SHORTCUT_DIR") and os.environ.get("APPDATA"):
        folders.add(Path(os.environ["APPDATA"]) / "Microsoft/Internet Explorer/Quick Launch/User Pinned/TaskBar")
    said = shortcuts._powershell(
        "$w = New-Object -ComObject WScript.Shell;"
        "foreach ($f in $env:SC_FOLDERS -split '\\|') { Get-ChildItem -LiteralPath $f -Filter *.lnk -File -ErrorAction Ignore |"
        " ForEach-Object { try { $s = $w.CreateShortcut($_.FullName);"
        " ConvertTo-Json -Compress @($_.FullName, $s.TargetPath, $s.Arguments) } catch {} } }",
        folders="|".join(map(str, sorted(folders))))
    return [(Path(at), target or "", args or "") for at, target, args in map(json.loads, filter(None, map(str.strip, said.splitlines())))]


def _point(link: Path, target: str, args: str) -> None:
    """A shortcut to start something else; its picture, its words and its place in the taskbar stay."""
    from . import shortcuts

    taskbar = shortcuts.link_app_id(link)
    shortcuts._powershell("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:SC_PATH);"
                          "$in = $s.WorkingDirectory; $s.TargetPath = $env:SC_TARGET; $s.Arguments = $env:SC_ARGS;"
                          "$s.WorkingDirectory = $in; $s.Save()",
                          path=str(link), target=target, args=args)
    if taskbar:
        shortcuts.set_link_app_id(link, taskbar)


# --- the call itself ---


def _another(folder: Path) -> bool:
    """Whether a tabmancer other than this one is on the PATH."""
    path = without_folder(os.environ.get("PATH", ""), str(folder / "bin"))
    return shutil.which("tabmancer", path=path) is not None


def main(argv: list[str]) -> int:
    folder = home()
    what, *more = argv or [""]
    if folder is None or what not in ("made", "moved", "leaving") or bool(more) != (what == "moved"):
        print("This is for tabmancer's Windows setup.", file=sys.stderr)
        return 2
    if what == "moved":
        try:
            return moved(folder, [Path(env) for env in more if env], lambda line: print(line, flush=True))
        except Exception as error:  # noqa: BLE001  (the setup shows the line, not a traceback)
            print(f"The old one stays: {error or type(error).__name__}")
            return STAYS
    print(f"In the Start menu: {made(folder)}" if what == "made" else f"Taken out: {', '.join(leaving(folder)) or 'nothing'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
