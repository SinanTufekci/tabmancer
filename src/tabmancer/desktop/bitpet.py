"""Bit in the window, alive: the terminal's mascot (bitart draws it, bitmoves moves it) as a pet on the floor of
its panel, its line beside it.

Its life (Life) is the terminal's (mascot.Mascot), timed the window's way: still between moves, a move now and
then (a stroll, a sit, a stretch; at the laptop while sessions work), a call while a session needs you, and in the
end a doze when nothing happens. A click: a hop (three quick ones make it dizzy), or awake again.

The board's news on its floor, under the Sessions board (the window tells it: needs_you, done): a session needing
you, Bit runs under its card's lane and calls there; a session done, it runs under its card, a picture of the card
drops into its hands and it carries it to the lane the card went to, puts it down and cheers (no carry when the
card stays put). Where the card is not in sight (another view, the board's panel closed, the floor not under it),
it calls or cheers where it stands. A click while it is out there brings it back home; so does the news ending.

Perched (View ▸ Bit, the default: config.json "pet"), Bit lives on the board's lane tops instead, drawn over the
window (Perch), its line alone in its panel: it strolls along them, runs over a card's lane for the news, carries a
card's picture up out of one lane and down into the next, and for a session needing you hops down onto its card's
top edge for one call and back up (a card's words hidden no longer than a call lasts; calm: no hop). It takes a
click only on its own pixels, never on the picture it carries. While the board is out of sight (Table, Live, the
Sessions panel closed, behind a tab or floating) it walks its panel's floor. While the window is away (minimised or
in the tray), Bit peeks over the taskbar's edge by the clock instead (desktop.peek), told what this Bit is told.

Cheap when nothing happens: a still Bit is one picture, made once (Sprites keeps it). The 20 fps timer runs only
while Bit moves; a blink, the next move, a call or a doze is a single-shot timer, and asleep it breathes twice a
second. Nothing runs while its panel or the window is out of sight.

b picks how it lives, as in the terminal (config.json "mascot", one choice for both): lively ("pixels"; the
terminal's "blocks" reads so too), calm (bitmoves.CALM: no hops or spins, fewer moves) or away (no Bit; its line
stays). View ▸ Reduce motion on top: calm, or off (a still Bit, its pose changing with the news alone)."""

from __future__ import annotations

import dataclasses
import math
import random
import time
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QHideEvent,
    QImage,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
    QRegion,
    QResizeEvent,
    QShowEvent,
    qRgba,
)
from PySide6.QtWidgets import QAbstractButton, QLabel, QSizePolicy, QWidget

from .. import bitart, bitmoves
from ..config import merge_json, read_json
from ..rowwords import SPINNING
from ..sessions import Exit, Session
from ..viewmodel import state_of
from . import look

if TYPE_CHECKING:
    from .peek import Peek

FPS = 20
FRAME_MS = 1000 // FPS
CELL = (6, 12)  # the window's Bit, 66x48 (bitart.size), as big as the still one before it
SPRITE_W, SPRITE_H = bitart.size(CELL)
OCTANT = CELL[0] / 2  # screen pixels a terminal octant pixel, which bitmoves' speeds go in
ROAM = 120  # pixels right of its home (the panel's left) Bit strolls, its line going along beside it
GAP = 10  # between Bit and its line
LEAST_LINE = 160  # the line's narrowest: Bit strolls less in a narrow panel
BLINK_MS = (3500, 8000)
MOVE_MS = (25_000, 70_000)  # a move this often, standing about...
WORK_MOVE_MS = (8_000, 20_000)  # ...and at the laptop this often while sessions work
CALL_FOR = 48  # frames of a call (bitmoves' call: the arms up, waved and down again)
CALL_GAP_MS = 8_000  # between two calls while a session needs you
CALL_HELD = 20  # motion off: a call held still at this frame, its arms up
LEAST_ROOM = 10  # octant pixels of floor a stroll needs: less, and Bit looks about instead
DOZE_MS = 90_000  # this long without news, nothing at work and nobody waiting: Bit dozes off (the terminal's)
SLEEP_MS = 500  # asleep: a breath this often (bitmoves' sleep SLEEP_STEP frames on)
SLEEP_STEP = 8
BLEND = 6  # frames, at least, a new move takes to come out of the last one's pose (mascot's)...
BLEND_PACE = 6.0  # ...and design pixels a hand goes a frame on its way
JUMP_SPEED = 0.45
DIZZY_CLICKS = 3  # clicks this close together (CLICK_S) make Bit dizzy
CLICK_S = 1.5
TRIP = {"hurry": 2.4, "walk": 1.2, "carry": 1.6}  # octant pixels a frame on a run along the floor (calm: walking)
RUN = 10 ** 6  # a run's frames: it ends where it goes, not by count
CATCH = 10  # frames a card's picture takes to drop into Bit's hands...
DROP = 8  # ...and to go up into its lane
DRAWN = {"catch": "carry", "drop": "carry", "hop": "jump"}  # the window's own moves, drawn as these
HELD = (40, 22)  # the most a carried card's picture is across and down
SAME = 4.0  # octant pixels: a card's lane this near where it was is the same place (no carry)
GHOST = 0.25  # Bit passing behind its line's words: this see-through
HOP = 8  # frames a hop down onto a card's top edge (perched) takes, and one back up
HOP_ARC = 10  # pixels up on the way
LEAST_HOP = 6  # pixels: a card's top edge nearer the lane tops than this, and Bit calls from them
RISE = 36  # perched: pixels a card's picture comes up out of its lane into Bit's hands, and goes down into the next
STAGES = {"perch": "Perches on the lane tops", "floor": "Walks the floor of its panel (covers no card)"}  # View ▸ Bit
STAGE_SAID = {"perch": "Bit perches on the lane tops.", "floor": "Bit walks the floor of its panel."}
REST = "rest"  # standing still: the idle pose at its first frame, the same picture until something happens
STILL = (REST, "sleep")
DROWSY = ("yawn", "nod", "sleep")
WAYS = ("pixels", "calm", "away")  # b, in turn: lively, calm, away
SAID = {"pixels": "Bit, lively.", "calm": "Bit, calm: fewer moves, no hops.", "away": "Bit is away: b brings it back."}


