"""What two said to each other, on the space: the pointer on their link (or on a head that has just talked) has a
small note beside it: who to whom, when, the message's gist and how long it is. A click has the Preview show the
whole of it, what those two said before under it.

Nothing is read ahead: a link's messages are looked up when the pointer comes to it."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from itertools import pairwise
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QTextDocument, QTextOption
from PySide6.QtWidgets import QFrame, QSizePolicy, QTextEdit, QVBoxLayout, QWidget

from ..teams import Message
from . import look
from .panelparts import CutLabel, Face, draw_face, lines_of
from .spacemessages import EVERYONE, Names, all_said
from .teamgraph import ui_px
from .widgets import text_label

if TYPE_CHECKING:
    from ..store import DashSnapshot
    from .graphspace import Member

Pairs = tuple[tuple[str, str], ...]
TALK_CARD = "talk:"  # before two dots' keys, in what the Preview shows
GIST = 150  # a gist's letters at most
LOOKED = 2_000  # letters of a line looked at for its first sentence
SHORT = 14  # a first sentence shorter than this ('Done.') takes the next along
NOTE_WIDE, NOTE_PAD = 268.0, 9.0
FAR, STEP = 14.0, 24.0  # the note's nearest side from the pointer; between two places tried for it
MOST_OPEN = 40  # messages in the Preview
_END = re.compile(r"(?<=[.!?…])\s+(?=[^\sa-z])")
_LEADS = re.compile(r"^\s*(?:#{1,6}\s+|[-*+]\s+|>\s*|\d+[.)]\s+)+")
_CODE = re.compile(r"`{1,3}([^`]+)`{1,3}")
# Only a pair round words, with room outside it: 'tests/*.py', 'a*b*c' and '__init__' are left as they are
_STRONG = re.compile(r"(?<!\S)(\*{1,3})(?![\s*])([^*]*[^\s*])\1(?=[.,;:!?)…]*(?:\s|$))")
_UNDER = re.compile(r"(?<!\S)(__)(?!\w+__)(?=\S)(.*?\S)__(?=[.,;:!?)…]*(?:\s|$))")
_ESCAPES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b\n]*(?:\x07|\x1b\\)?|[@-Z\\^_])")
_UNSEEN = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")  # and what turns a line about
_ACCENTS = re.compile("([\u0300-\u036f]{3})[\u0300-\u036f]+")
NO_WORDS = "no words"


def clean(text: str) -> str:
    """Words as they can be shown: a terminal's colour codes out, no hidden sign, no tower of accents."""
    return _ACCENTS.sub(r"\1", _UNSEEN.sub("", _ESCAPES.sub("", text.replace("\r\n", "\n"))))


