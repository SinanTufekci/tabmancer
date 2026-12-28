"""The tabmancers on this computer, whichever way each came: with uv, pipx or pip, or by the Windows setup.

doctor says when there are two (doctor.installs_check). The Windows setup looks for one as well (setup.nsi, LookForOld:
it has no Python by then) and moves over from it when you say so; what is in it, winsetup.moved reads here. Nothing here
changes anything."""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

NAME = "tabmancer"
WINDOWS = os.name == "nt"
UV_NOTE, PIPX_NOTE = "uv-receipt.toml", "pipx_metadata.json"  # what each keeps in an environment it made
LAUNCHER = re.compile(r'name = "(tabmancer[\w-]*)", install-path = "([^"]+)"')  # in uv's: a launcher's name and place
EDITABLE = re.compile(r'name = "tabmancer"[^}\n]*\beditable = (?!false)')
# The Python a launcher runs: somewhere in a Windows one, in the first line of a script.
PYTHON_IN = (re.compile(rb'[A-Za-z]:[\\/][^"\r\n\x00]{1,300}?python\w*\.exe', re.IGNORECASE), re.compile(rb'\A#!\s*"?([^"\r\n]+)'))
CAME = {"uv": "installed with uv", "pipx": "installed with pipx", "pip": "installed with pip",
        "setup": "from tabmancer-setup.exe"}


@dataclass(frozen=True)
class Install:
    """One tabmancer."""

    how: str  # "uv", "pipx", "pip" or "setup"
    env: Path  # the environment it is in
    commands: tuple[Path, ...] = ()  # its launchers, where your PATH has them
    source: bool = False  # it runs from a folder of its source (editable): a developer's

    def take_away(self) -> str:
        """How to be rid of it by hand."""
        if self.how == "setup":
            return "Windows' Settings > Apps"
        if self.how == "pip":
            python = self.env / ("python.exe" if WINDOWS else "bin/python3")
            return f'"{python}" -m pip uninstall {NAME}' if python.is_file() else f"pip uninstall {NAME}"
        return f"{'uv tool' if self.how == 'uv' else 'pipx'} uninstall {NAME}"


def same(one: Path | str, other: Path | str) -> bool:
    return os.path.normcase(os.path.abspath(one)) == os.path.normcase(os.path.abspath(other))


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _json(path: Path) -> dict:
    try:
        said = json.loads(_text(path) or "null")
    except ValueError:
        return {}
    return said if isinstance(said, dict) else {}


def _from_source(env: Path) -> bool:
    """Whether the package itself says it was installed editable, whatever uv or pipx wrote."""
    for lib in ("Lib", "lib/python*"):
        for note in env.glob(f"{lib}/site-packages/{NAME}-*.dist-info/direct_url.json"):
            about = _json(note).get("dir_info")
            if isinstance(about, dict) and about.get("editable"):
                return True
    return False


def _runs(launcher: Path, env: Path) -> bool:
    """Whether a launcher on your PATH is this environment's: uv and pipx keep theirs in the same folder, under the
    same names, and the one that came last has them."""
    try:
        if launcher.is_symlink():
            return env.resolve() in launcher.resolve().parents
        kept = launcher.read_bytes()
        own = env / ("Scripts" if WINDOWS else "bin")
        if (own / launcher.name).is_file() and (own / launcher.name).read_bytes() == kept:
            return True
        return str(own).replace("/", "\\").lower().encode() in kept.replace(b"/", b"\\").lower()
    except OSError:
        return False