def saved_way() -> str:
    """b's choice (config.json "mascot", bitart.way_of): lively ("pixels", the terminal's blocks too), calm or
    away."""
    saved = read_json("config.json")
    way = bitart.way_of(saved.get("mascot") if isinstance(saved, dict) else None)
    return "pixels" if way == "blocks" else way


def next_way(way: str) -> str:
    return WAYS[(WAYS.index(way) + 1) % len(WAYS)] if way in WAYS else WAYS[0]


def save_way(way: str) -> bool:
    return merge_json("config.json", mascot=way)


def saved_stage() -> str:
    """View ▸ Bit (config.json "pet"): perched on the board's lane tops (the default), or on its panel's floor."""
    saved = read_json("config.json")
    stage = saved.get("pet") if isinstance(saved, dict) else None
    return stage if stage in STAGES else "perch"


def save_stage(stage: str) -> bool:
    return merge_json("config.json", pet=stage)


def mood(sessions: Iterable[Session], hidden: Iterable[str] = ()) -> tuple[int, int]:
    """(at work, needing you) among the open sessions in sight, as the terminal's Bit counts them."""
    out_of_sight = set(hidden)
    open_now = [s for s in sessions if s.exit is Exit.RUNNING and s.session_id not in out_of_sight]
    return (sum(s.live_state.lower() in SPINNING for s in open_now),
            sum(state_of(s)[2] == 0 for s in open_now))


def rgb(colour: str) -> bitart.Colour:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


