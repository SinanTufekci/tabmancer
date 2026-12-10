"""Is there a newer tabmancer? Once a day the dashboard asks PyPI for tabmancer's latest version
(only that: nothing of yours goes with the question) and, when there is a newer one, says so with
the command that upgrades it the way it was installed. `tabmancer updates off` turns it off, and
so does TABMANCER_UPDATE_CHECK=0. A checkout of the source (an editable install) is never told:
git pull brings it up to date."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from collections.abc import Callable
from datetime import datetime, timedelta
from importlib import metadata

from . import __version__
from .config import read_json, write_json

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


def set_enabled(on: bool) -> None:
    saved = read_json("config.json")
    saved = saved if isinstance(saved, dict) else {}
    saved["update_check"] = on
    write_json("config.json", saved, indent=2)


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
    if "/uv/tools/" in where:
        return "uv tool upgrade tabmancer"
    if "/pipx/" in where:
        return "pipx upgrade tabmancer"
    if "/uv/cache/" in where or "/archive-v" in where:  # uvx: a passing environment
        from . import extras  # its extras kept: a bare tabmancer@latest has no dashboard since 0.2.0

        named = extras.requirement()
        return f'uvx --from "tabmancer[{named}]@latest" tabmancer' if named else "uvx tabmancer@latest"
    return "pip install --upgrade tabmancer"


def upgrade_argv() -> list[str] | None:
    """Strict, shell-free argv for an explicit user-confirmed upgrade; None for editable or uvx installs."""
    cmd = upgrade_command()
    if cmd == "uv tool upgrade tabmancer":
        return ["uv", "tool", "upgrade", "tabmancer"]
    if cmd == "pipx upgrade tabmancer":
        return ["pipx", "upgrade", "tabmancer"]
    if cmd == "pip install --upgrade tabmancer":
        return [sys.executable, "-m", "pip", "install", "--upgrade", "tabmancer"]
    return None


def check_now(now: datetime | None = None,
              ask: Callable[[], str | None] | None = None) -> tuple[str | None, str | None, bool]:
    """Explicitly ask PyPI right now (bypassing the 1-day cache): returns (latest, command, is_newer)."""
    now = now or datetime.now()
    found = (ask or ask_pypi)()
    if found:
        write_json(STATE, {"answered": now.isoformat(timespec="seconds"), "latest": found}, indent=2)
    cmd = upgrade_command()
    return found, cmd, bool(found and newer(found))


def news(now: datetime | None = None, ask: Callable[[], str | None] | None = None) -> tuple[str, str] | None:
    """(the newer version, the command that upgrades to it) when there is one to tell of."""
    if not enabled():
        return None
    command = upgrade_command()
    if command is None:
        return None
    found = latest(now, ask)
    return (found, command) if found and newer(found) else None
