"""The Windows setup (packaging/windows/setup.nsi): tabmancer in a folder of its own, for whoever has neither uv nor a
Python and types nothing.

The setup carries uv and lets it do the installing, all under one folder (FOLDERS): uv.exe, the tool's environment, its
launchers, a Python and uv's cache. So the update in the window works there as with any uv tool (updates.uv, updates.uv_env), nothing
of a uv you have is touched, and taking tabmancer away is taking the folder away.

What the setup leaves to this module, run by the Python it just installed (python -m tabmancer.winsetup made | leaving):
the launchers' folder on your PATH, the Start menu, and before it goes, whatever tabmancer put elsewhere. NSIS cannot do
the PATH: its strings end at 1024 letters, and a longer PATH written back would lose its end."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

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


# --- the setup's two calls ------------------------------------------------------------------------------------------------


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


def _another(folder: Path) -> bool:
    """Whether a tabmancer other than this one is on the PATH."""
    path = without_folder(os.environ.get("PATH", ""), str(folder / "bin"))
    return shutil.which("tabmancer", path=path) is not None


def main(argv: list[str]) -> int:
    folder = home()
    if folder is None or argv not in (["made"], ["leaving"]):
        print("This is for tabmancer's Windows setup.", file=sys.stderr)
        return 2
    print(f"In the Start menu: {made(folder)}" if argv == ["made"] else f"Taken out: {', '.join(leaving(folder)) or 'nothing'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
