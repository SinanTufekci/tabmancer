"""A team member that sits at its prompt without listening, and has mail: said to who writes to it, and woken
by a click.

A Claude Code or Antigravity member hears the team bus only while its background listen runs. One told to stop,
or whose listen timed out for the last time, reads nothing until somebody types into its tab. Codex needs none
of this: its messages are queued into its thread (codexbus).

- deaf(): what `tabmancer team send` and the team_send tool add for a receiver like that.
- offer(): whether a member's Wake click shows, and why it is off when it is.
- wake(): the click itself: one line typed into the member's tab, to listen again (a listen shows at once what
  waits). Only by a click: words half typed in that tab cannot be seen from here, and Enter sends them too.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, replace

from . import agy, handover, sessions, teambus, teams, typein
from .actions import Told
from .sessions import Exit, Session, Status
from .viewmodel import MemberView, at_limit

LABEL = "Wake"
TIP = ("Types one line into its tab and presses Enter, so that it listens again and reads its mail. "
       "Words half typed there now go with it.")
NOT_WINDOWS = "tabmancer types into a tab only on Windows: write a word in its tab instead."
NOT_SURE = "It is not certain which process has this session open, so nothing is typed: write a word in its tab instead."
LISTENS = "It listens already. Its mail stays unread because its sandbox lets it mark nothing as read."
AT_PROMPT = ("idle", "shell")  # Claude Code's status with its prompt free; "shell": a background command still runs
SETTLES = 1.5  # seconds: a listen that has just ended with a message has its session working by then
AGAIN = 20.0  # seconds before the same member can be woken again: it needs a moment to start its listen

_woken: dict[str, float] = {}  # session id -> when it was last typed into (time.monotonic)


@dataclass(frozen=True)
class Offer:
    """A Wake click to show. why: the reason it is off; "": it can be clicked."""

    why: str = ""
    label: str = LABEL

    @property
    def tip(self) -> str:
        return self.why or TIP


def _pid(session: Session, sure: bool = False) -> int | None:
    """The process that has this session open. sure: asked anew, as before typing; else what is known already."""
    if session.cli == "agy" and not sure:
        return agy.pid_for(session.session_id, kept=True)
    return typein.session_pid(session.session_id, cli=session.cli)


def offer(member: MemberView, session: Session | None) -> Offer | None:
    """The Wake click of a member; None where there is nothing to wake: no mail, it listens, works, asks you
    something, is at its limit or closed, or is Codex's."""
    if (session is None or not member.unread or member.cli == "codex"
            or ((member.bus or {}).get("listening") and not member.held)
            or session.exit is not Exit.RUNNING or session.status is Status.BACKGROUND
            or session.live_state.lower() not in handover.IDLE or at_limit(session)):
        return None
    if sys.platform != "win32":
        return Offer(NOT_WINDOWS)
    if session.cli == "agy" and agy.listening(session.session_id):
        return Offer(LISTENS)
    return Offer() if _pid(session) is not None else Offer(NOT_SURE)


def _at_prompt(team: teams.Team, member: teams.Member, session: Session | None) -> bool:
    """Whether the member sits at its prompt right now, read anew: never one that works, or asks you something
    (Enter would answer it)."""
    if member.cli == "agy":
        presence = teambus.read_presence(team.name).get(teambus.normalize_member(team.name, member.name)) or {}
        if session is None:
            known = teambus.read_bindings(team.name).get(member.name) or {}
            session_id = str(presence.get("session_id") or known.get("session_id") or "")
            if not presence.get("runner_alive") or not session_id:
                return False
            session = Session(session_id=session_id, path=None, cwd=team.cwd, cli="agy", exit=Exit.RUNNING,
                              status=Status.RUNNING)
        if teams._agy_live_state(replace(session, live_state=""), presence) not in ("idle", "resting"):
            return False
        return not agy.listening(session.session_id)
    if member.cli != "claude":
        return False
    name = team.session_name(member)
    info = next((i for i in sessions._registry_sessions()
                 if (i.get("sessionId") == session.session_id if session is not None else i.get("name") == name)), None)
    return info is not None and str(info.get("status") or "") in AT_PROMPT and not info.get("waitingFor")


