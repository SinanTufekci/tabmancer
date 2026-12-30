"""What the teams and the lone sessions said, for the space (graphspace): names as the space's keys, the messages
new since the last look (to fly), who talked across teams (the standing links), and mail nobody read yet.

A team's messages (teams.conversation) name its own members by their short names and anyone else by the name of
their session ('blog-lead' in the team shop). Names knows every dot by both, so a message goes to its dot
whichever team that is in, or a lone session. One between two teams stands in both teams' lists: it is one.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, NamedTuple

from .. import inbox, messagekind
from ..store import DashSnapshot
from .pixelflow import weighs
from .teamgraph import YOU, node_of

if TYPE_CHECKING:
    from ..teams import Message
    from .graphspace import Member

EVERYONE = ("all", "*")  # the receivers of a message to the whole team
WAITING_MOST = 12 * 3600.0  # seconds: mail not read this long after is no longer shown as waiting
JUST_SAID = 120.0  # seconds: of a member that goes on in another session, only what was said this short ago is new
BUS_NOTE = "(tabmancer team bus)"  # in what codexbus hands a Codex member: its team's words, not yours


def pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a <= b else (b, a)


def key_of(team: str, name: str, opened: set[str]) -> str | None:
    """A name in a team's messages as the space's key: its open member's, or you."""
    node = node_of(name, opened)
    return None if node is None else node if node == YOU else f"{team}/{node}"


class Wire(NamedTuple):
    """Two dots that talked: how they are tied, how often they talked, when last (epoch seconds, 0: not known)
    and who said the last word (a dot's key, or YOU)."""

    kind: str
    count: int
    at: float = 0.0
    last: str = ""


class Spoken(NamedTuple):
    """A message new since the last look: the dots it goes between, what it is, and how long (pixelflow)."""

    a: str
    b: str
    kind: str = "plain"
    weight: float = 0.35
    many: int = 1  # to how many it is said at once, and which of them this is
    nth: int = 0
    kept: bool = False  # done, and in git
    fits: bool = False  # the answer to a question that was asked
    own: str = ""  # yours, on an occasion of its own (pixelown): "thanks", "many", "picture", "wake", "long", "morning", "answer", "ok"
    note: bool = False  # it is one left for you: it stays beside your ring


LONG = 600  # letters: more than these are a long word of yours
SHOWN = re.compile(r"\[Image(?: #\d+)?\]\s*")  # a picture's place among the words


def yours(key: str, words: str, many: int = 1, nth: int = 0, *, letters: int = 0, picture: bool = False) -> Spoken:
    """A message of yours to a dot; many: the same words went to so many at once, and which of them this is; letters: how
    many they really are, where the words are cut; picture: one came with them. Whether it wakes the one it is for, or is
    the first of the day, the space says (spaceflights)."""
    letters = max(letters, len(words))
    thanks = messagekind.is_thanks(SHOWN.sub("", words) if picture else words)
    own = "many" if many > 1 else "thanks" if thanks else "picture" if picture else "long" if letters > LONG else ""
    return Spoken(YOU, key, "own", weighs(letters) if words else 0.35, many, nth, own=own)


def together(out: list[Spoken], words: dict[int, str]) -> list[Spoken]:
    """Yours with the same words to several (words: of those in out, by their place): one message to all of them."""
    said: dict[str, dict[str, int]] = {}
    for i, text in words.items():
        said.setdefault(text, {}).setdefault(out[i].b, i)
    for places in said.values():
        if len(places) > 1:
            for nth, i in enumerate(places.values()):
                out[i] = out[i]._replace(many=len(places), nth=nth, own="many")
    return out


JUST_KEPT = 900.0  # seconds: a commit this long before its session says "done" is that work's


class Unread(NamedTuple):
    """A message its receiver has not read yet: whose (a dot's key, "": it has none), how long, since when (epoch seconds)."""

    id: tuple[str, str, float]
    sender: str
    weight: float
    at: float
    needs: bool = False  # of a note to you: it wants something
    stands: bool = False  # it is there at once: no message brings it


class Note(NamedTuple):
    """One a session left for you (inbox.Note) that you have not dealt with yet."""

    id: str  # another one when it has newer words
    session: str  # whose it is today
    needs: bool  # it wants something of you; else it only tells
    letters: int
    at: float


