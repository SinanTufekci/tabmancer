"""Wakes a Claude Code member that sits idle without its listen when a team message comes for it.

teams.settings_file hands a team's members two hooks (given with --settings: your own settings are not touched):
- Stop, with asyncRewake: as a turn ends this file waits beside the session, with no model and no tokens. A message
  for the member ends it with exit code 2, and Claude Code wakes the session with what it wrote to stderr.
- Interrupt, for one of yours (Esc): kept in the bus folder, so that nothing wakes the member until you write to it
  again: neither this hook nor a listen left running (teambus.listen_command holds its messages back).

It only stands in: it leaves as soon as the member's own listen is there (that one also keeps the cache warm), as the
session is no longer at its prompt, or closes. MOST wakes within an hour without a word from you, and it wakes no
more until you write (two members can keep each other going): teambus.held says so. A listen's own messages are not
counted. Off with "wake_members": false in config.json (Settings ▸ Wake idle members for team messages), read at each
turn's end and again before a wake.

A message counts as read once the next turn has begun, not before: Claude Code may drop a wake (it stops after 8
that come quickly, one after another: CLAUDE_CODE_STOP_HOOK_BLOCK_CAP). This process is gone by then, so a second
one looks for it (taken); a message whose turn never came stays unread.

Run as `python -I wakehook.py <tabmancer's folder>`: isolated, as it starts in the session's project folder.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

MOST = 10  # wakes within HOUR, without a word from you
HOUR = 3600.0
TIMEOUT = 86400  # seconds Claude Code lets it wait (asyncRewake keeps to the timeout; 600 without one)
# Seconds after the turn: a listen started at its end has claimed the member's messages by then. It also keeps the
# wakes from counting as quick ones, which Claude Code drops after a while (2.1.358, its cap set to 2: five wakes at
# 2 s apart all came, at 0 s the third quick one did not).
SETTLE = 2.0
IDLE_WITHIN = 15.0  # seconds for the pid file to say that the turn is over
POLL = 0.5
TAKEN_WITHIN = 15.0  # seconds for the woken turn to begin (0.6 seen), or its messages stay unread
TAKEN = "--taken"
INTERRUPT_SINCE = (2, 1, 335)  # Claude Code with the Interrupt event: an older one may ask about it as it starts
AT_PROMPT = ("idle", "shell")  # the pid file's status with the prompt free; "shell": a background command still runs
MOST_TEXT = 8000  # characters handed over; more is read with the listen
WAKE = 2  # the exit code that wakes the session
SETTING = "wake_members"


def hooks(folder: Path, version: str = "") -> dict:
    """The "hooks" of a settings file whose sessions are woken so. version: the Claude Code they run on."""
    from tabmancer.teambus import console_python

    run = {"type": "command", "command": console_python(), "args": ["-I", str(Path(__file__).resolve()), str(folder)]}
    out = {"Stop": [{"hooks": [{**run, "asyncRewake": True, "timeout": TIMEOUT}]}]}
    parts = version.split(".")
    if all(p.isdigit() for p in parts) and tuple(map(int, parts)) >= INTERRUPT_SINCE:
        out["Interrupt"] = [{"matcher": "user", "hooks": [run]}]
    return out


def enabled() -> bool:
    """On unless turned off."""
    from tabmancer.config import read_json

    saved = read_json("config.json")
    return not (isinstance(saved, dict) and saved.get(SETTING) is False)


def set_enabled(on: bool) -> bool:
    from tabmancer.config import merge_json

    return merge_json("config.json", **{SETTING: on})


def _size(path: str) -> int:
    try:
        return os.stat(path).st_size
    except OSError:
        return 0


def _you_wrote(path: str, start: int) -> tuple[bool, int]:
    """(whether the transcript holds words of yours from this byte on: not a team's, nor what Claude Code puts in;
    how far it was looked through: the end of its last whole line)."""
    from tabmancer.sessions import _is_real_prompt, sanitize, typed_mid_turn

    try:
        with open(path, "rb") as file:
            if start > _size(path):  # another transcript than the one the mark was made in
                start = 0
            file.seek(start)
            for line in file:
                if not line.endswith(b"\n"):  # being written: looked at the next time
                    break
                start += len(line)
                if b'"user"' not in line and b'"queued_command"' not in line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(record, dict):
                    continue
                record = sanitize(record)
                origin = record.get("origin") if isinstance(record.get("origin"), dict) else {}
                if typed_mid_turn(record) or (_is_real_prompt(record) and origin.get("kind") in (None, "human")):
                    return True, start
    except OSError:
        pass
    return False, start


def interrupted(team: str, member: str, event: dict) -> None:
    """You stopped its turn: nothing wakes it until you write to it."""
    from tabmancer import teambus

    if event.get("source", "user") != "user":
        return
    kept = teambus.read_wakes(team, member)
    path = str(event.get("transcript_path") or "")
    teambus.write_wakes(team, member, {"session": str(event.get("session_id") or ""), "stopped": True,
                                       "wakes": kept.get("wakes", []), "capped": kept.get("capped", False),
                                       "read": _size(path)})


def kept_now(team: str, member: str, event: dict) -> dict:
    """What is kept of this member's wakes, as its turn ends: all gone once you wrote to it, or for a new session."""
    from tabmancer import teambus

    session, path = str(event.get("session_id") or ""), str(event.get("transcript_path") or "")
    fresh = {"session": session, "stopped": False, "capped": False, "wakes": [], "read": _size(path)}
    kept = teambus.read_wakes(team, member)
    if not kept:
        return fresh
    read = kept.get("read")
    yours, read = _you_wrote(path, read if isinstance(read, int) else 0)
    if kept.get("session") != session or yours:
        teambus.write_wakes(team, member, fresh)
        return fresh
    return {**fresh, **kept, "read": read}  # read: kept with the next write, so a long night is not read again


