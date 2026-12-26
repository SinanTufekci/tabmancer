"""Whose face a card of the window has: the members and lone sessions as Space draws them, in Space's own colours, also
for one that is not in it now (closed long ago, or while Space shows the open ones alone)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from .. import viewmodel as VM
from ..sessions import Exit
from ..store import DashSnapshot
from . import look
from .faces import mark_of
from .graphspace import STATES, GraphSpace, Member, lone_state, needs_words
from .panelparts import Face
from .spacetalk import MOST_OPEN, Line, Who, clean, gist, length, pairs_of_talk, said_when
from .teamgraph import YOU, standing


def faces_for(space: GraphSpace, snap: DashSnapshot, key: str) -> list[Face]:
    """A card's (a session's id: one; VM.TEAM_CARD + a team's name: its members', in its order); [] for none known."""
    if key.startswith(VM.TEAM_CARD):
        view = next((team for team in snap.view.teams if team.name == key[len(VM.TEAM_CARD):]), None)
        return [] if view is None else [member_face(space, snap, view, member) for member in view.members]
    for view in snap.view.teams:
        for member in view.members:
            if member.session == key:
                return [member_face(space, snap, view, member)]
    lone = next((session for session in snap.view.sessions if session.id == key), None)
    if lone is None:
        return []
    asks = getattr(lone, "asks", "")
    state = ("asks" if asks else lone_state(lone.tone)) if lone.open else (
        "stopped" if lone.tone.startswith("to-continue") else "idle")
    tint = space.colour_of(Member("", "", session=key, project=lone.project or ""))
    return [Face(lone.project or lone.title, lone.cli, state, lone.open, False, tint, mark_of(lone.label, lone.tone),
                 needs_words(lone.label) if state == "needs" else "", key)]


def talk_for(space: GraphSpace, snap: DashSnapshot, key: str) -> tuple[list[Face], str, list[tuple[str, str]], list[Line], int]:
    """What the Preview says of a link: its two faces and names, their team, the newest messages, how many there are."""
    pairs = pairs_of_talk(key)
    said, now = space.talk_of(pairs) if space.talk_of is not None else [], datetime.now()

    def face(at: str) -> Face | None:
        n = space.space.nodes.get(at)
        found = faces_for(space, snap, n.session) if n is not None and n.session else []
        return found[0] if found else None if at == YOU or n is None else Face(n.name, n.cli, live=n.live, tint=space.colour_of(n), key=at)

    ends = sorted({end for ends in pairs for end in ends})
    crew = {end: face(end) for end in ends}
    lines = [Line(f"{one.message.at.isoformat()} {one.by} {one.to}", crew[one.by], bare_ends(space.ends_of(one)), said_when(one.message.at, now),
                  length(one.message) + ("" if one.message.delivered else " · not read yet"), gist(one.message), clean(one.message.text).strip())
             for one in said[:MOST_OPEN]]
    teams = list(dict.fromkeys(n.team for end in ends if (n := space.space.nodes.get(end)) is not None and n.team))
    if len(pairs) == 1:
        names = [space.who_of(end, "").name for end in ends]
    else:  # two teams: all they say to each other
        names = list(dict.fromkeys(end.split("/")[0] or space.who_of(end, "").name for end in ends))
    where = [part for team in teams for part in (("  ·  ", look.DIM), (team, space.tint(team)))][1:]
    return [made for made in crew.values() if made is not None], " ↔ ".join(names), where, lines, len(said)


def bare_ends(ends: tuple[Who, Who]) -> tuple[Who, Who]:
    """Without their faces: the sender's stands beside them."""
    return replace(ends[0], face=None), replace(ends[1], face=None)


def member_face(space: GraphSpace, snap: DashSnapshot, view: VM.TeamView, member: VM.MemberView) -> Face:
    way = standing(member)
    session = snap.sessions.get(member.session) if member.session else None
    live = way != "closed" and (session.exit is Exit.RUNNING if session is not None else way != "stopped")
    state = "idle" if way == "closed" else STATES[way]
    if live and state == "idle" and (member.tone == "aside" or member.state == "shell" or bool(getattr(session, "aside", None))):
        state = "aside"
    return Face(member.name, member.cli, state, live, member.lead and not view.peers, space.tint(view.name),
                mark_of(member.label, member.tone), needs_words(member.label) if state == "needs" else "", f"{view.name}/{member.name}")


def pressing(crew: list[Face]) -> Face | None:
    """The one of a team that stands for it in a list: who needs you, else who waits for you, else its lead."""
    for states in (("asks", "needs"), ("waiting",)):
        found = next((face for face in crew if face.live and face.state in states), None)
        if found is not None:
            return found
    return next((face for face in crew if face.lead), crew[0] if crew else None)