def notes_to_you(notes: Iterable[tuple[inbox.Note, str]]) -> list[Note]:
    """What waits for you of the inbox, the oldest first: what needs something till it is put away, what only tells till you
    have read it. Each comes with the session it is of today."""
    waits = [(note, session) for note, session in notes if (note.waits if note.kind == inbox.NEEDS else not (note.away or note.read))]
    return [Note(note.mark, session, note.kind == inbox.NEEDS, len(note.words), note.at)
            for note, session in sorted(waits, key=lambda one: one[0].at)]


class Names:
    """Every dot by the names messages call it."""

    def __init__(self, snap: DashSnapshot, members: list[Member]) -> None:
        sessions = getattr(snap, "sessions", None) or {}
        self.opened: dict[str, set[str]] = {}  # each team's members with a dot
        self.outside: dict[str, str | None] = {}  # a session's name: its dot (None: two have it, so neither)
        self.aliases: dict[str, str] = {}  # a member's session called something else: the member's own full name
        self.own = {team: members_named(state) for team, state in snap.team_states.items()}  # with a dot or not
        for m in members:
            self.opened.setdefault(m.team, set()).add(m.name)
            if m.team:
                self.outside[f"{m.team}-{m.name}"] = m.key
        for team, state in snap.team_states.items():
            for name, session in (getattr(state, "sessions", None) or {}).items():
                if session is not None and session.title and session.title != f"{team}-{name}":
                    self.aliases.setdefault(session.title, f"{team}-{name}")
        self.outside |= {m.session: m.key for m in members if m.session and not m.team}  # two of one name: by their ids
        titles: dict[str, str | None] = {}
        for live in (True, False):  # an open session before a closed one of the same name
            now: dict[str, str | None] = {}
            for m in members:
                title = getattr(sessions.get(m.session), "title", "") if m.session and m.live is live else ""
                if title and not m.team:
                    now[title] = None if title in now else m.key
            titles = now | titles
        dotless: dict[str, str | None] = {f"{team}-{name}": None for team, own in self.own.items() for name in own}
        self.outside = titles | dotless | self.outside  # a member's name is never a lone session's

    def full(self, team: str, name: str, own: set[str]) -> str:
        """A name the same whichever team's messages it is read in: a member's, its session's name."""
        return f"{team}-{name}" if name in own else self.aliases.get(name, name)

    def key(self, team: str, name: str) -> str | None:
        """The dot a team's messages mean by a name ("": the lone sessions' own); None when it has none."""
        if not team:
            return self.outside.get(self.aliases.get(name, name))
        found = key_of(team, name, self.opened.get(team, set()))
        if found is not None or name in self.own.get(team, set()):  # its own member without a dot: nobody else
            return found
        return self.outside.get(self.aliases.get(name, name))


def members_named(state: object) -> set[str]:
    """Every member of a team, open or not."""
    team = getattr(state, "team", None)
    return {m.name for m in team.members} if team is not None else set()


def committed(snap: DashSnapshot, members: list[Member], key: str, at: float) -> bool:
    """Whether the session of a dot made a commit shortly before (epoch seconds)."""
    sid = next((m.session for m in members if m.key == key), "")
    when = getattr((getattr(snap, "sessions", None) or {}).get(sid), "committed", None)
    return when is not None and 0.0 <= at - when.timestamp() <= JUST_KEPT


def said_in(snap: DashSnapshot) -> Iterator[tuple[str, set[str], list[Message]]]:
    for team, state in snap.team_states.items():
        if not getattr(state, "heard", True):  # still being read: its first look is when it is in, so nothing old flies
            continue
        yield team, members_named(state), list(getattr(state, "said", None) or [])


LONE = ""  # the lone sessions' own messages, as if theirs were a team's list


def all_said(snap: DashSnapshot) -> Iterator[tuple[str, set[str], list[Message]]]:
    """Each team's messages, and those of the sessions in no team (teams.lone_said)."""
    yield from said_in(snap)
    if (said := getattr(snap, "lone_said", None)) is not None:  # none yet too: the first of them is new then
        yield LONE, set(), list(said)


def lone_sessions(snap: DashSnapshot, members: list[Member]) -> dict[str, str]:
    """The open lone sessions by both names lone_said has for one."""
    sessions = getattr(snap, "sessions", None) or {}
    out = {}
    for m in members:
        if m.session and m.live and not m.team:
            out[m.session] = out[getattr(sessions.get(m.session), "title", "") or m.session] = m.session
    return out


