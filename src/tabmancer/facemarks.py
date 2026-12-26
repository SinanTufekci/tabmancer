"""What each session's face has of its own: the shape of its eyes, a mark in a lighter shade, something on its head. By
its id, the same for ever. In a team they are handed out in the order its members joined, so that no two of the first six
have the same mark; the order is remembered (faces.json), so that nobody's face changes when another one leaves."""

from __future__ import annotations

import functools
import zlib
from collections.abc import Iterable
from dataclasses import dataclass, replace

from . import jobs
from .config import kept_json, merge_json

FILE = "faces.json"
EYES = ("oval", "round", "tall", "square")
MARKS = ("stripe", "two", "half", "chin", "cheeks", "side")
TOPS = ("", "cap", "nubs", "fin", "band")


@dataclass(frozen=True)
class Own:
    eye: str = "oval"
    mark: str = ""
    top: str = ""  # not drawn on a lead: that has its antenna


GEAR = {"build": "helmet", "test": "goggles", "review": "lens", "design": "beret", "docs": "pencil", "research": "hat",
        "speed": "wings", "ops": "headset", "data": "beanie", "security": "shield"}  # what a member wears by its work (jobs.of)
NOTHING = "none"  # picked by hand: it wears its own look and nothing of a job
PLAIN = Own()  # nobody's in particular: a sign's, a legend's


