"""Is there a newer tabmancer? Once a day the dashboard asks PyPI for tabmancer's latest version
(only that: nothing of yours goes with the question) and, when there is a newer one, says so with
the command that upgrades it the way it was installed. `tabmancer updates off` turns it off, and
so does TABMANCER_UPDATE_CHECK=0. A checkout of the source (an editable install) is never told:
git pull brings it up to date.

upgrade() runs that command from the window and says what came of it. uv's own exit code is not enough: on Windows
it cannot write over a launcher that is running (tabmancer-desktop.exe is the window, tabmancer.exe a member's
`team listen`), and leaves the new version with the other launchers gone; and it ends well without upgrading what was
installed as one fixed version."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from importlib import metadata
from pathlib import Path

from . import __version__, installs, winsetup
from .config import merge_json, read_json, write_json

PYPI = "https://pypi.org/pypi/tabmancer/json"
RELEASE_URL = "https://github.com/SinanTufekci/tabmancer/releases/tag/v{version}"
MAX_BYTES = 262_144  # 256 KB response ceiling against corrupt/malicious proxies
_VERSION_RE = re.compile(r"^\d+(?:\.\d+){1,3}$")
EVERY = timedelta(days=1)  # PyPI is asked this seldom; in between, its last answer stands
STATE = "updates.json"     # when PyPI last answered, and what it said


def enabled() -> bool:
    if os.environ.get("TABMANCER_UPDATE_CHECK", "").strip() == "0":
        return False
    saved = read_json("config.json")
    return not (isinstance(saved, dict) and saved.get("update_check") is False)


def set_enabled(on: bool) -> bool:
    """False when config.json could not be read or saved: it is as it was (config.merge_json)."""
    return merge_json("config.json", update_check=on)


def _parts(version: str) -> tuple[int, ...] | None:
    """1.2.3 as (1, 2, 3); None for a pre-release or anything else, which is never offered."""
    if not isinstance(version, str) or not _VERSION_RE.fullmatch(version.strip()):
        return None
    return tuple(int(part) for part in version.strip().split("."))


def newer(latest: str, current: str = __version__) -> bool:
    found, have = _parts(latest), _parts(current)
    return found is not None and have is not None and found > have


def release_url(version: str) -> str:
    """GitHub Release URL for a validated numeric version string."""
    clean = version.strip()
    if not _VERSION_RE.fullmatch(clean):
        return "https://github.com/SinanTufekci/tabmancer/releases"
    return RELEASE_URL.format(version=clean)


def ask_pypi(timeout: float = 5) -> str | None:
    """The latest version on PyPI, or None when it cannot be asked (offline, a proxy...)."""
    if not PYPI.startswith("https://"):
        return None
    import urllib.request  # slow to load, and asked once a day

    request = urllib.request.Request(PYPI, headers={"Accept": "application/json", "User-Agent": "tabmancer"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:
            raw = reply.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                return None
            found = str(json.loads(raw.decode("utf-8"))["info"]["version"]).strip()
            return found if _VERSION_RE.fullmatch(found) else None
    except (OSError, ValueError, KeyError, TypeError, UnicodeDecodeError):
        return None


def latest(now: datetime | None = None, ask: Callable[[], str | None] | None = None) -> str | None:
    """The latest version PyPI has: asked once a day at most, its answer remembered in between
    (asked again next time when it did not answer). None until it has answered once."""
    now = now or datetime.now()
    state = read_json(STATE)
    state = state if isinstance(state, dict) else {}
    try:
        answered = datetime.fromisoformat(state["answered"])
    except (KeyError, TypeError, ValueError):
        answered = None
    if answered is None or not timedelta(0) <= now - answered < EVERY:
        found = (ask or ask_pypi)()
        if found:
            state = {"answered": now.isoformat(timespec="seconds"), "latest": found}
            write_json(STATE, state, indent=2)
    found = state.get("latest")
    return found if isinstance(found, str) else None


def upgrade_command() -> str | None:
    """The command that upgrades tabmancer the way it was installed; None for an editable install
    of its source, which is never told of a newer version."""
    try:
        direct = metadata.distribution("tabmancer").read_text("direct_url.json")
    except metadata.PackageNotFoundError:
        return None
    try:
        if direct and json.loads(direct).get("dir_info", {}).get("editable"):
            return None
    except (ValueError, AttributeError):
        pass
    where = sys.prefix.replace("\\", "/").lower()
    if "/uv/tools/" in where or (Path(sys.prefix) / "uv-receipt.toml").exists():  # UV_TOOL_DIR may be any folder
        return "uv tool upgrade tabmancer"
    if "/pipx/" in where or (Path(sys.prefix) / "pipx_metadata.json").exists():  # and PIPX_HOME
        return "pipx upgrade tabmancer"
    if "/uv/cache/" in where or "/archive-v" in where:  # uvx: a passing environment
        from . import extras  # its extras kept: a bare tabmancer@latest has no dashboard since 0.2.0

        named = extras.requirement()
        return f'uvx --from "tabmancer[{named}]@latest" tabmancer' if named else "uvx tabmancer@latest"
    if into := uv_pip():
        return f"{into} --upgrade tabmancer"
    return "pip install --upgrade tabmancer"


def how_to_upgrade() -> str | None:
    """upgrade_command as it is told to you. From the Windows setup: the setup again, as its uv is not on your PATH and a uv
    of your own knows nothing of that folder."""
    return f"start the newest setup, {winsetup.SETUP_URL}" if winsetup.home() else upgrade_command()


def uv_pip() -> str:
    """How to install into this environment when uv made it without pip (uv venv): by hand only, no upgrade_argv. ""
    where pip does it."""
    from . import extras

    if not extras.uv_made(sys.prefix) or importlib.util.find_spec("pip"):
        return ""
    return f'uv pip install --python "{sys.prefix}"'


def uv() -> str | None:
    """The uv that has this tabmancer: the Windows setup's own, else yours. None without one."""
    own = winsetup.home()
    return str(own / "uv.exe") if own else "uv" if shutil.which("uv") else None