def sessions_of(state: object) -> dict[str, str]:
    """Each member's session, by its id."""
    return {name: str(getattr(session, "session_id", "") or "")
            for name, session in (getattr(state, "sessions", None) or {}).items() if session is not None}


@dataclass
class Told:
    """The same words from one to another, in one team's list."""

    listed: int = 0  # how often the list has them now
    ever: int = 0  # how often they were said, those gone from the list with them
    newest: float = 0.0  # when last (epoch seconds)
    gone: float = 0.0  # some went from the list (a member goes on in a new session): the newest till then
    unread: int = 0  # how many in the list are not read yet
    due: int = 0  # how many went from it unread: their receiver's reading of each is still to come


class Messages:
    """What was said, seen once: the messages new since the last look fly (the first look at a team only takes
    note), between any two dots, or a dot and you. The same words again are another message; a message two teams'
    lists hold is one. A list may lose messages (a member goes on in a new session) and get old ones (a session
    joins the team, one that was not read for a moment is back): none of those is new. Your prompts to a session whose words are in no team's list (a lone one, a Codex member)
    are told by its last prompt."""

    def __init__(self) -> None:
        self.seen: dict[str, dict[tuple[str, str, str], Told]] = {}  # each team's messages, by the names in its list
        self.in_team: dict[str, dict[str, str]] = {}  # each team's members' sessions at the last look
        self.looked: dict[str, tuple] = {}  # each team's list at the last look, in short: the same, nothing new
        self.seen_lone: dict[str, str] = {}
        self.talks = messagekind.Talks()
        # When you last wrote to each dot (epoch seconds; 0: never yet). Not in it: that is not known.
        self.written: dict[str, float] = {}

    def new(self, snap: DashSnapshot, members: list[Member], now: float | None = None) -> list[tuple[str, str]]:
        return [(said.a, said.b) for said in self.said(snap, members, now)]

    def said(self, snap: DashSnapshot, members: list[Member], now: float | None = None) -> list[Spoken]:
        names, now = Names(snap, members), time.time() if now is None else now
        out: list[Spoken] = []
        yours_to: dict[int, str] = {}  # your words in it, by their place
        # The teams known first: a message of theirs is not lost to the first look at the other team it is in.
        for team, own, said in sorted(all_said(snap), key=lambda told: told[0] not in self.seen):
            short = (len(said), sum(not m.delivered for m in said), said[-1].at, said[-1].sender, said[-1].receiver, said[-1].text) if said else (0,)
            if self.looked.get(team) == short:
                continue
            self.looked[team] = short
            first = team not in self.seen
            seen = self.seen.setdefault(team, {})
            before = self.in_team.get(team, {})
            sessions = lone_sessions(snap, members) if team == LONE else sessions_of(snap.team_states[team])
            self.in_team[team] = sessions
            if team != LONE:
                for name in names.opened.get(team, ()):
                    self.written.setdefault(f"{team}/{name}", 0.0)
            other = {name for name in before.keys() | sessions.keys() if before.get(name) != sessions.get(name)}
            listed = Counter((m.sender, m.receiver, m.text) for m in said)
            unread = Counter((m.sender, m.receiver, m.text) for m in said if not m.delivered)
            for key, told in seen.items():
                if (less := told.listed - listed[key]) > 0:
                    told.listed, told.gone = listed[key], told.newest
                    told.due += min(less, max(0, told.unread - unread[key]))
                told.unread = unread[key]
            count: Counter[tuple[str, str, str]] = Counter()
            for m in said:
                key, at = (m.sender, m.receiver, m.text), m.at.timestamp()
                count[key] += 1
                told = seen.setdefault(key, Told(unread=unread[key]))
                if count[key] <= told.listed:
                    continue
                told.listed = count[key]
                if m.sender == YOU:
                    for _, b in self.ends(names, team, m):
                        self.written[b] = max(self.written.get(b, 0.0), at)
                if at <= told.gone:  # it was gone, and is back
                    continue
                if told.due and m.delivered:  # sent in a session its sender left, read now
                    told.due -= 1
                    continue
                told.ever, told.newest = told.ever + 1, max(told.newest, at)
                if first or (now - at > JUST_SAID and
                             any(name.removeprefix(f"{team}-") in other for name in (m.sender, m.receiver))):
                    if now - at < messagekind.WHILE:  # a question what is new may answer
                        self.meant(names, team, m, snap, members)
                    continue
                if not self.known(names, team, m, told.ever):
                    new = self.meant(names, team, m, snap, members)
                    if len(new) == 1 and new[0].a == YOU:
                        yours_to[len(out)] = m.text
                    out.extend(new)
        for gone in set(self.seen) - set(snap.team_states) - {LONE}:
            del self.seen[gone]
            self.looked.pop(gone, None)
            self.in_team.pop(gone, None)
        for said, words in self.prompts(snap, members):
            yours_to[len(out)] = words
            out.append(said)
        return together(out, yours_to)

    def meant(self, names: Names, team: str, m: Message, snap: DashSnapshot, members: list[Member]) -> list[Spoken]:
        """What a message is, to each it goes to."""
        ends, to_all = self.ends(names, team, m), m.receiver in EVERYONE
        if not ends:
            return []
        a, b = ends[0]
        if a == YOU:
            self.talks.hear(a, f"{team}/*" if to_all else b, m.at.timestamp(), m.text, m.summary, to_all=to_all)
            letters, picture = getattr(m, "letters", 0), getattr(m, "picture", False)
            return [yours(b, m.text, len(ends), nth, letters=letters, picture=picture) for nth, (_, b) in enumerate(ends)]
        fits = not to_all and self.talks.last.get((b, a), (0.0, ""))[1] == messagekind.QUESTION
        what = self.talks.hear(a, f"{team}/*" if to_all else b, m.at.timestamp(), m.text, m.summary, to_all=to_all)
        if to_all:  # who asked it something hears this too: that question waits no more
            for _, b in ends:
                self.talks.last.pop((b, a), None)
        weight = weighs(len(m.text), what.kind)
        kept = what.kind == messagekind.DONE and (messagekind.in_git(m.text) or committed(snap, members, a, m.at.timestamp()))
        return [Spoken(a, b, what.kind, weight, len(ends), nth, kept, fits and what.kind == messagekind.ANSWER)
                for nth, (a, b) in enumerate(ends)]

    def known(self, names: Names, team: str, m: Message, times: int) -> bool:
        """Whether another team's list told of this message: the same words between the same two that often. Who is
        who by today's names: a session may have joined a team, or got another title, since."""
        if m.receiver in EVERYONE:  # each team has its own everyone
            return False
        ends = [names.full(team, name, names.own.get(team, set())) for name in (m.sender, m.receiver)]
        return any(told.ever >= times and text == m.text and receiver not in EVERYONE
                   and [names.full(other, name, names.own.get(other, set())) for name in (sender, receiver)] == ends
                   for other, seen in self.seen.items() if other != team
                   for (sender, receiver, text), told in seen.items())

    @staticmethod
    def ends(names: Names, team: str, m: Message) -> list[tuple[str, str]]:
        """The dots a message goes between: none without a dot at both ends; to all, one to each."""
        a = names.key(team, m.sender)
        if a is None:
            return []
        if m.receiver in EVERYONE:
            to = [f"{team}/{name}" for name in sorted(names.opened.get(team, set()))]
        else:
            to = [names.key(team, m.receiver)]
        return [(a, b) for b in to if b is not None and b != a]

    def prompts(self, snap: DashSnapshot, members: list[Member]) -> list[tuple[Spoken, str]]:
        """Your new prompts to the open sessions no team's list tells of, and their words."""
        out = []
        sessions = getattr(snap, "sessions", None) or {}
        told: set[str] = set()
        for m in members:
            if not (m.live and m.session) or (m.team and m.cli != "codex"):
                continue
            told.add(m.session)
            session = sessions.get(m.session)
            prompt = str(getattr(session, "last_prompt", "") or "").strip()
            if BUS_NOTE in prompt[:120]:
                continue
            when = getattr(session, "prompt_at", None)
            if when is not None or not prompt:  # one without a time: not known
                self.written[m.key] = max(self.written.get(m.key, 0.0), when.timestamp() if when is not None else 0.0)
            before = self.seen_lone.get(m.session)
            self.seen_lone[m.session] = prompt
            if before is not None and prompt and prompt != before:
                out.append((yours(m.key, prompt, letters=getattr(session, "prompt_letters", 0),
                                  picture=getattr(session, "prompt_picture", False)), prompt))
        for gone in set(self.seen_lone) - told:
            del self.seen_lone[gone]
        return out


