"""Two hooks for Codex: a team member's messages while it works, and the moment it stops to ask for your OK.

Without them a message queued for a busy member waits for its turn to end (codexbus), and a wait for your OK is worked
out from a call that is not back in time (codex._Scripts), seconds late and not for every tool: Codex writes it nowhere.

Off until you install them: `tabmancer codex-hooks install` adds two entries to hooks.json in Codex's folder
(CODEX_HOME, ~/.codex), beside any of your own, and keeps the file as it was in hooks.json.before-tabmancer. Codex then
runs neither before you have said yes to them in its own /hooks. `remove` takes them out again. Both run this module:

- PostToolUse, after each tool: a member's unread messages go to the turn that runs, as context Codex adds before its
  next request. Only in the member's own session (the bus's binding), never in a subagent.
- PermissionRequest, in the background: notes that it asks, and what, in codex-asks/<session>.json. It never answers.

https://learn.chatgpt.com/docs/hooks, read on 2026-12-26 (codex-cli 0.166). NOT TRIED in a running Codex yet.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import IO, NamedTuple

MODULE = "tabmancer.codexhooks"
TIMEOUT = 10  # seconds Codex gives a hook before it gives up on it
MOST = 8000  # letters handed over at once: of more than some 2,500 tokens Codex shows a part, and keeps the rest in a file
KEPT = 2 * 86400  # seconds a note of a question stays, where nothing took it away
OWN = "mcp__tabmancer__"  # the bus's own tools: what is unread, team_inbox and team_wait have just shown
SESSION = re.compile(r"[0-9A-Za-z-]{8,64}")  # an id, safe as a file's name
PLAIN = re.compile(r"[\w:\\/.\-~]+")  # a path cmd.exe takes without quotes


class Asked(NamedTuple):
    """A Codex session that stopped to ask for your OK: since when, and what for ("Run git push")."""

    at: datetime
    what: str


# --- what tabmancer reads ---------------------------------------------------------------------------

def _notes() -> Path:
    from .config import config_dir

    return config_dir() / "codex-asks"


def asked(session_id: str) -> Asked | None:
    """What this session's hook noted last, None for nothing. Whether it still waits, its own file says (codex)."""
    if not SESSION.fullmatch(session_id):
        return None
    try:
        kept = json.loads((_notes() / f"{session_id}.json").read_text(encoding="utf-8"))
        return Asked(datetime.fromisoformat(kept["at"]), str(kept.get("what") or ""))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


# --- the hooks --------------------------------------------------------------------------------------

def _what(tool: str, given: object) -> str:
    from . import codex

    told = given if isinstance(given, dict) else {}
    if tool == "apply_patch":
        return codex._tool_action(tool, str(told.get("command") or ""))
    return codex._tool_action("exec_command" if tool == "Bash" else tool, told)


def _note(session_id: str, event: dict) -> None:
    folder = _notes()
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.json"):
        if time.time() - old.stat().st_mtime > KEPT:
            old.unlink(missing_ok=True)
    try:
        what = _what(str(event.get("tool_name") or ""), event.get("tool_input"))
    except Exception:  # noqa: BLE001  (that it asks is what counts)
        what = ""
    fresh = folder / f"{session_id}.{os.getpid()}.tmp"
    fresh.write_text(json.dumps({"at": datetime.now().isoformat(), "what": what}), encoding="utf-8")
    fresh.replace(folder / f"{session_id}.json")


def _hand_over(session_id: str, sink: IO[str], environ: dict[str, str]) -> None:
    team, name = environ.get("TABMANCER_TEAM", ""), environ.get("TABMANCER_MEMBER", "")
    if not (team and name):
        return
    from . import teambus  # the standard library only

    member = teambus.normalize_member(team, name)
    if (teambus.read_bindings(team).get(member) or {}).get("session_id") != session_id:
        return  # another Codex, started by the member; or its thread is not known yet: codexbus finds it
    if not teambus._read_json_file(teambus._presence_path(team, member)).get("hooked"):
        teambus.update_presence(team, member, hooked=teambus._now_iso())  # codexbus leaves a running turn to this hook
    waiting = teambus.unread(team, member, since=teambus._read_team_file(team)[0])
    batch: list[dict] = []
    for message in waiting:
        if batch and sum(len(str(m.get("text"))) + 60 for m in (*batch, message)) > MOST:
            break
        batch.append(message)
    if not batch:
        return
    from .agyplugin import continue_reason

    sink.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": continue_reason(batch)}}))
    sink.flush()  # ASCII, so no code page can spoil it
    teambus.mark_delivered(team, member, [m["id"] for m in batch])  # only once it is out


def hook(stdin: IO[str] | None = None, stdout: IO[str] | None = None, environ: dict[str, str] | None = None) -> int:
    """Either hook, by the event it is given. Always exits 0 and says nothing when something is wrong: it never stands
    in Codex's way."""
    from .agyplugin import _read_event

    event = _read_event(stdin if stdin is not None else sys.stdin)
    session_id, kind = str(event.get("session_id") or ""), event.get("hook_event_name")
    try:
        if not SESSION.fullmatch(session_id):
            return 0
        if kind == "PermissionRequest":  # a subagent's too: its question is in this session's tab
            _note(session_id, event)
        elif kind == "PostToolUse":
            (_notes() / f"{session_id}.json").unlink(missing_ok=True)  # one ran: what it asked for is answered
            if not event.get("agent_id") and not str(event.get("tool_name") or "").startswith(OWN):
                _hand_over(session_id, stdout if stdout is not None else sys.stdout,
                           environ if environ is not None else dict(os.environ))
    except Exception:  # noqa: BLE001, S110
        pass
    return 0