class Life:
    """Bit's life, a frame at a time while it moves (advance), still between: the terminal's Mascot without its
    strip. x is in the terminal's octant pixels from home (bitmoves' speeds go in them)."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.action = REST
        self.left = 0  # frames the move has still to go
        self.beat = 0  # frames into it
        self.frame = 0  # frames lived
        self.x = 0.0
        self.direction = 1
        self.distance = 0.0
        self.gait = 0.0
        self.height = 0.0
        self.velocity = 0.0
        self.jumps_left = 0
        self.eyes = "normal"
        self.eyes_left = 0
        self.antenna = 0.0
        self.antenna_speed = 0.0
        self.calm = False
        self.working = 0
        self.waiting = 0
        self.calls = 0
        self.clicks: list[float] = []
        self.posed: bitart.Pose | None = None
        self.blend_from: bitart.Pose | None = None
        self.blend_for: int | None = None
        self.goal: float | None = None  # a run along the floor: where to...
        self.then = REST  # ...and what Bit does there (arrive)
        self.to: float | None = None  # a card's picture caught: where its lane is now
        self.carrying = False
        self.planned = False  # a run on its way (Pet.plan): no call at home first
        self.low = 0.0  # perched: pixels below the lane tops Bit stands (on a card's top edge, for a call)...
        self.hop_from = self.hop_to = 0.0  # ...a hop going from and to there...
        self.edge: float | None = None  # ...and where a run to call goes down to

    # --- what it is doing ------------------------------------------------------------------------

    def resting(self) -> bool:
        return self.action == REST

    def drowsy(self) -> bool:
        return self.action in DROWSY

    def blending(self) -> bool:
        return self.blend_from is not None and (self.blend_for is None or self.beat < self.blend_for)

    def moving(self) -> bool:
        """Whether the next frame can differ: a move under way, on its way out of the last one's pose, off the
        ground, a blink, or the antenna still swinging."""
        return (self.action not in STILL or self.blending() or self.height > 0 or self.velocity != 0
                or self.eyes_left > 0 or abs(self.antenna) > 0.5 or abs(self.antenna_speed) > 0.5)

    def holding(self) -> bool:
        """A card's picture in its hands, dropping into them or going up into its lane."""
        return self.carrying or self.action in ("catch", "drop")

    def out(self, span: float) -> bool:
        """Past its stroll: a run took it there."""
        return self.x > span + 0.5

    def lifted(self) -> float:
        """Pixels below its line Bit is drawn: where it stands, up on a hop's arc on the way."""
        if self.action != "hop":
            return self.low
        return self.low - HOP_ARC * math.sin(math.pi * min(1.0, self.beat / HOP))

    def speed(self) -> float:
        if self.goal is not None:
            return TRIP.get(self.action, 0.0)
        if self.action == "walk" and self.working:
            return 0.6
        trait = bitmoves.TRAITS.get(self.action)
        return trait.speed if trait else 0.0

    # --- what starts a move ----------------------------------------------------------------------

    def start(self, action: str, frames: int) -> None:
        if self.calm:
            action = bitmoves.CALM.get(action, action)
        if action not in TRIP:
            self.goal, self.then, self.edge = None, REST, None  # another move: the run is off...
            if action != "catch":
                self.to = None
        if action not in ("carry", "catch", "drop"):
            self.carrying = False  # ...and a card's picture it held let go
        if action not in ("hop", "call"):
            self.low = 0.0  # on a card's top edge only for a call, hopping there and back
        self.action, self.left, self.beat = action, frames, 0
        self.blend_from, self.blend_for = self.posed, None

    def rest(self) -> None:
        """Back to standing still, out of the move's pose."""
        self.start(REST, 0)

    def look(self, eyes: str, frames: int) -> None:
        self.eyes, self.eyes_left = eyes, frames

    def blink(self) -> None:
        self.look("blink", 3)

    def set_mood(self, working: int, waiting: int) -> bool:
        """working: sessions at work; waiting: sessions that need you. A first one waiting: a call at once; none
        any more: the call ends, and a run to call is off (it stands; its floor sends it home). Whether anything
        changed (news: it wakes Bit)."""
        news = (working, waiting) != (self.working, self.waiting)
        first = waiting and not self.waiting
        self.working, self.waiting = working, waiting
        if first and not self.planned:  # planned: it calls where it runs to
            self.call()
        elif not waiting and (self.action == "call" or self.then == "call"):
            if self.low:
                self.hop(0.0)  # off the card's top edge
            else:
                self.rest()
        return news

    def call(self) -> None:
        """A call: its arms up, waved (pointing, bouncing: each call another way) and down, eyes wide."""
        self.start("call", CALL_FOR)
        self.look("alarm", CALL_FOR)

    def next_move(self, span: float) -> None:
        """A move now and then: the terminal's choices (fewer while calm), at the laptop while sessions work."""
        if self.calm:
            choices = bitmoves.CALM_WORK_CHOICES if self.working else bitmoves.CALM_IDLE_CHOICES
        else:
            choices = bitmoves.WORK_CHOICES if self.working else bitmoves.IDLE_CHOICES
        action = self.rng.choice(choices)
        if bitmoves.TRAITS[action].speed and span < LEAST_ROOM:
            action = "look"  # no room to stroll
        self.start(action, self.rng.randint(*bitmoves.TRAITS[action].frames))
        if self.speed():  # off towards the farther end of its floor
            self.direction = 1 if self.x < span / 2 else -1
        if self.action == "look":
            self.look(self.rng.choice(("left", "right")), 20)
        elif self.action == "wave":
            self.look("happy", 36)
        elif self.action == "jump":
            self.jumps_left = 1

    def run_to(self, goal: float, then: str, pace: str = "hurry") -> None:
        """Off along the floor to goal at a run's pace (calm: walking), with the card's picture if it holds one;
        there, what then says (arrive)."""
        if self.drowsy():
            self.eyes, self.eyes_left = "normal", 0
        if abs(goal - self.x) < 0.5:
            self.then = then
            self.arrive()
            return
        self.direction = 1 if goal > self.x else -1
        self.start("carry" if self.carrying else pace, RUN)
        self.goal, self.then = goal, then

    def arrive(self) -> None:
        """Where a run went: a call (a session needs you), a card's picture caught, put down in its lane, a
        cheer; or standing (home again)."""
        then, self.goal, self.then = self.then, None, REST
        edge, self.edge = self.edge, None
        if then == "call":
            if edge and not self.calm:
                self.hop(edge)  # perched: down onto the card's top edge, to call there
            else:
                self.call()
        elif then == "catch":
            self.start("catch", CATCH)
            self.look("happy", CATCH)
        elif then == "drop":
            self.start("drop", DROP)
            self.carrying = True
        elif then == "cheer":
            self.cheer()
        else:
            self.rest()

    def cheer(self) -> None:
        """A session done: a cheer (two hops), a dance or a spin, as the terminal's Bit (calm: a wave)."""
        if self.drowsy():
            self.eyes, self.eyes_left = "normal", 0
        how = self.rng.choice(bitmoves.CHEERS)
        frames = bitmoves.TRAITS[how].frames[0]
        self.start(how, frames)
        self.jumps_left = 2 if self.action == "cheer" else 0
        self.look("happy", frames)

    def fetch(self, at: float, to: float) -> None:
        """A card gone to another lane: off to under it (at), its picture into Bit's hands, carried to under its
        lane (to)."""
        self.run_to(at, "catch")
        self.to = to

    def hop(self, to: float) -> None:
        """Perched: a hop down onto a card's top edge (to: pixels below the lane tops), or back up on them (0)."""
        self.hop_from, self.hop_to = self.low, to
        self.start("hop", HOP)

    def go_home(self, span: float) -> None:
        """Back to its stroll, walking (a card's picture it held let go)."""
        self.carrying, self.to = False, None
        self.run_to(self.rng.uniform(0.0, span) if span > 0 else 0.0, REST, pace="walk")

    def homeward(self, span: float) -> None:
        """Standing out past its stroll, nobody needing you: back home."""
        if self.goal is None and self.resting() and self.out(span) and not self.waiting:
            self.go_home(span)

    def doze(self) -> None:
        self.start("yawn", bitmoves.TRAITS["yawn"].frames[0])

    def rouse(self) -> None:
        """Woken from a doze: a start, and up."""
        self.start("wake", bitmoves.TRAITS["wake"].frames[0])
        self.jumps_left = 1
        self.look("alarm", 8)

    def click(self, now: float) -> None:
        """Clicked: off a card's top edge, awake if drowsy, else a hop, or dizzy after a few quick clicks."""
        if self.low or self.action == "hop":
            self.hop(0.0)
            return
        if self.drowsy():
            self.rouse()
            return
        self.clicks = [t for t in self.clicks if now - t < CLICK_S] + [now]
        if len(self.clicks) >= DIZZY_CLICKS:
            self.clicks = []
            self.start("dizzy", 40)
            return
        self.start("jump", 20)
        self.jumps_left = 1
        self.look("happy", 20)

    # --- a frame ---------------------------------------------------------------------------------

    def ended(self) -> None:
        """A move done: a yawn nods off, a nod falls asleep; anything else stands still again."""
        if self.action == "yawn":
            self.start("nod", bitmoves.TRAITS["nod"].frames[0])
        elif self.action == "nod":
            self.start("sleep", 0)
            self.eyes, self.eyes_left = "sleep", 0
        elif self.action == "catch":
            to, self.to = self.to, None
            self.carrying = True
            self.run_to(self.x if to is None else to, "drop")
        elif self.action == "drop":
            self.cheer()  # the picture let go in its lane
        elif self.action == "hop":
            self.low = self.hop_to
            if self.low and self.waiting:
                self.call()  # on the card's top edge: one call
            elif self.low:
                self.hop(0.0)  # nobody needs you any more
            else:
                self.rest()
        else:
            if self.action == "call":
                self.calls += 1  # the next call goes another way (bitmoves.CALLS)
                if self.low:
                    self.hop(0.0)  # back up: a card's words hidden no longer than a call lasts
                    return
            self.rest()

    def advance(self, span: float, floor: float | None = None) -> None:
        """One frame, span octant pixels of floor to stroll in, floor in all (a run goes anywhere on it)."""
        floor = span if floor is None else max(span, floor)
        self.frame += 1
        self.beat += 1
        if self.action not in STILL:
            self.left -= 1
            if self.left <= 0:
                self.ended()
        if self.action == "hop":
            self.low = self.hop_from + (self.hop_to - self.hop_from) * bitmoves.ease(min(1.0, self.beat / HOP))
        speed = self.speed()
        if speed and self.goal is not None:
            self.goal = max(0.0, min(self.goal, floor))
            step = min(speed, abs(self.goal - self.x))
            self.x += step * self.direction
            self.distance += step
            self.gait += step / bitmoves.stride_length(speed)
        elif speed:
            self.x += speed * self.direction
            self.distance += speed
            self.gait += speed / bitmoves.stride_length(speed)
            if (self.x <= 0 and self.direction < 0) or (self.x >= span and self.direction > 0):
                self.direction *= -1
        out_there = self.goal is not None or self.out(span)
        self.x = max(0.0, min(self.x, floor if out_there else max(0.0, span)))
        if self.goal is not None and abs(self.goal - self.x) < 1e-6:
            self.arrive()
        if self.calm:
            self.jumps_left = 0
        if self.jumps_left and self.height == 0 and self.velocity == 0:
            self.velocity = JUMP_SPEED
            self.jumps_left -= 1
            self.antenna_speed -= 3  # it lags behind as Bit takes off...
        if self.velocity or self.height:
            self.height += self.velocity
            self.velocity -= 0.1
            if self.height <= 0:
                self.height, self.velocity = 0.0, 0.0
                self.antenna_speed += 6 * self.rng.choice((-1, 1))  # ...and wobbles on landing
        lean = -self.direction * min(12.0, speed * 18)  # the antenna on a spring: it trails, and settles
        self.antenna_speed += (lean - self.antenna) * 0.25 - self.antenna_speed * 0.3
        self.antenna = max(-30.0, min(30.0, self.antenna + self.antenna_speed))
        if abs(self.antenna) <= 0.5 and abs(self.antenna_speed) <= 0.5 and not speed:
            self.antenna = self.antenna_speed = 0.0  # settled: the still picture again
        if self.eyes_left:
            self.eyes_left -= 1
            if not self.eyes_left:
                self.eyes = "normal"
        self.homeward(span)

    def picture(self, accent: bitart.Colour) -> bitart.Frame:
        """Bit this frame: the action's pose with what the life knows, out of the last move's pose."""
        red = bool(self.waiting)
        still = self.resting()
        height = self.height
        if self.action == "hop":  # in the air mid-hop: legs tucked (the hop's own arc moves Bit)
            height = 0.4 if 0.15 < self.beat / HOP < 0.85 else 0.0
        context = bitmoves.Context(
            beat=0 if still else self.beat, frame=0 if still else self.frame, direction=self.direction,
            distance=self.distance, gait=self.gait, height=height,
            eyes="normal" if self.eyes == "down" and self.action != "work" else self.eyes, antenna=self.antenna,
            beacon=(1.0 if self.frame % 10 < 5 or still else 0.15) if red else 0.6, beacon_red=red,
            working=bool(self.working),
            call="wave" if self.calm else bitmoves.CALLS[self.calls % len(bitmoves.CALLS)])
        made = bitmoves.frame("idle" if still else DRAWN.get(self.action, self.action), context)
        pose = bitart.themed(made.pose, accent)
        if self.holding():
            pose = dataclasses.replace(pose, prop=None)  # the card's picture in its hands, not the box
        if self.blend_from is not None:
            if self.blend_for is None:
                way = bitart.travel(self.blend_from, pose)
                self.blend_for = max(BLEND, min(BLEND * 3, round(way / BLEND_PACE)))
            if self.beat < self.blend_for:
                pose = bitmoves.steady(bitart.between(self.blend_from, pose, bitmoves.ease((self.beat + 1)
                                                                                          / (self.blend_for + 1))))
            else:
                self.blend_from = None
        self.posed = pose
        return bitart.Frame(pose, made.effects)


