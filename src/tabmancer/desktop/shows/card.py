"""The card: every week is a collector's card. Bit brings it, it turns over, you go into its picture, its strengths fill
in, it is held against last week's, and it goes into the album beside the weeks before. A month's four weeks are laid
beside it instead.

What a card shows is a Past (wrapstory.py), this week's as the album will keep it: one drawing for every card there is.
Its colour is the team's or the project's that did most; the five squares measure a week against your own other weeks,
never against anyone else. What is not known, or did not happen, has no row and no scene."""

from __future__ import annotations

import functools
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QPen, QTransform

from ...tokens import human
from ...wrapstory import DAYS, MONTH, MONTHS, Past, Step, Story, clock, varied
from ...wraptell import past
from .. import faces
from ..bitacts import eyes, hang, reach, up
from ..bitfine import Fine
from . import cardpics
from .cardkit import (
    CREAM,
    INK,
    ROSE,
    Who,
    arc,
    bit,
    blend,
    box,
    cheer,
    dangling,
    ease,
    face,
    held,
    leap,
    lines,
    mix,
    out,
    over,
    part,
    pix,
    puffs,
    said_wide,
    say,
    slid,
    stand,
    stepped,
    tone,
    toward,
    walk,
    wide,
)

W, H = 500, 700  # a card
PICTURE = QRectF(28, 74, 444, 249.75)  # as wide to as high as the stage, so that it can fill it
WINE, TABLE_TOP, TABLE_LOW, EDGE = "#5a2036", "#7c3a4e", "#431728", "#975062"
K, FLOOR, AT = 0.72, 628.0, 930.0  # a card's size on the table, where it stands and where on it
SEAT = 694.0, 640.0  # Bit's place beside it
LANDS = 1.0  # when in its scene a strength's number is in its row
SHOWN = 12  # cards in the open album
CELL_W, CELL_H = 158.0, 158 * H / W


# --- a card -------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Look:
    """What a card's front shows."""

    past: Past
    rows: tuple[tuple[str, str, int], ...]  # a strength, its number, how many of its five squares (0: none are drawn)
    dates: str
    foot: str
    more: int = 0  # sessions there was no room for
    who: tuple[Who, ...] = ()


ROWS: tuple[tuple[str, Callable[[Past], float]], ...] = (
    ("At work", lambda one: one.seconds if one.seconds >= 60 else 0),
    ("Side by side", lambda one: one.at_once if one.at_once > 1 else 0),
    ("Talk", lambda one: one.between or 0),
    ("Long haul", lambda one: one.longest if one.longest >= 60 else 0),
)


def look_of(one: Past, among: tuple[Past, ...], days: int = 7, more: int = 0) -> Look:
    """among: the weeks its squares are measured against."""
    rows = []
    for name, of in ROWS:
        if value := of(one):
            most = max((of(other) for other in among), default=0)
            text = clock(value) if name in ("At work", "Long haul") else f"{round(value):,}"
            rows.append((name, text, max(1, math.ceil(5 * value / max(most, value) - 1e-9)) if most else 0))
    who = tuple(Who(cli, tint, lead, f"{one.number}:{k}") for k, (cli, tint, lead) in enumerate(one.faces))
    return Look(one, tuple(rows), between(one.last - timedelta(days=days - 1), one.last), f"No.{one.number}", more, who)


def awake(who: tuple[Who, ...]) -> float:
    """A moment at which none of them blinks, for a picture that stands still."""
    return next((t / 10 for t in range(4, 90) if all(faces.openness(one.key, t / 10) == 1 for one in who)), 0.4)


def between(a: date, b: date) -> str:
    """18 – 24 Dec 2026"""
    start = f"{a.day}" if a.month == b.month else f"{a.day} {MONTHS[a.month - 1]}"
    return f"{start} – {b.day} {MONTHS[b.month - 1]} {b.year}"


def front(p: QPainter, look: Look, now: float, scene: float = 1e3, filled: tuple[int, ...] | None = None, lit: tuple[int, float] = (-1, 0.0)) -> None:
    """At (0, 0), W x H. scene: how far its picture has played. filled: the squares there of each strength, 0: not its
    number yet either (None: all). lit: the row that is being told, and how much of its light is on."""
    one = look.past
    tint = one.tint
    deep, soft, line = blend(tint, "#0d1a26", 0.62), blend(tint, CREAM, 0.80), blend(tint, CREAM, 0.5)
    p.setPen(Qt.PenStyle.NoPen)
    p.fillPath(stepped(0, 0, W, H, 5), tone(CREAM))
    p.fillPath(stepped(14, 14, W - 28, H - 28, 4), tone(tint))
    power = human(one.tokens)
    pix(p, W - 30, 23, power, 4, INK, "r")
    say(p, W - 31, 67, "tokens", 18, INK, "r")
    pix(p, 30, 33, one.title, 3, INK, most=W - 78 - wide(power, 4))
    box(p, PICTURE.x() - 4, PICTURE.y() - 4, PICTURE.width() + 8, PICTURE.height() + 8, INK)
    picture(p, one.title, scene, now, look.who, PICTURE)
    say(p, W / 2, 355, one.why, 25, INK, "c", most=444)
    high = 200 if look.who else 278
    p.fillPath(stepped(28, 370, 444, high, 4), soft)
    if look.rows:
        apart = _apart(look)
        for k, (name, text, squares) in enumerate(look.rows):
            y, on = row_at(look, k), 5 if filled is None else filled[k]
            if k == lit[0] and lit[1] > 0:
                box(p, 32, y - apart / 2 + 1, 436, apart - 2, blend(soft, blend(tint, "#ffffff", 0.35), 0.75 * lit[1]))
            if k:
                box(p, 44, y - apart / 2 - 1, 412, 2, line)
            say(p, 46, y + 8, name, 25, INK, most=(306 if squares else 446) - wide(text, 3) - 46)
            if on:
                pix(p, 312 if squares else 452, y - 10, text, 3, INK, "r")
            for i in range(5 if squares else 0):
                box(p, 332 + i * 25, y - 10, 20, 20, deep if i < min(squares, on) else line)
    else:
        say(p, W / 2, 370 + high / 2 - 6, "Its tokens are all", 21, INK, "c")
        say(p, W / 2, 370 + high / 2 + 24, "that was kept of it" if one.tokens else "there is to tell", 21, INK, "c")
    if look.who:
        p.fillPath(stepped(28, 582, 444, 66, 4), soft)
        more = f"+{look.more}" if look.more else ""
        apart = min(66.0, (392 - (wide(more, 3) if more else 22)) / len(look.who))  # their row, and how many more
        left = W / 2 - ((len(look.who) - 1) * apart + (wide(more, 3) + 34 if more else 0)) / 2
        for k, who in enumerate(look.who):
            face(p, left + k * apart, 618, 22, who, now)
        if more:
            pix(p, left + (len(look.who) - 1) * apart + 34, 605, more, 3, INK)
    say(p, 32, 673, look.dates, 20, INK)
    pix(p, W - 30, 657, look.foot, 3, INK, "r")
    left, right = 32 + said_wide(look.dates, 20), W - 30 - wide(look.foot, 3)
    say(p, (left + right) / 2, 673, "tabmancer", 20, INK, "c", most=right - left - 16)


def _apart(look: Look) -> int:
    return 46 if len(look.rows) == 4 else 58


