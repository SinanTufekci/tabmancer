"""The Board as bands: where everything in it is, and how it is drawn. A team is one band across WAITING FOR YOU and OPEN
NOW, its members' faces each on the side of their own state; a lone session is a thin band; what is to be continued stands
beside them as cards. Nothing here keeps time or knows the window: the widget is bands.py."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

from . import faces, listdraw, look, signs, spaceacts
from .listdraw import HUE, MONO, SECOND, SECOND_BOLD, STATUS_BOLD, Say, Seat, plate, say, wide
from .listrows import RANK, Head, Row, Second
from .paint import mixed

SIDE, GAP, SPLIT = 8.0, 18.0, 14.0  # the widget's margin; between the bands and the cards; between a band's parts
BETWEEN = 6.0  # one band to the next
WIDE = 300.0  # an OPEN NOW wider than this has room for whole names
LITTLE = 560.0  # bands narrower than this have their label over their sides
UNDER, LINE = 48.0, 17.0  # a row of faces with their names; a line of a question
FACE_X, WORDS_X = 14.0, 36.0  # from where a side begins: a face's middle, its words
CALLS = ("needs", "asks", "waiting")  # the states that stand on the waiting side
SAYS = {"needs": "needs your OK", "asks": "asks you", "waiting": "waiting for you"}
TITLE, PLAIN, NAME, SMALL, TINY = ((10.2, True, False), (10.2, False, False), (11.2, True, False), (8.8, False, False),
                                   (8.4, False, False))
MEMBER, OPTION = (9.6, True, False), 19.0


@dataclass(frozen=True)
class Band:
    """A team or a lone session, as it is shown."""

    key: str  # as the drawer says it
    row: Row
    title: str  # a team: its goal
    project: str
    tint: str
    of: str = ""  # a team's: how many of its members are open
    marks: str = ""  # git
    pinned: bool = False
    tick: str = ""  # ✓ ticked, – some of a team's
    armed: str = ""  # what it will do by itself: goes on at a time, is handed over
    tip: str = ""
    says: Mapping[str, Second] = field(default_factory=dict)  # a team's: the second lines of those that wait, by session...
    since: Mapping[str, str] = field(default_factory=dict)  # ...and how long each has (Row.since)
    began: float = 0.0  # when the first of those that want the most of you began to (VM.in_turn)

    @property
    def team(self) -> bool:
        return self.row.kind == "team"


Stands = Callable[[str, int], str]  # an answer's button, of whose question and which: "" free, "on" pointed at, "down", "off"


@dataclass(frozen=True)
class Places:
    """Where the parts are across: (from, how wide)."""

    label: tuple[float, float]
    waiting: tuple[float, float]
    open: tuple[float, float]
    band: tuple[float, float]
    slot: float  # one face and its name
    over: float = 0.0  # in little room the label is a line over the sides, so high


def places(room: float) -> Places:
    """In the room the bands have."""
    if room < LITTLE:
        half = (room - 3 * 10) / 2
        return Places((SIDE + 14, room - 28), (SIDE + 10, half + 10), (SIDE + 30 + half, half - 10), (SIDE, room), 43.0, 22.0)
    label = min(180.0, room * (0.24 if room > 700 else 0.22))
    sides = room - label - 2 * SPLIT
    begin = SIDE + label + SPLIT
    half = (begin + sides * 0.53 + SPLIT, sides * 0.47)
    return Places((SIDE + 14, label - 14), (begin, sides * 0.53), half, (SIDE, room), 53.0 if half[1] > WIDE else 43.0)


def side(state: str) -> str:
    return "waiting" if state in CALLS else "open"


def wrapped(words: str, kind: Say, room: float, most: int = 3) -> list[str]:
    """Words in lines that fit, the last one with all that is left (say cuts it)."""
    lines: list[str] = []
    line = ""
    for word in words.split():
        longer = f"{line} {word}" if line else word
        if not line or wide(longer, kind) <= room:
            line = longer
        else:
            lines.append(line)
            line = word
    lines.append(line)
    return lines if len(lines) <= most else [*lines[:most - 1], " ".join(lines[most - 1:])]


# --- how high ----------------------------------------------------------------------------------------------


def flow(options: Sequence[str], room: float) -> list[tuple[str, QRectF]]:
    """A question's answers as buttons, as many beside each other as there is room for; from their own corner."""
    out: list[tuple[str, QRectF]] = []
    x = y = 0.0
    for option in options:
        long = min(room, wide(option, SECOND_BOLD) + 18)
        if x and x + long > room:
            x, y = 0.0, y + OPTION + 3
        out.append((option, QRectF(round(x), y, round(long), OPTION)))
        x += long + 6
    return out