def line(team: teams.Team, member: teams.Member, waiting: int) -> str:
    """What is typed: the listen again, which prints what waits and marks it read."""
    how = "WaitMsBeforeAsync: 500" if member.cli == "agy" else "run_in_background: true"
    mail = "1 message from your team waits" if waiting == 1 else f"{waiting} messages from your team wait"
    return (f"{mail} for you, and you are not listening. Run `{teams.bus_cmd(team, member)} listen {team.name} "
            f"{member.name}` in the background again ({how}): it shows what waits at once. Then do what it asks.")


def wake(team: teams.Team, member: teams.Member, session: Session) -> Told:
    """Type the line into the member's tab, all of it checked anew first. Blocking: never on a window's own thread."""
    who = team.session_name(member)
    waiting = len(teambus.unread(team.name, who))
    if not waiting:
        return Told(f"{who} has read its messages meanwhile.", seconds=5)
    if teambus.listener(team.name, who) is not None and not teambus.held(team.name, who):
        return Told(f"{who} listens again: its messages are on their way to it.", seconds=5)
    if time.monotonic() - _woken.get(session.session_id, -AGAIN) < AGAIN:
        return Told(f"{who} was woken a moment ago.", seconds=5)
    if not _at_prompt(team, member, session):
        return Told(f"{who} is not at its prompt now: nothing was typed.", "warning", 8)
    if _pid(session, sure=True) is None:
        return Told(f"{who}: {NOT_SURE}", "warning", 12)
    _woken[session.session_id] = time.monotonic()
    if typein.type_into(session.session_id, line(team, member, waiting), cli=session.cli):
        return Told(f"Woke {who}: it listens again and reads its mail.", seconds=6)
    del _woken[session.session_id]
    return Told(f"Could not type into {who}'s tab: write a word there instead.", "warning", 10)


def deaf(team: teams.Team | None, sender: str, to: str) -> str:
    """What a sender is told of the receivers that sit idle without listening, and what helps; "" for none. Looked
    at twice: one that has just taken a message is idle for a moment, with its listen gone, before it works."""
    if team is None:
        return ""
    to = teambus.normalize_member(team.name, to)
    asked = [m for m in team.members if m.name == to or (to in ("*", "all") and m.name != sender)]
    for wait in (0.0, SETTLES):
        if asked:
            time.sleep(wait)
        asked = [m for m in asked if m.cli != "codex"
                 and (teambus.listener(team.name, m.name) is None or teambus.held(team.name, m.name))
                 and teambus.unread(team.name, m.name) and _at_prompt(team, m, None)]
    if not asked:
        return ""
    waits = {m.name: why for m in asked if (why := teambus.held(team.name, m.name))}
    told = [f"{name} reads this once its user writes to it "
            + ("(they stopped it)." if why.startswith("stopped") else "(it was woken too often).")
            for name, why in waits.items()]  # no other session is told how to wake these
    asked = [m for m in asked if m.name not in waits]
    if not asked:
        return " ".join(told)
    names = [m.name for m in asked]
    one = len(asked) == 1
    said = (f"{names[0] if one else ' and '.join([', '.join(names[:-1]), names[-1]])} {'is' if one else 'are'} idle and "
            f"not listening: nobody has read this, and nobody will until {'it is' if one else 'they are'} woken.")
    me = next((m for m in team.members if m.name == sender), None)
    claudes = [team.session_name(m) for m in asked if m.cli == "claude"]
    if me is not None and me.cli == "claude" and claudes:
        said += f" Your SendMessage tool wakes {', '.join(claudes)}."
    return " ".join([*told, said, "The user can: Wake on its card in tabmancer, or a word in its tab."])
