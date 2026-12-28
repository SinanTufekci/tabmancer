"""The window's List drawn: a row of listrows.rows in its box, with the faces Space has. What stands still (row) is apart
from what moves (faces), so that the words can be kept while the faces go on. Nothing glows; orange is what is chosen."""

from __future__ import annotations

import functools
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen

from .. import permits, rowwords
from ..permits import Runs
from . import faces, look, signs, spaceacts
from .listrows import (
    COUNTED,
    FOOT,
    GAP,
    HEAD_H,
    LINE_H,
    RANK,
    TEAM_H,
    Columns,
    Head,
    Row,
    Second,
    count_words,
)
from .paint import ASK, clamp, mixed, tinted
from .poses import Pose, pose

HUE = {"needs": look.RED, "asks": ASK, "waiting": look.GREEN, "working": look.BLUE, "aside": look.CYAN,
       "stopped": look.AMBER, "idle": look.QUIET, "closed": look.QUIET}
GROUPS = {"open": "Open now", "pinned": "Pinned", "rest": "Earlier"}
ALARM = "#a52a2a"  # behind the words of one that needs you
READ, SOFT, FAINT = "#c3c4cc", "#9c9da8", "#74747e"  # words to read; a second line; an earlier one's project
IN, IN_MEMBER = 8, 16  # a row's plate, from the list's sides
LONE_R, MEMBER_R, EARLY_R, STRIP_R = 11.5, 10.0, 8.0, 12.0  # how large a face is
SLOT, TIGHT = 62.0, 25.0  # a face's room in its team's row, at its most and least
NAME_LEAST = 30.0  # less room than this says nothing of a name
RISES = 5.0  # a new second line comes up from so far under its place
ARROW_X = 26  # a team's arrow, a closed one's box
SAMPLE, SAMPLE_WIDE = "needs your OK, waiting for team", 169.0  # and how wide it is in the letters the columns were made for
Say = tuple[float, bool, bool]  # a font: its size, bold, mono
COMMAND: Say = (8.4, False, True)  # what your OK is wanted for
STATUS, STATUS_BOLD, SECOND, SECOND_BOLD, MONO, COUNT = ((9.2, False, False), (9.2, True, False), (8.8, False, False),
                                                  (8.8, True, False), (8.4, False, True),
                                                         (8.6, False, False))


@dataclass(frozen=True)
class See:
    """How the list is seen now: its columns, the colours of teams and lone sessions, what is picked and pointed at."""

    columns: Columns
    team_tint: Callable[[str], str]
    lone_tint: Callable[[str], str]  # by the session's id
    picked: str = ""
    hovered: str = ""
    live: bool = False
    lit: Callable[[str], float] = lambda _key: 0.0  # how much light is on a row whose state just changed
    stands: Callable[[Second, int], str] = lambda _second, _n: ""  # an answer's button: "" free, "on" pointed at, "down", "off"
    come: Callable[[str], float] = lambda _key: 1.0  # how far a second line that just changed has come

    def tint(self, row: Row) -> str:
        return self.team_tint(row.team) if row.team else self.lone_tint(row.key)


# --- words --------------------------------------------------------------------------------------------------


@functools.lru_cache(maxsize=64)
def font(kind: Say) -> tuple[QFont, QFontMetricsF]:
    size, bold, mono = kind
    made = look.font(size, bold) if mono else look.ui_font(size, bold)
    return made, QFontMetricsF(made)


def wide(words: str, kind: Say) -> float:
    return font(kind)[1].horizontalAdvance(words)


def scale() -> float:
    """How wide the window's letters are against those the columns were made for (listrows.columns)."""
    return max(1.0, wide(SAMPLE, STATUS) / SAMPLE_WIDE)


def say(p: QPainter, x: float, mid: float, words: str, colour: str, kind: Say, room: float = 9999.0, *,
        alpha: float = 1.0, middle: bool = False, name: bool = False) -> float:
    """Words in one line round a height, cut to their room; how wide they came. name: a member's, cut in its middle,
    as those of one team often begin the same."""
    if not words or room < 8 or alpha <= 0.01:
        return 0.0
    made, metrics = font(kind)
    if metrics.horizontalAdvance(words) > room:
        words = metrics.elidedText(words, Qt.TextElideMode.ElideMiddle if name else Qt.TextElideMode.ElideRight, room)
    long = metrics.horizontalAdvance(words)
    p.setFont(made)
    p.setPen(tinted(colour, 255 * alpha))
    p.drawText(QPointF(round(x - (long / 2 if middle else 0)), round(mid + (metrics.ascent() - metrics.descent()) / 2)),
               words)
    return long


