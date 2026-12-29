"""What each row of the window's List says, how high it stands and where its columns are. No drawing here: listdraw
draws it, table.Table shows it. The words are rowwords', as the terminal's; what is only the window's is added: the
state a face shows, the second line of a session with something to say, a team's heads and counts."""

from __future__ import annotations

import functools
import re
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime

from .. import permits, rowwords
from .. import viewmodel as VM
from ..asking import Asking, Permit
from ..permits import Runs
from ..sessions import INTERRUPTED, NO_WORDS, Exit, Session
from .graphspace import plain_words

GROUP_H, DAY_H = 40, 24  # a group's heading; a day's name, over the first row of that day
OPEN_H, EARLY_H = 44, 27  # a lone session's row, open and closed
TEAM_H, LINE_H, HEAD_H = 54, 19, 40  # a folded team's row, the line under its heads, an open team's row
MEMBER_H, TOLD_H = 30, 41  # a member's row, and one with a second line
GAP, FOOT = 3, 6  # over and under a team's block; under its last member

STATES = {"needs-you": "needs", "waiting": "waiting", "working": "working", "shell": "aside", "limit": "stopped"}
RANK = {state: at for at, state in enumerate(
    ("needs", "asks", "waiting", "stopped", "working", "aside", "idle", "closed"))}
COUNTED = {"needs": ("needs you", "need you"), "asks": ("asks you", "ask you"),
           "waiting": ("waits for you", "wait for you"), "stopped": ("to continue", "to continue"),
           "working": ("at work", "at work"), "aside": ("in background", "in background"),
           "idle": ("resting", "resting"), "closed": ("closed", "closed")}
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
WHOLE = 10_000  # letters: rowwords cuts nothing for the window, whose columns are pixels
ANSWERS = 3  # options at most, to be buttons in a row
RECOMMENDED = " (Recommended)"  # as Claude Code marks one: not said on its button
# A tool's own label in Session.last_action, whose second word on is a file, a command or what is looked for.
LABELS = re.compile(r"(?:Edit|Read|Run|Search|Web) (?=\S)")
SENT = re.compile(r"Msg\b")


WANTS_H = 8  # its buttons stand clear of the title over them and of the red words beside it


# --- what a row says --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Second:
    """The line under a title. kind: needs (what it wants your OK for), asks (its question), said (its last reply in
    a sentence) or does. words: plain ones; what: a file or a command; who: the member it is of, under a team's heads."""

    kind: str
    words: str = ""
    what: str = ""
    who: str = ""
    short: str = ""  # a question's own short name, for little room
    options: tuple[str, ...] = ()  # its answers, where a click on one can give it
    session: str = ""  # whose question it is
    turn: str = ""  # a question its turn ended with: its note's id, for the Answer button
    wants: Permit | None = None  # what your OK can be given for from here, its own request (words, what: as it has them)...
    runs: Runs = ()  # ...what it shows of it, with marks for what does not show by itself...
    whole: bool = False  # ...and whether that is all of it


@dataclass(frozen=True)
class Head:
    """A member in its team's row."""

    name: str
    state: str
    cli: str = "claude"
    session: str = ""  # "" for one that never started
    lead: bool = False
    opened: bool = False


@dataclass(frozen=True)
class Row:
    """key: as rowwords.keys gives it; kind: group, team (its members folded), open_team, member or session;
    cells: rowwords' words, a column each."""

    key: str
    kind: str
    cells: tuple[rowwords.Cell, ...]
    height: int
    state: str = ""
    status: str = ""  # how it stands, in words: what one at work does, too ('editing')
    mark: str = ""  # the sign before them, of a closed one ('✓', '▲', '◐')
    cli: str = "claude"
    opened: bool = False  # open in a terminal or the background; a team: a member is
    day: str = ""  # the day's name over it
    team: str = ""
    member: str = ""
    lead: bool = False
    last: bool = False  # the last of its team's block
    share: float | None = None  # how full its context is
    crowded: bool = False  # so full that a handover is worth it
    second: Second | None = None
    heads: tuple[Head, ...] = ()
    counts: tuple[tuple[str, int], ...] = ()  # (state, how many) of a team's open members, the most urgent first
    since: str = ""  # how long one that wants something of you has ('12m'; VM.waited), a team: the first of those members

    def cell(self, column: str) -> rowwords.Cell:
        return self.cells[rowwords.COLUMNS.index(column)]

    def text(self, column: str) -> str:
        return "".join(words for words, _style in self.cell(column))