def effects_key(frame: bitart.Frame) -> tuple:
    return tuple((e.kind, round(e.x * 2) / 2, round(e.y * 2) / 2, e.size, round(e.alpha, 1), e.colour)
                 for e in frame.effects)


class Sprites:
    """Bit's pictures, each made once: a still Bit, a blink and the poses a move comes round to are drawn again
    from here (bitmoves.steady makes poses repeat)."""

    def __init__(self, most: int = 600) -> None:
        self.most = most
        self.kept: dict[tuple, QPixmap] = {}
        self.masks: dict[tuple, QRegion] = {}

    def get(self, frame: bitart.Frame) -> tuple[tuple, QPixmap]:
        key = (frame.pose, effects_key(frame))
        pixmap = self.kept.get(key)
        if pixmap is None:
            if len(self.kept) >= self.most:
                self.kept.clear()
                self.masks.clear()
            pixmap = self.kept[key] = sprite(frame)
        return key, pixmap

    def mask(self, key: tuple) -> QRegion:
        """Bit's own pixels in a picture made here (perched, a click beside them goes to what is under it)."""
        made = self.masks.get(key)
        if made is None:
            pixmap = self.kept.get(key)
            made = self.masks[key] = QRegion(pixmap.mask()) if pixmap is not None else QRegion()
        return made


def sprite(frame: bitart.Frame) -> QPixmap:
    """A frame as a picture, clear where nothing is drawn (bitart's palette and rows of indices: one byte a
    pixel, an 8-bit image with that palette)."""
    palette, rows = bitart.indexed(frame, CELL)
    data = b"".join(rows)
    image = QImage(data, SPRITE_W, SPRITE_H, SPRITE_W, QImage.Format.Format_Indexed8)
    image.setColorTable([qRgba(0, 0, 0, 0) if colour is None else qRgba(*colour, 255) for colour in palette])
    return QPixmap.fromImage(image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied))