def read(env: Path) -> Install | None:
    """The tabmancer in this environment, by what uv or pipx noted there. None: neither did, or it cannot be read."""
    if env.name.lower() != NAME:
        return None
    if said := _text(env / UV_NOTE):
        how = "setup" if WINDOWS and env.parent.name == "tools" and (env.parent.parent / "uv.exe").is_file() else "uv"
        found = [Path(at) for _, at in LAUNCHER.findall(said)]
        source = bool(EDITABLE.search(said))
    elif said := _json(env / PIPX_NOTE):
        main = said.get("main_package")
        if not isinstance(main, dict) or main.get("package") != NAME:
            return None
        how, apps = "pipx", main.get("apps")
        folder = Path(os.environ.get("PIPX_BIN_DIR") or Path.home() / ".local" / "bin").expanduser()
        found = [folder / app for app in (apps if isinstance(apps, list) else []) if re.fullmatch(r"tabmancer[\w-]*(\.exe)?", str(app))]
        args = main.get("pip_args")
        source = isinstance(args, list) and any(str(one).startswith(("-e", "--editable")) for one in args)
    else:
        return None
    return Install(how, env, tuple(at for at in found if at.is_file() and _runs(at, env)), source or _from_source(env))


def environments() -> list[Path]:
    """Where uv, pipx and the setup keep a tabmancer, whether there is one or not. setup.nsi has the Windows ones too."""
    home, said = Path.home(), os.environ.get
    out = [Path(at) / NAME for at in (said("UV_TOOL_DIR"),) if at]
    if WINDOWS:
        roaming, local = Path(said("APPDATA") or home / "AppData/Roaming"), Path(said("LOCALAPPDATA") or home / "AppData/Local")
        out += [roaming / "uv" / "tools" / NAME, roaming / "uv" / "data" / "tools" / NAME,
                local / "Programs" / NAME / "tools" / NAME]
        homes = [home / ".local" / "pipx", home / "pipx", local / "pipx" / "pipx", local / "pipx"]
    else:
        out += [Path(said("XDG_DATA_HOME") or home / ".local/share") / "uv" / "tools" / NAME,
                home / "Library/Application Support/uv/tools" / NAME]
        homes = [home / ".local/pipx", home / ".local/share/pipx", home / "Library/Application Support/pipx"]
    if at := said("PIPX_HOME"):
        homes.insert(0, Path(at).expanduser())
    return out + [at / "venvs" / NAME for at in homes]


def on_path() -> list[Path]:
    """Every `tabmancer` on your PATH, the one the command starts first."""
    out: list[Path] = []
    for folder in filter(None, os.environ.get("PATH", "").split(os.pathsep)):
        at = Path(folder.strip('"')) / (f"{NAME}.exe" if WINDOWS else NAME)
        try:
            if at.is_file() and not any(same(at, had) for had in out):
                out.append(at)
        except OSError:
            continue
    return out


def _by_launcher(launcher: Path) -> Install | None:
    """What a launcher none of the known environments has belongs to: a setup or uv in a folder of your choice, else pip.
    None for a virtual environment's, which is on your PATH only while it is in use."""
    try:
        named = PYTHON_IN[0 if WINDOWS else 1].findall(launcher.read_bytes())
        python = Path(os.fsdecode(named[-1])) if named else launcher.resolve().parent / "python"
    except (OSError, ValueError):
        return None
    for env in (launcher.parent.parent / "tools" / NAME, python.parent.parent, launcher.resolve().parent.parent):
        if one := read(env):
            return one
        if (env / "pyvenv.cfg").is_file():
            return None
    return Install("pip", python.parent if WINDOWS else python.parent.parent, (launcher,))


def found() -> list[Install]:
    """Every tabmancer here, the one the command `tabmancer` starts first."""
    out: list[Install] = []
    for env in [Path(sys.prefix), *environments()]:
        if not any(same(env, had.env) for had in out) and (one := read(env)):
            out.append(one)
    paths = on_path()
    for at in paths:
        if any(same(at, had) for one in out for had in one.commands):
            continue
        if (one := _by_launcher(at)) and not any(same(one.env, had.env) for had in out):
            out.append(one)
    first = {id(one): next((n for n, at in enumerate(paths) if any(same(at, had) for had in one.commands)), len(paths))
             for one in out}
    return sorted(out, key=lambda one: first[id(one)])