class Prompt:
    """The session's own pid file: whether it is at its prompt."""

    def __init__(self, session: str) -> None:
        self.session = session
        home = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
        self.folder = (Path(home) if home else Path.home() / ".claude") / "sessions"
        self.path: Path | None = None

    def _info(self, path: Path) -> dict:
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return info if isinstance(info, dict) and info.get("sessionId") == self.session else {}

    def free(self) -> bool | None:
        """None: it cannot be told just now (the file is being written)."""
        if self.path is None:
            self.path = next((p for p in self.folder.glob("*.json") if self._info(p)), None)
        info = self._info(self.path) if self.path is not None else {}
        return info.get("status") in AT_PROMPT and not info.get("waitingFor") if info else None


def words(messages: list[dict], team: str, member: str) -> tuple[str, list[str]]:
    """(what the woken session reads, the ids it has read with it)."""
    from tabmancer import teambus

    again = (f"Handle it now, answer with your bus send command where one is needed, then start `tabmancer team listen "
             f"{team} {member}` in the background again before you end your turn.")
    lines = "\n".join(f"{teambus.header(m)}: {m.get('text')}" for m in messages)
    if len(lines) > MOST_TEXT:
        return (f"{len(messages)} messages from your team wait for you (tabmancer team bus). Start `tabmancer team listen "
                f"{team} {member}` in the background: it shows them at once. Then do what they ask."), []
    return (f"Messages from your team came while you were idle (tabmancer team bus):\n{lines}\n{again}",
            [m["id"] for m in messages])


def stopped(team: str, member: str, event: dict) -> int:
    """The turn is over: wait for a message, as long as nothing else does and the session stays at its prompt."""
    from tabmancer import teambus

    kept = kept_now(team, member, event)
    if kept["stopped"] or kept["capped"]:
        teambus.write_wakes(team, member, kept)
        return 0
    if not enabled():
        return 0
    prompt = Prompt(kept["session"])
    end = time.monotonic() + IDLE_WITHIN
    time.sleep(SETTLE)
    while not prompt.free():
        if time.monotonic() > end:
            return 0
        time.sleep(POLL)
    there = teambus.listener(team, member)
    if there is not None and not there.get("hook"):
        return 0  # its own listen: that one wakes it

    def leave() -> bool:
        return prompt.free() is False or bool(teambus.read_wakes(team, member).get("stopped"))

    since = teambus._read_team_file(team)[0]
    try:
        arrived = teambus.listen(team, member, timeout=TIMEOUT - 60, poll=POLL, since=since,
                                 watch_pid=teambus.agent_pid(), ack=False, stop=leave, hook=True)
    except teambus.Superseded:
        return 0  # its listen, or the next turn's hook
    if not arrived or leave() or not enabled():
        return 0
    now = time.time()
    wakes = [at for at in kept["wakes"] if now - at < HOUR] + [now]
    teambus.write_wakes(team, member, {**kept, "wakes": wakes, "capped": len(wakes) >= MOST})
    text, read = words(arrived, team, member)
    sys.stderr.buffer.write(text.encode("utf-8", errors="replace"))
    sys.stderr.buffer.flush()
    if read:
        look_for_the_turn(team, member, kept["session"], read)
    return WAKE


def look_for_the_turn(team: str, member: str, session: str, ids: list[str]) -> None:
    """Start the process that outlives this one, and marks the messages read once the woken turn has begun."""
    from tabmancer import teambus

    flags = ({"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
             else {"start_new_session": True})
    with contextlib.suppress(OSError):  # not started: unread, so handed over again rather than lost
        subprocess.Popen([teambus.console_python(), "-I", str(Path(__file__).resolve()), TAKEN,
                          os.environ.get("TABMANCER_CONFIG_DIR", ""), team, member, session, *ids],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **flags)


def taken(team: str, member: str, session: str, ids: list[str]) -> bool:
    """Whether the woken turn began: its messages are marked read then, and only then."""
    from tabmancer import teambus

    prompt = Prompt(session)
    end = time.monotonic() + TAKEN_WITHIN
    while time.monotonic() < end:
        if prompt.free() is False:
            teambus.mark_delivered(team, member, ids)
            return True
        time.sleep(0.05)
    return False


def main(folder: str) -> int:
    team, member = os.environ.get("TABMANCER_TEAM", ""), os.environ.get("TABMANCER_MEMBER", "")
    if not (team and member):
        return 0  # a team that is not on the bus
    os.environ["TABMANCER_CONFIG_DIR"] = folder  # a tab need not have the environment tabmancer had
    from tabmancer import teambus

    event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    member = teambus.normalize_member(team, member)
    if event.get("agent_id"):
        return 0
    if event.get("hook_event_name") == "Interrupt":
        interrupted(team, member, event)
        return 0
    return stopped(team, member, event) if event.get("hook_event_name") == "Stop" else 0


if __name__ == "__main__":
    sys.path.append(str(Path(__file__).resolve().parents[1]))  # where pip install --user puts it, -I does not look
    code = 0
    with contextlib.suppress(Exception):
        if sys.argv[1] == TAKEN:
            os.environ["TABMANCER_CONFIG_DIR"] = sys.argv[2]
            taken(*sys.argv[3:6], sys.argv[6:])
        else:
            code = main(sys.argv[1])
    raise SystemExit(code)
