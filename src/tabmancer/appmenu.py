"""tabmancer among the applications of macOS and Linux (`tabmancer shortcut`, and `shortcut off` to take it away): on Linux
an entry of the menu with Bit's head as its icon, on macOS a small tabmancer.app in your own Applications folder. Made
again it is the same one; one of that name that is not ours is left alone. Made here, on the computer, nothing of it is
quarantined on macOS. What it starts has no shell behind it: loginshell asks yours for its PATH."""

from __future__ import annotations

import os
import plistlib
import shlex
import shutil
import struct
import sys
from pathlib import Path

from . import bithead
from .shortcuts import ABOUT, PROG, desktop_value, window_argv

# The entry's name, its StartupWMClass and what the window says it is (desktop/icon.use): one, so that the dock shows the
# window under the entry.
ENTRY = PROG
OURS = "X-Tabmancer-Entry=menu"  # a line of the entry: we made it
BUNDLE = "com.tabmancer.desktop"  # the .app's identifier: the same
SIZES = (16, 24, 32, 48, 64, 128, 256)
ICNS = ((b"ic11", 32), (b"ic12", 64), (b"ic07", 128), (b"ic13", 256), (b"ic08", 256))  # an .icns names its PNGs by size


class NotOurs(OSError):
    """Something of that name is there, and we did not make it."""


def place() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Applications" / f"{ENTRY}.app"
    return _data() / "applications" / f"{ENTRY}.desktop"


def _data() -> Path:
    given = os.environ.get("XDG_DATA_HOME") or ""
    return Path(given) if os.path.isabs(given) else Path.home() / ".local" / "share"  # as the spec has it


def _icons() -> list[tuple[int, Path]]:
    return [(size, _data() / "icons" / "hicolor" / f"{size}x{size}" / "apps" / f"{ENTRY}.png") for size in SIZES]


def _ours(path: Path) -> bool:
    try:
        if sys.platform == "darwin":
            return plistlib.loads((path / "Contents" / "Info.plist").read_bytes()).get("CFBundleIdentifier") == BUNDLE
        return OURS in path.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError, AttributeError, plistlib.InvalidFileException):
        return False


def put() -> Path:
    """tabmancer into the menu, or made anew there. Raises OSError (NotOurs) where it cannot be."""
    path = place()
    if os.path.lexists(path) and not _ours(path):
        raise NotOurs(f"{path} is there already, and tabmancer did not make it")
    if sys.platform == "darwin":
        _bundle(path)
    else:
        _entry(path)
    return path


def take_away() -> Path | None:
    """What put() made, gone; None when there was none. Raises OSError (NotOurs) for one that is not ours."""
    path = place()
    if not os.path.lexists(path):
        return None
    if not _ours(path):
        raise NotOurs(f"{path} is not one that tabmancer made: it is left there")
    if sys.platform == "darwin":
        shutil.rmtree(path)
        return path
    path.unlink()
    for _size, icon in _icons():
        icon.unlink(missing_ok=True)
    return path


def _entry(path: Path) -> None:
    for size, icon in _icons():
        icon.parent.mkdir(parents=True, exist_ok=True)
        icon.write_bytes(bithead.png(size))
    os.utime(_data() / "icons" / "hicolor")  # a cache of its icons older than this is not believed
    argv = window_argv()
    program = argv[0].replace("\\", "\\\\")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[Desktop Entry]\nType=Application\n"
                    f"Name={PROG}\nComment={ABOUT}\nExec={desktop_value(argv)}\n"
                    f"TryExec={program}\n"  # tabmancer uninstalled: the menu does not show it
                    f"Icon={ENTRY}\nTerminal=false\nCategories=Development;\nKeywords=claude;codex;antigravity;agents;sessions;\n"
                    f"StartupWMClass={ENTRY}\n{OURS}\n", encoding="utf-8", newline="\n")


def _bundle(path: Path) -> None:
    inside = path / "Contents"
    for folder in ("MacOS", "Resources"):
        (inside / folder).mkdir(parents=True, exist_ok=True)
    (inside / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleIdentifier": BUNDLE, "CFBundleName": PROG, "CFBundleDisplayName": PROG, "CFBundleExecutable": PROG,
        "CFBundleIconFile": PROG, "CFBundlePackageType": "APPL", "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleShortVersionString": "1.0", "CFBundleVersion": "1",  # the bundle's: tabmancer's changes under it
        "NSHighResolutionCapable": True,
        "LSArchitecturePriority": ["arm64", "x86_64"],  # its program is a script: else macOS may ask for Rosetta
        "NSAppleEventsUsageDescription": "tabmancer opens your sessions in the terminal's tabs, and brings them forward."}))
    (inside / "Resources" / f"{PROG}.icns").write_bytes(icns())
    script = inside / "MacOS" / PROG
    script.write_text(f"#!/bin/sh\nexec {shlex.join(window_argv())}\n", encoding="utf-8", newline="\n")
    script.chmod(0o755)
    os.utime(path)  # Finder looks at its icon again


def icns() -> bytes:
    """Bit's head as an .icns: PNGs one behind the other, each with its kind and length."""
    parts = b"".join(kind + struct.pack(">I", len(png) + 8) + png for kind, png in ((kind, bithead.png(size)) for kind, size in ICNS))
    return b"icns" + struct.pack(">I", len(parts) + 8) + parts