def cross_wires(snap: DashSnapshot, members: list[Member]) -> dict[tuple[str, str], Wire]:
    """The dots that talked across teams, or a lone session with a member: how often, when last, who last."""
    names = Names(snap, members)
    counts: dict[tuple[str, str], dict[tuple[str, str], int]] = {}  # the dots, each message: how often
    latest: dict[tuple[str, str], tuple[float, str]] = {}
    for team, own, said in all_said(snap):
        here: dict[tuple[str, str], dict[tuple[str, str], int]] = {}
        inside = own | {*EVERYONE}
        for m in said:
            if m.sender in inside and m.receiver in inside:
                continue
            a, b = names.key(team, m.sender), names.key(team, m.receiver)
            if a is None or b is None or YOU in (a, b) or a == b or a.split("/")[0] == b.split("/")[0] != "":
                continue
            ends = pair(a, b)
            texts = here.setdefault(ends, {})
            texts[(a, m.text)] = texts.get((a, m.text), 0) + 1
            latest[ends] = max(latest.get(ends, (0.0, "")), (m.at.timestamp(), a))
        for ends, texts in here.items():  # in both teams' lists: once
            kept = counts.setdefault(ends, {})
            for text, n in texts.items():
                kept[text] = max(kept.get(text, 0), n)
    return {ends: Wire("cross", sum(texts.values()), *latest[ends]) for ends, texts in counts.items()}