def fitting(kind: Say, room: float, *words: str) -> str:
    """The first of these ways to say it that has room; the last where none has."""
    return next((said for said in words if wide(said, kind) <= room), words[-1])


def plate(p: QPainter, box: QRectF, fill: str, edge: str = "") -> None:
    p.setPen(QPen(QColor(edge), 1.0) if edge else Qt.PenStyle.NoPen)
    p.setBrush(QColor(fill))
    p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5) if edge else box, 4, 4)


# --- where things are in a row ------------------------------------------------------------------------------


def lines(row: Row, box: QRectF) -> tuple[float, float]:
    """The middles of a row's first and second lines (the same where it has one)."""
    top = box.top() + (24 if row.day else 0)
    high = box.bottom() - top - (FOOT + GAP if row.last else 0)
    if row.kind in ("team", "open_team"):
        first = top + GAP + (TEAM_H if row.kind == "team" else HEAD_H) / 2
        return first, top + GAP + TEAM_H + LINE_H / 2 - 2.5
    if row.second is None:
        return top + high / 2, top + high / 2
    if row.second.wants is not None:
        return top + 14.5, top + 37.0
    return top + 14.5, top + (30.0 if row.kind == "member" else 31.5)


@dataclass(frozen=True)
class Seat:
    """A face in a row: whose, where, how large; name: how much room its name has under it (0: it has none)."""

    key: str  # its session, or team/member for one that never started
    head: Head
    at: QPointF
    r: float
    name: float = 0.0
    mark: str = ""  # why it stopped, for its sign (Row.mark)