def held_picture(card: QPixmap) -> QPixmap:
    """A card's picture as small as Bit carries it (HELD at most, its shape kept), edged in a light line: a dark
    card that small would vanish on the dark floor."""
    ratio = card.devicePixelRatio()
    made = card.scaled(round(HELD[0] * ratio), round(HELD[1] * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
    made.setDevicePixelRatio(ratio)
    painter = QPainter(made)
    painter.setPen(look.qcolor(look.MUTED))
    size = made.deviceIndependentSize()
    painter.drawRect(QRectF(0.5, 0.5, size.width() - 1, size.height() - 1))
    painter.end()
    return made


class Line(QLabel):
    """Bit's line: words told it change the floor's height for them (a long note wraps), and where it goes."""

    def setText(self, text: str) -> None:
        super().setText(text)
        floor = self.parentWidget()
        if isinstance(floor, Pet):
            floor.updateGeometry()
            floor.place_line()


def single(owner: QObject, then) -> QTimer:
    made = QTimer(owner)
    made.setSingleShot(True)
    made.timeout.connect(then)
    return made


class PerchedBit(QWidget):
    """Bit perched over the board: as big as its picture, and there only on Bit's own pixels (its mask), so a
    click beside Bit goes to the card under it."""

    clicked = Signal()

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.pixmap: QPixmap | None = None
        self.shown: tuple | None = None
        self.hide()

    def show_at(self, at: QRect, pixmap: QPixmap, key: tuple, mask: QRegion) -> None:
        if key != self.shown:
            self.shown, self.pixmap = key, pixmap
            self.setMask(mask)
            self.update()
        if self.geometry() != at:
            self.setGeometry(at)
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.pixmap is not None:
            painter = QPainter(self)
            painter.drawPixmap(0, 0, self.pixmap)
            painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        else:
            event.ignore()


class PerchedCard(QWidget):
    """The card's picture perched Bit carries: drawn over the board, never taking a click."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.picture: QPixmap | None = None
        self.clear = 1.0
        self.hide()

    def show_at(self, at: QRect, picture: QPixmap, clear: float) -> None:
        if picture is not self.picture or clear != self.clear:
            self.picture, self.clear = picture, clear
            self.update()
        if self.geometry() != at:
            self.setGeometry(at)
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.picture is not None:
            painter = QPainter(self)
            painter.setOpacity(self.clear)
            painter.drawPixmap(0, 0, self.picture)
            painter.end()


class Perch(QObject):
    """Where Bit perches (View ▸ Bit): the board's lane tops (tops: on the screen, read each frame), Bit and the
    card's picture it carries drawn over the window there. Its feet on them, Bit may stand over the Sessions panel's
    title bar, never its buttons (the line ends short of them). The panel or the board moved, resized, shown or
    hidden: moved, so a still Bit is drawn where they are now; a panel raised over it: Bit raised again."""

    moved = Signal()

    def __init__(self, window: QWidget, tops: Callable[[], QRect | None], panel: QWidget | None = None,
                 watched: Iterable[QWidget] = ()) -> None:
        super().__init__(window)
        self.tops = tops
        self.bit = PerchedBit(window)
        self.card = PerchedCard(window)
        self.buttons = [button for button in panel.findChildren(QAbstractButton)
                        if button.parentWidget() is panel] if panel is not None else []
        self.later = QTimer(self)  # after Qt's own handling: a panel raised checks it is on top (its tab to front)
        self.later.setSingleShot(True)
        self.later.setInterval(0)
        self.later.timeout.connect(self.moved.emit)
        for widget in (*watched, *([panel] if panel is not None else [])):
            widget.installEventFilter(self)

    def line(self) -> tuple[int, int, int] | None:
        """The lane tops in the window: (left, where Bit's feet go, how far across), short of the panel's title
        bar buttons Bit would stand over; None while the board is out of sight."""
        tops = self.tops()
        if tops is None:
            return None
        window = self.window()
        left = window.mapFromGlobal(tops.topLeft())
        right = left.x() + tops.width()
        for button in self.buttons:
            if button.isVisible():
                spot = QRect(window.mapFromGlobal(button.mapToGlobal(QPoint(0, 0))), button.size())
                if spot.top() <= left.y() and spot.bottom() >= left.y() - SPRITE_H:
                    right = min(right, spot.left() - GAP)
        return left.x(), left.y(), max(0, right - left.x())

    def window(self) -> QWidget:
        window = self.bit.parentWidget()
        assert window is not None  # made on it: never kept here (a window held by its own Bit outlives its close)
        return window

    def local(self, place: QPoint) -> QPoint:
        """A place on the screen, in the window."""
        return self.window().mapFromGlobal(place)

    def show(self, at: QRect, pixmap: QPixmap, key: tuple, mask: QRegion,
             held: tuple[QRect, float] | None, carried: QPixmap | None) -> None:
        self.bit.show_at(at, pixmap, key, mask)
        if held is not None and carried is not None:
            self.card.show_at(held[0], carried, held[1])
        else:
            self.card.hide()
        widgets = [kid for kid in self.window().children() if isinstance(kid, QWidget)]
        if widgets[-2:] != [self.bit, self.card]:  # over the panels, the picture in front of Bit, as on its floor
            self.bit.raise_()
            self.card.raise_()

    def hide(self) -> None:
        self.bit.hide()
        self.card.hide()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.Hide,
                            QEvent.Type.ZOrderChange):
            self.later.start()  # many at once in a layout's change: one draw
        return super().eventFilter(watched, event)


class Pet(QWidget):
    """Bit's floor in its panel: Bit where it stands (home at the left, strolling up to ROAM pixels right), its
    line beside it, as the terminal's words go beside its Bit."""

    def __init__(self, accent: str, seed: int | None = None) -> None:
        super().__init__()
        self.accent = rgb(accent)
        self.life = Life(random.Random(seed))
        self.sprites = Sprites()
        self.way = "pixels"
        self.motion = "full"
        self.at = QRect()  # where Bit is drawn: none away
        self.pixmap: QPixmap | None = None
        self.shown: tuple | None = None
        self.carried: QPixmap | None = None  # a card's picture Bit carries
        self.held: tuple[QRect, float] | None = None  # where it is drawn, and how clear
        self.ghost = False  # Bit behind its line's words
        self.planned: tuple | None = None  # a run for the board's news, aimed on the event loop's next turn
        self.stage = "floor"  # where Bit is: on this floor, or perched (STAGES; the window says)...
        self.perch: Perch | None = None  # ...on the board's lane tops
        self.peek: Peek | None = None  # Bit by the clock while the window is away, told what this one is told
        self.line = Line(self)
        self.line.setFont(look.font(9.5))
        self.line.setStyleSheet(f"color:{look.MUTED}; background:transparent;")
        self.line.setWordWrap(True)
        self.line.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setMinimumHeight(SPRITE_H)
        self.ticker = QTimer(self)
        self.ticker.setInterval(FRAME_MS)
        self.ticker.timeout.connect(self.step)
        self.blinker = single(self, self.blink)
        self.mover = single(self, self.stroll)
        self.caller = single(self, self.call)
        self.dozer = single(self, self.doze)
        self.breather = single(self, self.breathe)
        self.aimer = single(self, self.aim)
        self.aimer.setInterval(0)
        self.timers = (self.ticker, self.blinker, self.mover, self.caller, self.dozer, self.breather, self.aimer)
        self.draw()

    # --- what the window tells it ----------------------------------------------------------------

    def set_way(self, way: str) -> None:
        """b's choice: lively, calm or away."""
        self.way = way if way in WAYS else "pixels"
        self.changed()

    def set_motion(self, mode: str) -> None:
        """View ▸ Reduce motion (teamgraph.motion: calm too while Bit is calm)."""
        self.motion = mode
        self.changed()

    def set_perch(self, perch: Perch) -> None:
        """Where Bit perches, drawn again as the board moves; a click on it, as on its floor."""
        self.perch = perch
        perch.moved.connect(self.draw)
        perch.bit.clicked.connect(self.poke)

    def set_peek(self, peek: Peek) -> None:
        """Bit by the clock while the window is away: b, motion and the sessions' mood passed on from now."""
        self.peek = peek
        peek.tell(self.way, self.motion)
        peek.set_mood(self.life.working, self.life.waiting)

    def set_stage(self, stage: str) -> None:
        """Perched on the board's lane tops, or on this floor (the window: the floor while the board is out of
        sight). A run, a hop or a card's picture carried across is let go; Bit stays as far along."""
        stage = stage if stage in STAGES and (stage == "floor" or self.perch is not None) else "floor"
        if stage == self.stage:
            return
        self.pause()
        life = self.life
        if life.goal is not None or life.holding() or life.action == "hop":
            life.rest()
        life.low = 0.0
        self.stage = stage
        self.carried = None
        life.x = min(life.x, self.floor())
        self.updateGeometry()  # its line: the whole panel while Bit perches
        self.draw()
        self.place_line()
        self.resume()

    def perched(self) -> bool:
        return self.stage == "perch" and self.perch is not None

    def changed(self) -> None:
        self.life.calm = self.way == "calm" or self.motion == "calm"
        if self.peek is not None:
            self.peek.tell(self.way, self.motion)
        self.hold_still()
        self.pause()
        self.draw()
        self.resume()

    def set_mood(self, working: int, waiting: int) -> None:
        """What the sessions do (mood): news wakes Bit; one needing you, a call (by the clock too)."""
        if self.peek is not None:
            self.peek.set_mood(working, waiting)
        if not self.life.set_mood(working, waiting):
            return
        if self.lively() and self.life.drowsy() and not waiting:
            self.life.rouse()
        if self.lively():
            self.life.homeward(self.span())  # nobody needs you any more: back from under the lane
        self.hold_still()
        self.dozer.stop()
        self.draw()
        self.go()

    def needs_you(self, where: Callable[[], int | None], edge: Callable[[], int | None] | None = None) -> None:
        """A session needs you (front's alert): Bit runs under its card's lane and calls there. where: that lane's
        middle on the screen, asked once the board has the card where it goes (None: not in sight, and Bit calls
        where it stands). Perched, over the lane, and down onto the card's top edge (edge, on the screen) for
        one call."""
        self.plan("call", None, None, where, edge)

    def done(self, at: int | None, card: QPixmap | None, where: Callable[[], int | None]) -> None:
        """A session done (front's celebrate): Bit runs under its card where it is (at, on the screen), a picture
        of it (card) drops into its hands, and it carries it to the lane the card goes to (where, asked once the
        board has moved it), puts it down there and cheers. The card staying put: a cheer under it; out of
        sight: where Bit stands."""
        self.plan("cheer", at, card, where)

    def plan(self, then: str, at: int | None, card: QPixmap | None, where: Callable[[], int | None],
             edge: Callable[[], int | None] | None = None) -> None:
        """The board's news, aimed on the event loop's next turn (the window moves the cards after it tells the
        news). Out of sight, away, or with motion off: nothing runs (the line and the call held still say it).
        News told in one reading: the last aimed, but a call is never lost to a cheer (one needing you first)."""
        if not self.lively():
            return
        if self.planned is not None and self.planned[0] == "call" and then != "call":
            return
        self.planned = (then, at, card, where, edge)
        self.life.planned = True
        self.aimer.start()

    def aim(self) -> None:
        planned, self.planned = self.planned, None
        self.life.planned = False
        if planned is None or not self.lively():
            return
        then, at, card, where, edge = planned
        life, to = self.life, self.floor_x(where())
        if then == "call":
            if to is None:
                life.call()
            else:
                life.edge = self.low_at(edge() if edge is not None else None)
                life.run_to(to, "call")
        else:
            start = self.floor_x(at)
            if start is None:
                life.cheer()
            elif card is None or to is None or abs(to - start) < SAME:
                life.run_to(start, "cheer")
            else:
                self.carried = held_picture(card)
                life.fetch(start, to)
        self.dozer.stop()
        self.draw()
        self.go()

    def hold_still(self) -> None:
        """Motion off: no move plays. A call holds its arms up, eyes wide; anything else stands, eyes open."""
        if self.motion != "off":
            return
        life = self.life
        if life.action == "call":
            life.beat = CALL_HELD
        else:
            if not life.resting():
                life.rest()
            life.eyes = "normal"
        life.eyes_left, life.blend_from = 0, None
        life.height = life.velocity = life.antenna = life.antenna_speed = 0.0
        life.low = 0.0  # never held still on a card's top edge

    def poke(self) -> None:
        """Bit clicked, on its floor or perched: back home from under a lane, back up off a card's top edge, else
        a hop (dizzy after a few) or awake again."""
        if self.way == "away" or self.motion == "off":
            return
        if not self.perched() and self.life.out(self.span()):
            self.life.go_home(self.span())  # out under a lane: the click brings it back
        else:
            self.life.click(time.monotonic())
        self.dozer.stop()
        self.draw()
        self.go()

    # --- its timers ------------------------------------------------------------------------------

    def lively(self) -> bool:
        """Whether Bit moves at all now: it is here, may move, and is in sight."""
        window = self.window()
        return (self.way != "away" and self.motion != "off" and self.isVisible()
                and not (window is not None and window.isMinimized()))

    def go(self) -> None:
        """The frame timer while Bit moves; still, the single-shot timers for what comes next."""
        if not self.lively():
            self.ticker.stop()
            return
        if self.life.moving():
            if not self.ticker.isActive():
                self.ticker.start()
            return
        self.ticker.stop()
        self.arm()

    def arm(self) -> None:
        """Still: the next blink, move, call, doze or breath, each a single shot (one running is left be)."""
        life = self.life
        asleep = life.action == "sleep"

        def once(timer: QTimer, ms: int) -> None:
            if not timer.isActive():
                timer.start(ms)

        if not asleep:
            once(self.blinker, life.rng.randint(*BLINK_MS))
        if life.waiting:
            self.mover.stop()
            once(self.caller, CALL_GAP_MS)
        else:
            self.caller.stop()
            if not asleep:
                once(self.mover, life.rng.randint(*(WORK_MOVE_MS if life.working else MOVE_MS)))
        if not (life.working or life.waiting or life.drowsy()):
            once(self.dozer, DOZE_MS)
        if asleep and not life.calm:
            once(self.breather, SLEEP_MS)

    def pause(self) -> None:
        for timer in self.timers:
            timer.stop()
        self.planned, self.life.planned = None, False

    def resume(self) -> None:
        if self.lively():
            self.go()

    def step(self) -> None:
        self.life.advance(self.span(), self.floor())
        self.draw()
        self.go()

    def blink(self) -> None:
        if self.life.resting():
            self.life.blink()
        self.go()

    def stroll(self) -> None:
        if self.life.resting() and not self.life.waiting:
            if self.life.out(self.span()):
                self.life.go_home(self.span())
            else:
                self.life.next_move(self.span())
        self.go()

    def call(self) -> None:
        if self.life.waiting and self.life.action in STILL:
            self.life.call()
        self.go()

    def doze(self) -> None:
        if self.life.resting() and not (self.life.working or self.life.waiting):
            self.life.doze()
        else:
            self.dozer.start(DOZE_MS)
        self.go()

    def breathe(self) -> None:
        if self.life.action == "sleep":
            self.life.frame += SLEEP_STEP
            self.draw()
        self.go()

    # --- drawing ---------------------------------------------------------------------------------

    def roam(self) -> int:
        """Pixels of floor right of home Bit strolls in: ROAM, less where the line would get too narrow."""
        return max(0, min(ROAM, self.width() - SPRITE_W - GAP - LEAST_LINE))

    def span(self) -> float:
        """Octant pixels Bit strolls in: right of home on its floor; perched, all along the lane tops."""
        return self.floor() if self.perched() else self.roam() / OCTANT

    def floor(self) -> float:
        """Octant pixels of the whole floor (a run goes anywhere on it): its panel's, or the lane tops."""
        if self.perch is not None and self.stage == "perch":
            line = self.perch.line()
            return max(0, line[2] - SPRITE_W) / OCTANT if line is not None else 0.0
        return max(0, self.width() - SPRITE_W) / OCTANT

    def floor_x(self, place: int | None) -> float | None:
        """Where Bit stands to be under a place on the screen (its middle under it; perched, over it); None off
        its floor."""
        if place is None:
            return None
        if self.perch is not None and self.stage == "perch":
            line = self.perch.line()
            if line is None:
                return None
            local = self.perch.local(QPoint(place, 0)).x() - line[0]
            if not -SPRITE_W <= local <= line[2] + SPRITE_W:  # a folded lane past the line's end: as far as it goes
                return None
        else:
            local = self.mapFromGlobal(QPoint(place, 0)).x()
            if not 0 <= local < self.width():
                return None
        return max(0.0, min((local - SPRITE_W / 2) / OCTANT, self.floor()))

    def low_at(self, edge: int | None) -> float | None:
        """Perched: how far below the lane tops a card's top edge on the screen is (Bit hops down onto it to
        call); None on the floor, or with the edge too near to hop."""
        if edge is None or self.perch is None or self.stage != "perch":
            return None
        line = self.perch.line()
        if line is None:
            return None
        low = self.perch.local(QPoint(0, edge)).y() - line[1]
        return float(low) if low >= LEAST_HOP else None

    def draw(self) -> None:
        """Bit as the life has it now (and a card's picture it carries), drawn again only where it was and is,
        and only when it changed: on its floor here, or perched (the perch's own widgets over the window, this
        floor empty but for the line)."""
        perch = self.perch if self.stage == "perch" else None
        key, pixmap, at, held = None, None, QRect(), None
        if self.way != "away":
            key, pixmap = self.sprites.get(self.life.picture(self.accent))
            x = round(min(self.life.x, self.floor()) * OCTANT)
            if perch is None:
                at = QRect(x, self.height() - SPRITE_H, SPRITE_W, SPRITE_H)
            else:
                line = perch.line()
                if line is not None:
                    at = QRect(line[0] + x, line[1] - SPRITE_H + round(self.life.lifted()), SPRITE_W, SPRITE_H)
            held = self.held_place(at)
        if held is None and self.life.then != "catch":
            self.carried = None  # put down, or let go (none on its way to its hands)
        if self.perch is not None:
            if perch is not None and key is not None and pixmap is not None and not at.isNull() and self.isVisible():
                perch.show(at, pixmap, key, self.sprites.mask(key), held, self.carried)
            else:
                self.perch.hide()
        if perch is not None:
            key, pixmap, at, held = None, None, QRect(), None  # nothing on this floor
        if key == self.shown and at == self.at and held == self.held:
            return
        moved = at.topLeft() != self.at.topLeft() or at.isNull() != self.at.isNull()
        was = self.held[0] if self.held is not None else QRect()
        old, self.at, self.pixmap, self.shown, self.held = self.at, at, pixmap, key, held
        self.update(old.united(at).united(was).united(held[0] if held is not None else QRect()))
        if moved:
            self.place_line()

    def held_place(self, at: QRect) -> tuple[QRect, float] | None:
        """Where the card's picture Bit carries is this frame, and how clear: dropping into its hands (catch),
        held in front of it where bitmoves holds a box, going up into its lane (drop). Perched, it comes up out of
        its lane below Bit, and goes down into the next."""
        life, card = self.life, self.carried
        if card is None or not life.holding() or at.isNull():
            return None
        hands = life.posed.prop_at if life.posed is not None else (55.0, 66.0)
        across, down = bitart.scale(CELL)
        size = card.deviceIndependentSize()
        w, h = round(size.width()), round(size.height())
        rest = QRect(at.x() + round(hands[0] * across) - w // 2, at.y() + round(hands[1] * down) - 2 - h // 2, w, h)
        perched = self.perched()
        if life.action == "catch":
            done = bitmoves.ease(min(1.0, (life.beat + 1) / CATCH))
            way = round(RISE * (1 - done)) if perched else -round((rest.bottom() + 1) * (1 - done))
            return rest.translated(0, way), round(done, 2)
        if life.action == "drop":
            done = bitmoves.ease(min(1.0, (life.beat + 1) / DROP))
            way = round(RISE * done) if perched else -round((rest.bottom() + 1) * done)
            return rest.translated(0, way), round(1 - done, 2)
        return rest, 1.0

    def place_line(self) -> None:
        """The line beside Bit, as wide wherever it goes (at the left, Bit away): right of it as it strolls; out
        on a run, on the side its words fit, else where it stood last, Bit passing behind them see-through."""
        if self.at.isNull():
            self.line.setGeometry(0, 0, max(1, self.width()), self.height())
            self.set_ghost(False)
            return
        wide = max(1, self.width() - SPRITE_W - GAP - self.roam())
        words = self.words_width(wide)
        right = self.at.x() + SPRITE_W + GAP
        farthest = self.roam() + SPRITE_W + GAP  # the line's place with Bit at the end of its stroll
        if right <= farthest or right + words <= self.width():
            left = right
        elif self.at.x() - GAP - words >= 0:
            left = self.at.x() - GAP - words
        else:
            left = farthest
        self.line.setGeometry(left, 0, wide, self.height())
        self.set_ghost(left < self.at.right() and self.at.x() < left + words)

    def words_width(self, wide: int) -> int:
        """How far across the line's words go, wrapped as wide."""
        words = self.line.text()
        if not words:
            return 0
        return self.line.fontMetrics().boundingRect(QRect(0, 0, wide, 10_000), Qt.TextFlag.TextWordWrap,
                                                    words).width()

    def set_ghost(self, ghost: bool) -> None:
        if ghost != self.ghost:
            self.ghost = ghost
            self.update(self.at)

    def line_width(self, width: int) -> int:
        if self.way == "away" or self.perched():
            return width
        return width - SPRITE_W - GAP - max(0, min(ROAM, width - SPRITE_W - GAP - LEAST_LINE))

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return max(SPRITE_H, self.line.heightForWidth(max(1, self.line_width(width))))

    def sizeHint(self) -> QSize:
        return QSize(SPRITE_W + GAP + LEAST_LINE, SPRITE_H)

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.pixmap is None or self.at.isNull():
            return
        painter = QPainter(self)
        painter.setOpacity(GHOST if self.ghost else 1.0)
        painter.drawPixmap(self.at.topLeft(), self.pixmap)
        if self.held is not None and self.carried is not None:
            place, clear = self.held
            painter.setOpacity(clear * (GHOST if self.ghost else 1.0))
            painter.drawPixmap(place.topLeft(), self.carried)
        painter.end()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if not self.perched():
            self.life.x = min(self.life.x, self.floor())
        self.shown = None  # its place changes with the floor's height
        self.draw()
        self.place_line()

    # --- in sight or not -------------------------------------------------------------------------

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        window = self.window()
        if window is not self:  # its minimising stops Bit; installed again, it is still installed once. Never
            window.installEventFilter(self)  # kept here: a window held by its own Bit would outlive its close
        self.draw()  # perched: over the board again
        self.resume()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self.pause()
        if self.perch is not None:
            self.perch.hide()  # its panel closed: no Bit anywhere

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.WindowStateChange and watched is self.window():
            if self.lively():
                self.resume()
            else:
                self.pause()
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self.way == "away" or not self.at.contains(event.position().toPoint()) or self.motion == "off":
            event.ignore()
            return
        self.poke()