def waiting_mail(snap: DashSnapshot, members: list[Member], now: float | None = None) -> dict[str, int]:
    """The dots with messages they have not read yet, and how many each."""
    return {b: len(unread) for b, unread in waiting_letters(snap, members, now).items()}


def waiting_letters(snap: DashSnapshot, members: list[Member], now: float | None = None) -> dict[str, list[Unread]]:
    """The messages each dot has not read yet, the oldest first. Not a message to all: nobody's
    reading of one is told. Nor one sent to a session its receiver has left (a handover, /clear): that one had it.
    Mail on the bus waits for whichever session comes."""
    names, now = Names(snap, members), time.time() if now is None else now
    found: dict[tuple[str, str, str, float], str] = {}
    for team, own, said in said_in(snap):
        for m in said:
            if m.delivered or m.receiver in EVERYONE or now - m.at.timestamp() > WAITING_MOST:
                continue
            if (b := names.key(team, m.receiver)) is None or b == YOU:
                continue
            if b.startswith("/"):  # nobody reads a lone session's transcript for this: not known, so not said
                continue
            home, name = b.split("/", 1)
            state = snap.team_states.get(home)
            born = getattr((getattr(state, "sessions", None) or {}).get(name), "started", None)
            if not m.on_bus and born is not None and m.at < born:
                continue
            if m.receiver not in own and any(  # another team's member: its own team knows whether it was read
                    other.delivered and other.text == m.text
                    for other in getattr(state, "said", None) or []):
                continue
            found.setdefault((b, names.full(team, m.sender, own), m.text, m.at.timestamp()), names.key(team, m.sender) or "")
    out: dict[str, list[Unread]] = {}
    for (b, who, text, at), sender in sorted(found.items(), key=lambda one: one[0][3]):
        out.setdefault(b, []).append(Unread((who, text, at), sender, weighs(len(text)), at))
    return out


def open_questions(messages: Messages) -> dict[tuple[str, str], float]:
    """Who asked whom without an answer yet, and when (epoch seconds). Not you, and not what was asked of all."""
    return {(a, b): at for (a, b), (at, what) in messages.talks.last.items()
            if what == messagekind.QUESTION and YOU not in (a, b) and not b.endswith("/*")}


FRESH = 900.0  # seconds a team is new


def fresh_teams(snap: DashSnapshot, now: float | None = None) -> frozenset[str]:
    """The teams just made in which at most one word to all was said."""
    now, out = time.time() if now is None else now, set()
    for team, state in snap.team_states.items():
        if not getattr(state, "heard", True):
            continue
        try:
            made = datetime.fromisoformat(str(state.team.created)).timestamp()
        except (AttributeError, ValueError):
            continue
        if now - made < FRESH and sum(m.receiver in EVERYONE for m in getattr(state, "said", None) or []) <= 1:
            out.add(team)
    return frozenset(out)
