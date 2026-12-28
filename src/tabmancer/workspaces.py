"""Workspaces: named sets of project folders that open together.

A workspace remembers folders, not session ids. Ids go stale as soon as you /clear
or start a new session, so opening a workspace continues the most recent session
in each folder instead.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from . import clis, picks, teams
from .config import config_dir, locked, read_json, write_json
from .launch import Launch, Mode, default_mode
from .sessions import Exit, Session

FILE = "workspaces.json"

CONTINUE = "continue"  # the folder's most recent session
NEW = "new"            # a fresh session in the folder


@dataclass
class Entry:
    cwd: str
    mode: str = CONTINUE


def is_folder(path: str | os.PathLike[str]) -> bool:
    """Whether a session could start there. Asked by name (workspaces.is_folder): the demo's projects are on no disk."""
    return Path(path).is_dir()


@dataclass
class Workspace:
    name: str
    entries: list[Entry] = field(default_factory=list)
    opened: str = ""  # when its tabs were last opened, ISO; "" for never, or saved by a version that did not note it

    @property
    def summary(self) -> str:
        return ", ".join(Path(e.cwd).name or e.cwd for e in self.entries)


def clean_name(name: str) -> str:
    """Workspace names end up in file names and wt.exe arguments; keep them plain."""
    return re.sub(r'[<>:"/\\|?*;]', "-", name).strip(" .")


def load(tries: int | None = None) -> dict[str, Workspace]:
    """The workspaces saved, by name; none when there is no file, or it could not be read (held by another
    process past tries: config.read_json's; UI_TRIES on a UI thread)."""
    return _parsed(read_json(FILE, tries))


def _parsed(data: object) -> dict[str, Workspace]:
    workspaces = {}
    for item in data.get("workspaces", []) if isinstance(data, dict) else []:
        try:
            entries = [Entry(e["cwd"], e.get("mode", CONTINUE)) for e in item["entries"]]
            workspaces[item["name"]] = Workspace(item["name"], entries, str(item.get("opened") or ""))
        except (KeyError, TypeError):
            continue
    return workspaces


def save(workspaces: dict[str, Workspace], tries: int | None = None) -> bool:
    """These, and no others, saved: False, the file left as it is, as for keep."""

    def change(saved: dict[str, Workspace]) -> None:
        saved.clear()
        saved.update(workspaces)

    return _change(change, tries)


def keep(workspace: Workspace, tries: int | None = None) -> bool:
    """A workspace saved, one by its name replaced, the others kept as the file has them now. False when it
    was not: empty/invalid cleaned name, the file there but unreadable, or holding no dict (load read it as
    none: written, every workspace in it would be lost), another tabmancer changing it past tries
    (config.locked; UI_TRIES on a UI thread), or not written. The file is left as it is."""
    if not clean_name(workspace.name):
        return False

    def change(saved: dict[str, Workspace]) -> None:
        saved[workspace.name] = workspace

    return _change(change, tries)


def drop(name: str, tries: int | None = None) -> bool:
    """The workspace named so deleted, the others kept; False as for keep."""

    def change(saved: dict[str, Workspace]) -> None:
        saved.pop(name, None)

    return _change(change, tries)


def opened_now(name: str, tries: int | None = None) -> bool:
    """Noted that its tabs were just opened; False as for keep. One deleted meanwhile stays deleted."""

    def change(saved: dict[str, Workspace]) -> None:
        if name in saved:
            saved[name].opened = datetime.now().isoformat(timespec="seconds")

    return _change(change, tries)


def _change(change: Callable[[dict[str, Workspace]], None], tries: int | None) -> bool:
    """workspaces.json read, changed and written back by one process at a time (config.locked): a window, the
    terminal dashboard and `tabmancer workspaces` would each write back its own read, and lose the other's."""
    try:
        with locked(FILE, tries):
            data = read_json(FILE, tries)
            if not isinstance(data, dict) and os.path.lexists(config_dir() / FILE):
                return False
            saved = _parsed(data)
            change(saved)
            write_json(FILE, {"workspaces": [asdict(w) for w in saved.values()]}, indent=2)
    except OSError:  # config.Busy, the lock not got, among them
        return False
    return True


def find(workspaces: dict[str, Workspace], name: str) -> Workspace | None:
    return workspaces.get(name) or next(
        (w for w in workspaces.values() if w.name.casefold() == name.casefold()), None)


def from_sessions(name: str, sessions: list[Session], modes: dict[str, Mode]) -> Workspace:
    """Picked sessions become their folders: continued, unless the row was set to new."""
    return Workspace(clean_name(name), [
        Entry(s.cwd, NEW if modes.get(s.session_id) is Mode.NEW else CONTINUE) for s in sessions])


def _folder_key(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def resolve(workspace: Workspace, sessions: list[Session]) -> tuple[list[Launch], list[str]]:
    """What to open for a workspace, plus notes on folders that were skipped.

    sessions must be newest first. A folder listed k times continues its k most
    recent sessions. Sessions already open count towards k, so opening a workspace
    a second time does not open the same session twice.
    """
    folders: dict[str, list[Entry]] = {}
    for entry in workspace.entries:
        folders.setdefault(_folder_key(entry.cwd), []).append(entry)

    tagged: list[tuple[bool, Launch]] = []
    notes: list[str] = []
    saved = teams.load()  # a team member resumed comes back as that member
    enabled = clis.enabled()
    default_cli = clis.main_cli()
    if default_cli not in enabled and enabled:
        default_cli = enabled[0]
    for key, entries in folders.items():
        cwd = entries[0].cwd
        name = Path(cwd).name or cwd
        if not is_folder(cwd):
            notes.append(f"{name}: folder not found ({cwd})")
            continue
        here = [s for s in sessions if s.cwd and _folder_key(s.cwd) == key]
        wanted = sum(e.mode == CONTINUE for e in entries)
        # Open in a tab or in the background (claude --bg): either way a process writes it, and a
        # background one taken for closed was resumed a second time.
        missing = max(0, wanted - sum(s.exit is Exit.RUNNING for s in here))
        if wanted and not missing:
            notes.append(f"{name}: already open")
        resumable = teams.lead_last([s for s in here if s.exit is not Exit.RUNNING][:missing], saved)
        for s in resumable:
            env = (("CLAUDE_CONFIG_DIR", s.account_dir),) if s.cli == "claude" and s.account_dir else ()
            launch = picks.resumed(
                teams.as_member(
                    s,
                    Launch(f"{name}: {s.title}", s.cwd, default_mode(s.status), s.session_id, cli=s.cli, env=env),
                    saved,
                ),
                context=s.context or 0,
            )
            found = teams.member_of(s, saved)
            tagged.append((bool(found and found[1].lead), launch))
        for _ in range(missing - len(resumable)):
            # Nothing recent enough in the list. claude --continue finds older ones,
            # but only if no session in the folder is open (it could pick that one).
            mode = Mode.CONTINUE if not here and not launches_in([item for _, item in tagged], key) else Mode.NEW
            base = Launch(f"{name}: {mode.value}", cwd, mode, "", cli=default_cli)
            tagged.append((False, picks.fresh(base, picks.Pick()) if mode is Mode.NEW else base))
        for e in entries:
            if e.mode == NEW:
                base = Launch(f"{name}: new", cwd, Mode.NEW, "", cli=default_cli)
                tagged.append((False, picks.fresh(base, picks.Pick())))
    launches = [launch for _, launch in sorted(tagged, key=lambda pair: pair[0])]
    return launches, notes


def launches_in(launches: list[Launch], key: str) -> bool:
    return any(_folder_key(launch.cwd) == key for launch in launches)