def gist(m: Message, most: int = GIST) -> str:
    """The summary its sender gave it, else its first sentence (the next one too after a very short one), cut at a word."""
    words = " ".join(clean(m.summary).split())
    if not words:
        lines = [" ".join(_UNDER.sub(r"\2", _STRONG.sub(r"\2", _CODE.sub(r"\1", _LEADS.sub("", line[:LOOKED])))).split()) for line in clean(m.text).splitlines()]
        parts = [part for line in lines if line for part in _END.split(line)]
        words = parts[0] if parts else ""
        for part in parts[1:]:
            if len(words) >= SHORT:
                break
            words += " " + part
    if len(words) <= most:
        return words
    kept = words[:most - 1]
    return (kept.rpartition(" ")[0] if " " in kept[most // 2:] else kept).rstrip(" ,;:-") + "…"


def length(m: Message) -> str:
    count = len(m.text.split())
    return f"{count:,} words" if count > 1 else "1 word" if count else NO_WORDS


def said_when(at: datetime, now: datetime) -> str:
    """'14:02 · 3m ago' today, '26 Dec 14:02' before."""
    if at.date() != now.date():
        return f"{at.day} {at:%b %H:%M}"
    since = max(0.0, now.timestamp() - at.timestamp())
    ago = "now" if since < 60 else f"{int(since // 60)}m ago" if since < 3600 else f"{int(since // 3600)}h ago"
    return f"{at:%H:%M} · {ago}"


@dataclass(frozen=True)
class Said:
    """One message between two dots, by their keys."""

    by: str
    to: str
    message: Message

    @property
    def all(self) -> bool:
        return self.message.receiver in EVERYONE


def between(snap: DashSnapshot, members: list[Member], pairs: Iterable[tuple[str, str]]) -> list[Said]:
    """What these pairs of dots said to each other, newest first; a message in both teams' lists is one."""
    names, wanted = Names(snap, members), {frozenset(ends) for ends in pairs}
    found: dict[tuple[str, str, str, int], Said] = {}
    kept: dict[tuple[str, str, str, int], str] = {}
    for team, _own, said in all_said(snap):
        times: dict[tuple[str, str, str], int] = {}
        known: dict[str, str | None] = {}
        for m in said:
            for name in (m.sender, m.receiver):
                if name not in known:
                    known[name] = names.key(team, name)
            a = known[m.sender]
            if a is None:
                continue
            to = [b for ends in wanted if a in ends for b in ends - {a} if b.split("/")[0] == team] \
                if m.receiver in EVERYONE else [known[m.receiver]]
            for b in to:
                if b is None or frozenset((a, b)) not in wanted:
                    continue
                words = (a, b, m.text)
                times[words] = times.get(words, 0) + 1
                one = (*words, times[words])
                if kept.setdefault(one, team) == team or (m.delivered and not found[one].message.delivered):
                    found[one] = Said(a, b, m)
    return sorted(found.values(), key=lambda one: one.message.at, reverse=True)


TalkOf = Callable[[Pairs], list[Said]]


@dataclass(frozen=True)
class Who:
    """An end of a talk as it is written: 'api', and 'atlas' after it where the other is in another team."""

    name: str
    colour: str
    team: str = ""
    face: Face | None = None  # None: you, or everyone


def waits_words(ends: tuple[Who, Who], at: datetime, now: datetime) -> str:
    """What the snail of a question nobody has answered means: 'tests asked lead 3m ago, no answer yet'."""
    asker, owing = (f"{who.name} ({who.team})" if who.team else who.name for who in ends)
    return f"{asker} asked {owing} {ago(at, now)} ago, no answer yet"


def ago(at: datetime, now: datetime) -> str:
    since = max(60.0, now.timestamp() - at.timestamp())
    return f"{int(since // 60)}m" if since < 3600 else f"{int(since // 3600)}h"


def pile_words(ends: tuple[Who, Who], at: datetime, now: datetime, many: int, till: datetime | None = None) -> str:
    """What the blocks beside a head mean, 'api has not read 3 messages, the first 4m ago', and its hourglass (till: when
    its limit lifts), 'docs is at its limit till 16:00, 3 messages wait'. ends: of the first of them."""
    sender, busy = ends[0].name, ends[1].name
    if till is not None:
        when = f"{till:%H:%M}" if till.timestamp() - now.timestamp() < 20 * 3600 else f"{till:%a %H:%M}"
        return f"{busy} is at its limit till {when}, " + ("1 message waits" if many == 1 else f"{many} messages wait")
    if many == 1:
        return f"{busy} has not read {f'what {sender} wrote' if sender else 'a message sent'} {ago(at, now)} ago"
    return f"{busy} has not read {many} messages, the first {ago(at, now)} ago"


def near_path(point: QPointF, spots: list[QPointF]) -> float:
    """How far a point is from a line through these."""
    best = math.inf
    for a, b in pairwise(spots):
        dx, dy = b.x() - a.x(), b.y() - a.y()
        t = max(0.0, min(1.0, ((point.x() - a.x()) * dx + (point.y() - a.y()) * dy) / max(1e-6, dx * dx + dy * dy)))
        best = min(best, math.hypot(a.x() + dx * t - point.x(), a.y() + dy * t - point.y()))
    return best


def note_spot(point: QPointF, size: tuple[float, float], sky: QRectF, taken: list[tuple[QRectF, float]]) -> QRectF:
    """Where a note of that size covers least of what is there (each with its weight), near a point, never on it, and
    inside the open sky."""
    wide, tall = size
    best, least = QRectF(point.x() + FAR, point.y() + FAR, wide, tall), math.inf
    reach = QRectF(point.x() - wide - 80, point.y() - tall - 100, 2 * wide + 160, 2 * tall + 200)
    near = [(other.left(), other.top(), other.right(), other.bottom(), weight) for other, weight in taken if other.intersects(reach)]
    for down in (*(FAR + n * STEP for n in range(4)), *(-tall - FAR - n * STEP for n in range(4)), -tall / 2):
        for along in (FAR, FAR + STEP, -wide - FAR, -wide - FAR - STEP, *(-wide / 2 + n * wide / 6 for n in range(-3, 4))):
            box = QRectF(point.x() + along, point.y() + down, wide, tall)
            box.moveLeft(max(sky.left(), min(box.left(), sky.right() - wide)))
            box.moveTop(max(sky.top(), min(box.top(), sky.bottom() - tall)))
            if box.adjusted(-6, -6, 6, 6).contains(point):
                continue
            off = math.hypot(max(box.left() - point.x(), 0.0, point.x() - box.right()), max(box.top() - point.y(), 0.0, point.y() - box.bottom()))
            cost = 22.0 * off + abs(box.center().x() - point.x())
            left, top, right, bottom = box.left(), box.top(), box.right(), box.bottom()
            for x0, y0, x1, y1, weight in near:
                if cost >= least:
                    break
                if x0 < right and left < x1 and y0 < bottom and top < y1:
                    cost += (min(right, x1) - max(left, x0)) * (min(bottom, y1) - max(top, y0)) * weight
            if cost < least:
                best, least = box, cost
    return best


def beside_team(point: QPointF, size: tuple[float, float], team: QRectF, sky: QRectF, taken: list[tuple[QRectF, float]]) -> QRectF | None:
    """Where a note of that size stands beside a crowded team, off all of its faces, as near the point as may be; None: no
    room there."""
    wide, tall = size
    x, y = max(team.left(), min(point.x() - wide / 2, team.right() - wide)), max(team.top(), min(point.y() - tall / 2, team.bottom() - tall))
    ways = [(left, y + down) for left in (team.left() - wide - 8, team.right() + 8) for down in (0, -60, 60, -120, 120, -180, 180)]
    ways += [(x + along, top) for top in (team.top() - tall - 8, team.bottom() + 8) for along in (0, -80, 80, -160, 160)]
    best, least = None, math.inf
    for left, top in ways:
        box = QRectF(left, top, wide, tall)
        if not sky.contains(box) or box.intersects(team):
            continue
        cost = math.dist((box.center().x(), box.center().y()), (point.x(), point.y()))
        for other, weight in taken:
            hit = box.intersected(other)
            cost += 0.0 if hit.isEmpty() else hit.width() * hit.height() * weight
        if cost < least:
            best, least = box, cost
    return best


class TalkNote(QWidget):
    """The note: it takes no click and no key, and goes with the pointer's leaving."""

    def __init__(self, over: QWidget) -> None:
        super().__init__(over)
        self.setObjectName("space-talk-note")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.ends: tuple[Who, Who] | None = None
        self.when = self.foot = ""
        self.click = True
        self.lines: list[str] = []
        self.waits: list[str] = []  # over a snail or blocks: what it means, in place of who to whom
        self.hide()

    def tell(self, one: Said, ends: tuple[Who, Who], count: int, now: datetime, *, click: bool = True,
             waits: str = "", place: str = "") -> tuple[float, float]:
        """What it says; the size it needs. waits: what the snail or the blocks it is about mean. place: which of
        several it is, 'the last of 4' unless told."""
        m = one.message
        self.ends, self.click = ends, click and bool(m.text.split())
        self.when = said_when(m.at, now)
        self.lines = lines_of(gist(m), ui_px(12), NOTE_WIDE - 2 * NOTE_PAD, 3)[0]
        self.waits = lines_of(waits, ui_px(12, True), NOTE_WIDE - 2 * NOTE_PAD, 2)[0] if waits else []
        parts = [length(m), "" if m.delivered or place else "not read yet", place or (f"the last of {count}" if count > 1 and not waits else "")]
        self.foot = " · ".join(part for part in parts if part)
        self.update()
        return NOTE_WIDE, 2 * NOTE_PAD + 2.0 + 16.0 * (max(1, len(self.waits)) + len(self.lines)) + 17.0

    def said(self) -> str:
        """All of it as words, for the tests."""
        if self.ends is None:
            return ""
        a, b = (f"{who.name} ({who.team})" if who.team else who.name for who in self.ends)
        return "\n".join([" ".join(self.waits) or f"{a} → {b}  {self.when}", *self.lines, self.foot])

    def paintEvent(self, event) -> None:
        if self.ends is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#34343d"), 1.0))
        p.setBrush(look.qcolor(look.CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS, look.RADIUS)
        left, right, y = NOTE_PAD, self.width() - NOTE_PAD, NOTE_PAD
        if self.waits:
            p.setFont(ui_px(12, True))
            p.setPen(look.qcolor(look.TEXT))
            for line in self.waits:
                p.drawText(QRectF(left, y, right - left + 2, 16), Qt.AlignmentFlag.AlignVCenter, line)
                y += 16.0
            y += 4.0
        else:
            p.setFont(ui_px(11))
            small = QFontMetricsF(p.font())
            across = small.horizontalAdvance(self.when)
            p.setPen(look.qcolor(look.MUTED))
            p.drawText(QRectF(right - across, y, across + 1, 15), Qt.AlignmentFlag.AlignVCenter, self.when)
            room = right - left - across - 10.0
            draw_ends(p, QRectF(left, y, room, 15), self.ends)
            y += 20.0
        p.setFont(ui_px(12))
        p.setPen(look.qcolor(look.TEXT))
        for line in self.lines:
            p.drawText(QRectF(left, y, right - left + 2, 16), Qt.AlignmentFlag.AlignVCenter, line)
            y += 16.0
        y += 3.0
        p.setFont(ui_px(11))
        p.setPen(look.qcolor(look.MUTED))
        p.drawText(QRectF(left, y, right - left, 14), Qt.AlignmentFlag.AlignVCenter, self.foot)
        if not self.click:
            return
        p.setPen(look.qcolor(look.TEXT))
        p.drawText(QRectF(left, y, right - left, 14), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight), "Click to read it")


def draw_ends(p: QPainter, box: QRectF, ends: tuple[Who, Who]) -> None:
    """'api → tests' in their colours, cut where there is no room for both."""
    bold, plain = ui_px(12, True), ui_px(11)
    b, s = QFontMetricsF(bold), QFontMetricsF(plain)
    arrow = s.horizontalAdvance(" → ") + 3.0
    whole = [18.0 * bool(who.face) + b.horizontalAdvance(who.name) + (s.horizontalAdvance(f" {who.team}") if who.team else 0.0) for who in ends]
    room = box.width() - arrow
    if sum(whole) > room:  # the shorter one whole where it can be
        half = room / 2
        whole = [min(w, max(half, room - other)) for w, other in zip(whole, reversed(whole), strict=True)]
    x = box.left()
    for k, (who, wide) in enumerate(zip(ends, whole, strict=True)):
        if who.face is not None:
            draw_face(p, who.face, QPointF(x + 7.0, box.center().y()), 7.0, ring=False, badge=False)
            x, wide = x + 18.0, wide - 18.0
        p.setFont(bold)
        p.setPen(look.qcolor(who.colour))
        name = b.elidedText(who.name, Qt.TextElideMode.ElideRight, wide + 0.5)
        p.drawText(QRectF(x, box.top(), wide + 2, box.height()), Qt.AlignmentFlag.AlignVCenter, name)
        told = b.horizontalAdvance(name)
        if who.team and wide - told > 16:
            p.setFont(plain)
            p.setPen(look.qcolor(look.MUTED))
            p.drawText(QRectF(x + told, box.top(), wide - told + 1, box.height()), Qt.AlignmentFlag.AlignVCenter,
                       s.elidedText(f" {who.team}", Qt.TextElideMode.ElideRight, wide - told + 0.5))
        x += wide
        if not k:
            p.setFont(plain)
            p.setPen(look.qcolor(look.MUTED))
            p.drawText(QRectF(x, box.top(), arrow + 1, box.height()), Qt.AlignmentFlag.AlignVCenter, " → ")
            x += arrow


# --- in the Preview --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Line:
    """A message as the Preview's talk has it."""

    key: str  # which it is: the same words may be said twice
    face: Face | None  # None: you
    ends: tuple[Who, Who]
    when: str
    more: str  # '412 words · not read yet'
    gist: str
    whole: str

    def told(self) -> tuple:
        return self.key, self.ends, self.more, self.whole


class Whole(QTextEdit):
    """All of a message's words, to read, mark and copy: as high as they are, a word wider than the panel broken where
    it must be."""

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setAcceptRichText(False)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFont(look.ui_font(9.4))
        self.setStyleSheet(f"QTextEdit {{ color: {look.TEXT}; background: transparent; border: none; padding: 0; }}")
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.document().setDocumentMargin(0)
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.high: tuple[int, int] = (0, 0)  # for that width, so high

    def say(self, words: str) -> None:
        self.high = (0, 0)
        self.setPlainText(words)
        self.setVisible(bool(words))
        self.updateGeometry()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        if self.high[0] != width:
            laid = QTextDocument(self.toPlainText())
            laid.setDefaultFont(self.font())
            laid.setDocumentMargin(0)
            option = QTextOption()
            option.setWrapMode(self.wordWrapMode())
            laid.setDefaultTextOption(option)
            laid.setTextWidth(width)
            self.high = width, math.ceil(laid.size().height())
        return self.high[1]

    def sizeHint(self) -> QSize:
        width = self.width() if self.width() > 60 else 320
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:
        return QSize(40, 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.updateGeometry()

    def wheelEvent(self, event) -> None:
        event.ignore()  # the panel scrolls, not the words in it


class OneSaid(QWidget):
    """One message: its sender's face, who to whom and when, its gist, or opened all of its words. A click opens or folds it."""

    toggled = Signal()

    def __init__(self, line: Line, opened: bool) -> None:
        super().__init__()
        self.line, self.opened = line, opened
        self.pressed: QPointF | None = None
        box = QVBoxLayout(self)
        box.setContentsMargins(26, 22, 0, 10)
        box.setSpacing(3)
        self.gist = CutLabel(look.ui_font(9.4), look.TEXT if opened else look.MUTED, most=2)
        self.whole = Whole()
        self.gist.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        box.addWidget(self.gist)
        box.addWidget(self.whole)
        self.more = text_label("", look.MUTED, 8.4)
        self.more.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.more.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        box.addWidget(self.more)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open(opened)

    def open(self, on: bool) -> None:
        self.opened = on
        whole = self.line.whole
        self.whole.say(whole if on else "")
        self.gist.say("" if on else self.line.gist or NO_WORDS)
        self.more.setText(self.line.more + ("" if on or not whole or " ".join(whole.split()) == self.line.gist else " · all of it"))
        self.update()

    def mousePressEvent(self, event) -> None:
        self.pressed = event.position() if event.button() == Qt.MouseButton.LeftButton else None

    def mouseReleaseEvent(self, event) -> None:
        if self.pressed is not None and (event.position() - self.pressed).manhattanLength() < 4:
            self.open(not self.opened)
            self.toggled.emit()
        self.pressed = None

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.line.face is not None:
            draw_face(p, self.line.face, QPointF(9.5, 11.0), 8.5, ring=False, badge=False)
        else:  # you, as the dot you are in the space
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(look.qcolor(look.TEXT))
            p.drawEllipse(QPointF(9.5, 11.0), 5.0, 5.0)
        p.setFont(ui_px(11))
        wide = QFontMetricsF(p.font()).horizontalAdvance(self.line.when)
        p.setPen(look.qcolor(look.MUTED))
        p.drawText(QRectF(self.width() - wide - 1, 3, wide + 1, 16), Qt.AlignmentFlag.AlignVCenter, self.line.when)
        draw_ends(p, QRectF(26, 3, self.width() - wide - 36, 16), self.line.ends)
        p.end()


class TalkList(QWidget):
    """What two said to each other, newest first and that one opened, the rest by their gists."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[Line] = []
        self.whose = ""
        self.made: list[OneSaid] = []
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 8, 0, 0)
        self.column.setSpacing(0)
        self.heading = text_label("", look.MUTED, 7.6, bold=True, mono=True)
        self.heading.setContentsMargins(0, 0, 0, 7)
        self.column.addWidget(self.heading)
        self.column.addStretch(1)

    def set(self, whose: str, lines: list[Line], count: int) -> None:
        if (whose, lines) == (self.whose, self.lines):
            return
        if whose == self.whose and [line.told() for line in lines] == [line.told() for line in self.lines]:
            self.lines = list(lines)  # only the time went on, or a face changed: words marked with the mouse stay marked
            for made, line in zip(self.made, lines, strict=True):
                made.line = line
                made.update()
            return
        opened = {made.line.key for made in self.made if made.opened} if whose == self.whose else set()
        if whose != self.whose and lines:
            opened = {lines[0].key}
        self.whose, self.lines = whose, list(lines)
        for made in self.made:
            self.column.removeWidget(made)
            made.hide()
            made.deleteLater()
        self.made = [OneSaid(line, line.key in opened) for line in lines]
        for made in self.made:
            self.column.insertWidget(self.column.count() - 1, made)
        self.heading.setText("MESSAGES" + (f"  ·  {len(lines)} of {count}" if count > len(lines) else f"  ·  {count}" if count else ""))

    def plain(self) -> str:
        out = [self.heading.text()]
        for made in self.made:
            a, b = (who.name for who in made.line.ends)
            out.append(f"{made.line.when}  {a} → {b}  {made.line.whole if made.opened else made.line.gist}  {made.more.text()}")
        return "\n".join(out)


def key_of_talk(pairs: Iterable[tuple[str, str]]) -> str:
    return TALK_CARD + json.dumps(sorted(pairs), ensure_ascii=False)


def pairs_of_talk(key: str) -> Pairs:
    return tuple((str(a), str(b)) for a, b in json.loads(key[len(TALK_CARD):]))


__all__ = ["TALK_CARD", "Line", "Said", "TalkList", "TalkNote", "TalkOf", "Who", "between", "gist", "key_of_talk", "length", "near_path",
           "note_spot", "pairs_of_talk", "said_when"]