def row_at(look: Look, k: int) -> float:
    """How far down a card its k-th strength stands."""
    return 370 + ((200 if look.who else 278) - _apart(look) * len(look.rows)) / 2 + (k + 0.5) * _apart(look)


def picture(p: QPainter, title: str, t: float, now: float, who: tuple[Who, ...], rect: QRectF) -> None:
    scene = cardpics.of(title)
    with held(p):
        p.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        p.translate(rect.topLeft())
        p.scale(rect.width() / 1280, rect.height() / 720)
        scene.draw(p, min(t, scene.long), now, who)


def rear(p: QPainter, number: str, words: str, now: float) -> None:
    """Its back: faces of every kind, and between them which week it is."""
    p.setPen(Qt.PenStyle.NoPen)
    p.fillPath(stepped(0, 0, W, H, 5), tone(CREAM))
    p.fillPath(stepped(14, 14, W - 28, H - 28, 4), tone("#273a66"))
    tints = ("#4db6a8", "#e9c46a", "#d48fc0", "#a08ce0", "#4fc3f7", "#9cc05a")
    for j in range(9):
        for i in range(6):
            if not (3 <= j <= 5 and 1 <= i <= 4):
                who = Who(("claude", "agy", "codex")[(i + j) % 3], tints[(i + j * 2) % 6], (i + j) % 5 == 0, f"r{i}{j}")
                face(p, 62 + i * 75, 66 + j * 71, 24, who, now)
    p.fillPath(stepped(104, 246, 292, 208, 5), tone(CREAM))
    pix(p, 250, 286, "tabmancer", 4, INK, "c")
    pix(p, 250, 338, number, 6, "#273a66", "c", most=260)
    say(p, 250, 424, words, 24, INK, "c")


def plain(p: QPainter, step: Step, now: float) -> None:
    """A week the album has no card of: its dates, its tokens and whose work it was."""
    tint = step.parts[0][0] if step.parts else "#8fa8c8"
    p.setPen(Qt.PenStyle.NoPen)
    p.fillPath(stepped(0, 0, W, H, 5), tone(CREAM))
    p.fillPath(stepped(14, 14, W - 28, H - 28, 4), tone(tint))
    say(p, W / 2, 70, between(step.first, step.last)[:-5], 40, INK, "c", most=430)
    box(p, 34, 100, W - 68, 380, INK)
    left = 38.0
    for colour, share in step.parts or ((tint, 1.0),):  # as wide as its share
        across = (W - 76) * share
        box(p, left, 104, across, 372, blend(colour, CREAM, 0.25))
        for k in range(int(across / 32) + 1):
            for j in range(12):
                if (k + j) % 2 == 0 and left + k * 32 + 14 < left + across:
                    box(p, left + k * 32, 104 + j * 31, 14, 14, colour)
        left += across
    pix(p, W / 2, 530, human(step.tokens), 13, INK, "c", most=420)
    say(p, W / 2, 662, "tokens", 34, INK, "c")


# --- the room --------------------------------------------------------------------------------------------------------

@functools.lru_cache(8)
def _specks(x: float, y: float, w: float, table: float) -> QPainterPath:
    path = QPainterPath()
    for j in range(math.floor(y / 48), math.ceil(table / 48)):
        for i in range(math.floor(x / 64), math.ceil((x + w) / 64)):
            a, b = i * 64 + 32 * (j % 2), j * 48 + 6
            path.addRect(a, b - 4, 4, 12)
            path.addRect(a - 4, b, 4, 4)
            path.addRect(a + 4, b, 4, 4)
    return path


@dataclass(frozen=True)
class Light:
    """What comes in by the window: how the wall looks in it, and where its panes lie on the wall."""

    wall: str
    tint: str
    much: float
    x: float
    slant: float  # how far a pane leans, to the right as it goes down
    y: float


EVENING = Light(WINE, "#ffb27a", 0.10, 300, 0.45, 60)
LIGHTS = {"At work": Light("#6c2f42", "#ffe6b8", 0.17, 180, 0.15, 40),  # noon, sunset, the moon, the next morning
          "Side by side": Light("#74343a", "#ff9a55", 0.24, -40, 0.95, 130),
          "Talk": Light("#372347", "#a9bcff", 0.15, 420, -0.35, 30),
          "Long haul": Light("#5d2f58", "#ffb9c6", 0.20, 520, -0.95, 90)}
PANE, STEP = (150, 154), 14
WORDS = 312.0  # how far down the wall they go


def lit_by(a: Light, b: Light, u: float) -> Light:
    if a == b or u <= 0:
        return a
    return Light(blend(a.wall, b.wall, u).name(), blend(a.tint, b.tint, u).name(),
                 *(mix(getattr(a, name), getattr(b, name), u) for name in ("much", "x", "slant", "y")))


