"""Whom a jump of the command palette goes to (commandbar.Who), told as the List shows them: a session's own face in its
team's colour or its project's, its state, and what one wants; a team by its members' faces; and which sessions want the
user, the ones that need them first."""

from __future__ import annotations

from collections.abc import Callable

from ..commands import Command
from ..store import DashSnapshot
from . import faces, listrows, look
from .commandbar import Who, nobody
from .house import Face, face_of

WANTS = ("needs", "asks", "waiting")  # the states that want the user, in this order
MOST_FACES = 8


class Told:
    """One reading of the dashboard, for the palette while it is open. team_tint: a team's colour, as the List and Space
    have it; where: what the window shows them in ('Space', 'the Table')."""

    def __init__(self, snap: DashSnapshot | None, team_tint: Callable[[str], str], where: str) -> None:
        self.team_tint, self.where = team_tint, where
        self.sessions = snap.sessions if snap is not None else {}
        self.teams = {team.name: team for team in snap.view.teams} if snap is not None else {}
        self.crews = {member.session: (team.name, member) for team in self.teams.values() for member in team.members
                      if member.session}

    def wants(self, entries: list[Command]) -> list[Command]:
        """The jumps to the sessions that want the user."""
        states = {entry.target: listrows.state_of(self.sessions.get(entry.target)) for entry in entries
                  if entry.kind == "session"}
        return [entry for state in WANTS for entry in entries
                if entry.kind == "session" and states[entry.target] == state]

    def who(self, command: Command) -> Who:
        if command.kind == "session" and command.target in self.sessions:
            return self.session(command.target)
        if command.kind == "team" and command.target in self.teams:
            return self.team(command.target)
        if command.kind == "project":
            return Who((), "project", command.said.removesuffix(" in sight"), goes=f"Shows only {command.words}.")
        return nobody(command)

    def session(self, sid: str) -> Who:
        session, state = self.sessions[sid], listrows.state_of(self.sessions[sid])
        team, member = self.crews.get(sid, ("", None))
        tint = self.team_tint(team) if team else ""  # a lone one's is its project's (house.face_of)
        wants = listrows.second_of(session, state) if state in ("needs", "asks") else None
        beside = [team or session.project, (wants.words or wants.what) if wants is not None else ""]
        return Who((face_of(session, tint, member is not None and member.lead),),
                   " · ".join(part for part in beside if part), listrows.COUNTED[state][0],
                   faces.STATES.get(state, look.QUIET), f"Shows it in {self.where}.")

    def team(self, name: str) -> Who:
        team, tint = self.teams[name], self.team_tint(name)
        crew = [Face(member.cli, tint, listrows.state_of(self.sessions.get(member.session or "")), member.lead,
                     member.session or f"{name}/{member.name}") for member in team.members]
        state = next((state for state in (*WANTS, "working") if any(one.state == state for one in crew)), "")
        said = listrows.count_words(state, sum(one.state == state for one in crew)) if state else ""
        return Who(tuple(crew[:MOST_FACES]), team.goal or team.project, said, faces.STATES.get(state, look.QUIET),
                   f"Shows the team in {self.where}.")