def strip(row: Row, box: QRectF, columns: Columns) -> tuple[list[Seat], int]:
    """A folded team's faces side by side, and how many had no room: the quietest, the lead never."""
    title, heads = columns["title"], row.heads
    room = title.width - 14.0
    slot = min(SLOT, max(TIGHT, room / max(1, len(heads))))
    fits = len(heads)
    if slot * fits > room + 1:
        fits = max(1, int((room - wide("+99", STATUS) - 8) // slot))
    kept = sorted(sorted(range(len(heads)), key=lambda i: (not heads[i].lead, RANK[heads[i].state], i))[:fits])
    all_named = all(wide(h.name, (8.4, h.lead, False)) < slot - 5 for h in heads)  # else those that need you alone
    y = lines(row, box)[0] - TEAM_H / 2 + 21
    named = [n for n, i in enumerate(kept) if all_named or heads[i].state in ("needs", "asks")]
    seats = []
    for n, i in enumerate(kept):
        x, long = title.left + slot * (n + 0.5), 0.0
        if n in named:  # as far as the next one with a name, and not out of its column
            apart = min((abs(n - other) for other in named if other != n), default=len(kept)) * slot
            long = min(apart - 5, 2 * (x - title.left) + 8, 2 * (title.left + title.width - 8 - x))
        seats.append(Seat(heads[i].session or f"{row.team}/{heads[i].name}", heads[i], QPointF(x, y),
                          min(STRIP_R, slot * 0.27 + 1.5), long if long >= NAME_LEAST else 0.0, row.mark))
    return seats, len(heads) - fits


def seats(row: Row, box: QRectF, columns: Columns) -> list[Seat]:
    """The faces of a row."""
    if row.kind == "team":
        return strip(row, box, columns)[0]
    if row.kind not in ("session", "member"):
        return []
    member = row.kind == "member"
    first, second = lines(row, box)
    mid = (first + second) / 2 + (1.5 if second == first else -0.75)  # beside one line: the middle of its letters
    r = EARLY_R if not row.opened else MEMBER_R if member else LONE_R
    return [Seat(row.key, Head(row.member, row.state, row.cli, row.key, row.lead, row.opened),
                 QPointF(columns.face + (8 if member else 0), mid), r, mark=row.mark)]


def box_of(row: Row, box: QRectF) -> QRectF | None:
    """The square to tick, as large as it is easy to hit; None where there is none."""
    if not row.text("sel").startswith("["):
        return None
    return QRectF(ARROW_X - 14, lines(row, box)[0] - 13, 28, 26)


def end_of(row: Row, columns: Columns) -> float:
    """How far a second line may go: under the columns that have one line, but not under a filled mark in its own row."""
    loud = row.kind != "team" and row.state in ("needs", "asks") and (row.second is None or row.second.wants is None)
    return columns["status" if loud else "exit"].left - 20.0


ALLOW, REFUSE, LOOK = "Allow once", "Refuse", "Look"


def cut(runs: Runs, room: float) -> Runs:
    """As much of it as there is room for, ... where it was cut."""
    out: list[tuple[str, bool]] = []
    for text, mark in runs:
        long = wide(text, COMMAND)
        if long > room:
            return (*out, (font(COMMAND)[1].elidedText(text, Qt.TextElideMode.ElideRight, int(max(0.0, room))) or "…", mark))
        out.append((text, mark))
        room -= long
    return tuple(out)


def allowing(second: Second, columns: Columns, end: float) -> tuple[float, Runs, tuple[str, ...]]:
    """Where what it wants your OK for begins, that in the room there is, and its buttons: Allow once and Refuse only where
    all of it stands there to be read, else Look."""
    left = columns["title"].left + (wide(second.who, SECOND_BOLD) + 9 if second.who else 0.0)
    if not_a_command(second):
        left += wide(second.words, SECOND) + 9

    def room(buttons: tuple[str, ...]) -> float:
        return end + 8 - left - 12 - sum(wide(one, SECOND_BOLD) + 24 for one in buttons) + 6

    if second.whole and wide(second.what, COMMAND) <= room((ALLOW, REFUSE)):
        return left, second.runs, (ALLOW, REFUSE)
    return left, cut(second.runs, room((LOOK,))), (LOOK,)


def not_a_command(second: Second) -> bool:
    return second.wants is not None and second.wants.tool not in permits.SHELLS


def answers(row: Row, box: QRectF, columns: Columns) -> list[tuple[str, QRectF]]:
    """The buttons of a question that one click answers, or of what your OK is wanted for, right after its words; [] where
    they have no room."""
    if row.second is not None and row.second.wants is not None:
        left, runs, buttons = allowing(row.second, columns, end_of(row, columns))
        made, x = [], left + sum(wide(text, COMMAND) for text, _ in runs) + 12
        for one in buttons:
            long = wide(one, SECOND_BOLD) + 18
            made.append((one, QRectF(round(x), round(lines(row, box)[1] - 9.5), round(long), 19)))
            x += long + 6
        return made
    if row.second is None or not row.second.options:
        return []
    end = end_of(row, columns)
    left, words, _ = asked(row.second, columns, end)
    made, x = [], left + wide(words, SECOND) + 12
    for option in row.second.options:
        long = wide(option, SECOND_BOLD) + 18
        made.append((option, QRectF(round(x), round(lines(row, box)[1] - 9.5), round(long), 19)))
        x += long + 6
    return made if x - 6 <= end + 8 else []


QUESTION_LEAST = 150.0  # in less room a cut question says less than its short name


def asked(second: Second, columns: Columns, end: float) -> tuple[float, str, float]:
    """Where a question's words begin, the words there is room for beside its answers (cut at their end, or in very
    little room its short name), and that room."""
    left = columns["title"].left + (wide(second.who, SECOND_BOLD) + 9 if second.who else 0.0)
    room = end - left
    take = sum(wide(option, SECOND_BOLD) + 24 for option in second.options) + 6 if second.options else 0.0
    if wide(second.words, SECOND) <= room - take:
        return left, second.words, room - take
    if second.options and room - take >= QUESTION_LEAST:
        return left, font(SECOND)[1].elidedText(second.words, Qt.TextElideMode.ElideRight, int(room - take)), room - take
    if second.options and second.short and wide(second.short, SECOND) <= room - take:
        return left, second.short, room - take
    return left, second.words, room


# --- a row, but for its faces -------------------------------------------------------------------------------


def draw_row(p: QPainter, row: Row, box: QRectF, see: See, *, block: bool = True) -> None:
    """Its ground and its words. block: its team's frame too."""
    p.save()
    p.setClipRect(box, Qt.ClipOperation.IntersectClip)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    first, second = lines(row, box)
    if row.day:
        say(p, see.columns["title"].left, box.top() + 16, row.day, look.DIM, (8.6, True, False))
    if row.kind == "group":
        _group(p, row, box)
    elif row.kind in ("team", "open_team"):
        if block:
            _block(p, row, box, see)
        _team(p, row, box, first, see)
    else:
        if row.kind == "member" and block:
            _block(p, row, box, see)
        _ground(p, row, box, see)
        _session(p, row, first, see)
    if row.second is not None:
        come = see.come(row.key)
        p.setOpacity(p.opacity() * come)
        _second(p, row, box, second + RISES * (1 - come), see)
    p.restore()


def _group(p: QPainter, row: Row, box: QRectF) -> None:
    cell = row.cell("project")
    name = row.key.removeprefix(rowwords.HEADING)
    many = "".join(words for words, _ in cell[1:]).strip(" ·")
    mid = box.bottom() - 15
    long = say(p, 16, mid, GROUPS.get(name, name), look.TEXT, (12.0, True, False))
    say(p, 16 + long + 9, mid + 1, many, look.QUIET, (9.4, False, True))


def _block(p: QPainter, row: Row, box: QRectF, see: See) -> None:
    """Its part of its team's one frame: a row in the middle has no upper or lower edge."""
    tint = see.team_tint(row.team)
    top = box.top() + (24 if row.day else 0) + (GAP if row.kind != "member" else -20)
    bottom = box.bottom() - GAP if row.kind == "team" or row.last else box.bottom() + 20
    hot = row.kind != "member" and see.hovered == row.key
    plate(p, QRectF(IN, top, see.columns.wide - 2 * IN, bottom - top),
          mixed(look.CARD, tint, 0.055 if hot else 0.035).name(), mixed(look.LINE, tint, 0.10).name())
    if row.kind != "member" and see.picked == row.key:
        _picked(p, QRectF(IN, top, see.columns.wide - 2 * IN, (box.bottom() - top) if row.kind == "open_team" else bottom - top),
                0.5)


def draw_block(p: QPainter, row: Row, box: QRectF, see: See, head: float) -> None:
    """The whole of a team's frame at once, of any height (it opens, it folds); head: how high its own row is in it."""
    tint = see.team_tint(row.team)
    top = box.top() + (24 if row.day else 0) + GAP
    whole = QRectF(IN, top, see.columns.wide - 2 * IN, box.bottom() - GAP - top)
    plate(p, whole, mixed(look.CARD, tint, 0.055 if see.hovered == row.key else 0.035).name(), mixed(look.LINE, tint, 0.10).name())
    if see.picked == row.key:
        _picked(p, QRectF(IN, top, whole.width(), min(whole.height(), box.top() + head - top)), 0.5)


def _picked(p: QPainter, plate_: QRectF, ground: float = 1.0) -> None:
    p.save()
    p.setOpacity(p.opacity() * ground)
    plate(p, plate_.adjusted(1, 1, -1, -1), look.RAISED)
    p.restore()
    p.fillRect(QRectF(plate_.left(), plate_.top() + 8, 3, max(8.0, plate_.height() - 16)), QColor(look.ACCENT))


def _ground(p: QPainter, row: Row, box: QRectF, see: See) -> None:
    left = IN_MEMBER if row.kind == "member" else IN
    top = box.top() + (24 if row.day else 0)
    whole = QRectF(left, top + 1, see.columns.wide - 2 * left, box.bottom() - top - 2 - (FOOT + GAP if row.last else 0))
    if see.picked == row.key:
        _picked(p, whole)
    elif see.hovered == row.key:
        plate(p, whole, "#1c1c22" if row.kind == "member" else look.HOVER)


def _tick(p: QPainter, row: Row, mid: float) -> None:
    words = row.text("sel")
    if words.startswith("["):
        signs.draw_box(p, words, ARROW_X, mid, 13, look.ACCENT if words != "[ ]" else "#4a4a54", look.CARD)


def _session(p: QPainter, row: Row, mid: float, see: See) -> None:
    c, open_ = see.columns, row.opened
    _tick(p, row, mid)
    room = c["project"].width - 14
    title, title_room = c["title"].left, c["title"].width - 20
    if row.kind == "member":
        say(p, c["project"].left + 6, mid, row.member, mixed(see.tint(row), "#ffffff" if open_ else look.CARD, 0.25).name(),
            (9.6, True, False), room - 6, name=True)
        _message(p, row, title, mid, title_room, see)
    else:
        say(p, c["project"].left, mid, row.text("project"), look.QUIET if open_ else FAINT,
            (9.2 if open_ else 9.0, False, False), room)
        marks = row.cell("title")[:-1]  # '★ ' pinned, 'hidden · '
        for words, _style in marks:
            if words.startswith("★"):
                signs.draw(p, "★", title + 6, mid, 12, look.ACCENT)
                title, title_room = title + 17, title_room - 17
            else:
                long = say(p, title, mid, words, look.QUIET, (9.4, False, False), title_room)
                title, title_room = title + long, title_room - long
        words = row.cell("title")[-1][0] if row.cell("title") else ""
        if open_:
            say(p, title, mid, words, look.TEXT, (10.2, row.state in ("needs", "asks", "waiting"), False), title_room)
        else:
            loud = row.state == "stopped" or row.text("sel") == "[x]"
            say(p, title, mid, words, "#d6d7dd" if loud else "#b4b5be", (9.4, False, False), title_room)
    _status(p, row, mid, see)
    _facts(p, row, mid, see)


def _message(p: QPainter, row: Row, x: float, mid: float, room: float, see: See) -> None:
    """A member's last message, to or from whom in its team's colour; else what it is on."""
    cell = row.cell("title")
    ink = READ if row.state not in ("idle", "closed") else look.QUIET
    if len(cell) == 4:  # teamwords.message_parts: the arrow, who, ': ', the words
        long = say(p, x, mid, cell[0][0] + cell[1][0], mixed(see.tint(row), look.QUIET, 0.35).name(), (9.4, False, False),
                   room) + 8
        say(p, x + long, mid, cell[3][0], ink, (9.4, False, False), room - long)
    else:
        say(p, x, mid, "".join(words for words, _ in cell), ink, (9.4, False, False), room)


def under(mid: float, kind: Say, high: float = 22.0) -> int:
    """Where a plate under words that `say` puts round mid begins: as much of it over their capitals as under them."""
    metrics = font(kind)[1]
    return round(round(mid + (metrics.ascent() - metrics.descent()) / 2) - metrics.capHeight() / 2 - high / 2)


def _loud(p: QPainter, x: float, mid: float, words: str, state: str, room: float) -> float:
    """What wants something of you: the one filled mark of a row."""
    long = min(room, wide(words, STATUS_BOLD) + 16)
    plate(p, QRectF(round(x - 8), under(mid, STATUS_BOLD), round(long), 22), ALARM if state == "needs" else ASK)
    say(p, x, mid, words, "#ffffff" if state == "needs" else "#1a1a1f", STATUS_BOLD, long - 15)
    return long


def _status(p: QPainter, row: Row, mid: float, see: See) -> None:
    x, room = see.columns["status"].left, see.columns["status"].width - 12.0
    if row.state in ("needs", "asks"):
        how_long(p, row.since, x + _loud(p, x, mid, row.status, row.state, room + 8) - 3, mid, x + room + 8)
        return
    kind = STATUS_BOLD if row.state in ("waiting", "working") else STATUS
    lit = see.lit(row.key)
    if lit > 0.02:
        long = min(room, wide(row.status, kind) + (16 if row.mark else 0)) + 16
        plate(p, QRectF(x - 8, under(mid, kind), long, 22), mixed(look.CARD, HUE[row.state], 0.42 * lit).name())
    if row.mark:
        signs.draw(p, row.mark, x + 5, mid, 12, HUE[row.state])
        x, room = x + 16, room - 16
    shorter = row.status.removeprefix("limit · ").replace("background command", "background")  # its sign says 'limit'
    if row.status.endswith(" · quiet"):
        shorter = "quiet"
    long = say(p, x, mid, fitting(kind, room, row.status, shorter), HUE[row.state], kind, room)
    how_long(p, row.since, x + long + 5, mid, x + room + 8)


def how_long(p: QPainter, since: str, x: float, mid: float, end: float) -> float:
    """How long it has wanted that of you (Row.since), in quiet ink beside it, where it has room up to end; how wide it is."""
    words = f"· {since}"
    return say(p, x, mid, words, look.QUIET, STATUS) if since and x + wide(words, STATUS) <= end else 0.0


def _facts(p: QPainter, row: Row, mid: float, see: See) -> None:
    """The model, the context (or how a closed one ended), when it last did something, how it opens."""
    c, quiet = see.columns, not row.opened
    model, _, effort = row.text("model").partition("·")
    if c["model"].width:
        room = c["model"].width - 10
        long = say(p, c["model"].left, mid, model, look.QUIET if quiet else READ, MONO, room) + 7
        say(p, c["model"].left + long, mid, effort, look.DIM if quiet else look.QUIET, MONO, room - long)
    share_at = "mode" if see.live else "exit"
    for name in ("exit", "active", "mode"):
        cell, place = row.cell(name), c[name]
        words = "".join(words for words, _ in cell).strip()
        if name == share_at and row.opened:
            _context(p, row, place.left, mid, place.width - 6, see)
        elif name == "exit" and not see.live:
            say(p, place.left, mid, words, look.AMBER if words == "killed" else look.DIM, MONO, place.width - 6)
        else:
            plain = "".join(value for kind, value in signs.pieces(words) if kind == "text").strip()
            late = "quiet" in words and see.live
            if late:
                plain = fitting(MONO, place.width - 6, plain, plain.replace(" · ", " "), "quiet")
            say(p, place.left, mid, plain, look.AMBER if late else look.DIM if quiet and name == "active" else look.QUIET,
                MONO if name == "active" else (9.0, False, False), place.width - 6)


def _context(p: QPainter, row: Row, x: float, mid: float, room: float, see: See) -> None:
    """How full its context is: a bar and its share; another CLI's name stands where the bar would."""
    said = f"{row.share:.0%}" if row.share is not None else ""
    hue = faces.HOT if (row.share or 0) >= faces.FULL else look.AMBER if row.crowded else look.QUIET
    named = "" if row.cli == "claude" else next((words for words, _ in row.cell("exit") if "%" not in words), "").strip()
    if room >= 84:
        if named and not see.live:
            x += say(p, x, mid, named, look.QUIET, MONO, room - 34) + 7
        elif row.share is not None:
            faces.bar(p, QRectF(x, mid - 1.5, 44, 3), row.share, look.AMBER if row.crowded else see.tint(row), 255)
            x += 53
    say(p, x, mid, said or ("" if room >= 84 else named), hue, MONO, room)


def _team(p: QPainter, row: Row, box: QRectF, mid: float, see: See) -> None:
    c, folded = see.columns, row.kind == "team"
    if row.text("sel").startswith("["):
        _tick(p, row, mid)
    else:
        signs.draw(p, "▸" if folded else "▾", ARROW_X, mid, 13, look.QUIET)
    left = max(c.face - 12.0, ARROW_X + 12.0)
    room = c["title"].left - left - 12
    ink = mixed(see.team_tint(row.team), "#ffffff" if row.opened else look.CARD, 0.18 if row.opened else 0.35).name()
    many = len(row.heads)
    say(p, left, mid - (9 if folded else 0), row.team, ink, (11.2, True, False), room)
    if folded:
        say(p, left, mid + 10, f"{many} member{'' if many == 1 else 's'}", look.QUIET, (8.6, False, False), room)
        shown, more = strip(row, box, c)
        for seat in shown:
            if seat.name:
                loud = seat.head.state in ("needs", "asks")
                say(p, seat.at.x(), seat.at.y() + 23, seat.head.name, HUE[seat.head.state] if loud else
                    look.QUIET if seat.head.state == "idle" or not seat.head.opened else "#b4b5be", (8.4, seat.head.lead, False), seat.name, middle=True, name=True)
        if more and shown:
            say(p, shown[-1].at.x() + shown[-1].r + 9, shown[-1].at.y(), f"+{more}", look.QUIET, STATUS)
    else:
        say(p, c["title"].left, mid, row.text("title"), look.QUIET, (9.0, False, False), c["title"].width - 20)
    _counts(p, row, mid, folded, see)
    tokens, last = row.text("exit"), row.text("active")
    say(p, c["exit"].left, mid, tokens, look.QUIET, MONO, c["exit"].width - 6)
    say(p, c["active"].left, mid, last, look.QUIET, MONO, c["active"].width - 6)


def _counts(p: QPainter, row: Row, mid: float, folded: bool, see: See) -> None:
    """What its members do, the most urgent first; the rest under it (beside it, while the team is open)."""
    x, end = see.columns["status"].left, see.columns["exit"].left - 8.0
    if not row.counts:  # nobody is open
        words = row.text("status").strip()
        mark = words[:1] if words[:1] and not words[:1].isalnum() else ""
        if mark:
            signs.draw(p, mark, x + 5, mid, 12, HUE[row.state])
        say(p, x + (16 if mark else 0), mid, words.removeprefix(mark).strip(), HUE[row.state], STATUS, end - x - 16)
        return
    state, many = row.counts[0]
    words, below = count_words(state, many), len(row.counts) > 1 and folded
    loud = state in ("needs", "asks")
    up = (11 if loud else 9) if below else 0
    if loud:
        long = _loud(p, x, mid - up, words, state, end - x + 8) - 8 + 14
    else:
        long = say(p, x, mid - up, words, HUE[state], (9.4, RANK[state] <= RANK["working"], False), end - x) + 14
    if folded:  # open, each has a row of its own
        told = how_long(p, row.since, x + long - 9, mid - up, end)
        long += told + 5 if told else 0
    x, y = (x, mid + 11) if below else (x + long, mid)
    left = row.counts[1:]
    while left:
        (state, many), rest = left[0], left[1:]
        words, more = count_words(state, many), sum(many for _, many in left)
        after = wide(f"+{more}", COUNT) + 12 if rest else 0.0  # room to say how many are not told of
        if x + wide(words, COUNT) + after > end and x + sum(wide(count_words(*one), COUNT) + 12 for one in left) - 12 > end:
            if folded:  # open, each has a row of its own
                say(p, x, y, f"+{more}", look.QUIET, COUNT, end - x + 6)
            break
        ink = mixed(HUE[state], look.CARD, 0.25).name() if state != "idle" else look.QUIET
        x, left = x + say(p, x, y, words, ink, COUNT) + 12, rest


def _second(p: QPainter, row: Row, box: QRectF, mid: float, see: See) -> None:
    """The line under it: what it wants, asks, said or does; how it stands only the Status says."""
    second, columns = row.second, see.columns
    assert second is not None
    x, end = float(columns["title"].left), end_of(row, columns)
    if second.who:
        say(p, x, mid, second.who, HUE[row.state], SECOND_BOLD, end - x)
    if second.kind == "asks":
        x, words, room = asked(second, columns, end)
        say(p, x, mid, words, "#e2ded6", SECOND, room)
        for n, (option, button) in enumerate(answers(row, box, columns)):
            way = see.stands(second, n)
            plate(p, button, spaceacts.MAIN_ON if way in ("on", "down") else spaceacts.MAIN,
                  spaceacts.EDGE_ON if way == "down" else spaceacts.MAIN_EDGE)
            say(p, button.left() + 9, mid, option, look.QUIET if way == "off" else look.TEXT, SECOND_BOLD)
        return
    if second.wants is not None:
        at, runs, _ = allowing(second, columns, end)
        if not_a_command(second):
            say(p, at - 9 - wide(second.words, SECOND), mid, second.words, SOFT, SECOND)
        for text, mark in runs:
            at += say(p, at, mid, text, look.AMBER if mark else READ, COMMAND)
        for n, (option, button) in enumerate(answers(row, box, columns)):
            way, main = see.stands(second, n), option == ALLOW
            plate(p, button, spaceacts.MAIN_ON if way in ("on", "down") else spaceacts.MAIN if main else look.RAISED,
                  spaceacts.EDGE_ON if way == "down" else spaceacts.MAIN_EDGE if main or way == "on" else look.EDGE_STRONG)
            say(p, button.left() + 9, mid, option, look.QUIET if way == "off" else look.TEXT, SECOND_BOLD)
            x = button.right() + 12
        said = f"“{second.words}”"  # Claude's words about it: beside it, never in its place, and only where they are whole
        if second.words and not not_a_command(second) and x + wide(said, SECOND) <= end:
            say(p, x, mid, said, "#6d6e78", SECOND)
        return
    x += wide(second.who, SECOND_BOLD) + 9 if second.who else 0.0
    room = end - x
    if second.kind == "said":
        say(p, x, mid, f"“{second.words}”", SOFT, SECOND, room)
        return
    if second.words:
        long = say(p, x, mid, second.words, READ if second.kind == "needs" else SOFT, SECOND, room) + 9
        x, room = x + long, room - long
    say(p, x, mid, second.what, "#6d6e78" if second.words else look.QUIET, (8.2, False, True), room)


def hint(row: Row, box: QRectF, see: See, at: QPointF) -> tuple[str, QRect]:
    """What the pointer is told there, and for which place: who a face is, or the words that are cut."""
    columns = see.columns
    if row.kind == "team":
        for seat in strip(row, box, columns)[0]:
            if (seat.at - at).manhattanLength() < seat.r * 1.8:
                return (f"{seat.head.name}: {COUNTED[seat.head.state][0]}",
                        QRectF(seat.at.x() - seat.r, seat.at.y() - seat.r, 2 * seat.r, 2 * seat.r).toRect())
    title = columns["title"]
    if row.kind == "group" or not title.left <= at.x() < title.left + title.width:
        return "", QRect()
    first, second = lines(row, box)
    under = row.second is not None and at.y() > (first + second) / 2
    if under:
        said = row.second
        assert said is not None
        if said.wants is not None:
            return "", QRect()  # all of it is behind Look
        words = " · ".join(filter(None, (said.words, said.what)))
        if said.kind == "asks":
            _, shown, room = asked(said, columns, end_of(row, columns))
            cut = shown != words or wide(words, SECOND) > room
        else:
            cut = wide(words, SECOND) + (wide(said.who, SECOND_BOLD) + 9 if said.who else 0) > end_of(row, columns) - title.left
    elif row.kind == "team":
        return "", QRect()
    else:
        words = row.text("title")
        cut = wide(words, (10.2, True, False) if row.opened else (9.4, False, False)) > title.width - 20
    return (words, QRectF(title.left, box.top(), title.width, box.height()).toRect()) if cut else ("", QRect())


# --- its faces ----------------------------------------------------------------------------------------------


def reach_of(seat: Seat) -> tuple[float, float]:
    """How far its ring is from its middle, and how large its lines are against Space's."""
    size = seat.r / 13.0
    return faces.ring_at(seat.r, seat.head.cli, size), size * 1.05


def draw_round(p: QPainter, seat: Seat, alpha: float = 1.0) -> None:
    """What stands still round a face: its ring where that does not turn, else the track under it."""
    head = seat.head
    if not head.opened or head.state == "idle":
        return
    reach, size = reach_of(seat)
    draw = faces.track if head.state in faces.TURNING else faces.ring
    draw(p, seat.at, reach, head.state, 255 * alpha, size=size, cli=head.cli)


def draw_face(p: QPainter, seat: Seat, tint: str, now: float | None = None, *, q: Pose | None = None, awake: bool = False,
              alpha: float = 1.0, before: str = "", since: float = 99.0, sign: bool = True) -> None:
    """The face, its ring where that turns, and its sign over what it wears: what a beat draws again. now, q: the moment and
    how it holds itself then (None: it stands still). awake: a closed one that is ticked, to be opened. before: the state it
    had, since seconds ago."""
    head, at, r, full = seat.head, seat.at, seat.r, 255.0 * alpha
    if not head.opened and not awake:
        faces.closed(p, at, r, head.cli, tint, full, seen=r, lead=head.lead, key=seat.key)
        return
    state = head.state if head.opened else "waiting"
    if head.opened and state in faces.TURNING:
        reach, size = reach_of(seat)
        faces.ring(p, at, reach, state, full, now or 0.0, size, cli=head.cli)
    if not faces.head(p, at, r, head.cli, tint, state, full, lead=head.lead, seen=r, q=q, before=before,
                      part=clamp(since / 0.4), key=seat.key):
        faces.eyes(p, at, r, state, full, key=seat.key, now=now, seen=r, q=q, before=before, since=since)
    if sign and head.opened and state in ("needs", "waiting", "stopped", "aside"):
        faces.badge(p, at, r, state, seat.mark, full, reach_of(seat)[1], cli=head.cli)


def draw_faces(p: QPainter, row: Row, box: QRectF, see: See, now: float | None = None) -> None:
    """All of a row's, with what is round them."""
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    tint = see.tint(row) if row.kind != "group" else ""
    for seat in seats(row, box, see.columns):
        draw_round(p, seat)
        q = pose(seat.head.state, seat.key, now, seen=seat.r) if now is not None and seat.head.opened else None
        draw_face(p, seat, tint, now, q=q, awake=row.text("sel") == "[x]")


def draw_names(p: QPainter, box: QRectF, see: See) -> None:
    """The columns' names, over the rows."""
    p.fillRect(box, QColor(look.GROUND))
    for name, words in zip(rowwords.COLUMNS, rowwords.labels(see.live, bool(see.columns["model"].width)), strict=True):
        place = see.columns[name]
        say(p, place.left, box.center().y(), words, look.QUIET, (8.6, False, False), clamp(place.width / 6) * (place.width - 4))
