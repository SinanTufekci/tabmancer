"""What the team monitor says, with no UI behind it: the members' colours, the plan limits and agy's
chain, who needs you, and a member's facts. Each comes as parts, (words, style): the style a colour
from palette.py with 'bold ' before it where the words stand out, '' for none. The terminal monitor
(monitorview, teamview) puts them into rich Text, the desktop window into its own; both say the same."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import NamedTuple

from . import agy, clis, teams
from . import viewmodel as VM
from .palette import AMBER, BLUE, CYAN, GREEN, MUTED, ORANGE, RED, TEXT
from .sessions import Exit, Session
from .tokens import human

Part = tuple[str, str]  # (words, style)

PALETTE = [CYAN, GREEN, AMBER, ORANGE, "#c678dd", "#61afef", "#e5c07b", "#56b6c2"]  # the members, in turn


def colours(team: teams.Team, accent: str) -> dict[str, str]:
    """The lead in the theme's accent, the others in the palette's colours; peers, all of them."""
    out = {teams.YOU: TEXT, teams.TABMANCER: MUTED}
    if team.lead is not None:
        out[team.lead.name] = accent
    others = [m for m in team.members if not m.lead]
    out.update({m.name: PALETTE[i % len(PALETTE)] for i, m in enumerate(others)})
    return out


def percent_style(percent: float) -> str:
    """Red from 85%, amber from 60%, plain below."""
    return f"bold {RED}" if percent >= 85 else AMBER if percent >= 60 else TEXT


def quota_parts(limits: list, agy_view: dict, with_agy: bool, now: datetime | None = None) -> list[Part]:
    """The plan limits as the dashboard read them last ('session 42% · week 18%') and, for a team
    with agy members, where agy's chain stands ('Neon out till Tue 09:02 · Hydrogen 31%'). A quota
    read longer ago than agy.STALE says so instead: it tells nothing of now."""
    now = now or datetime.now()
    out: list[Part] = []
    for i, limit in enumerate(limits):
        out.append((" · " if i else "Claude ", MUTED))
        out.append((f"{limit.label} {limit.percent}%", percent_style(limit.percent)))
    if not with_agy or not agy_view:
        return out
    if out:
        out.append(("   ", ""))
    read_at = agy_view.get("read_at")
    if read_at is None:
        return [*out, (f"{agy.NAME} quota not read", MUTED)]
    if now - read_at > agy.STALE:
        return [*out, (f"{agy.NAME} quota read {agy.read_when(read_at, now)}", MUTED)]
    out.append((f"{agy.NAME} ", MUTED))
    for i, standing in enumerate(agy_view.get("chain") or []):
        if i:
            out.append((" · ", MUTED))
        name, left, back = standing.get("name") or standing.get("model", "?"), standing.get("left"), standing.get("back")
        if back is not None:
            when = f"{back:%H:%M}" if back.date() == now.date() else f"{back:%a %H:%M}"
            out.append((f"{name} out till {when}", RED))
        elif left is None:
            out.append((f"{name} ?", MUTED))
        else:
            out.append((f"{name} {left:.0f}%", percent_style(100 - left)))
    return out


def needs_parts(view: VM.TeamView, palette: dict[str, str], tone_style: Callable[[str], str]) -> list[Part] | None:
    """'NEEDS YOU  lead: waiting for an answer · dash: done   j picks them in turn'; None when
    nobody waits for you. tone_style: the front end's style for a member's tone (VM.MemberView.tone)."""
    waiting = [m for m in view.members if m.needs_you]
    if not waiting:
        return None
    out: list[Part] = [("NEEDS YOU  ", f"bold {RED}")]
    for i, member in enumerate(waiting):
        if i:
            out.append((" · ", MUTED))
        out.append((member.name, f"bold {palette.get(member.name, TEXT)}"))
        asks = member.asks if member.state != "needs-you" else ""  # Codex and Antigravity stay 'working' while they ask
        out.append((f": asks: {asks}", tone_style("your-turn!")) if asks else (f": {member.label}", tone_style(member.tone)))
    return [*out, ("   j picks them in turn", MUTED)]


def one_line(text: str) -> str:
    return " ".join(text.split())


def head(state: teams.TeamState, tokens: int, accent: str, *, open_now: int | None = None) -> list[Part]:
    """'TEAM tabmancer · 3 of 3 open · 12 messages · 14.9M tokens': a team's preview, first line.
    open_now: how many members are open as the front's list has them (else the reader's own copies,
    which can lag the list's)."""
    team = state.team
    said = len(state.between_members())
    if open_now is None:
        open_now = state.open_count()
    what = f"  ·  {open_now} of {len(team.members)} open  ·  {said} message{'s' if said != 1 else ''}"
    return [("TEAM ", f"bold {MUTED}"), (team.name, f"bold {accent}"), (what, MUTED),
            (f"  ·  {human(tokens)} tokens" if tokens else "", MUTED)]