def uv_env() -> dict[str, str]:
    """The environment uv runs in: this one, kept inside the setup's folder where the setup made one."""
    own = winsetup.home()
    return {**os.environ, **(winsetup.env(own) if own else {})}


def upgrade_argv() -> list[str] | None:
    """Strict, shell-free argv for an explicit user-confirmed upgrade; None for editable and uvx installs, and for a
    uv venv, which has no pip."""
    cmd = upgrade_command()
    if cmd == "uv tool upgrade tabmancer":
        return [uv() or "uv", "tool", "upgrade", "tabmancer"]
    if cmd == "pipx upgrade tabmancer":
        return ["pipx", "upgrade", "tabmancer"]
    if cmd == "pip install --upgrade tabmancer":
        return [sys.executable, "-m", "pip", "install", "--upgrade", "tabmancer"]
    return None


@dataclass(frozen=True)
class Upgraded:
    """What came of an upgrade."""

    ok: bool
    version: str = ""  # what is installed now; "" when it does not start
    why: str = ""  # when not ok, in plain words
    command: str = ""  # and what to run by hand then


ASIDE = ".old-"  # a launcher in use, moved out of uv's way: gone at the next upgrade
WINDOWS = os.name == "nt"
UPGRADE_SECONDS = 900  # Qt is an 80 MB download
START_SECONDS = 90


def launchers() -> list[tuple[Path, Path]]:
    """uv's launchers of tabmancer on Windows: (the one in its environment, its copy on PATH). None elsewhere: the
    others have links there, or replace theirs themselves."""
    if not WINDOWS or upgrade_command() != "uv tool upgrade tabmancer":
        return []
    try:
        receipt = (Path(sys.prefix) / "uv-receipt.toml").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    return [(Path(sys.prefix) / "Scripts" / f"{name}.exe", Path(at)) for name, at in installs.LAUNCHER.findall(receipt)
            if Path(at).name.lower() == f"{name}.exe"]


def mend_launchers() -> list[str]:
    """The launchers uv lost (an upgrade while tabmancer ran) put back, as uv makes them: copies of the ones in its
    environment; and the ones moved aside taken away, once nothing runs from them. The names of those put back."""
    out = []
    for own, there in launchers():
        for old in there.parent.glob(f"{there.name}{ASIDE}*"):
            try:
                old.unlink()
            except OSError:
                continue  # still running
        if there.exists() or not own.exists():
            continue
        try:
            shutil.copy2(own, there)
            out.append(there.stem)
        except OSError:
            continue
    return out


def _step_aside() -> None:
    """Every launcher moved aside and a copy put in its place at once: Windows lets a running program be renamed but
    not written over, and nothing runs from the copy."""
    mend_launchers()
    for _, there in launchers():
        n = 0
        while (old := there.with_name(f"{there.name}{ASIDE}{n}")).exists():
            n += 1
        try:
            there.rename(old)
        except OSError:
            continue
        try:
            shutil.copy2(old, there)
        except OSError:
            old.rename(there)