@functools.lru_cache(maxsize=4096)
def own_of(key: str) -> Own:
    """By its id alone."""
    n = zlib.crc32(b"face" + key.encode("utf-8", "surrogatepass"))
    return Own(EYES[n % 4], MARKS[n // 4 % 6], TOPS[n // 24 % 5])


def handed(keys: Iterable[str]) -> dict[str, Own]:
    """What each of a team has, in the order they joined: its own by its id if that is free, else the next that is. No mark
    twice among the first six, none twice with the same thing on the head among thirty. One more changes nobody's."""
    out: dict[str, Own] = {}
    marks: set[int] = set()
    pairs: set[tuple[int, int]] = set()
    for key in keys:
        own = own_of(key)
        if len(marks) == len(MARKS):  # all are out: a second round, with something else on the head
            marks = set()
        first, many = MARKS.index(own.mark), len(MARKS)
        free = [i % many for i in range(first, first + many) if i % many not in marks]
        mark = next((i for i in free if MARKS[i] != "cheeks"), free[0])  # cheeks are not seen on a small one: the last to go
        first, many = TOPS.index(own.top), len(TOPS)
        top = next((i % many for i in range(first, first + many) if (mark, i % many) not in pairs), first)
        marks.add(mark)
        pairs.add((mark, top))
        out[key] = Own(own.eye, MARKS[mark], TOPS[top])
    return out


class Book:
    """Who joined which team, in which order, and so who has what."""

    def __init__(self, kept: object = None) -> None:
        self.teams: dict[str, tuple[str, list[str]]] = {}  # a team's name: when it was made, who joined it, also who left
        self.owns: dict[str, Own] = {}  # "team/member"
        self.gear: dict[str, str] = {}  # "team/member": what it wears by its work
        self.jobs: dict[str, dict[str, str]] = {}  # a team's name: whose work was picked by hand, and which (or NOTHING)
        self.members: dict[str, str] = {}  # a session's id: its "team/member"
        for name, row in kept.items() if isinstance(kept, dict) else ():
            if isinstance(row, dict) and isinstance(row.get("joined"), list):
                self.hand(str(name), str(row.get("made") or ""), [str(who) for who in row["joined"]])
                picked = row.get("jobs")
                self.jobs[str(name)] = {str(who): job for who, job in (picked.items() if isinstance(picked, dict) else ())
                                        if job in (*GEAR, NOTHING)}

    def hand(self, team: str, made: str, joined: list[str]) -> None:
        self.teams[team] = made, joined
        self.owns.update(handed(f"{team}/{who}" for who in joined))

    def meet(self, team: str, made: str, members: Iterable[str]) -> bool:
        """A team as it is now: who is new comes last. Whether that is news."""
        members = list(members)
        was, joined = self.teams.get(team, ("", []))
        if was != made:  # another team of that name
            joined = []
            self.jobs.pop(team, None)
        new = [who for who in members if who not in joined]
        if not new and was == made:
            return False
        self.hand(team, made, [*joined, *new])
        return True

    def dress(self, team: str, name: str, focus: str, lead: bool) -> None:
        """What it wears by its work as it is told now: picked by hand, else read from its name and what it is to do."""
        job = "" if lead else self.jobs.get(team, {}).get(name) or jobs.of(name, focus)
        if job in GEAR:
            self.gear[f"{team}/{name}"] = GEAR[job]
        else:
            self.gear.pop(f"{team}/{name}", None)

    def told(self) -> dict[str, dict]:
        return {name: {"made": made, "joined": joined, **({"jobs": self.jobs[name]} if self.jobs.get(name) else {})}
                for name, (made, joined) in self.teams.items()}


BOOK = Book()


def of(key: str) -> Own:
    """A face's own things. key: "team/member", or a session's id; "" for nobody's."""
    if not key:
        return PLAIN
    key = key.removeprefix("/")  # a lone one's in the Space
    who = BOOK.members.get(key, key)
    own = BOOK.owns.get(who) or own_of(key)
    return replace(own, top=BOOK.gear[who]) if who in BOOK.gear else own


_unread = False  # faces.json is there and could not be read yet: not written, and read again at the next meeting


def load(tries: int | None = None) -> None:
    """The order of joining as it was kept."""
    global BOOK, _unread
    kept = kept_json(FILE, tries, aside=True)
    _unread = kept is None
    if kept is not None or tries is None:
        BOOK = Book((kept or {}).get("teams"))


def meet(states: Iterable, keep: bool = True) -> None:
    """The teams of a reading (teams.TeamState): new members are handed theirs. keep: and that is written down."""
    news = False
    if _unread:
        load(tries=1)
    for state in states:
        team = state.team
        news = _greeted(team) or news
        for who, session in state.sessions.items():
            if session is not None:
                BOOK.members[session.session_id] = f"{team.name}/{who}"
    if news and keep and not _unread:
        merge_json(FILE, teams=BOOK.told())


def greet(team, keep: bool = True) -> None:
    """A team (teams.Team) that was made this moment, before the first reading with it."""
    if _greeted(team) and keep and not _unread:
        merge_json(FILE, teams=BOOK.told())


def _greeted(team) -> bool:
    news = BOOK.meet(team.name, team.created, [m.name for m in team.members])
    for m in team.members:
        BOOK.dress(team.name, m.name, m.focus, m.lead)
    return news


def crew_of(team: str, members: Iterable, joined: Iterable[str] = ()) -> dict[str, Own]:
    """What each of these members (their name, focus and lead) has in that team, also of one that is only being put
    together: its marks by the order they join in, after those who joined before, and what it wears by its work."""
    members = list(members)
    order = dict.fromkeys([*joined, *(m.name for m in members)])
    given, picked = handed(f"{team}/{who}" for who in order), BOOK.jobs.get(team, {}) if joined else {}
    out = {}
    for m in members:
        job = "" if m.lead else picked.get(m.name) or jobs.of(m.name, m.focus)
        own = given[f"{team}/{m.name}"]
        out[m.name] = replace(own, top=GEAR[job]) if job in GEAR else own
    return out


def job_of(team: str, name: str) -> str:
    """The work picked for this member by hand: one of jobs.JOBS, NOTHING, or "" where its name and its task tell it."""
    return BOOK.jobs.get(team, {}).get(name, "")


def pick_job(team: str, name: str, focus: str, job: str, keep: bool = True) -> bool:
    """Its work picked by hand ("": as its name and its task tell it). Whether that is written down."""
    if team not in BOOK.teams:
        return False
    picked = BOOK.jobs.setdefault(team, {})
    if job:
        picked[name] = job
    else:
        picked.pop(name, None)
    BOOK.dress(team, name, focus, False)
    return keep and not _unread and merge_json(FILE, teams=BOOK.told())