def state_of(session: Session | None) -> str:
    """The state its face shows, as in Space (graphspace.STATES); 'closed' for one that ended well or never began."""
    if session is None:
        return "closed"
    if session.exit is not Exit.RUNNING:
        return "stopped" if session.status in INTERRUPTED else "closed"
    if session.asks:
        return "asks"
    return STATES.get(VM.state_id(session), "idle")


def status_of(session: Session, state: str, cell: rowwords.Cell) -> tuple[str, str]:
    """(its sign, its words) of a Status cell; one at work says what it does, where that is known."""
    words = "".join(part for part, _style in cell).strip()
    first, _, rest = words.partition(" ")
    mark, words = (first, rest) if rest and len(first) == 1 and not first.isalnum() else ("", words)
    if state == "asks":
        return "", COUNTED[state][0]
    if state == "working":
        _, bg, _ = words.partition(" · bg")
        if VM.gone_quiet(session):  # what it did last is no longer what it does
            return "", f"working{bg} · quiet"
        return "", (plain_words(session.last_action) or "working") + bg
    return ("" if session.exit is Exit.RUNNING and state != "stopped" else mark), words


def count_words(state: str, many: int) -> str:
    return f"{many} {COUNTED[state][many != 1]}"


def options_of(asked: Asking | None) -> tuple[str, ...]:
    """The answers of a question one click can answer: one question, one choice, a few short options."""
    if asked is None or len(asked.questions) != 1 or asked.questions[0].multi:
        return ()
    options = asked.questions[0].options
    if not 0 < len(options) <= ANSWERS or any(option.preview for option in options):
        return ()
    return tuple(option.label.removesuffix(RECOMMENDED) for option in options)


@functools.lru_cache(maxsize=64)
def wanted(permit: Permit, who: str = "") -> Second:
    """What it wants your OK for, never from what it was last seen to do: a command with Claude's words for it, or the file
    it would change (words: how), from its project's folder on when it is in there."""
    told = permits.written(permit)
    runs, words = told.row, "".join(text for text, _ in told.note)
    if permits.file_of(permit.tool, permit.input):
        words, here = told.verb, permit.cwd.replace("\\", "/").rstrip("/") + "/"
        if len(here) > 1 and runs and runs[0][0].replace("\\", "/").casefold().startswith(here.casefold()):
            runs = tuple(run for run in ((runs[0][0][len(here):], runs[0][1]), *runs[1:]) if run[0])
    return Second("needs", words, "".join(text for text, _ in runs), who, session=permit.session_id, wants=permit,
                  runs=runs, whole=told.whole)


def second_of(session: Session, state: str, asked: Asking | None = None, who: str = "", wants: Permit | None = None) -> Second | None:
    """What there is to say under its title; None where its row says it all already."""
    if state == "needs" and wants is not None:
        return wanted(wants, who)
    if state == "asks":
        if asked is not None and asked.questions:
            first = asked.questions[0]
            return Second("asks", first.text, who=who, short=first.header or session.asks,
                          options=options_of(asked), session=session.session_id)
        return Second("asks", session.asks, who=who) if session.asks != NO_WORDS else None
    if state == "waiting":
        said = session.closing or session.last_reply
        return Second("said", said, who=who) if said else None
    if state not in ("needs", "working"):
        return None
    doing = session.last_action
    if not doing or SENT.match(doing):  # a message sent stands in its row
        return None
    kind = "needs" if state == "needs" else "does"
    if session.last_command == doing:  # what is written beside it is the command again
        return Second(kind, what=doing, who=who)
    if session.last_command:  # a sentence: both
        return Second(kind, doing, session.last_command, who=who)
    label = LABELS.match(doing)
    return Second(kind, what=doing[label.end():], who=who) if label else Second(kind, doing, who=who)


def day_words(day: date, today: date) -> str:
    """The day a closed session was last at work, in words."""
    ago = (today - day).days
    if ago <= 0:
        return "Today"
    if ago == 1:
        return "Yesterday"
    if ago < 7:
        return WEEKDAYS[day.weekday()]
    return "Last week" if ago < 14 else "Older"


