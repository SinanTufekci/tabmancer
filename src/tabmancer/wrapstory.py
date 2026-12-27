"""What tabmancer Wrapped tells: a finished week (the seven days before your day: wrapdays) or the last four of them, as one Story that
every show draws (desktop/shows). No UI, and nothing a show may not say: a fact that is not known is None, one that
did not happen is 0, and a show leaves the scene of either out."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from itertools import zip_longest

SHOWS = ("sky", "game", "posters", "card", "paper", "cassette", "match")  # the order they take turns in
FIRST = date(2026, 12, 24)  # the last day of the week that the first of them told
WEEK, MONTH = "week", "month"


@dataclass(frozen=True)
class Face:
    """One session of the period, as its face is drawn (desktop/faces.py)."""

    key: str  # its id: no two blink in step
    cli: str = "claude"
    tint: str = "#4db6ac"  # its team's colour, or its project's
    lead: bool = False
    crew: int | None = None  # its team, in Story.crews
    name: str = ""  # the member's name, or the project's: only shown when Story.names
    steps: tuple[int, ...] = ()  # tokens in each of Story.steps
    calls: tuple[int, ...] = ()  # tool calls in each of Story.steps
    seconds: float = 0.0  # at work
    back: bool = False  # tabmancer brought it back

    @property
    def tokens(self) -> int:
        return sum(self.steps)

    @property
    def first(self) -> int:
        """The step it first worked in."""
        return next((k for k, n in enumerate(self.steps) if n), 0)


@dataclass(frozen=True)
class Crew:
    name: str
    tint: str
    faces: tuple[int, ...]  # in Story.cast, the lead first: each member once, whatever sessions it took


@dataclass(frozen=True)
class Step:
    """A day of a week, or a week of a month."""

    first: date
    last: date
    tokens: int = 0
    seconds: float = 0.0
    calls: int = 0
    sessions: int = 0
    parts: tuple[tuple[str, float], ...] = ()  # (tint, share) by project, the largest first; together 1

    @property
    def short(self) -> str:
        """Fr, or 4 Dec for a week."""
        return DAYS[self.first.weekday()][:2] if self.first == self.last else f"{self.first.day} {MONTHS[self.first.month - 1]}"


@dataclass(frozen=True)
class Story:
    period: str  # WEEK or MONTH
    steps: tuple[Step, ...]  # seven days, or four weeks
    cast: tuple[Face, ...] = ()  # those who did most first; at most MOST, `sessions` says how many there were
    crews: tuple[Crew, ...] = ()  # the one that did most first
    sessions: int = 0
    tokens: int = 0
    seconds: float = 0.0
    calls: int = 0
    before: int | None = None  # the tokens of the period before
    at_once: int = 0
    at_once_at: datetime | None = None
    longest: float = 0.0  # one session at work without a long pause, in seconds
    longest_by: int | None = None  # in cast
    between: int | None = None  # messages between sessions
    pair: tuple[int, int, int] | None = None  # the two who talked most, in cast, and how many messages
    yours: int | None = None  # your messages
    your_words: int | None = None
    their_words: int | None = None
    questions: int | None = None  # of theirs that you answered
    back: int = 0  # sessions tabmancer opened again; after a restart: those that came back then
    back_at: datetime | None = None  # when the most of them came back
    restart: bool = False  # ... and the computer had restarted then
    title: str = "The Builder"
    why: str = ""  # the fact that earned it: "4 sessions came back after a restart"
    number: int = 1  # the how many-eth week tabmancer has told
    album: tuple[Past, ...] = ()  # the weeks before this one, the newest last; a month's own four too
    names: bool = False  # whether the names of teams and projects may be shown

    @property
    def first(self) -> date:
        return self.steps[0].first

    @property
    def last(self) -> date:
        return self.steps[-1].last

    @property
    def best(self) -> int:
        """The step with the most tokens."""
        return max(range(len(self.steps)), key=lambda k: self.steps[k].tokens)

    def called(self, who: Face | Crew) -> str:
        """Its name, on one line and not too long for one, or nothing while names are off."""
        if not self.names:
            return ""
        name = " ".join("".join(c if c.isprintable() or c == "\u200d" else " " for c in who.name).split())
        return name if len(name) <= NAME else name[:NAME - 1].rstrip(" -_\u200d") + "…"


@dataclass(frozen=True)
class Past:
    """A week told before, as the album keeps it: numbers, faces and colours, no names."""

    last: date
    number: int
    title: str
    why: str = ""
    tint: str = "#4db6ac"
    tokens: int = 0
    seconds: float = 0.0
    at_once: int = 0
    between: int | None = None
    longest: float = 0.0
    faces: tuple[tuple[str, str, bool], ...] = field(default=())  # (cli, tint, lead), at most six


MOST = 40  # faces in a cast
NAME = 28  # letters of a name that are shown
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def finished(today: date, day: int = 4) -> date:
    """The last day of the week that is finished, one that is told on `day` (0: Monday; Friday: Friday to Thursday): it
    stays the same one till the next such day."""
    return today - timedelta(days=(today.weekday() - day) % 7 + 1)


def turn(last: date) -> str:
    """Whose turn it is where no week was shown yet: the next show every week, always the same one for the same week."""
    return SHOWS[(last - FIRST).days // 7 % len(SHOWS)]


def clock(seconds: float) -> str:
    """15h 52m"""
    minutes = round(seconds / 60)
    return f"{minutes // 60}h {minutes % 60:02d}m" if minutes >= 60 else f"{minutes}m"


def varied(cast: tuple[Face, ...], most: int) -> tuple[Face, ...]:
    """The first of them, a colour after another: where one large team did nearly all, the others are seen too."""
    by: dict[str, list[Face]] = {}
    for who in cast:
        by.setdefault(who.tint, []).append(who)
    return tuple([who for turn in zip_longest(*by.values()) for who in turn if who is not None][:most])


def post(story: Story) -> str:
    """What a post says beside the picture, short enough for X's 280 and Bluesky's 300: no names in it."""
    from . import clis
    from .tokens import human
    from .wrapped import REPO, TAG

    kinds = list(dict.fromkeys(face.cli for face in story.cast))
    with_ = clis.label(kinds[0]) if len(kinds) == 1 else " + ".join(clis.short(kind) for kind in kinds) or "tabmancer"
    facts = [f"{story.sessions} session{'' if story.sessions == 1 else 's'}", f"{human(story.tokens)} tokens"]
    if story.between:
        facts.append(f"{story.between:,} messages between them")
    elif story.at_once > 1:
        facts.append(f"{story.at_once} at work at once")
    return (f"My {story.period} with {with_}: {', '.join(facts)}. I'm {story.title}. {TAG}\n\n"
            f"Made with tabmancer: https://{REPO}")


def dates(story: Story) -> str:
    """18 – 24 December 2026, or 27 Nov – 24 Dec 2026"""
    a, b = story.first, story.last
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day} – {b.day} {LONG[b.month - 1]} {b.year}"  # not %B: that is in the system's language
    year = f" {a.year}" if a.year != b.year else ""
    return f"{a.day} {MONTHS[a.month - 1]}{year} – {b.day} {MONTHS[b.month - 1]} {b.year}"


LONG = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
        "December")