# --- install and remove -----------------------------------------------------------------------------

def file() -> Path:
    from . import codex

    return codex.home() / "hooks.json"


def _before() -> Path:
    return file().with_name("hooks.json.before-tabmancer")


def _word(path: str) -> str:
    if sys.platform == "win32":
        return path if PLAIN.fullmatch(path) else f'"{path}"'
    return shlex.quote(path)


def entries() -> dict[str, dict]:
    """What install adds: event -> its entry. Codex asks you again whenever a word of one changes, so nothing in
    here changes with the version, a team or a session."""
    from . import isolated
    from .teambus import console_python

    command = f"{_word(console_python())} {isolated.arguments(MODULE, _word)}"
    run = {"type": "command", "command": command, "timeout": TIMEOUT}
    return {"PostToolUse": {"hooks": [run]}, "PermissionRequest": {"hooks": [{**run, "async": True}]}}


class HooksError(Exception):
    """hooks.json as it is cannot be added to."""


def _read() -> dict:
    try:
        text = file().read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as problem:
        raise HooksError(f"{file()} cannot be read ({problem})") from problem
    try:
        whole = json.loads(text)
    except ValueError as problem:
        raise HooksError(f"{file()} is no JSON ({problem})") from problem
    hooks = whole.get("hooks", {}) if isinstance(whole, dict) else None
    if not isinstance(hooks, dict) or not all(isinstance(groups, list) for groups in hooks.values()):
        raise HooksError(f"{file()} does not look like Codex's hooks")
    return whole


def _ours(handler: object) -> bool:
    return isinstance(handler, dict) and MODULE in str(handler.get("command") or "").split()


def _without_ours(whole: dict) -> dict:
    kept: dict[str, list] = {}
    for event, groups in whole.get("hooks", {}).items():
        left = []
        for group in groups:
            handlers = group.get("hooks") if isinstance(group, dict) else None
            if isinstance(handlers, list) and any(map(_ours, handlers)):
                others = [handler for handler in handlers if not _ours(handler)]
                if others:
                    left.append({**group, "hooks": others})
            else:
                left.append(group)
        if left or not groups:
            kept[event] = left
    return {**whole, "hooks": kept}


def _write(whole: dict) -> None:
    fresh = file().with_name(f"hooks.json.{os.getpid()}.tmp")
    try:
        fresh.write_text(json.dumps(whole, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        fresh.replace(file())
    finally:
        fresh.unlink(missing_ok=True)


def status() -> str:
    """'installed', 'outdated' (not as install writes them now), 'missing', or 'unreadable'."""
    try:
        whole = _read()
    except HooksError:
        return "unreadable"
    mine = [(event, group) for event, groups in whole.get("hooks", {}).items() for group in groups
            if isinstance(group, dict) and isinstance(group.get("hooks"), list) and any(map(_ours, group["hooks"]))]
    if not mine:
        return "missing"
    return "installed" if sorted(mine, key=str) == sorted(entries().items(), key=str) else "outdated"


def install() -> tuple[bool, str]:
    """(done, what to tell)."""
    if not file().parent.is_dir():
        return False, f"Codex has no folder here yet ({file().parent}): start Codex once first."
    try:
        whole = _read()
    except HooksError as problem:
        return False, f"Nothing installed: {problem}."
    if status() == "installed":
        return True, f"Codex already has them ({file()}). It runs them once you have said yes to them in its /hooks."
    fresh = _without_ours(whole)
    for event, entry in entries().items():
        fresh["hooks"][event] = [*fresh["hooks"].get(event, []), entry]
    try:
        if file().is_file() and status() == "missing":
            shutil.copy2(file(), _before())
        _write(fresh)
    except OSError as problem:
        return False, f"Nothing installed: {file()} cannot be written ({problem})."
    return True, (f"Added two hooks to {file()}: a team member's messages reach it while it works, and tabmancer knows "
                  "at once when Codex asks for your OK. Codex runs them only after you say yes to both: type /hooks "
                  "in Codex. Undo: tabmancer codex-hooks remove")


def remove() -> tuple[bool, str]:
    """Take them out; the file goes too where nothing else is left in it and there was none before."""
    try:
        whole = _read()
        if status() == "missing":
            return True, "Codex has none of tabmancer's hooks."
        left = _without_ours(whole)
        if left == {"hooks": {}} and not _before().is_file():
            file().unlink()
        else:
            _write(left)
        _before().unlink(missing_ok=True)
    except (HooksError, OSError) as problem:
        return False, f"Nothing removed: {problem}."
    return True, f"Took tabmancer's two hooks out of {file()}."


SAYS = {"installed": "installed (Codex runs them once you have said yes to them in its /hooks)",
        "outdated": "installed, but not as this tabmancer writes them: tabmancer codex-hooks install",
        "missing": "not installed: tabmancer codex-hooks install",
        "unreadable": "not known: the hooks.json in Codex's folder cannot be read"}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:  # as Codex runs it
        return hook()
    if args == ["status"]:
        print(SAYS[status()])
        return 0
    if args in (["install"], ["remove"]):
        done, said = install() if args == ["install"] else remove()
        print(said, file=sys.stdout if done else sys.stderr)
        return 0 if done else 1
    print("usage: tabmancer codex-hooks install|remove|status", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