def crew_of(listing: rowwords.Listing, name: str) -> list[tuple[Head, Session | None]]:
    """Every member of a team with its session, in the team's order, the lead first, the closed ones too."""
    state = listing.team_states.get(name)
    if state is None:
        return []
    listed = dict(rowwords.team_members(listing, name))
    out = []
    for member in state.team.ordered:
        session = listed.get(member.name) or state.sessions.get(member.name)
        head = Head(member.name, state_of(session), session.cli if session is not None else member.cli or "claude",
                    session.session_id if session is not None else "", member.lead,
                    session is not None and session.exit is Exit.RUNNING)
        out.append((head, session))
    return out


def session_row(listing: rowwords.Listing, key: str, session: Session, cells: tuple[rowwords.Cell, ...],
                asked: Asking | None = None, *, last: bool = False, wants: Permit | None = None) -> Row:
    """A lone session's row, or a member's under its team's."""
    team, name = listing.grouped.members.get(key, ("", "")) if not listing.live else ("", "")
    state, opened = state_of(session), session.exit is Exit.RUNNING
    second = second_of(session, state, asked, wants=wants) if opened else None
    state_of_team = listing.team_states.get(team)
    lead = state_of_team.team.lead if state_of_team is not None else None
    if team:
        height = (TOLD_H if second is not None else MEMBER_H) + (FOOT + GAP if last else 0)
    else:
        height = OPEN_H if opened else EARLY_H
    if second is not None and second.wants is not None:
        height += WANTS_H
    mark, status = status_of(session, state, cells[rowwords.COLUMNS.index("status")])
    context = cells[rowwords.COLUMNS.index("mode" if listing.live else "exit")]
    crowded = opened and any("%" in words and style != rowwords.MUTED for words, style in context)
    return Row(key, "member" if team else "session", cells, height, state, status, mark, session.cli, opened,
               team=team, member=name,
               lead=lead is not None and lead.name == name, last=last, second=second,
               share=VM.context_share(session, rowwords.cap_of(listing, session)) if opened else None,
               crowded=crowded, since=VM.waited(session))


def team_row(listing: rowwords.Listing, key: str, cells: tuple[rowwords.Cell, ...],
             asked: Mapping[str, Asking], wants: Mapping[str, Permit] | None = None) -> Row:
    """A team's: folded its heads, and one line, of the member that needs you or asks, if any does."""
    name = key.removeprefix(rowwords.TEAM_ROW)
    crew, folded = crew_of(listing, name), name not in listing.unfolded
    heads = tuple(head for head, _ in crew)
    counts = tuple(sorted(Counter(h.state for h in heads if h.opened).items(), key=lambda one: RANK[one[0]]))
    second = None
    if folded:
        calls = min(((h, s) for h, s in crew if h.opened and s is not None and h.state in ("needs", "asks")),
                    key=lambda one: (RANK[one[0].state], VM.in_turn(one[1])), default=None)
        if calls is not None:
            head, session = calls
            second = second_of(session, head.state, asked.get(head.session), head.name, (wants or {}).get(head.session))
    calling = [s for h, s in crew if counts and h.opened and h.state == counts[0][0] and s is not None]
    since = VM.waited(min(calling, key=VM.in_turn)) if calling else ""  # how long the first of them has
    state = counts[0][0] if counts else "stopped" if any(h.state == "stopped" for h in heads) else "closed"
    height = GAP + (TEAM_H + (LINE_H if second is not None else 0) + GAP if folded else HEAD_H)
    return Row(key, "team" if folded else "open_team", cells, height, state, opened=bool(counts), team=name,
               second=second, heads=heads, counts=counts, since=since)


ANSWER = "Answer"


def with_questions(made: list[Row], asked: Mapping[str, object]) -> list[Row]:
    """The rows with what a session's turn ended by asking (inbox.Note, by session): its words, and Answer."""
    out = []
    for row in made:
        second = row.second
        if second is not None and second.kind == "said" and (note := asked.get(row.key)) is not None:
            row = replace(row, second=replace(second, kind="asks", words=" ".join(note.words.split()), options=(ANSWER,), session=row.key,
                                              turn=note.id))
        out.append(row)
    return out