def _held() -> str:
    """The name of a launcher pip could not replace, "" for none: pip's own launchers keep their file shut while they
    run (tabmancer-desktop.exe is the window), and pip has the old version taken out before it finds that out: nothing
    would be left. Asked by moving each aside and back."""
    if not WINDOWS:
        return ""
    try:
        files = metadata.distribution("tabmancer").files or []
    except metadata.PackageNotFoundError:
        return ""
    for file in files:
        if not (file.name.startswith("tabmancer") and file.name.endswith(".exe")):
            continue
        own = Path(file.locate())
        aside = own.with_name(f"{own.name}{ASIDE}try")
        try:
            own.rename(aside)
            aside.rename(own)
        except FileNotFoundError:
            continue
        except OSError:
            return own.name
    return ""


def starts(python: Path | None = None) -> tuple[str, str]:
    """(the version installed now, "") from a fresh start of the window's code, or ("", why it does not start). python:
    another install's, such as one got ready aside (updating)."""
    try:
        done = subprocess.run(
            [str(python or sys.executable), "-c", "import tabmancer, tabmancer.desktop.main; print(tabmancer.__version__)"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=START_SECONDS, check=False,
            cwd=sys.prefix, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as error:
        return "", str(error)
    found = done.stdout.strip().rpartition("\n")[2].strip()
    return (found, "") if done.returncode == 0 and _parts(found) else ("", last_line(done.stderr))


def last_line(text: str) -> str:
    return next((line.strip() for line in reversed((text or "").splitlines()) if line.strip()), "").removeprefix("Caused by: ")


def by_hand() -> str:
    """The command that sets tabmancer right whatever its state, the extras there kept: upgrade_command's does nothing
    after an upgrade cut short, nor for one fixed version. From the Windows setup: where that is, to be run again."""
    from . import extras

    if winsetup.home():
        return winsetup.SETUP_URL
    command = upgrade_command() or ""
    named = extras.requirement()
    if not command.startswith(("uv tool", "pipx")):
        return command
    return f'{"uv tool" if command.startswith("uv") else "pipx"} install --force "tabmancer{f"[{named}]" if named else ""}"'


def upgrade(version: str) -> Upgraded:
    """Upgrade to `version`, the way tabmancer was installed (upgrade_argv), with its window open. Never `ok` unless
    that version, or a later one, is there and starts, with all its launchers. Takes seconds to minutes: not for the
    window's thread."""
    argv = upgrade_argv()
    if argv is None:
        return Upgraded(False, __version__, "This install is not one tabmancer can upgrade.", upgrade_command() or "")
    hand = by_hand()  # read now: an upgrade cut short may leave nothing that says how tabmancer was installed
    if "pip" in argv and (held := _held()):
        return Upgraded(False, __version__, f"{held} is running, and pip cannot replace it. Nothing was changed.", hand)
    _step_aside()
    said = ""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=UPGRADE_SECONDS, check=False, stdin=subprocess.DEVNULL, env=uv_env(),
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if done.returncode:
            said = last_line(done.stderr) or last_line(done.stdout) or f"exit code {done.returncode}"
    except (OSError, subprocess.SubprocessError) as error:
        said = str(error)
    mend_launchers()
    found, broken = starts()
    lost = [there.stem for _, there in launchers() if not there.exists()]
    if not found:
        return Upgraded(False, "", f"tabmancer does not start after the upgrade: {broken or said}"[:240], hand)
    if newer(version, found):
        why = said or "The upgrade changed nothing: it may have been installed as one fixed version."
        return Upgraded(False, found, f"Still at {found}. {why}"[:240], hand)
    if lost:
        return Upgraded(False, found, f"{found} is installed, but {' and '.join(lost)} could not be put back.", hand)
    return Upgraded(True, found)


def check_now(now: datetime | None = None,
              ask: Callable[[], str | None] | None = None) -> tuple[str | None, str | None, bool]:
    """Explicitly ask PyPI right now (bypassing the 1-day cache): returns (latest, command, is_newer)."""
    now = now or datetime.now()
    found = (ask or ask_pypi)()
    if found:
        write_json(STATE, {"answered": now.isoformat(timespec="seconds"), "latest": found}, indent=2)
    cmd = how_to_upgrade()
    return found, cmd, bool(found and newer(found))


def news(now: datetime | None = None, ask: Callable[[], str | None] | None = None) -> tuple[str, str] | None:
    """(the newer version, the command that upgrades to it) when there is one to tell of."""
    if not enabled():
        return None
    command = how_to_upgrade()
    if command is None:
        return None
    found = latest(now, ask)
    return (found, command) if found and newer(found) else None
