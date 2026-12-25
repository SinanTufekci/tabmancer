"""Whose face a card of the window has: the members and lone sessions as Space draws them, in Space's own colours, also
for one that is not in it now (closed long ago, or while Space shows the open ones alone)."""

from __future__ import annotations

from .. import viewmodel as VM
from ..sessions import Exit
from ..store import DashSnapshot
from .faces import mark_of
from .graphspace import STATES, GraphSpace, Member, lone_state, needs_words
from .panelparts import Face
from .teamgraph import standing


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