def rows(listing: rowwords.Listing, words: Callable[[str, Session | None], rowwords.RowWords] | None = None,
         asked: Mapping[str, Asking] | None = None, today: date | None = None,
         wants: Mapping[str, Permit] | None = None) -> list[Row]:
    """The List's rows from the top. words: a row's, where the window has its own (Table.show_rows), else rowwords';
    asked: the questions that can be answered from here (asking.waiting), by session; wants: what your OK can
    be given for from here. The words are whole."""
    listing = replace(listing, width=WHOLE)
    words = words or (lambda key, session: rowwords.row(listing, key, session))
    asked, wants, today = asked or {}, wants or {}, today or datetime.now().date()
    listed = rowwords.keys(listing)
    group, named = listing.grouped.groups[0][0] if listing.grouped.groups else "", ""
    out: list[Row] = []
    for at, (key, session) in enumerate(listed):
        cells = words(key, session).cells
        if key.startswith(rowwords.HEADING):
            group = key.removeprefix(rowwords.HEADING)
            out.append(Row(key, "group", cells, GROUP_H))
            continue
        if session is None:
            row = team_row(listing, key, cells, asked, wants)
        else:
            team = listing.grouped.members.get(key, ("",))[0]
            after = listed[at + 1][0] if at + 1 < len(listed) else ""
            row = session_row(listing, key, session, cells, asked.get(key), wants=wants.get(key),
                              last=bool(team) and not listing.live and listing.grouped.members.get(after, ("",))[0] != team)
        if group == "rest" and not listing.live and row.kind != "member":
            times = [session.last_active] if session is not None else [
                s.last_active for _, s in rowwords.team_members(listing, row.team)]
            day = day_words(max(times).date(), today) if times else named
            if day != named:
                named = day
                row = replace(row, day=day, height=row.height + DAY_H)
        out.append(row)
    return out


# --- where its columns are ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Column:
    left: int
    width: int  # 0: no room for it


@dataclass(frozen=True)
class Columns:
    """Each of rowwords.COLUMNS' place, and where a face stands (its middle)."""

    places: Mapping[str, Column]
    face: int
    wide: int

    def __getitem__(self, name: str) -> Column:
        return self.places[name]


# (its least width, the most it wants), in pixels at the window's own font; the title takes what is left.
SIZES = {"sel": (62, 86), "project": (56, 142), "status": (98, 176), "model": (0, 138), "exit": (42, 108),
         "active": (34, 56), "mode": (46, 86)}
LIVE_SIZES = {**SIZES, "exit": (66, 90), "active": (66, 112), "mode": (42, 108)}
MODEL_LEAST = 112  # narrower than this it is left out, and first of all
TITLE_LEAST, TITLE_GOOD = 112, 300


def columns(width: int, live: bool = False, scale: float = 1.0) -> Columns:
    """The columns in a list this wide: all of them always, but the model's, which goes first. scale: how wide the
    window's letters are against the ones the sizes were made for; where they leave no room, words are cut."""
    wanted = LIVE_SIZES if live else SIZES
    scale = min(scale, width / (sum(least for least, _ in wanted.values()) + TITLE_LEAST))
    sizes = {name: (least * scale, most * scale) for name, (least, most) in wanted.items()}
    if scale < 1:  # its box and its face are as large as ever
        sizes["sel"] = wanted["sel"]
    least = sum(low for low, _ in sizes.values()) + TITLE_LEAST * scale
    growth = sum(high - low for name, (low, high) in sizes.items() if name != "model")
    room = max(0.0, width - least)
    model = 0.0
    if room >= (MODEL_LEAST + 90) * scale:  # the others have a little of their own by then
        model = min(sizes["model"][1], max(MODEL_LEAST * scale, room * 0.25))
        room -= model
    share = min(1.0, room / (growth + (TITLE_GOOD - TITLE_LEAST) * scale))
    wide = {name: model if name == "model" else low + (high - low) * share for name, (low, high) in sizes.items()}
    wide["title"] = max(0.0, width - sum(wide.values()))
    places, left = {}, 0.0
    for name in rowwords.COLUMNS:
        places[name] = Column(round(left), round(left + wide[name]) - round(left))
        left += wide[name]
    return Columns(places, max(44, round(wide["sel"] * 0.66)), width)