def told(second: Second | None, room: float) -> tuple[list[str], list[tuple[str, QRectF]], float]:
    """Of one that waits: its question's lines, its answers, and how high it all is under its name."""
    if second is None or second.kind != "asks":
        return [], [], 42.0
    lines = wrapped(second.words, SECOND, room)
    buttons = flow(second.options, room)
    return lines, buttons, 42.0 + LINE * (len(lines) - 1) + (buttons[-1][1].bottom() + 3 if buttons else 0)


@dataclass(frozen=True)
class Crew:
    """A team's members in its band: those that wait, each from where; the rest in rows of so many."""

    waits: tuple[tuple[Head, float], ...]
    rest: tuple[Head, ...]
    a_row: int
    height: float


def crew(band: Band, at: Places) -> Crew:
    waits, y, room = [], 8.0 + at.over, at.waiting[1] - WORDS_X - 4
    for head in band.row.heads:
        if side(head.state) == "waiting":
            waits.append((head, y))
            y += told(band.says.get(head.session), room)[2]
    rest = sorted((head for head in band.row.heads if side(head.state) == "open"), key=lambda head: RANK[head.state])
    a_row = max(1, int((at.open[1] + 4) // at.slot))
    return Crew(tuple(waits), tuple(rest), a_row, max(y + 4, 14 + at.over + UNDER * -(-len(rest) // a_row), 40.0 + at.over if at.over else 63.0))


def height(band: Band, at: Places) -> float:
    if band.team:
        return crew(band, at).height
    second, state = band.row.second, band.row.state
    if second is not None and second.kind == "asks":
        return told(second, at.waiting[1] - WORDS_X - 4)[2] + 20 + 14 + at.over
    return (58.0 if state in ("needs", "asks") else 50.0) + at.over


def seats(band: Band, box: QRectF, at: Places) -> list[Seat]:
    top, row = box.top(), band.row
    if not band.team:
        begin = lone_side(band, at)[0]
        head = Head("", row.state, row.cli, row.key, False, row.opened)
        return [Seat(row.key, head, QPointF(begin + FACE_X, top + 25 + at.over), 12.0, 0, row.mark)]
    who = crew(band, at)
    out = [Seat(head.session, head, QPointF(at.waiting[0] + FACE_X, top + y + 18), 12.0, 0, row.mark) for head, y in who.waits]
    for n, head in enumerate(who.rest):
        spot = QPointF(at.open[0] + at.slot * (n % who.a_row) + 22, top + at.over + 24 + UNDER * (n // who.a_row))
        out.append(Seat(head.session or f"{row.team}/{head.name}", head, spot, 11.0, at.slot - 4, row.mark))
    return out


def lone_side(band: Band, at: Places) -> tuple[float, float]:
    """A lone session's side; one that waits for you has both in little room."""
    if side(band.row.state) == "open":
        return at.open
    return (at.waiting[0], at.open[0] + at.open[1] - at.waiting[0]) if at.over else at.waiting


def buttons(band: Band, box: QRectF, at: Places) -> list[tuple[str, int, QRectF]]:
    """The answers one click gives: whose question, which of them, where."""
    out, x, room = [], at.waiting[0] + WORDS_X, at.waiting[1] - WORDS_X - 4
    for session, second, y in asking(band, box, at):
        lines, made, _ = told(second, room)
        down = y + LINE * (len(lines) - 1) + 10
        out += [(session, n, spot.translated(x, down)) for n, (_, spot) in enumerate(made)]
    return out


def asking(band: Band, box: QRectF, at: Places) -> list[tuple[str, Second, float]]:
    """The questions in a band, and where each one's first line is."""
    if band.team:
        return [(head.session, second, box.top() + y + 29) for head, y in crew(band, at).waits
                if (second := band.says.get(head.session)) is not None and second.kind == "asks"]
    second = band.row.second
    return [(band.row.key, second, box.top() + at.over + 61)] if second is not None and second.kind == "asks" else []


# --- drawing -----------------------------------------------------------------------------------------------


def ending(p: QPainter, right: float, mid: float, words: str, ink: str, kind: Say = MONO) -> float:
    """Words that end there; where they begin."""
    long = wide(words, kind)
    say(p, right - long, mid, words, ink, kind)
    return right - long


def loud(p: QPainter, x: float, mid: float, words: str, state: str) -> float:
    """What wants something of you, on its plate; where what comes after it begins."""
    long = wide(words, STATUS_BOLD) + 16
    plate(p, QRectF(round(x), listdraw.under(mid, STATUS_BOLD), round(long), 22),
          listdraw.ALARM if state == "needs" else listdraw.ASK)
    say(p, x + 8, mid, words, "#ffffff" if state == "needs" else "#1a1a1f", STATUS_BOLD)
    return x + long + 9


def share(p: QPainter, right: float, mid: float, row: Row, tint: str) -> float:
    """How full its context is, ending at right; where it begins."""
    if row.share is None:
        return right
    hue = faces.HOT if row.share >= faces.FULL else look.AMBER if row.crowded else look.QUIET
    begin = ending(p, right, mid, f"{row.share:.0%}", hue)
    faces.bar(p, QRectF(begin - 43, mid - 1.5, 36, 3), row.share, look.AMBER if row.crowded else tint, 255)
    return begin - 51


def model(p: QPainter, x: float, mid: float, row: Row, right: float) -> float:
    """Its model and effort, each whole or not at all; where they end."""
    name, _, effort = row.text("model").partition("·")
    if wide(name, MONO) > right - x:
        return x
    x += say(p, x, mid, name, look.QUIET, MONO) + 6
    return x + (say(p, x, mid, effort, look.DIM, MONO, right - x) if wide(effort, MONO) <= right - x else 0)


def tells(p: QPainter, x: float, mid: float, room: float, second: Second) -> None:
    if second.kind == "said":
        say(p, x, mid, f"“{second.words}”", listdraw.SOFT, SECOND, room)
        return
    if second.words:
        long = say(p, x, mid, second.words, listdraw.READ if second.kind == "needs" else listdraw.SOFT, SECOND, room) + 8
        x, room = x + long, room - long
    say(p, x, round(mid) + 1, second.what, "#6d6e78" if second.words else look.QUIET, (8.2, False, True), room)


def question(p: QPainter, x: float, y: float, second: Second, room: float, stands: Stands, session: str) -> None:
    lines, answers, _ = told(second, room)
    for n, words in enumerate(lines):
        say(p, x, y + LINE * n, words, "#e2ded6", SECOND, room)
    down = y + LINE * (len(lines) - 1) + 10
    for n, (option, box) in enumerate(answers):
        way = stands(session, n)
        plate(p, box.translated(x, down), spaceacts.MAIN_ON if way in ("on", "down") else spaceacts.MAIN,
              spaceacts.EDGE_ON if way == "down" else spaceacts.MAIN_EDGE)
        say(p, x + box.left() + 9, down + box.center().y(), option, look.QUIET if way == "off" else look.TEXT, SECOND_BOLD,
            box.width() - 14)


def _ground(p: QPainter, band: Band, box: QRectF, picked: bool, hovered: bool, plain: str) -> None:
    if band.team:
        plate(p, box, mixed(look.CARD, band.tint, 0.07 if hovered else 0.035).name(), mixed(look.LINE, band.tint, 0.10).name())
    else:
        plate(p, box, look.HOVER if hovered else plain, "#1b1b21" if plain != look.CARD else look.LINE)
    if picked:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(look.ACCENT), 1.6))
        p.drawRoundedRect(box.adjusted(0.8, 0.8, -0.8, -0.8), 4, 4)


def draw_band(p: QPainter, band: Band, box: QRectF, at: Places, *, picked: bool = False, hovered: bool = False,
              member: str = "", stands: Stands = lambda _session, _n: "") -> None:
    """All of a band but its faces. member: the one of its members that is picked; stands: how an answer's button does."""
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    _ground(p, band, box, picked, hovered, "#101013")
    p.save()
    p.setClipRect(box, Qt.ClipOperation.IntersectClip)
    if band.team:
        _team(p, band, box.top(), at, member, stands)
    else:
        _lone(p, band, box.top(), at, stands)
    p.restore()


def _signs(p: QPainter, band: Band, end: float, mid: float, marks: bool = True) -> float:
    """What is marked of it, ending there: how long ago, its star, its tick, git's; where they begin."""
    end = ending(p, end, mid, band.row.text("active"), look.QUIET) - 7
    if band.pinned:
        signs.draw(p, "★", end - 6, mid, 12, look.ACCENT)
        end -= 16
    if band.tick:
        end = ending(p, end, mid, band.tick, look.ACCENT, STATUS_BOLD) - 6
    if band.marks and marks:
        end = ending(p, end, mid, band.marks, look.AMBER) - 6
    return end


def _team(p: QPainter, band: Band, y: float, at: Places, member: str, stands: Stands) -> None:
    x, room = at.label
    end = _signs(p, band, x + room, y + (14 if at.over else 18))
    name = mixed(band.tint, "#ffffff", 0.18).name()
    if at.over:
        after = x + say(p, x, y + 14, band.row.team, name, NAME, (end - x) * 0.6) + 10
        say(p, after, y + 15, band.title, look.QUIET, SMALL, end - after)
    else:
        say(p, x, y + 18, band.row.team, name, NAME, end - x)
        say(p, x, y + 35, band.title, look.QUIET, SMALL, room)
        say(p, x, y + 51, f"{band.project} · {band.of}", look.DIM, TINY, room)
    who, x, room = crew(band, at), at.waiting[0] + WORDS_X, at.waiting[1] - WORDS_X - 4
    for head, down in who.waits:
        top = y + down
        after = x + say(p, x, top + 10, head.name, look.ACCENT if head.session == member else look.TEXT, MEMBER, room * 0.5) + 9
        if head.state == "waiting":
            after += say(p, after, top + 10, SAYS[head.state], HUE[head.state], STATUS_BOLD, x + room - after) + 5
        else:
            after = loud(p, after, top + 10, SAYS[head.state], head.state) - 4
        listdraw.how_long(p, band.since.get(head.session, ""), after, top + 10, x + room)
        second = band.says.get(head.session)
        if second is not None and second.kind == "asks":
            question(p, x, top + 29, second, room, stands, head.session)
        elif second is not None:
            tells(p, x, top + 29, room, second)
    for n, head in enumerate(who.rest):
        ink = look.QUIET if head.state == "idle" or not head.opened else "#b4b5be"
        ink = look.ACCENT if head.session and head.session == member else ink
        say(p, at.open[0] + at.slot * (n % who.a_row) + 22, y + at.over + 45 + UNDER * (n // who.a_row), head.name, ink,
            (8.4, head.lead, False), at.slot - 4, middle=True, name=True)


def _lone(p: QPainter, band: Band, y: float, at: Places, stands: Stands) -> None:
    row, (x, room) = band.row, at.label
    if at.over:
        end = _signs(p, band, x + room, y + 14)
        end = share(p, end, y + 14, row, band.tint)
        after = x + say(p, x, y + 14, band.project, look.QUIET, SMALL, (end - x) * 0.6) + 9
        model(p, after, y + 14, row, end)
    else:
        say(p, x, y + 17, band.project, look.QUIET, (9.4, False, False), _signs(p, band, x + room, y + 17) - x)
        model(p, x, y + 34, row, share(p, x + room, y + 34, row, band.tint))
    begin, long = lone_side(band, at)
    x, y, room = begin + WORDS_X, y + at.over, long - WORDS_X - 4
    say(p, x, y + 16, band.title, look.TEXT, TITLE if row.state in CALLS else PLAIN, room)
    if row.state in ("needs", "asks"):
        after = loud(p, x, y + 40, row.status, row.state)
        long = listdraw.how_long(p, row.since, after - 4, y + 40, x + room)
        after += long + 5 if long else 0
        if row.second is not None and row.second.kind == "asks":
            question(p, x, y + 61, row.second, at.waiting[1] - WORDS_X - 4, stands, row.key)
            return
        down = y + 40
    else:
        down = y + 34
        after = x + say(p, x, down, row.status, HUE[row.state], STATUS_BOLD, room) + 9
        long = listdraw.how_long(p, row.since, after - 4, down, x + room)
        after += long + 5 if long else 0
    if band.armed:
        after += say(p, after, down, band.armed, look.TEXT, listdraw.STATUS, x + room - after) + 9
    if row.second is not None:
        tells(p, after, down, x + room - after, row.second)


# --- what is to be continued, and what is done: cards --------------------------------------------------------


def card_height(band: Band, room: float) -> float:
    return 62.0 if band.team else 40.0 + 18 * len(wrapped(band.title, PLAIN, room - 94, 2))


def card_seats(band: Band, box: QRectF) -> list[Seat]:
    row = band.row
    lead = next((head for head in row.heads if head.lead), row.heads[0] if row.heads else None) if band.team else None
    head = lead or Head("", row.state, row.cli, row.key, False, row.opened)
    return [Seat(head.session or row.key, head, QPointF(box.left() + 25, box.top() + 26), 10.0, 0, row.mark)]


def draw_card(p: QPainter, band: Band, box: QRectF, *, picked: bool = False, hovered: bool = False) -> None:
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    _ground(p, band, box, picked, hovered, look.CARD)
    row, x, right, y = band.row, box.left() + 48, box.right() - 12, box.top() + 19
    end = _signs(p, band, right, y, marks=False)
    if band.team:
        say(p, x, y, row.team, mixed(band.tint, "#ffffff", 0.18).name(), NAME, end - x)
        say(p, x, y + 17, band.title, look.QUIET, SMALL, right - x)
        y += 33
    else:
        for n, words in enumerate(wrapped(band.title, PLAIN, box.width() - 94, 2)):
            say(p, x, y, words, "#d6d7dd", PLAIN, (right if n else end) - x)
            y += 18
        y += 3
    if row.mark:
        signs.draw(p, row.mark, x + 5, y, 12, HUE[row.state])
        x += 16
    if row.status:
        x += say(p, x, y, row.status, HUE[row.state], listdraw.STATUS, right - x) + 9
    if band.armed:
        x += say(p, x, y, band.armed, look.TEXT, listdraw.STATUS, right - x) + 9
    end = share(p, right, y, row, band.tint)
    if band.marks:
        end = ending(p, end, y, band.marks, look.AMBER) - 7
    x += say(p, x, y, f"{band.project} · {band.of}" if band.team else band.project, look.QUIET, SMALL, end - x) + 9
    if not band.team:
        model(p, x, y, row, end)
