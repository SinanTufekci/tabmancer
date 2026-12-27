"""Build tabmancer-setup.exe (setup.nsi): python packaging/windows/build.py [--out FILE] [--work FOLDER]

It fetches the pinned uv from its GitHub release and checks it against the hash below, draws the pictures
(scripts/setup_art.py: Qt, so the desktop extra) and runs makensis, which has to be installed (on PATH, or where its own
setup puts it). The setup is not signed: Windows says 'unknown publisher' (docs/setup.md)."""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
UV = "0.14.0"
UV_ZIP = f"https://github.com/astral-sh/uv/releases/download/{UV}/uv-x86_64-pc-windows-msvc.zip"
UV_SHA256 = "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"


def version() -> str:
    said = (REPO / "src/tabmancer/__init__.py").read_text(encoding="utf-8")
    return re.search(r'^__version__ = "(\d+\.\d+\.\d+)"', said, re.MULTILINE)[1]


def uv_exe(work: Path) -> Path:
    """The pinned uv.exe, fetched once into the work folder."""
    there = work / f"uv-{UV}" / "uv.exe"
    if not there.exists():
        with urllib.request.urlopen(UV_ZIP, timeout=120) as reply:
            raw = reply.read()
        if (found := hashlib.sha256(raw).hexdigest()) != UV_SHA256:
            raise SystemExit(f"uv {UV} is not the one pinned here: {found}")
        there.parent.mkdir(parents=True, exist_ok=True)
        there.write_bytes(zipfile.ZipFile(io.BytesIO(raw)).read("uv.exe"))
    return there


def makensis() -> str:
    found = shutil.which("makensis") or next(
        (str(at) for name in ("ProgramFiles(x86)", "ProgramFiles") if os.environ.get(name)
         and (at := Path(os.environ[name]) / "NSIS" / "makensis.exe").is_file()), None)
    if found is None:
        raise SystemExit("makensis is not here: https://nsis.sourceforge.io (choco install nsis)")
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("--out", type=Path, default=REPO / "dist" / "tabmancer-setup.exe")
    parser.add_argument("--work", type=Path, help="keeps uv and the pictures for the next build (else a passing folder)")
    asked = parser.parse_args()
    with tempfile.TemporaryDirectory() as passing:
        work = (asked.work or Path(passing)).resolve()
        art = work / "art"
        art.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(REPO / "scripts" / "setup_art.py"), str(art)], check=True,
                       env={**os.environ, "PYTHONPATH": str(REPO / "src")})  # this checkout's Bit, whatever is installed
        out = asked.out.resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        given = {"VERSION": version(), "UV": uv_exe(work), "ART": art, "LICENSES": HERE / "licenses", "OUT": out}
        subprocess.run([makensis(), "-V2", "-WX", "-INPUTCHARSET", "UTF8", *(f"-D{name}={value}" for name, value in given.items()),
                        str(HERE / "setup.nsi")], check=True)
    print(f"{out}  {out.stat().st_size / 1e6:.1f} MB  sha256 {hashlib.sha256(out.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