class TeamDetail(NamedTuple):
    """A team's preview, its first lines: the head, its goal, and while it is closed what Enter does
    ([] while at work)."""

    head: list[Part]
    goal: list[Part]
    closed: list[Part]


def team_detail(state: teams.TeamState, tokens: int, accent: str, open_now: int) -> TeamDetail:
    """A team's preview, its first lines, as both fronts show them. open_now: how many of its members
    are open as the front's list has them, the same count its row goes by."""
    closed: list[Part] = []
    if not open_now:
        last = f", {state.team.lead.name} last" if state.team.lead is not None else ""
        closed = [(f"Closed. Enter starts it: each member resumed as itself{last}.", AMBER)]
    return TeamDetail(head(state, tokens, accent, open_now=open_now), [("Goal  ", MUTED), (one_line(state.team.goal), TEXT)], closed)


def gist(message: teams.Message, other: str = "") -> str:
    """What a message says, on one line: its summary when it has one. A summary that starts with
    the other side's name ("cad: start once the memory is free") loses it where that name shows."""
    text = one_line(message.summary or message.text)
    if other and text.casefold().startswith(f"{other.casefold()}:"):
        text = text[len(other) + 1:].lstrip()
    return text


def message_parts(message: teams.Message, member: str, colours: dict[str, str]) -> list[Part]:
    """'→ dash: Heads-up…' when this member said it, '← lead: …' when it was said to it."""
    out = message.sender == member
    other = message.receiver if out else message.sender
    return [("→ " if out else "← ", MUTED), (other, f"bold {colours.get(other, TEXT)}"), (": ", MUTED),
            (gist(message, other), TEXT)]


def warm_words(warm_until: datetime | None) -> str:
    """' · warm to 14:32' for a member done for now with a keep-warm sleep running (an answer before then finds
    its cache warm), else ''."""
    return f" · warm to {warm_until:%H:%M}" if warm_until is not None else ""


def member_status(session: Session | None) -> tuple[str, str, bool]:
    """(label, style, spinning) for a member's card, in the dashboard's colours: blue works, red
    waits for you, amber is stopped at a usage limit (as in the list); a member done for now is
    idle, quiet, warm till its keep-warm sleep ends; cyan waits for a command it left running in the
    background."""
    if session is None:
        return "not started", MUTED, False
    if VM.at_limit(session):
        return "at the limit", AMBER, False
    if session.exit is not Exit.RUNNING:
        return "closed", MUTED, False
    state = session.live_state.lower()
    if state in ("busy", "working"):
        return "working", BLUE, True
    if state == "aside":
        return "background command", CYAN, False
    if state == "permission":
        return "needs your OK", f"bold {RED}", False
    if state in ("blocked", "waiting"):
        return "needs you", f"bold {RED}", False
    warm = warm_words(session.warm_until if session.turn_over else None)
    if state == "resting":
        return f"idle{warm}", MUTED, False
    return f"waiting{warm}", RED, False


def member_status_words(member: VM.MemberView) -> str:
    """A member's state as the window's team views say it: the view's label, and until when its cache stays
    warm (VM.MemberView.warm_until: set only while its turn is over)."""
    return member.label + warm_words(member.warm_until)


def model_of(member: VM.MemberView) -> str:
    """'Claude · opus 5.5 · high', 'Antigravity · Neon (High)': as the team view and the desktop monitor say it."""
    return f"{clis.short(member.cli)} · {VM.model_words(member)}"


def facts(member: VM.MemberView) -> list[Part]:
    """What the picked member's first line and the table say of it: its model first."""
    out: list[Part] = [(model_of(member), CYAN if member.cli != "claude" else MUTED)]
    if member.fell_back:
        out.append((f"fell back: {member.fell_back}", AMBER))
    if member.context is not None:
        out.append((f"context {member.context:.0%}", percent_style(member.context * 100)))
    if member.tokens:
        out.append((f"{human(member.tokens)} tokens", MUTED))
    if member.bus is not None and member.state != "not-started":
        since = member.bus.get("since")
        if member.bus.get("listening"):
            out.append((f"bus: listening since {since:%H:%M}" if since else "bus: listening", GREEN))
        elif member.bus.get("runner"):
            out.append(("bus: runner alive", MUTED))
        else:
            out.append(("bus: not listening", AMBER))
    if member.unread:
        out.append((f"{member.unread} unread", AMBER))
    if member.held:
        out.append((member.held, AMBER))
    if member.git:
        git = member.git
        words = git.get("branch") or "git"
        words += f" +{git['changed']}" if git.get("changed") else ""
        words += f" ↑{git['ahead']}" if git.get("ahead") else ""
        out.append((words, MUTED))
    if member.quota and member.quota.get("back") is not None:
        out.append((f"out of quota till {member.quota['back']:%H:%M}", RED))
    if member.model_note:
        out.append((member.model_note, MUTED))
    return out