def wall(p: QPainter, x: float, y: float, w: float, h: float, table: float, light: Light = EVENING) -> None:
    """Wallpaper down to the table, from (x, y) on, and on it what light there is."""
    box(p, x, y, w, table - y, light.wall)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.fillPath(_specks(x, y, w, table), blend(light.wall, "#ffffff", 0.055))
    for row in range(3):
        for j in range(PANE[1] // STEP):
            down = row * (PANE[1] + STEP) + j * STEP
            if light.y + down > table - 100:  # as far as the panels
                break
            # The words of a scene stand high on the wall: behind them there is only a hint of it.
            shines = tone(light.tint, 255 * light.much * mix(0.3, 1.0, part(light.y + down, WORDS, WORDS + 5 * STEP)))
            for pane in range(2):
                box(p, light.x + round(light.slant * down / STEP) * STEP + pane * (PANE[0] + STEP), light.y + down, PANE[0], STEP, shines)
    low = table - 92  # panels under it
    box(p, x, low, w, table - low, blend(light.wall, INK, 0.22))
    box(p, x, low, w, 6, blend(light.wall, "#ffffff", 0.13))
    for k in range(math.floor(x / 128), math.ceil((x + w) / 128)):
        box(p, k * 128 + 14, low + 20, 100, 58, blend(light.wall, INK, 0.31))
        box(p, k * 128 + 14, low + 74, 100, 4, blend(light.wall, "#ffffff", 0.07))
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    box(p, x, table, w, y + h - table, blend(TABLE_TOP, light.wall, 0.28))
    box(p, x, table, w, 4, blend(EDGE, light.wall, 0.2))


def room(p: QPainter, light: Light = EVENING) -> None:
    wall(p, -640, -384, 2560, 1500, FLOOR - 14, light)
    box(p, -640, FLOOR + 34, 2560, 600, blend(TABLE_LOW, light.wall, 0.15))


def shade(p: QPainter, x: float, w: float) -> None:
    box(p, x - w / 2 + 6, FLOOR - 4, w, 8, tone(INK, 110))


def onto(p: QPainter, x: float, y: float, s: float, flip: float = 1.0, turn: float = 0.0, tall: float = 1.0) -> None:
    """The painter to where a card stands, the middle of its lower edge at (x, y)."""
    p.translate(x, y)
    p.rotate(turn)
    p.scale(s * max(0.012, abs(flip)), s * tall)
    p.translate(-W / 2, -H)


View = tuple[float, float, float]  # how near, and the point in the middle
FAR: View = (1.0, 640.0, 360.0)
NEAR: View = (1.18, 646.0, 348.0)
INSIDE: View = (1280 / (PICTURE.width() * K), AT + (PICTURE.center().x() - W / 2) * K,
                FLOOR + (PICTURE.center().y() - H) * K)


def _on_the_way(a: View, b: View, u: float) -> View:
    if a[0] == b[0]:
        return a
    near = math.exp(mix(math.log(a[0]), math.log(b[0]), u))
    v = (1 / a[0] - 1 / near) / (1 / a[0] - 1 / b[0])
    return near, mix(a[1], b[1], v), mix(a[2], b[2], v)


# --- the show --------------------------------------------------------------------------------------------------------

def fact(why: str) -> tuple[str, str]:
    """The number a title was earned with, and the rest of the sentence: "20", "sessions at work at once"."""
    if found := re.fullmatch(r"([\d.,]+[KMBT%]?) (.+)", why):
        return found[1], found[2]
    if found := re.fullmatch(r"(.+) for (\d+h \d\dm|\d+m)(.*)", why):
        return found[2], found[1][0].lower() + found[1][1:] + found[3]
    return "", why


def _part_of(number: str, share: float) -> str:
    """A number on its way up; one that is no plain number is there at once."""
    if share >= 1 or not re.fullmatch(r"[\d,]+%?", number):
        return number
    return f"{round(int(number.strip('%').replace(',', '')) * share):,}{'%' if number.endswith('%') else ''}"


@dataclass(frozen=True)
class Strength:
    name: str
    number: Callable[[float], str]  # with how much of it is counted
    what: str
    more: str
    draw: Callable[[QPainter, float, float], None]


TOLD = {"The Conductor": "Side by side", "The Go-Between": "Talk", "The Marathoner": "Long haul"}  # by the picture


class Card:
    stops: tuple[float, ...]

    def __init__(self, story: Story) -> None:
        self.story = story
        self.month = story.period == MONTH
        kept = past(story)
        among = () if self.month else story.album
        faces_ = len(kept.faces)
        self.look = look_of(kept, among, 28 if self.month else 7, max(0, story.sessions - faces_) if faces_ == 6 else 0)
        if self.month:
            self.look = replace(self.look, foot="Month")
        self.who = tuple(Who(f.cli, f.tint, f.lead, f.key or f"{k}") for k, f in enumerate(story.cast))
        self.weeks = (*story.album, kept)[-SHOWN:]
        self.looks = {one.number: look_of(one, self.weeks) for one in self.weeks[:-1]}
        last = story.album[-1] if story.album and not self.month else None
        rival = last is not None and last.last == story.first - timedelta(days=1) and last.tokens and kept.tokens
        self.rival = look_of(last, (*story.album, kept)) if rival else None
        self.big, self.rest = fact(story.why)
        self.scene = cardpics.of(story.title)
        self.picture_who = self._picture_who()
        self.strengths = self._strengths()
        self._small: dict[tuple[int, int], QImage] = {}
        # When each scene begins, and where it has said its word.
        stops = [2.9]
        self.turn_at = stops[-1]
        stops.append(self.turn_at + 1.85)
        self.in_at = stops[-1]
        self.scene_at = self.in_at + 0.6
        stops.append(self.scene_at + self.scene.long)
        self.out_at = stops[-1]
        self.strength_at = []
        for k in range(len(self.strengths)):
            self.strength_at.append(stops[-1] + (0.75 if k == 0 else 0.12))
            stops.append(self.strength_at[-1] + 1.55)
        self.duel_at = self.end_at = stops[-1] if self.strengths else self.out_at + 0.8
        if self.rival is not None:
            self.end_at = self.duel_at + 2.6
            stops.append(self.end_at)
        stops.append(self.end_at + (2.7 if self.month else 3.1))
        self.stops = tuple(stops)

    def _picture_who(self) -> tuple[Who, ...]:
        """Whom the title is about first, then the rest, a colour after another."""
        story, first, rest = self.story, (), self.who
        if story.title == "The Comeback Kid":
            rest = tuple(who for who, one in zip(self.who, story.cast, strict=True) if one.back)
        elif story.title == "The Marathoner" and story.longest_by is not None:
            first = (story.longest_by,)
        elif story.title == "The Go-Between" and story.pair is not None:
            first = story.pair[:2]
        rest = tuple(who for who in rest if who not in [self.who[k] for k in first])
        return (*(self.who[k] for k in first), *varied(rest, len(rest)))

    # -- its strengths ----------------------------------------------------------------------------------------------

    def _strengths(self) -> list[Strength]:
        story, out_ = self.story, []
        shown = {name for name, _, _ in self.look.rows} - {TOLD.get(story.title)}
        if "At work" in shown:
            busiest = max(story.steps, key=lambda step: step.seconds)
            much = sum(1 for step in story.steps if step.seconds) > 1
            when = f"in the week of {busiest.short}" if self.month else f"on {DAYS[busiest.first.weekday()]}"
            other = "in any other" if self.month else "on any other day"
            out_.append(Strength("At work", lambda c: clock(story.seconds * c) if c < 1 else clock(story.seconds), "at work",
                                 f"More {when} than {other}" if much else f"All of it {when}", self._at_work))
        if "Side by side" in shown:
            at = story.at_once_at
            when = "All at the same time"
            if at is not None:
                day = f"{at.day} {MONTHS[at.month - 1]}" if self.month else DAYS[at.weekday()]
                when = f"{day}, {at:%H:%M}: all of them at once"
            out_.append(Strength("Side by side", lambda c: f"{max(1, round(story.at_once * c))}", "side by side", when,
                                 self._side_by_side))
        if "Talk" in shown and self.who:
            more = ""
            if story.pair is not None:
                a, b = (story.called(story.cast[k]) for k in story.pair[:2])
                whom = f"{a} and {b}" if a and b and len(a + b) <= 32 else "these two"  # longer, it would be too small to read
                more = f"{story.pair[2]:,} of them between {whom}"
            out_.append(Strength("Talk", lambda c: f"{round(story.between * c):,}",
                                 "message between sessions" if story.between == 1 else "messages between sessions", more,
                                 self._talk))
        if "Long haul" in shown and story.sessions > 1:
            name = story.called(story.cast[story.longest_by]) if story.longest_by is not None else ""
            out_.append(Strength("Long haul", lambda c: clock(story.longest * c) if c < 1 else clock(story.longest),
                                 "without a long pause", f"{name} just kept going" if name else "One of them just kept going",
                                 self._long_haul))
        return out_

    def _at_work(self, p: QPainter, u: float, now: float) -> None:
        """They sit at their screens, and what they do flies up and makes the days."""
        steps, crew = self.story.steps, varied(self.who, 4)
        best, apart = max(1.0, *(step.seconds for step in steps)), 624 / len(steps)
        across, busiest = min(64.0, 0.72 * apart), max(range(len(steps)), key=lambda k: steps[k].seconds)
        r = 66
        seats = [62 + 78 + k * 156 for k in range(len(crew))]
        for k, step in enumerate(steps):
            x, tint = 62 + (k + 0.5) * apart, step.parts[0][0] if step.parts else CREAM
            say(p, x, 470, step.short, 22, CREAM if k == busiest else ROSE, "c", most=apart - 6)
            box(p, x - across / 2, 440, across, 4, tone(CREAM, 60))
            for j in range(max(1, round(6 * step.seconds / best)) if step.seconds else 0):
                v = ease(part(u, 0.1 + 0.03 * k + 0.09 * j, 0.42 + 0.03 * k + 0.09 * j))
                if v <= 0:
                    continue
                y, colour = 440 - (j + 1) * 17, blend(tint, CREAM, 0.45 if k == busiest else 0.1)
                if v >= 1 or not seats:
                    box(p, x - across / 2, y, across, 14, colour)
                else:
                    s = mix(10, 16, v)
                    box(p, mix(seats[(k + j) % len(seats)], x, v) - s / 2, mix(620, y, v) - 40 * arc(v), s, s, colour)
        for k, (x, who) in enumerate(zip(seats, crew, strict=True)):
            v = over(part(u, 0.06 * k, 0.06 * k + 0.34))
            if v <= 0:
                continue
            types = math.sin(now * 11 + k * 2.1) * (math.sin(now * 1.3 + k * 1.7) > -0.5)  # and a pause to think
            face(p, x, 596 + 2.5 * types, r * v, who, now, gaze=(0.25 * math.sin(now * 2.3 + k), 0.55))
            with held(p):
                p.translate(x, 692)
                p.scale(v, v)
                p.fillPath(stepped(-56, -62, 112, 56, 4), tone(blend(INK, who.tint, 0.18)))  # its screen, from behind
                p.fillPath(stepped(-50, -56, 100, 44, 4), tone(blend(INK, who.tint, 0.32)))
                box(p, -8, -42, 16, 16, blend(who.tint, CREAM, 0.35 + 0.25 * types))
                box(p, -66, -8, 132, 10, blend(INK, who.tint, 0.45))
            for lane in range(2):  # it goes on
                turn, w = divmod(now * 0.8 + k * 0.37 + lane / 2, 1.0)
                s = 9 * min(1.0, 5 * w, 3 * (1 - w)) * ease(part(u, 1.0, 1.4))
                box(p, x + (64 + 8 * math.sin(turn * 2.4 + k)) * (1 if lane else -1) - s / 2, 628 - 74 * w - s / 2, s, s, blend(who.tint, CREAM, 0.4))

    def _side_by_side(self, p: QPainter, u: float, now: float) -> None:
        """As many faces as there were at once, as for a photograph: the back ones first, and higher."""
        there = varied(self.who, self.story.at_once)
        n = len(there)
        if n <= 4:  # one row, every second one a step back
            r, places = 84, [(62 + 92 + i * (0 if n < 2 else min(196.0, 470 / (n - 1))), 690 - 84 - 50 * (i % 2)) for i in range(n)]
        else:
            across = math.ceil(n / 2) if n <= 10 else 7 if n <= 21 else 9
            r, apart = (62, 122) if n <= 10 else (44, 88) if n <= 21 else (33, 67)
            places = [(62 + r + 10 + i % across * apart + (apart / 2 if i // across % 2 else 0), 690 - r - i // across * r * 1.62) for i in range(n)]
        for k in sorted(range(n), key=lambda k: places[k][1]):
            (x, y), v = places[k], u - 0.6 * k / n
            if v <= 0:
                continue
            hop = 0.16 * r * abs(math.sin(now * 2.2 + k * 0.9)) * ease((v - 0.4) / 0.4)
            drop = max(0.0, 1 - v / 0.26)
            face(p, x, y - hop - 330 * (1 - (1 - drop) ** 2), r, there[k], now, glad=1.0 if k % 3 == 1 else 0.0,
                 gaze=(0, -0.2) if k % 3 == 1 else (0, 0))

    def _talk(self, p: QPainter, u: float, now: float) -> None:
        a, b = self.story.pair[:2] if self.story.pair else (0, min(1, len(self.who) - 1))
        left, right = self.who[a], self.who[b]
        much, beat = ease((u - 0.1) / 0.5), now * 0.9
        for j in range(6):
            v = (beat + j / 6) % 1.0
            for q in range(3):
                w = max(0.0, v - 0.045 * q)
                w = w if j % 2 == 0 else 1 - w
                s = (20 - q * 5) * much
                x, y = mix(236, 540, w), 690 - 150 - 104 * math.sin(math.pi * w) * (1 + 0.2 * (j % 3))
                c = CREAM if q == 0 else blend((left, right)[j % 2].tint, CREAM, 0.35)
                box(p, round((x - s / 2) / 4) * 4, round((y - s / 2) / 4) * 4, s, s, c)
        for who, x, r, side, off in ((left, 166, 100, 1, 0.0), (right, 606, 98, -1, 0.5)):
            glad = max(0.0, math.sin((beat * 3 + off) * 2 * math.pi)) * much
            v = over(part(u, 0, 0.35))
            face(p, x, 690 - r - 4 * glad, r * v, who, now, glad=glad, gaze=(side, -0.4), smile=0.6 + 0.4 * glad)

    def _long_haul(self, p: QPainter, u: float, now: float) -> None:
        go = ease(u / 1.35)
        x = mix(110, 588, go)
        self._clock(p, 300, 430, self.story.longest * out(u / 0.8) + now, over(part(u, 0.0, 0.35)))
        for k in range(24):
            if 40 + k * 24 < x - 60:
                box(p, 40 + k * 24, 682, 14, 8, "#d9919f")
        k = self.story.longest_by
        rest = (4 * abs(math.sin(now * 2)) + 26 * arc(part(now % 1.9, 0.0, 0.42))) * ease((go - 0.9) * 10)
        if k is None:  # nobody knows who: Bit walks it
            bit(p, x, 690, 2.2, leap(walk(u * 1.5), cheer(now), (u - 1.35) / 0.4))
            return
        hop = 10 * abs(math.sin(u * 9)) * min(1.0, (1 - go) * 6)
        face(p, x, 690 - 106 - hop - rest, 106, self.who[k], now, turn=720 * go, glad=ease((go - 0.9) * 10), gaze=(0, 0.1))

    @staticmethod
    def _clock(p: QPainter, x: float, y: float, seconds: float, much: float) -> None:
        """On the wall, and it has gone round with the one that did not stop."""
        if much <= 0:
            return
        with held(p):
            p.translate(x, y)
            p.scale(much, much)
            p.fillPath(stepped(-66, -66, 132, 132, 6), tone(INK))
            p.fillPath(stepped(-60, -60, 120, 120, 6), tone(CREAM))
            for k in range(12):
                a = math.tau * k / 12
                s = 8 if k % 3 == 0 else 5
                box(p, 46 * math.sin(a) - s / 2, -46 * math.cos(a) - s / 2, s, s, tone(INK) if k % 3 == 0 else blend(CREAM, INK, 0.45))
            for turn, far, s, c in ((seconds / 43200, 24, 9, INK), (seconds / 3600, 36, 7, INK), (math.floor(seconds) / 60, 38, 4, "#c8553d")):
                a = math.tau * turn
                for d in range(0, far, 4):
                    box(p, d * math.sin(a) - s / 2, -d * math.cos(a) - s / 2, s, s, c)

    # -- painting ------------------------------------------------------------------------------------------------------

    def paint(self, p: QPainter, at: float, now: float) -> None:
        at = max(0.0, min(at, self.stops[-1]))
        p.setPen(Qt.PenStyle.NoPen)
        if at > self.out_at + 0.85 and not self.month and int(now * 30) % 3 == 0:  # the camera rests: until then a frame has enough to do
            self._get_ready(p)
        with held(p):
            near, x, y = self._view(at)
            p.setTransform(QTransform().translate(640, 360).scale(near, near).translate(-x, -y), True)
            if not self.scene_at <= at <= self.out_at:  # then the picture is all there is to see
                room(p, self._light(at))
            if at < self.scene_at:
                self._comes(p, at, now)
            elif at <= self.duel_at:
                self._stands(p, at, now)
            elif at <= self.end_at:
                self._duel(p, at - self.duel_at, now)
            elif self.month:
                self._four(p, at - self.end_at, now)
            else:
                self._leaves(p, at - self.end_at, now)
        if self.in_at < at < self.out_at + 0.2:
            self._says_fact(p, at, now)
        for k, begun in enumerate(self.strength_at):
            if begun < at < self.stops[3 + k] + 0.17:
                self._says_strength(p, k, at, now)
        if at > self.end_at and not self.month:
            self._album(p, at - self.end_at, now)

    def _light(self, at: float) -> Light:
        """Every strength has its hour of the day; before them and after it is evening."""
        light = EVENING
        for one, begun in zip(self.strengths, self.strength_at, strict=True):
            light = lit_by(light, LIGHTS[one.name], ease((at - begun) / 0.7))
        return lit_by(light, EVENING, ease((at - self.duel_at) / 0.6)) if self.strengths else light

    def _view(self, at: float) -> View:
        there = NEAR if self.strengths else FAR
        if at < self.in_at:
            return FAR
        if at <= self.out_at:
            return _on_the_way(FAR, INSIDE, ease((at - self.in_at) / 0.75))
        if at <= self.duel_at:
            return _on_the_way(INSIDE, there, ease((at - self.out_at) / 0.8))
        return _on_the_way(there, FAR, ease((at - self.duel_at) / 0.5))

    def _front(self, p: QPainter, now: float, at: float) -> None:
        """This week's card, as much of it as has been told."""
        done = [max(0, min(9, math.ceil((at - begun - LANDS) / 0.09))) for begun in self.strength_at]
        named = {s.name: n for s, n in zip(self.strengths, done, strict=True)}
        told = 9 if at >= self.out_at else 0  # one that has no scene of its own
        filled = tuple(named.get(name, told) for name, _, _ in self.look.rows)
        front(p, self.look, now, max(0.0, at - self.scene_at), filled, self._told_now(at))

    def _told_now(self, at: float) -> tuple[int, float]:
        """The row the scene is about, and how much it is lit: it goes with the scene."""
        names = [name for name, _, _ in self.look.rows]
        for one, begun, stop in zip(self.strengths, self.strength_at, self.stops[3:], strict=False):
            if begun < at < stop + 0.12:
                return names.index(one.name), min(ease((at - begun) / 0.3), 1 - ease((at - stop) / 0.12))
        return -1, 0.0

    def _landed(self, at: float) -> float:
        """Seconds since the last number came into its row."""
        return min((at - begun - LANDS for begun in self.strength_at if at >= begun + LANDS), default=9.0)

    def _comes(self, p: QPainter, t: float, now: float) -> None:
        """Bit brings it on two ropes and turns it over."""
        swing = (9 * math.sin(t * 4.2) * math.exp(-t * 0.9) - 7 * (1 - min(1.0, t / 1.75))) if t < 1.95 else 0.0
        x = AT if t >= 1.75 else -260 + (AT + 260) * out(t / 1.75)
        y = FLOOR - 20 * (1 - part(t, 1.95, 2.1) ** 2)
        thud = math.exp(-(t - 2.1) * 11) * math.cos((t - 2.1) * 30) if t >= 2.1 else 0.0
        turned = t - self.turn_at
        flip = math.cos(math.pi * ease((turned - 0.15) / 0.75))
        top = y - H * K
        what = "month" if self.month else "week"
        still = ease((t - 2.6) / 0.25) * (1 - min(1.0, max(0.0, turned) / 0.12))
        knock = now % 2.6 / 0.55  # something in there wants out
        shake = 1.5 * math.sin(knock * 6 * math.pi) * (1 - knock) * still if knock < 1 else 0.0
        with held(p):  # the words come out from behind it
            p.setClipRect(QRectF(-100, 0, max(0.0, x - 50), 720), Qt.ClipOperation.IntersectClip)
            if turned < 0.6:
                with slid(p, 1.0, turned - 0.3):
                    pix(p, 78, 236, f"Your {what}", 8, CREAM)
                    pix(p, 78, 312, "is in.", 8, CREAM)
                    say(p, 80, 424, self._when(), 34, ROSE, most=620)
        if turned > 0.85:
            with slid(p, turned - 0.85):
                self._title(p, f"This {what} you were", now)
            self._bursts(p, turned - 0.6)
        if t > 1.2:
            shade(p, x, W * K * max(0.05, abs(flip)) * part(t, 1.2, 2.0))
        if t < 2.0:
            above = top - 12 + 3 * math.sin(t * 7)
            p.setPen(QPen(tone(CREAM), 3))
            for side in (-1, 1):
                end = QTransform().translate(x, top).rotate(-swing).map(QPointF(side * 110, 4))
                p.drawLine(QPointF(x + side * 24, above - 26), end)
            p.setPen(Qt.PenStyle.NoPen)
        with held(p):
            p.translate(x, top)
            p.rotate(-swing)
            p.translate(-x, -top)
            onto(p, x, y, K, flip, shake, 1 - 0.035 * thud)
            if flip > 0:
                rear(p, "4 weeks" if self.month else self.look.foot, f"Your {what}", now)
            else:
                self._front(p, now, t)
        puffs(p, AT, FLOOR + 4, W * K / 2, part(t, 2.1, 2.7), "#c98f9c")
        self._carrier(p, t, x, top, turned, now)

    def _carrier(self, p: QPainter, t: float, x: float, top: float, turned: float, now: float) -> None:
        if t < 2.65:
            u = ease((t - 1.98) / 0.62)
            above = top - 12 + 3 * math.sin(t * 7)
            fast = 1 - min(1.0, t / 1.7)
            pose = Fine(beacon=1, chest=0.95, lean=14 * fast - 8 * arc(u), turn=30 * fast - 100 * u * (1 - u), knees=0.35,
                        left=reach(34, 70), right=reach(76, 70), lids=eyes("happy" if t > 1.4 else "open"), look=(0, 2),
                        antenna=-14 * fast)
            bit(p, mix(x, SEAT[0], u), mix(above, SEAT[1], u * u) - 40 * arc(u), mix(1.7, 2.1, u), pose,
                jet=(mix(1.15, 0.6, u), round(t * 30), 1), shadow=u > 0.95)
            return
        push = ease(part(turned, 0.0, 0.2)) * (1 - ease(part(turned, 0.85, 1.05)))
        pose = cheer(now)
        if turned < 1.45:
            ready = replace(stand(now), turn=46 * push, lean=11 * push,
                            left=reach(mix(48, 84, push), mix(66, 56, push)), right=reach(mix(62, 92, push), mix(66, 52, push)),
                            left_foot=1.5 * push * (1 + math.sin(turned * 20)), lids=eyes("focused" if push > 0.4 else "open"),
                            squash=1 - 0.12 * math.exp(-max(0.0, t - 2.65) * 16))
            seen = math.sin(math.pi * part(now % 2.6, 0.05, 1.1)) * (1 - min(1.0, max(0.0, turned) / 0.12)) * ease((t - 2.65) / 0.25)
            ready = toward(ready, replace(ready, turn=34, lean=-5, head_y=-1.0, lids=eyes("wide"), look=(3.0, -1.0)), seen)
            pose = leap(ready, pose, (turned - 1.05) / 0.4)
        bit(p, SEAT[0] + 16 * push, SEAT[1], 2.1, pose, shadow=True)

    def _title(self, p: QPainter, before: str, now: float) -> None:
        say(p, 80, 226, before, 36, ROSE)
        words, n = title_rows(self.story.title), 0
        for k, word in enumerate(words):
            if wide(word, 9) > 520:
                pix(p, 78, 256 + k * 82, word, 9, CREAM, most=520)
                continue
            for i, letter in enumerate(word):  # now and then a hop goes through it
                pix(p, 78 + 54 * i, 256 + k * 82 - 14 * arc(part((now - 0.05 * n) % 3.4, 0.0, 0.34)), letter, 9, CREAM)
                n += 1

    @staticmethod
    def _bursts(p: QPainter, u: float) -> None:
        """Paper squares, once, as its face comes round."""
        if not 0 < u < 1.2:
            return
        tints = ("#4db6a8", "#e9c46a", "#d48fc0", "#a08ce0", "#4fc3f7", CREAM)
        for n in range(44):
            a, fast = -math.pi * (0.06 + 0.88 * (n * 0.618 % 1)), 330 + 420 * (n * 0.367 % 1)
            v = u / (0.85 + 0.3 * (n * 0.27 % 1))
            if v < 1:
                s = (8, 12, 16)[n % 3] * min(1.0, (1 - v) * 4)
                box(p, AT + 60 * math.cos(a) + fast * math.cos(a) * u * 1.15, 380 + fast * math.sin(a) * u + 620 * u * u, s, s * (0.35 + 0.65 * abs(math.sin(u * 9 + n))), tints[n % 6])

    def _when(self) -> str:
        a, b = self.story.first, self.story.last
        if self.month:
            return f"Four weeks, {a.day} {MONTHS[a.month - 1]} – {b.day} {MONTHS[b.month - 1]}"
        return f"{DAYS[a.weekday()]} {a.day} – {DAYS[b.weekday()]} {b.day} {MONTHS[b.month - 1]}"

    def _on_top(self, now: float) -> Fine:
        """Bit on the card's upper edge."""
        return dangling(now, turn=-20, tilt=-6, look=(-2, 2), lids=eyes("happy"))

    def _stands(self, p: QPainter, t: float, now: float) -> None:
        """The card on the table; near enough, only its picture is seen."""
        if not self.scene_at <= t <= self.out_at:
            shade(p, AT, W * K)
        with held(p):
            since = self._landed(t)
            onto(p, AT, FLOOR, K, tall=1 - 0.022 * math.exp(-since * 9) * math.cos(since * 26))
            self._front(p, now, t)
        if t > self.out_at:
            self._sits(p, now, self._landed(t))

    def _sits(self, p: QPainter, now: float, since: float) -> None:
        """Bit up there: it is thrown up a little when a number comes in under it."""
        thrown = arc(part(since, 0.0, 0.3))
        pose = toward(self._on_top(now), Fine(turn=-20, knees=0.3, left=up(10), right=up(10), lids=eyes("happy"), look=(-1, 5)), thrown)
        bit(p, AT + 96, 126 - 24 * thrown, 1.45, pose)

    def _says_fact(self, p: QPainter, at: float, now: float) -> None:
        t, gone = at - self.scene_at, at - self.out_at
        scene, ink = self.scene, self.scene.ink
        share = scene.told(t) if gone <= 0 else 1.0
        if scene.before:
            first = "The computer restarted." if self.story.restart else scene.before
            if share <= 0:
                with slid(p, t - 0.05):
                    pix(p, 70, 96, first, 7, ink)
                return
        if t < 0.2:
            return
        with slid(p, 1.0 if scene.before else t - 0.2, gone):
            if not self.big:
                for k, row in enumerate(lines(self.rest, 60, 1000)[:2]):
                    say(p, 70, 130 + k * 72, row, 60, ink)
                return
            s = {1: 27, 2: 27, 3: 23, 4: 20}.get(len(self.big), 17)
            text = _part_of(self.big, share)
            pix(p, 70, 154 - 3.5 * s, text, s, ink)
            left = 70 + wide(self.big, s) + 40
            size = next((size for size in range(46, 33, -2) if len(lines(self.rest, size, max(300, 1240 - left))) < 3), 34)
            rows = lines(self.rest, size, max(300, 1240 - left))[:3]  # a third would stand in the picture
            for k, row in enumerate(rows):
                say(p, left, 170 - 29 * (len(rows) - 1) + 58 * k, row, size, ink, most=1240 - left)

    def _says_strength(self, p: QPainter, k: int, at: float, now: float) -> None:
        u, gone = at - self.strength_at[k], at - self.stops[3 + k]
        one, c = self.strengths[k], out(u / 0.8)
        with slid(p, u, gone):
            full = one.number(1.0)
            pix(p, 62, 112, one.number(c), min(15, 620 / wide(full, 1)), CREAM)
            say(p, 64, 264, one.what, 38, CREAM)
            say(p, 64, 310, one.more, 32, ROSE, most=640)
            one.draw(p, u, now)
        fly = part(u, LANDS - 0.42, LANDS)
        if 0 < fly < 1:  # a copy of it goes into its row
            row = next(n for n, (name, _, _) in enumerate(self.look.rows) if name == one.name)
            near, mx, my = self._view(at)
            end = 3 * K * near
            x = 640 + (AT + ((312 if self.look.rows[row][2] else 452) - W / 2) * K - mx) * near - wide(full, end)
            y = 360 + (FLOOR + (row_at(self.look, row) - 10 - H) * K - my) * near
            v = ease(fly)
            size, end_, soft = mix(min(15, 620 / wide(full, 1)), end, v), part(fly, 0.82, 1.0), blend(self.look.past.tint, CREAM, 0.80)
            x, y, m = mix(62, x, v), mix(112, y, v) - 70 * arc(v), 2.4 * size * min(1.0, 6 * fly)  # on a slip of its own: it is
            if m > 1:  # read over the wall and over the card
                p.fillPath(stepped(x - m, y - m, wide(full, size) + 2 * m, 7 * size + 2 * m, 3), blend(INK, soft, end_))
            pix(p, x, y, full, size, blend(CREAM, INK, end_))

    # -- against last week ------------------------------------------------------------------------------------------------

    def _pair(self, u: float) -> tuple[View, View]:
        """Where last week's and this week's cards stand: x, y and turn."""
        won = self.look.past.tokens >= self.rival.past.tokens
        lunge, hit = arc(part(u, 1.53, 2.05)), part(u, 1.75, 2.25)
        there, here = mix(-260, 375, over(part(u, 0.15, 0.75), 1.1)), mix(AT, 905, ease(u / 0.55))
        low = FLOOR - 12 * arc(part(u, 1.45, 1.75))
        nudged = (46 * out(hit), 5 * over(hit, 3) if hit else 0.0)
        if won:
            return (there - nudged[0], FLOOR, -nudged[1]), (here - 158 * lunge, low, -5 * lunge)
        return (there + 158 * lunge, low, 5 * lunge), (here + nudged[0], FLOOR, nudged[1])

    def _duel(self, p: QPainter, u: float, now: float, gone: float = 0.0, cards: bool = True) -> None:
        (x1, y1, r1), (x2, y2, r2) = self._pair(u)
        old, new = self.rival.past.tokens, self.look.past.tokens
        won = new >= old
        if cards:
            for x in (x1, x2):
                shade(p, x, W * K)
            with held(p):
                onto(p, x1, y1, K, 1, r1)
                front(p, self.rival, now)
            with held(p):
                onto(p, x2, y2, K, 1, r2)
                self._front(p, now, self.duel_at + u)
        puffs(p, 562 if won else 718, FLOOR, 10, part(u, 1.75, 2.3), "#c98f9c")
        v = ease(u / 0.62)  # down from the card
        falls = Fine(turn=20, knees=0.6 * arc(v), left=up(6), right=up(6), lids=eyes("wide"))
        looks = stand(now, turn=-30, lids=eyes("wide"))
        if u < 0.62:
            pose = toward(self._on_top(now), falls, u / 0.15)
        elif u < 1.85:
            pose = toward(falls, looks, (u - 0.62) / 0.2)
        else:
            waves = stand(now, right=up(18 + 8 * math.sin(now * 9)), turn=-16, lids=eyes("happy"), blush=won)
            pose = leap(looks, waves, (u - 1.85) / 0.4)
        bit(p, mix(AT + 96, 1185, v), mix(126, 650, v * v) - 30 * arc(v), mix(1.45, 1.9, v), pose, shadow=v > 0.97)
        if u <= 0.6:
            return
        count, grown = out((u - 0.6) / 0.9), over(part(u, 1.75, 2.0), 2.5)
        with slid(p, u - 0.6, gone):
            for x, much, what, best in ((375, old, "tokens last week", not won), (905, new, "tokens this week", won)):
                s = 6 + 2.6 * grown * best
                c = CREAM if best else "#d9a5af"
                pix(p, x, 73 - 3.5 * s + 6 * best, human(round(much * count)), s, c, "c")
                say(p, x, 38 - 9 * grown * best, what, 23, c, "c")

    # -- the album ---------------------------------------------------------------------------------------------------------

    def _leaves(self, p: QPainter, u: float, now: float) -> None:
        """What is on the table while the album comes up."""
        if u > 0.62:
            return
        if self.rival is not None:
            self._duel(p, self.end_at - self.duel_at, now, u, cards=False)
            return
        v = ease(u / 0.5)
        flies = Fine(beacon=1, chest=0.95, knees=0.4 * v, left=hang(22), right=hang(22), lids=eyes("happy"))
        bit(p, AT + 96 + 60 * v, 126 - 420 * v * v, 1.45, toward(self._on_top(now), flies, u / 0.15), jet=(1.1, round(u * 30), 1))

    def _cell(self, k: int) -> tuple[float, float]:
        """The middle of the lower edge of the album's k-eth place."""
        return 95 + k // 6 * 572 + k % 3 * 180 + CELL_W / 2, 142 + k % 6 // 3 * 264 + CELL_H

    def _album(self, p: QPainter, u: float, now: float) -> None:
        """Both cards find their places beside the weeks before."""
        this, size = len(self.weeks) - 1, self._size(p, CELL_W)
        twins = [k for k, one in enumerate(self.weeks) if one.title == self.story.title]
        lands = {this: 1.2 if self.rival is not None else 0.85}
        if self.rival is not None:
            lands[this - 1] = 0.85
        with held(p):
            p.translate(0, 720 * (1 - out(u / 0.6)))
            p.setPen(Qt.PenStyle.NoPen)
            p.fillPath(stepped(56, 110, 1168, 584, 5), tone("#8fa8c8"))
            for x in (72, 644):
                p.fillPath(stepped(x, 122, 564, 560, 4), tone("#20304f"))
            box(p, 636, 122, 8, 560, "#5f7699")
            for k in range(SHOWN):
                x, y = self._cell(k)
                p.fillPath(stepped(x - CELL_W / 2 - 5, y - CELL_H - 5, CELL_W + 10, CELL_H + 10, 3), tone("#2d4066"))
                number = self.weeks[k].number if k <= this else self.weeks[-1].number + k - this
                pix(p, x, y + 13, str(number), 2, "#a9bbd8", "c")
                if k > this or k in lands and u < lands[k] + 0.35:
                    continue
                hop = 0.0
                if len(twins) > 1 and k in twins:  # the others of its name
                    hop = abs(math.sin(now * 3 + k * 0.4)) * ease((u - 2.0) / 0.5) * 0.5
                with held(p):
                    onto(p, x, y - 22 * hop, CELL_W / W * (1 + 0.05 * hop))
                    if k == this:
                        self._front(p, now, self.stops[-1] + 1)
                    else:
                        self._kept(p, self.weeks[k], size)
        for k, start in sorted(lands.items()):
            x, y = self._cell(k)
            v = ease((u - start) / 0.35)
            if u >= start + 0.35:
                puffs(p, x, y, CELL_W / 2, part(u, start + 0.35, start + 0.85), "#a9bbd8", 6)
                continue
            a, b, turn = (AT, FLOOR, 0.0) if self.rival is None else self._pair(self.end_at - self.duel_at)[k == this]
            near, mx, my = self._view(self.end_at + u)  # it stood in the room, and the album is before it
            a, b = 640 + (a - mx) * near, 360 + (b - my) * near
            with held(p):
                onto(p, mix(a, x, v), mix(b, y, v) - 60 * arc(v), mix(K * near, CELL_W / W, v), 1, turn * (1 - v))
                if k == this:
                    self._front(p, now, self.end_at)
                else:
                    front(p, self.rival, now)
        if u > 1.65:
            with slid(p, u - 1.65):
                self._counts(p)
        v = ease((u - 1.0) / 0.95)
        if u > 1.0:
            sits = dangling(now, lids=eyes("happy"), blush=True, turn=-8, right=up(-2 + 20 * math.sin(now * 8)))
            flies = Fine(beacon=1, chest=0.95, lean=-12 * (1 - v), turn=-32 * (1 - v), knees=0.4, left=hang(24), right=hang(24))
            bit(p, mix(1420, 1080, v), mix(-60, 112, v) - 50 * arc(v), 1.75, toward(flies, sits, (u - 1.75) / 0.25),
                jet=None if v >= 1 else (mix(1.15, 0.6, v), round(u * 30), -1))

    def _counts(self, p: QPainter) -> None:
        count = len(self.story.album) + 1
        same = 1 + sum(1 for one in self.story.album if one.title == self.story.title)
        name = self.story.title.removeprefix("The ")
        big = f"{count} weeks" if count > 1 else "1 week"
        pix(p, 74, 34, big, 8, CREAM)
        x = 74 + wide(big, 8) + 34
        say(p, x, 58, "in your album." if count > 1 else "in your album: the first.", 28, CREAM)
        say(p, x, 91, f"Your {nth(same)} {name}.", 28, ROSE)

    def _get_ready(self, p: QPainter) -> None:
        """One card of the album now and then, so that they are all there when it comes up."""
        size = self._size(p, CELL_W)
        if one := next((one for one in self.weeks[:-1] if (one.number, size) not in self._small), None):
            self._image(one, size)

    @staticmethod
    def _size(p: QPainter, across: float) -> int:
        """How many of the screen's pixels that is, in steps: a hop needs no new picture."""
        now = p.transform()
        return min(W, math.ceil(across * math.hypot(now.m11(), now.m12()) * p.device().devicePixelRatioF() * 1.1 / 20) * 20)

    def _image(self, one: Past, size: int) -> QImage:
        key = (one.number, size)
        if key not in self._small:
            s = size / W
            image = QImage(size, round(H * s), QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
            q = QPainter(image)
            q.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
            q.scale(s, s)
            front(q, self.looks[one.number], awake(self.looks[one.number].who))
            q.end()
            self._small[key] = image
        return self._small[key]

    def _kept(self, p: QPainter, one: Past, size: int) -> None:
        """A card in its place in the album: painted once."""
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.drawImage(QRectF(0, 0, W, H), self._image(one, size))

    # -- a month's four weeks -------------------------------------------------------------------------------------------------

    def _four(self, p: QPainter, u: float, now: float) -> None:
        """The month's card steps aside, and the four weeks it is made of come onto the table."""
        story = self.story
        known = {one.last: one for one in story.album}
        go, s = ease(u / 0.6), 0.40
        with held(p):
            x = mix(AT, 226, go)
            shade(p, x, W * K)
            onto(p, x, FLOOR, K)
            self._front(p, now, self.end_at + u)
        for k, step in enumerate(story.steps):
            v = u - 0.55 - 0.22 * k
            if v <= 0:
                continue
            x, best = 522 + k * 210, k == story.best
            lift = 420 * max(0.0, 1 - v / 0.3) ** 2 if v < 0.3 else 0.0
            hop = 16 * abs(math.sin(now * 2.6)) * ease((u - 1.9) / 0.5) if best else 0.0
            shade(p, x, W * s)
            with held(p):
                onto(p, x, FLOOR - hop - lift, s)
                one = known.get(step.last)
                if one is not None:
                    front(p, look_of(one, tuple(known.values())), now)
                else:
                    plain(p, step, now)
            puffs(p, x, FLOOR, W * s / 2, part(v, 0.3, 0.8), "#c98f9c", 5)
        if u > 1.5:
            best = story.steps[story.best]
            with slid(p, u - 1.5):
                pix(p, 440, 96, "Four weeks", 9, CREAM)
                say(p, 442, 214, f"{human(story.tokens)} tokens. The week of {best.short} did the most.", 30, ROSE, most=790)
        v, w = ease(u / 0.6), ease((u - 1.35) / 0.55)  # Bit comes down, then up onto the best of them
        hop = 16 * abs(math.sin(now * 2.6)) * ease((u - 1.9) / 0.5)
        x, y = mix(AT + 96, 440, v), mix(126, 668, v * v) - 60 * arc(v)
        falls = Fine(turn=-20, knees=0.6 * arc(v), left=up(6), right=up(6), lids=eyes("wide"))
        waits = stand(now, turn=26, lids=eyes("happy"))
        rises = Fine(turn=24, knees=0.6 * arc(w), left=up(6), right=up(6), lids=eyes("happy"))
        if u < 0.6:
            pose = toward(self._on_top(now), falls, u / 0.15)
        elif u < 1.35:
            pose = toward(falls, waits, (u - 0.6) / 0.2)
        elif u < 1.7:
            pose = toward(waits, rises, (u - 1.35) / 0.15)
        else:
            sits = dangling(now, lids=eyes("happy"), blush=True, turn=-8, right=up(-2 + 20 * math.sin(now * 8)))
            pose = toward(rises, sits, (u - 1.7) / 0.2)
        x, y = mix(x, 522 + story.best * 210, w), mix(y, FLOOR - H * s + 2, w) - 90 * arc(w) - hop
        bit(p, x, y, mix(mix(1.45, 1.6, v), 1.25, w), pose, shadow=v > 0.97 and w <= 0)

    # -- to share ----------------------------------------------------------------------------------------------------------------

    def _fan(self, p: QPainter, x: float, y: float, s: float, spread: float) -> None:
        """The card, and behind it the two before (their backs, where there are none)."""
        older = [] if self.month else list(self.story.album[-2:])[::-1]
        for k, turn in enumerate((-spread, spread)):
            with held(p):
                p.translate(x, y + 250 * s)
                p.rotate(turn)
                p.translate(-W / 2 * s, -H * s / 2 - 250 * s)
                p.scale(s, s)
                if k < len(older):
                    look = look_of(older[k], self.weeks)
                    front(p, look, awake(look.who))
                else:
                    rear(p, "4 weeks" if self.month else self.look.foot, "Your month" if self.month else "Your week", 0.4)
        with held(p):
            p.translate(x - W / 2 * s, y - H / 2 * s)
            p.scale(s, s)
            p.fillPath(stepped(9, 9, W, H, 5), tone(INK, 120))
            front(p, self.look, awake(self.look.who))

    def _sentences(self, size: float, most: float) -> list[str]:
        story = self.story
        if story.title == "The Comeback Kid" and story.restart:
            return ["The computer restarted.", f"{'All ' if story.back == story.sessions else ''}{story.back} sessions came back."]
        return lines(f"{story.why}." if story.why else "", size, most)

    def _signed(self) -> str:
        return "my last four weeks" if self.month else f"No. {self.story.number} of my weeks"

    def post(self, p: QPainter) -> None:
        wall(p, 0, 0, 1600, 900, 780)
        self._fan(p, 1090, 452, 1.13, 9)
        rows = title_rows(self.story.title)
        said = self._sentences(32, 480)
        top = 400 - 50 * len(rows) - 22 * len(said)
        say(p, 90, top + 34, f"My {'month' if self.month else 'week'} as a card", 34, ROSE)
        for k, word in enumerate(rows):
            pix(p, 88, top + 70 + k * 100, word, 11, CREAM, most=560)
        for k, row in enumerate(said):
            say(p, 90, top + 70 + len(rows) * 100 + 34 + k * 44, row, 32, CREAM)
        bit(p, 640, 836, 3.0, cheer(0.05), shadow=True)
        say(p, 90, 846, "tabmancer", 30, CREAM)
        say(p, 90 + said_wide("tabmancer", 30) + 14, 846, self._signed(), 26, ROSE)

    def tall(self, p: QPainter) -> None:
        wall(p, 0, 0, 1080, 1920, 1640)
        say(p, 540, 170, f"My {'month' if self.month else 'week'} as a card", 46, ROSE, "c")
        pix(p, 540, 210, self.story.title, 10, CREAM, "c", most=960)
        self._fan(p, 540, 1010, 1.62, 7)
        bit(p, 850, 1765, 4.0, cheer(0.05), shadow=True)
        for k, row in enumerate(self._sentences(38, 540)[:3]):
            say(p, 90, 1706 + k * 50, row, 38, CREAM)
        say(p, 90, 1870, "tabmancer", 36, CREAM)
        say(p, 90 + said_wide("tabmancer", 36) + 16, 1870, self._signed(), 32, ROSE)


def title_rows(title: str) -> list[str]:
    """The Weekend Warrior in three rows."""
    return title.split(" ") if len(title.split(" ")) <= 3 else lines(title, 60, 400)


def nth(n: int) -> str:
    if n == 1:
        return "first"
    tail = "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{tail}"

