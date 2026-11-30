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

Cheap when nothing happens: a still Bit is one picture, made once (Sprites keeps it). The 20 fps timer runs only
while Bit moves; a blink, the next move, a call or a doze is a single-shot timer, and asleep it breathes twice a
second. Nothing runs while its panel or the window is out of sight.

b picks how it lives, as in the terminal (config.json "mascot", one choice for both): lively ("pixels"; the
terminal's "blocks" reads so too), calm (bitmoves.CALM: no hops or spins, fewer moves) or away (no Bit; its line
stays). View ▸ Reduce motion on top: calm, or off (a still Bit, its pose changing with the news alone)."""

from __future__ import annotations

import dataclasses
import random
import time
from collections.abc import Callable, Iterable

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QHideEvent,
    QImage,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
    QResizeEvent,
    QShowEvent,
    qRgba,
)
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from .. import bitart, bitmoves
from ..config import merge_json, read_json
from ..rowwords import SPINNING
from ..sessions import Exit, Session
from ..viewmodel import state_of
from . import look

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
DRAWN = {"catch": "carry", "drop": "carry"}  # the window's own moves, drawn as these (the card's picture held)
HELD = (40, 22)  # the most a carried card's picture is across and down
SAME = 4.0  # octant pixels: a card's lane this near where it was is the same place (no carry)
GHOST = 0.25  # Bit passing behind its line's words: this see-through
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
            self.goal, self.then = None, REST  # another move: the run is off...
            if action != "catch":
                self.to = None
        if action not in ("carry", "catch", "drop"):
            self.carrying = False  # ...and a card's picture it held let go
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
        if then == "call":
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
        """Clicked: awake if drowsy, else a hop, or dizzy after a few quick clicks."""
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
        else:
            if self.action == "call":
                self.calls += 1  # the next call goes another way (bitmoves.CALLS)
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
        context = bitmoves.Context(
            beat=0 if still else self.beat, frame=0 if still else self.frame, direction=self.direction,
            distance=self.distance, gait=self.gait, height=self.height,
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

    def get(self, frame: bitart.Frame) -> tuple[tuple, QPixmap]:
        key = (frame.pose, effects_key(frame))
        pixmap = self.kept.get(key)
        if pixmap is None:
            if len(self.kept) >= self.most:
                self.kept.clear()
            pixmap = self.kept[key] = sprite(frame)
        return key, pixmap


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

    def changed(self) -> None:
        self.life.calm = self.way == "calm" or self.motion == "calm"
        self.hold_still()
        self.pause()
        self.draw()
        self.resume()

    def set_mood(self, working: int, waiting: int) -> None:
        """What the sessions do (mood): news wakes Bit; one needing you, a call."""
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

    def needs_you(self, where: Callable[[], int | None]) -> None:
        """A session needs you (front's alert): Bit runs under its card's lane and calls there. where: that lane's
        middle on the screen, asked once the board has the card where it goes (None: not in sight, and Bit calls
        where it stands)."""
        self.plan("call", None, None, where)

    def done(self, at: int | None, card: QPixmap | None, where: Callable[[], int | None]) -> None:
        """A session done (front's celebrate): Bit runs under its card where it is (at, on the screen), a picture
        of it (card) drops into its hands, and it carries it to the lane the card goes to (where, asked once the
        board has moved it), puts it down there and cheers. The card staying put: a cheer under it; out of
        sight: where Bit stands."""
        self.plan("cheer", at, card, where)

    def plan(self, then: str, at: int | None, card: QPixmap | None, where: Callable[[], int | None]) -> None:
        """The board's news, aimed on the event loop's next turn (the window moves the cards after it tells the
        news). Out of sight, away, or with motion off: nothing runs (the line and the call held still say it).
        News told in one reading: the last aimed, but a call is never lost to a cheer (one needing you first)."""
        if not self.lively():
            return
        if self.planned is not None and self.planned[0] == "call" and then != "call":
            return
        self.planned = (then, at, card, where)
        self.life.planned = True
        self.aimer.start()

    def aim(self) -> None:
        planned, self.planned = self.planned, None
        self.life.planned = False
        if planned is None or not self.lively():
            return
        then, at, card, where = planned
        life, to = self.life, self.floor_x(where())
        if then == "call":
            if to is None:
                life.call()
            else:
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
        return self.roam() / OCTANT

    def floor(self) -> float:
        """Octant pixels of the whole floor (a run goes anywhere on it)."""
        return max(0, self.width() - SPRITE_W) / OCTANT

    def floor_x(self, place: int | None) -> float | None:
        """Where Bit stands to be under a place on the screen (its middle under it); None off its floor."""
        if place is None:
            return None
        local = self.mapFromGlobal(QPoint(place, 0)).x()
        if not 0 <= local < self.width():
            return None
        return max(0.0, min((local - SPRITE_W / 2) / OCTANT, self.floor()))

    def draw(self) -> None:
        """Bit as the life has it now (and a card's picture it carries), drawn again only where it was and is,
        and only when it changed."""
        if self.way == "away":
            key, pixmap, at, held = None, None, QRect(), None
        else:
            key, pixmap = self.sprites.get(self.life.picture(self.accent))
            x = round(min(self.life.x, self.floor()) * OCTANT)
            at = QRect(x, self.height() - SPRITE_H, SPRITE_W, SPRITE_H)
            held = self.held_place(at)
        if held is None and self.life.then != "catch":
            self.carried = None  # put down, or let go (none on its way to its hands)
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
        held in front of it where bitmoves holds a box, going up into its lane (drop)."""
        life, card = self.life, self.carried
        if card is None or not life.holding() or at.isNull():
            return None
        hands = life.posed.prop_at if life.posed is not None else (55.0, 66.0)
        across, down = bitart.scale(CELL)
        size = card.deviceIndependentSize()
        w, h = round(size.width()), round(size.height())
        rest = QRect(at.x() + round(hands[0] * across) - w // 2, at.y() + round(hands[1] * down) - 2 - h // 2, w, h)
        if life.action == "catch":
            done = bitmoves.ease(min(1.0, (life.beat + 1) / CATCH))
            return rest.translated(0, -round((rest.bottom() + 1) * (1 - done))), round(done, 2)
        if life.action == "drop":
            done = bitmoves.ease(min(1.0, (life.beat + 1) / DROP))
            return rest.translated(0, -round((rest.bottom() + 1) * done)), round(1 - done, 2)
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
        return width - (0 if self.way == "away" else SPRITE_W + GAP + max(0, min(ROAM, width - SPRITE_W - GAP
                                                                                   - LEAST_LINE)))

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
        self.resume()

    def hideEvent(self, event: QHideEvent) -> None:
        super().hideEvent(event)
        self.pause()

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
        if self.life.out(self.span()):
            self.life.go_home(self.span())  # out under a lane: the click brings it back
        else:
            self.life.click(time.monotonic())
        self.dozer.stop()
        self.go()
