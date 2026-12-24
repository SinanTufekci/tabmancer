"""Bit's workshop, in the update's card (updatecard.UpdateCard): Bit on a stand, an arm on a rail over it. As each package
is here (updating.Progress.parts) the arm takes the new part of Bit off the belt and puts it in, and the old one hops into
a box: the light on its chest, its screen, its antenna and ears. While it waits the arm has other things to do with Bit, one
after the other, for as long as it takes. Then Bit, new, tries itself out, waits for you, turns on its stand and is off.
Called off, or failed with nothing changed: it gets its old parts back.

What comes when is the updater's to say; how long each thing takes, the scene's: told that all is ready while the arm is
still at it, the arm hurries. Calm or with motion off: a still picture a stage."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, replace

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from .. import bitart, updating
from ..bitart import Effect
from . import bitfine, bitpet
from .bitacts import TAU, during, ease, eyes, hang, mix, reach, up
from .bitbody import Body
from .bitfine import PIECES, Fine
from .statslook import INK, SEMI, SOFT, font

STAGES = ("preparing", "trying", "ready", "swapping", "restarting", "restart_waits", "failed", "cancelled")  # Bit is in the card
WIDE, HIGH = 294, 183  # what the scene is laid out in: narrower, all of it is smaller
FPS = 30
K = 2.5  # how many times as large as in the window Bit is here
BIT, FLOOR, STAND = 148.0, 170.0, 158.0  # the middle of the stand; the shop's floor; the stand's top
RAIL = 9.0
CRATE = (40.0, 183.0)
BELT_END = (250.0, 156.0)  # where a new part waits for the arm
HOME = (240.0, 96.0)  # the hand, with nothing to do
STEEL, STEEL_LOW, STEEL_HIGH, CLOTH = "#9aa3b0", "#565d6a", "#dfe4ea", "#78c4ff"
DULL = QColor(74, 68, 62)  # laid over what is old...
DULL_SHARE = 0.46  # ...so much of it
IDLE = ("wipe", "follow", "screw", "tickle", "knock")  # what the arm does while it waits, in turn
LONG = {"enter": 0.62, "wipe": 2.7, "follow": 3.0, "screw": 2.5, "tickle": 2.1, "knock": 1.8, "rest": 0.9, "chest": 2.0,
        "screen": 2.1, "ends": 2.5, "all": 1.9, "back": 1.5}
# when each part of a job is taken off and put in, seconds into it
TIMES = {"chest": {"chest": (0.75, 1.5)}, "screen": {"screen": (0.7, 1.55)},
         "ends": {"antenna": (0.55, 1.2), "left ear": (1.35, 1.7), "right ear": (1.75, 2.12)}}
NAP = 500  # ready and still: a look at the clock this often, till the next wave
WAVE_EVERY = 9.0


@dataclass
class Job:
    """What the arm is at: t of its LONG[what] seconds gone. path: where the hand goes, (when, where), from where it was."""

    what: str
    path: list[tuple[float, tuple[float, float]]] = field(default_factory=list)
    t: float = 0.0
    items: tuple[str, ...] = ()

    @property
    def left(self) -> float:
        return LONG[self.what] - self.t


def share(t: float, start: float, end: float) -> float:
    return max(0.0, min(1.0, (t - start) / (end - start)))


def arc(a: tuple[float, float], b: tuple[float, float], u: float, high: float) -> tuple[float, float]:
    return mix(a[0], b[0], u), mix(a[1], b[1], u) - high * 4 * u * (1 - u)


def here(parts: tuple[updating.Part, ...]) -> set[str]:
    """Which of Bit's parts have come: tabmancer is the light on its chest, Qt its screen, the others antenna and ears."""
    found: set[str] = set()
    names = {"chest": lambda n: n == "tabmancer", "screen": lambda n: n.startswith(("pyside6", "shiboken6"))}
    for part, whose in names.items():
        some = [p for p in parts if whose(p.name.lower())]
        if some and all(p.done for p in some):
            found.add(part)
    others = [p for p in parts if not any(whose(p.name.lower()) for whose in names.values())]
    if others and all(p.done for p in others):
        found |= {"antenna", "left ear", "right ear"}
    return found


class Scene(QWidget):
    """What it is told: tell, each Progress, the first being the stage the card opens in; let_go, the card folds or
    closes. over: called off, and Bit is itself again: the card may go on without it."""

    HEIGHT = 184
    over = Signal()

    def __init__(self, accent: str, version_now: str, motion: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.accent = bitpet.rgb(accent)
        self.old, self.new = version_now, version_now
        self.lively = motion == "full"
        self.now = updating.Progress()
        self.stage = ""
        self.t = 0.0  # its own clock
        self.since = 0.0  # when this stage's own act began: the arm was done with what it was at
        self.fitted: set[str] = set()  # Bit's new parts
        self.clean = 0.0  # how much of the helmet and the rest is as new
        self.dull = 0.0  # how old the old looks
        self.off: set[str] = set()  # taken off, and nothing there yet
        self.crated: list[str] = []
        self.arm = 1.0  # down from its rail, or up and out of sight
        self.bench = 1.0  # box and belt in sight
        self.flip = 0.0  # the number on the stand, turned to the new one
        self.job: Job | None = None
        self.turn = 0  # which of IDLE comes next
        self.hand = HOME
        self.body = Body()
        self.seen = Fine()
        self.marks: list[Effect] = []
        self.sparks: list[tuple[str, float]] = []  # a part that clicked in, and when
        self.loose: dict[tuple, QPixmap] = {}
        self.bits = [(random.Random(n).uniform(-1, 1), random.Random(n + 99).uniform(0.6, 1), n % 4) for n in range(26)]
        self.done_with = False
        self.spots = {name: self.at(name) for name in PIECES}
        self.ticker = QTimer(self)
        self.ticker.setTimerType(Qt.TimerType.PreciseTimer)
        self.ticker.setInterval(1000 // FPS)
        self.ticker.timeout.connect(self.step)

    # --- what it is told ------------------------------------------------------------------------------------------

    def tell(self, now: updating.Progress) -> None:
        first, was, self.now = not self.stage, self.stage, now
        self.new = now.version or self.new
        if now.stage != was:
            self.stage, self.since, self.done_with = now.stage, self.t, False
        if first or not self.lively:
            self.at_once(first)
        elif now.stage != was and self.job is not None and self.job.what in (*IDLE, "rest") and not self.working():
            self.drop_job()
        self.go()
        self.update()

    def let_go(self) -> None:
        self.ticker.stop()

    def working(self) -> bool:
        """Under way behind the scene, with nothing for Bit to show yet: the arm has the floor. pip and pipx put the new
        version in place at once (swapping, and nobody asked for the restart yet)."""
        return self.stage == "preparing" or self.stage == "swapping" and not self.now.asked

    def renewed(self) -> bool:
        return self.stage in ("trying", "ready", "restarting", "restart_waits") or self.stage == "swapping" and self.now.asked

    def numbered(self) -> bool:
        """Whether the new version is the one on the stand: it is in its place."""
        return (self.stage in ("restarting", "restart_waits") or self.stage == "swapping" and self.now.asked
                or self.stage == "ready" and not self.now.can_cancel)

    def restored(self) -> bool:
        return self.stage == "cancelled" or self.stage == "failed" and not self.now.touched

    def at_once(self, first: bool) -> None:
        """All as this stage has it, with no way there: opened in it, or a still picture."""
        self.job = None
        self.fitted = set(PIECES) if self.renewed() else here(self.now.parts) if self.working() else set()
        self.crated = [] if self.restored() else sorted(self.fitted)
        self.clean = 1.0 if self.renewed() else 0.0
        self.dull = 1.0 if self.working() or self.stage == "failed" else 0.0
        self.arm = 0.0 if self.renewed() or self.stage == "cancelled" else 1.0
        self.bench = 0.0 if self.numbered() else 1.0
        self.flip = 1.0 if self.numbered() else 0.0
        self.hand = self.path_end()
        if first and self.lively and self.working():
            self.dull = 0.0
            self.job = Job("enter")
        self.body.snap(self.pose()[0])
        self.seen, self.marks = self.pose()

    # --- the clock ------------------------------------------------------------------------------------------------

    def go(self) -> None:
        if self.lively and self.isVisible() and self.stage and not self.done_with:
            if not self.ticker.isActive():
                self.ticker.start()
        else:
            self.ticker.stop()

    def showEvent(self, _event) -> None:
        self.go()

    def hideEvent(self, _event) -> None:
        self.ticker.stop()

    def step(self) -> None:
        quiet = self.ticker.interval() == NAP
        self.move(NAP / 1000 if quiet else 1 / FPS)
        still = (self.stage in ("ready", "restart_waits", "failed") and self.job is None and self.body.settled
                 and self.t - self.since > 4 and not self.waving())
        if still != quiet:
            self.ticker.setInterval(NAP if still else 1000 // FPS)
        if not (still and quiet):
            self.update()

    def move(self, dt: float) -> None:
        """So much later."""
        self.t += dt
        if self.job is None:
            self.next_job()
        if self.job is not None:
            waits = self.working() and self.job.what in (*IDLE, "rest") and here(self.now.parts) - self.fitted
            hurry = 1.0 if self.job.what in ("all", "back", "enter") else 1.7 if waits else 1.0 if self.working() else 2.2
            self.at_job(self.job, dt * hurry)
        else:
            end = self.path_end()
            self.hand = tuple(a + (b - a) * min(1.0, dt * 5) for a, b in zip(self.hand, end, strict=True))
        busy = self.job is not None
        for name, to, quick in (("dull", 0.0 if self.stage == "cancelled" and not busy else 1.0, 2.2),
                                ("arm", 0.0 if (self.renewed() or self.stage == "cancelled") and not busy else 1.0, 2.0),
                                ("bench", 0.0 if self.numbered() and not busy else 1.0, 1.6),
                                ("flip", 1.0 if self.numbered() and not busy else 0.0, 1.7)):
            at = getattr(self, name)
            setattr(self, name, min(to, at + quick * dt) if to > at else max(to, at - quick * dt))
        pose, self.marks = self.pose()
        spinning = self.stage == "swapping" and self.now.asked and not busy and self.t - self.since < 2.0
        hard = ("turn", "body") if spinning else ()
        self.body.step(pose, hard=(*hard, "lift", "squash") if pose.lift else hard)
        self.seen = self.body.show(pose)
        self.sparks = [spark for spark in self.sparks if self.t - spark[1] < 0.4]
        if self.stage == "cancelled" and not busy and self.t - self.since > 2.4 and not self.done_with:
            self.done_with = True
            self.go()
            self.over.emit()

    # --- what the arm does ----------------------------------------------------------------------------------------

    def next_job(self) -> None:
        missing = set(PIECES) - self.fitted
        if self.working():
            come = here(self.now.parts) & missing
            what = ("chest" if "chest" in come else "screen" if "screen" in come else "ends" if come
                    else "rest" if self.turn % 2 else IDLE[self.turn // 2 % len(IDLE)])
            if not come:
                self.turn += 1
            self.begin(what, ("antenna", "left ear", "right ear") if what == "ends" else (what,) if come else ())
        elif self.renewed() and missing:
            self.begin("all", tuple(name for name in PIECES if name in missing))
        elif self.restored() and self.fitted:
            self.begin("back", tuple(name for name in PIECES if name in self.fitted))

    def begin(self, what: str, items: tuple[str, ...] = ()) -> None:
        belt = BELT_END[0], BELT_END[1] - {"chest": 24, "screen": 44, "ends": 32}.get(what, 0)
        head = STAND - 101  # over its helmet
        to = self.spots
        paths = {
            "chest": [(0.45, belt), (0.6, belt), (1.05, (BIT + 52, to["chest"][1] - 24)), (1.5, (to["chest"][0], to["chest"][1] - 8)),
                      (2.0, HOME)],
            "screen": [(0.45, belt), (0.6, belt), (1.1, (BIT + 44, to["screen"][1] - 34)), (1.55, (to["screen"][0], to["screen"][1] - 14)),
                       (2.1, HOME)],
            "ends": [(0.4, belt), (0.5, belt), (0.95, (BIT + 26, to["antenna"][1] - 22)), (1.2, (to["antenna"][0], to["antenna"][1] - 10)),
                     (1.55, (to["left ear"][0] - 8, to["left ear"][1] - 30)), (1.7, (to["left ear"][0], to["left ear"][1] - 6)),
                     (1.98, (to["right ear"][0] + 4, to["right ear"][1] - 34)), (2.12, (to["right ear"][0], to["right ear"][1] - 6)), (2.5, HOME)],
            "wipe": [(0.4, (BIT - 58, head + 4)), *((0.4 + 1.9 * n / 6, (BIT - 58 + 118 * n / 6, head + (14 if n % 2 else 0))) for n in range(1, 7)),
                     (2.7, HOME)],
            "follow": [(0.5, (BIT + 34, to["screen"][1] - 6)), (1.0, (BIT - 40, to["screen"][1] - 14)), (1.5, (BIT + 40, to["screen"][1] - 14)),
                       (2.0, (BIT, to["antenna"][1] - 14)), (2.35, (BIT, to["antenna"][1] - 14)), (3.0, HOME)],
            "screw": [(0.5, (BIT + 40, to["chest"][1] - 26)), (0.75, (to["chest"][0] + 16, to["chest"][1] - 12)),
                      (1.95, (to["chest"][0] + 16, to["chest"][1] - 12)), (2.5, HOME)],
            "tickle": [(0.45, (BIT + 40, to["chest"][1] - 14)), (1.6, (BIT + 40, to["chest"][1] - 14)), (2.1, HOME)],
            "knock": [(0.45, (BIT + 8, head - 12)), (0.58, (BIT + 8, head + 3)), (0.74, (BIT + 8, head - 11)), (0.88, (BIT + 8, head + 3)),
                      (1.1, (BIT + 14, head - 14)), (1.8, HOME)],
            "rest": [(0.9, HOME)], "all": [(0.5, (HOME[0] + 4, HOME[1] - 40)), (1.9, (HOME[0] + 4, HOME[1] - 40))],
            "back": [(0.5, (HOME[0] + 4, HOME[1] - 40)), (1.5, (HOME[0] + 4, HOME[1] - 40))],
        }
        self.job = Job(what, [(0.0, self.hand), *paths[what]], items=items)

    def times(self, job: Job, name: str) -> tuple[float, float]:
        if job.what in ("all", "back"):
            at = 0.05 + 0.2 * job.items.index(name)
            return at, at + 0.55
        return TIMES[job.what][name]

    def at_job(self, job: Job, dt: float) -> None:
        before, job.t = job.t, job.t + dt
        for name in job.items:
            taken, put = self.times(job, name)
            if before < taken <= job.t:
                self.off.add(name)
                if job.what == "back":
                    self.fitted.discard(name)
                    if name in self.crated:
                        self.crated.remove(name)
            if before < put <= job.t:
                self.off.discard(name)
                self.sparks.append((name, self.t))
                if job.what != "back":
                    self.fitted.add(name)
            if job.what != "back" and before < taken + 0.5 <= job.t:
                self.crated.append(name)
        if job.what == "wipe":
            self.clean = max(self.clean, share(job.t, 0.4, 2.3))
        elif job.what == "all":
            self.clean = max(self.clean, share(job.t, 0.1, 1.5))
        elif job.what == "back":
            self.clean = min(self.clean, 1 - share(job.t, 0.1, 1.2))
        for (ta, a), (tb, b) in zip(job.path, job.path[1:], strict=False):
            if ta <= job.t < tb:
                u = ease((job.t - ta) / (tb - ta))
                self.hand = mix(a[0], b[0], u), mix(a[1], b[1], u)
        if job.t >= LONG[job.what]:
            self.drop_job()

    def drop_job(self) -> None:
        self.job, self.since = None, self.t

    def path_end(self) -> tuple[float, float]:
        if self.stage == "failed":
            return HOME[0] + 6, HOME[1] + 26 + (1.5 * math.sin(self.t * 1.7) if self.lively else 0.0)  # hung down
        return HOME

    # --- what Bit does --------------------------------------------------------------------------------------------

    def waving(self) -> bool:
        return self.lively and (self.t - self.since) % WAVE_EVERY < 2.2

    def pose(self) -> tuple[Fine, list[Effect]]:
        """What Bit is about now, and the signs round it."""
        s, job = self.t - self.since, self.job
        breath = math.sin(self.t * TAU / 3.4) if self.lively else 0.0
        lamps = {"beacon": 0.95 if "antenna" in self.fitted else 0.3, "chest": 0.95 if "chest" in self.fitted else 0.25}
        base = replace(Fine(squash=1 + 0.008 * breath, head_y=-0.4 * breath, left=hang(10), right=hang(10)), **lamps)
        if job is not None:
            made, marks = self.pose_at(job, base)
        elif self.working() or not self.lively and self.stage in ("trying", "ready"):
            made, marks = (replace(base, look=(2.0, 0.5)) if self.working() else
                           replace(base, lids=eyes("happy"), right=up(4), blush=True)), []
        else:
            made, marks = getattr(self, f"_{self.stage}", lambda s_, b: (b, []))(s, base)
        return bitart.themed(made, self.accent), marks

    def pose_at(self, job: Job, b: Fine) -> tuple[Fine, list[Effect]]:
        t, what = job.t, job.what
        to_hand = max(-3.2, min(3.2, (self.hand[0] - BIT) / 22)), max(-3.0, min(3.0, (self.hand[1] - self.spots["screen"][1]) / 16))
        clicked = max((1 - share(self.t, at, at + 0.24) for _, at in self.sparks), default=0.0)
        b = replace(b, squash=b.squash - 0.05 * math.sin(math.pi * clicked))
        if what == "enter":
            u = t / LONG["enter"]
            air = u < 0.66
            return replace(b, lift=26.0 * (1 - (u / 0.66) ** 2) if air else 0.0, squash=1.05 if air else 1 - 0.14 * math.sin(math.pi * (u - 0.66) / 0.34),
                           left=up(4) if air else hang(40), right=up(4) if air else hang(40), knees=0.5 if air else 0.0,
                           lids=eyes("happy" if air else "squint")), []
        if what == "wipe":
            s = during(t, 0.4, 2.3, 0.2)
            return replace(b, tilt=5 * math.sin(t * 5.2) * s, lids=eyes("closed" if 0.6 < t < 2.2 else "open"), blush=t > 1.6, look=to_hand), []
        if what == "follow":  # its eyes go after the hand, then its head
            over = 2.0 < t < 2.5
            return replace(b, look=to_hand, turn=to_hand[0] * 5, tilt=to_hand[0] * 1.2, lids=eyes("big" if over else "wide")), []
        if what == "screw":
            twist = math.sin((t - 0.75) * TAU * 1.6) * during(t, 0.75, 1.95, 0.15)
            return replace(b, look=(1.2, 3.0), head_y=1.0, tilt=1.6 * twist, hip=(0.7 * twist, 0.0), lids=eyes("focused" if abs(twist) > 0.1 else "open"),
                           left=hang(20), right=hang(26)), []
        if what == "tickle":
            on = during(t, 0.5, 1.7, 0.12)
            shake = math.sin(t * TAU * 4.2) * on
            return replace(b, tilt=-6 * on + 3 * shake, lean=-3.0 * on, hip=(-1.4 * on + 0.5 * shake, 0.0), squash=1 + 0.02 * shake, blush=on > 0.2,
                           lids=eyes("happy" if on > 0.2 else "open"), left=hang(30 + 12 * shake), right=reach(70, 64) if on > 0.4 else hang(10)), []
        if what == "knock":
            hit = max(during(t, 0.56, 0.7, 0.05), during(t, 0.86, 1.0, 0.05))
            return replace(b, head_y=2.4 * hit, squash=1 - 0.05 * hit, look=(0.6, -3.0 if t < 1.5 else 0.0),
                           lids=eyes("blink" if hit > 0.4 else "big" if 1.0 < t < 1.5 else "open"), tilt=4.0 * during(t, 1.0, 1.6)), []
        if what in ("chest", "screen", "ends"):
            first_off, last = self.times(job, job.items[0])[0], self.times(job, job.items[-1])[1]
            if what == "chest":
                down = during(t, 0.6, last + 0.1)
                return replace(b, look=(mix(to_hand[0], 0.0, down), mix(to_hand[1], 3.0, down)), head_y=1.2 * down,
                               lids=eyes("happy" if t > last else "wide" if t > first_off else "open"),
                               left=hang(10 + 16 * down), right=hang(10 + 16 * down)), []
            if what == "screen":
                gone = t - last
                return replace(b, lids=eyes("blink" if 0.2 < gone < 0.3 else "wide" if gone > 0 else "open"), look=(0.0, 0.0) if gone < 0 else to_hand), []
            tilt = 5 * during(t, 1.62, 1.85, 0.06) - 5 * during(t, 2.05, 2.3, 0.06)
            return replace(b, look=to_hand, tilt=tilt, lids=eyes("happy" if t > last else "open")), []
        if what in ("all", "back"):
            gone = during(t, 0.0, 1.5, 0.2)
            return replace(b, lids=eyes("squint" if self.off else "wide"), left=hang(10 + 22 * gone), right=hang(10 + 22 * gone),
                           tilt=2.5 * math.sin(t * 15) * gone), []
        return replace(b, look=to_hand if (self.t % 5) < 3 else (0.0, 0.0), lids=eyes("blink" if self.t % 2.7 < 0.12 else "open")), []

    def _trying(self, s: float, b: Fine) -> tuple[Fine, list[Effect]]:
        """New, it tries what it has: its head, one arm, the other, both, a turn to each side; and again, slower."""
        t = s % 5.4
        roll = 13 * math.sin(TAU * t / 1.0) * during(t, 0.0, 1.0, 0.1)
        side = 16 * during(t, 2.7, 3.3) - 16 * during(t, 3.4, 4.0)
        left, right = 1.1 < t < 1.6 or 2.05 < t < 2.6, 1.55 < t < 2.6
        return replace(b, tilt=roll, turn=side, look=(0.0, -3.0) if t < 1.0 else (side / 6, 0.0), left=up(2) if left else hang(10),
                       right=up(2) if right else hang(10), lids=eyes("open") if t < 1.1 or t > 2.7 else eyes("happy", "open") if t < 1.55 else eyes("happy"),
                       blush=1.1 < t < 2.7), []

    def _ready(self, s: float, b: Fine) -> tuple[Fine, list[Effect]]:
        """It waves at you, and then waits, glad; a wave now and then."""
        if self.waving():
            swing = math.sin(s * TAU * 2.2)
            return replace(b, lids=eyes("happy"), right=up(2 + 24 * swing), tilt=-4 + 1.6 * swing, hip=(-1.4, 0.0), blush=True), []
        return replace(b, squash=1.0, head_y=0.0, lids=eyes("happy" if s % WAVE_EVERY < 4 else "open"), blush=True), []

    def _swapping(self, s: float, b: Fine) -> tuple[Fine, list[Effect]]:
        """Twice round on its stand as the number turns; then it waits there, up and down on its toes."""
        if not self.lively:
            return replace(b, lids=eyes("happy")), []
        if s < 1.8:
            out = math.sin(math.pi * share(s, 0.2, 1.7))
            return replace(b, turn=720 * ease(share(s, 0.2, 1.7)) % 360, left=hang(10 + 36 * out), right=hang(10 + 36 * out), lids=eyes("happy")), []
        t = (s - 1.8) % 6.0
        side = during(t, 0.4, 2.0) - during(t, 2.4, 4.0)
        toe = max(0.0, math.sin(t * TAU * 1.5)) * during(t, 4.2, 5.8)
        return replace(b, look=(3.0 * side, -0.4), turn=12 * side, tilt=2 * side, right_foot=2.2 * toe, lids=eyes("happy" if t > 4.1 else "open")), []

    def _restarting(self, s: float, b: Fine) -> tuple[Fine, list[Effect]]:
        """Off it goes: hops, both arms up, till the window closes."""
        if not self.lively:
            return replace(b, lids=eyes("happy"), left=up(4), right=up(4), blush=True), []
        u = s % 0.8 / 0.62
        air = max(0.0, 4 * u * (1 - u)) if u < 1 else 0.0
        swing = math.sin(s * TAU * 2.4)
        return replace(b, lift=(17 if s < 0.8 else 9) * air, squash=1.05 if air else 0.92, knees=0.5 * air, left=up(4 + 16 * swing), right=up(4 - 16 * swing),
                       eyes="star" if s < 0.8 else "open", lids=None if s < 0.8 else eyes("happy"), blush=True), []

    def _restart_waits(self, s: float, b: Fine) -> tuple[Fine, list[Effect]]:
        """All is in place, but the window stayed: it sits down on its stand and wiggles its feet."""
        moves = 1.0 if self.lively and s % WAVE_EVERY < 4 else 0.0
        foot = math.sin(s * TAU * 1.3) * moves
        return replace(b, squash=1.0, head_y=0.0, sitting=True, left_foot=max(0.0, 1.8 * foot), right_foot=max(0.0, -1.8 * foot),
                       left=hang(26), right=up(2 + 22 * math.sin(s * TAU * 2.2)) if self.waving() else hang(26),
                       lids=eyes("happy"), blush=True), []

    def _failed(self, s: float, b: Fine) -> tuple[Fine, list[Effect]]:
        """Not what it hoped for. After a while it only stands there."""
        at_first = 1.0 if self.lively and s < 8 else 0.0
        sway = math.sin(s * 1.9) * at_first
        a = (s / 1.3) % 1
        drop = [Effect("sweat", 84 + 1.5 * a, 20 + 20 * a * a, size=0.6 + 0.4 * ease(a * 3), alpha=min(1.0, 6 * a) * (1 - a) ** 0.5)] if at_first else []
        return replace(b, squash=0.985, head_y=1.4, look=(2.2 * sway, 1.4), turn=7 * sway, tilt=2 * sway, left=reach(51, 67), right=reach(59, 67),
                       lids=eyes("worried"), antenna=-12), drop

    def _cancelled(self, s: float, b: Fine) -> tuple[Fine, list[Effect]]:
        """Its old self again: it looks down itself, and nods."""
        nod = max(0.0, math.sin((s - 0.8) * TAU * 1.7)) * during(s, 0.8, 1.9, 0.1) if self.lively else 0.0
        looks = during(s, 0.0, 0.75, 0.12) if self.lively else 0.0
        return replace(b, look=(0.0, 3.0 * looks), head_y=1.4 * looks + 3.0 * nod, lids=eyes("open" if s < 0.75 and self.lively else "happy"),
                       left=hang(10 + 20 * looks), right=hang(10 + 20 * looks), beacon=0.8, chest=0.8), []

    # --- how it is drawn ------------------------------------------------------------------------------------------

    def at(self, name: str) -> tuple[float, float]:
        """Where a part is on Bit, standing on its stand."""
        middle = bitfine.Drawing(Fine()).where(name, K).boundingRect().center()
        if name not in ("chest", "screen"):  # their areas reach out past them
            across, down = PIECES[name]
            screen = bitfine.Drawing(Fine()).where("screen", K).boundingRect().center()
            return BIT + (across - 55) * bitfine.SX * K, STAND + screen.y() + (down - 41.5) * bitfine.SY * K
        return BIT + middle.x(), STAND + middle.y()

    def piece(self, name: str, old: bool) -> QPixmap:
        """A part by itself, old or new, its middle in the middle."""
        ratio = self.devicePixelRatioF()
        key = name, old, ratio
        if key not in self.loose:
            image = self.blank(150, 90, ratio)
            p = QPainter(image)
            p.translate(75, 45)
            bitfine.piece(p, name, K, self.accent)
            p.end()
            if old:
                self.age(image, 1.0)
            self.loose[key] = QPixmap.fromImage(image)
        return self.loose[key]

    @staticmethod
    def blank(wide: float, high: float, ratio: float) -> QImage:
        image = QImage(math.ceil(wide * ratio), math.ceil(high * ratio), QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        image.fill(Qt.GlobalColor.transparent)
        return image

    @staticmethod
    def age(image: QImage, much: float) -> None:
        """A picture as old as this: its colours gone dull."""
        p = QPainter(image)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
        colour = QColor(DULL)
        colour.setAlphaF(DULL_SHARE * much)
        p.fillRect(QRectF(0, 0, image.width(), image.height()), colour)
        p.end()

    def draw_piece(self, p: QPainter, name: str, at: tuple[float, float], old: bool, turn: float = 0.0, size: float = 1.0) -> None:
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(*at)
        p.rotate(turn)
        p.scale(size, size)
        p.drawPixmap(QPointF(-75, -45), self.piece(name, old))
        p.restore()

    def paintEvent(self, _event: QPaintEvent) -> None:
        if not self.stage:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = min(1.0, self.width() / WIDE)
        p.translate((self.width() - WIDE * size) / 2, self.height() - HIGH * size)
        p.scale(size, size)
        self.draw_shop(p)
        self.draw_confetti(p)
        self.draw_bit(p)
        self.draw_flying(p)
        if self.arm > 0:
            p.save()
            p.translate(0, -130 * ease(1 - self.arm))
            self.draw_arm(p)
            p.restore()
        self.draw_sparks(p)
        p.end()

    @staticmethod
    def box(p: QPainter, x: float, y: float, w: float, h: float, colour: str) -> None:
        p.fillRect(QRectF(round(x), round(y), round(w), round(h)), QColor(colour))

    def draw_shop(self, p: QPainter) -> None:
        self.box(p, 0, RAIL - 3, WIDE, 2, "#32323c")
        away = ease(1 - self.bench)
        if away < 1:
            right = 80 * away
            self.box(p, 218 + right, FLOOR - 14, WIDE, 4, "#454b57")
            self.box(p, 218 + right, FLOOR - 10, WIDE, 5, "#23262d")
            self.box(p, 226 + right, FLOOR - 5, 4, 18, "#2a2d35")
            runs = self.t * 26 if self.job is not None and self.working() else 0.0
            for n in range(8):
                x = 218 + (n * 12 - runs) % 96
                if x + right < WIDE:
                    self.box(p, x + right, FLOOR - 9, 3, 3, "#454b57")
            x, y = CRATE[0] - 90 * away, CRATE[1]
            lie = {"chest": (-11, 6, -18), "screen": (3, 2, 12), "antenna": (12, -3, 26), "left ear": (-15, -1, 0), "right ear": (17, 5, 0)}
            for name in self.crated:
                dx, dy, turn = lie[name]
                self.draw_piece(p, name, (x + dx, y - 33 + dy), True, turn, 0.42)
            self.box(p, x - 25, y - 30, 50, 30, "#8a7350")
            self.box(p, x - 25, y - 30, 50, 4, "#a38a63")
            self.box(p, x - 25, y - 4, 50, 4, "#6f5b3e")
            self.words(p, x, y - 11, self.old, "#1d1810")
        self.box(p, BIT - 50, STAND, 100, 3, "#6b7280")
        self.box(p, BIT - 54, STAND + 3, 108, 5, "#454b57")
        self.box(p, BIT - 30, STAND + 8, 60, 17, "#2a2d35")
        p.save()
        p.translate(BIT, STAND + 17)
        p.scale(1, max(0.04, abs(math.cos(math.pi * self.flip))))
        self.words(p, 0, 4, self.new if self.flip > 0.5 else self.old, INK if self.flip > 0.5 else SOFT)
        p.restore()

    @staticmethod
    def words(p: QPainter, x: float, y: float, words: str, colour: str) -> None:
        p.setFont(font(11, SEMI))
        p.setPen(QColor(colour))
        p.drawText(QRectF(x - 40, y - 12, 80, 16), Qt.AlignmentFlag.AlignCenter, words)

    def draw_bit(self, p: QPainter) -> None:
        """Bit on its stand: what is new of it as it is, the rest dull, and what is behind a part that is off."""
        drawing = bitfine.Drawing(self.seen)
        p.save()
        p.translate(BIT, STAND)
        drawing.under(p, K)
        whole = self.fitted >= set(PIECES) and self.clean >= 1 and not self.off
        if whole or self.dull <= 0 and not self.off:
            drawing.figure(p, K)
            drawing.over(p, K, effects=self.marks)
            p.restore()
            return
        left, top, wide, high = -100, -150, 200, 160
        fresh = self.blank(wide, high, self.devicePixelRatioF())
        q = QPainter(fresh)
        q.translate(-left, -top)
        drawing.figure(q, K)
        q.end()
        made, areas = fresh.copy(), {name: drawing.where(name, K) for name in PIECES}
        self.age(made, self.dull)
        q = QPainter(made)  # put together in one picture: an edge drawn twice would be twice as dark
        q.translate(-left, -top)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        new = QPainterPath()
        new.addRect(QRectF(left, top, 40 + 124 * self.clean if self.clean else 0, high))  # as far as the cloth has been
        for name, area in areas.items():
            new = new.united(area) if name in self.fitted else new.subtracted(area)
        q.setClipPath(new)
        q.drawImage(QPointF(left, top), fresh)
        q.setClipping(False)
        for name in self.off - {"chest", "screen"}:
            q.fillPath(areas[name], Qt.GlobalColor.transparent)
        q.end()
        p.drawImage(QPointF(left, top), made)
        for name in ("chest", "screen"):
            if name in self.off:
                self.draw_behind(p, name, areas[name])
        booted = min((self.t - at for name, at in self.sparks if name == "screen"), default=1.0)
        if booted < 0.2:  # the new screen's first moment: a line
            glass = areas["screen"].boundingRect()
            p.fillPath(areas["screen"], QColor(*bitart.VISOR))
            w = 62 * ease(booted / 0.16)
            p.fillRect(QRectF(glass.center().x() - w / 2, glass.center().y() - 1, w, 2), QColor("#e8f4ff"))
        if "screen" not in self.off and booted >= 0.2:
            drawing.over(p, K, effects=self.marks)
        p.restore()

    def draw_behind(self, p: QPainter, name: str, area: QPainterPath) -> None:
        """What is behind a part that is off: wheels behind the screen, wires behind the light."""
        p.save()
        p.setClipPath(area)
        p.fillPath(area, QColor("#22262e"))
        at = area.boundingRect().center()
        p.setPen(Qt.PenStyle.NoPen)
        if name == "screen":
            for dx, dy, r, way in ((-19, 3, 11, 1), (2, -6, 8, -1), (19, 4, 12, 1)):
                p.save()
                p.translate(at.x() + dx, at.y() + dy)
                p.rotate(self.t * 900 * way / r)
                p.setBrush(QColor("#7b8492"))
                p.drawEllipse(QPointF(0, 0), r - 2, r - 2)
                for n in range(8):
                    p.save()
                    p.rotate(n * 45)
                    p.drawRect(QRectF(-1.7, -r, 3.4, 3.4))
                    p.restore()
                p.setBrush(QColor("#262a33"))
                p.drawEllipse(QPointF(0, 0), 2.8, 2.8)
                p.restore()
        else:
            for n, colour in enumerate((QColor(*self.accent), QColor(CLOTH), QColor("#fac848"))):
                p.fillRect(QRectF(at.x() - 8 + n * 7, at.y() - 10, 2, 20), colour)
        p.restore()

    def draw_flying(self, p: QPainter) -> None:
        """Parts on their way with nobody's hand on them: a new one in on the belt, an old one into the box; all of them
        at the end, and back out of the box when it is called off."""
        job = self.job
        if job is None:
            return
        low = {"chest": 9, "screen": 19, "antenna": 14}
        crate = CRATE[0], CRATE[1] - 34
        for name in job.items:
            taken, put = self.times(job, name)
            out = share(job.t, taken, taken + 0.5)
            if job.what == "back":
                if 0 < out < 1:
                    self.draw_piece(p, name, arc(self.spots[name], (WIDE + 40, FLOOR - 30), out, 26), False, 200 * out)
                back = share(job.t, taken, put)
                if 0 < back < 1:
                    self.draw_piece(p, name, arc(crate, self.spots[name], back, 40), True, -240 * (1 - back), mix(0.42, 1, back))
                continue
            if 0 < out < 1:
                self.draw_piece(p, name, arc(self.spots[name], crate, out, 44), True, -240 * out, mix(1, 0.42, out))
            if job.what == "all":
                come = share(job.t, taken, put)
                if 0 < come < 1:
                    self.draw_piece(p, name, arc((WIDE + 30, BELT_END[1] - 20), self.spots[name], come, 34), False, 200 * (1 - come))
        lead = job.items[0] if job.what in TIMES else ""
        if lead and job.t < 0.5:
            self.draw_piece(p, lead, (mix(WIDE + 50, BELT_END[0], ease(share(job.t, 0.0, 0.42))), BELT_END[1] - low[lead]), False)

    def holds(self) -> str:
        """What is in the hand: a part, the cloth, the wrench."""
        job = self.job
        if job is None:
            return ""
        if job.what in TIMES:
            since = 0.5
            for name in job.items:
                put = self.times(job, name)[1]
                if since <= job.t < put:
                    return name
                since = put + 0.12
            return ""
        return {"wipe": "cloth", "screw": "wrench"}.get(job.what, "") if 0.2 < job.t < LONG[job.what] - 0.25 else ""

    def draw_arm(self, p: QPainter) -> None:
        """A carriage on the rail, two links, two fingers. The carriage keeps to its right, the elbow low."""
        hx, hy = self.hand
        top, long = RAIL + 9, 60.0
        down = hy - 14 - top
        cx = min(WIDE - 36.0, hx + math.sqrt(max(0.0, 112.0 ** 2 - down * down)))
        dx = hx - cx
        far = min(2 * long - 0.5, max(12.0, math.hypot(dx, down)))
        way = math.atan2(down, dx) - math.acos(min(1.0, far / (2 * long)))
        elbow, wrist = (cx + math.cos(way) * long, top + math.sin(way) * long), (hx, hy - 14)

        def link(a: tuple[float, float], b: tuple[float, float], wide: float, colour: str) -> None:
            p.setPen(QPen(QColor(colour), wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(*a), QPointF(*b))

        self.box(p, cx - 15, RAIL - 1, 30, 7, STEEL_LOW)
        self.box(p, cx - 11, RAIL + 6, 22, 5, STEEL)
        for a, b in (((cx, top), elbow), (elbow, wrist)):
            link(a, b, 8, STEEL_LOW)
            link(a, b, 4.4, STEEL)
        p.setPen(Qt.PenStyle.NoPen)
        for (x, y), r in (((cx, top), 5.5), (elbow, 6.0), (wrist, 5.0)):
            p.setBrush(QColor(STEEL_LOW))
            p.drawEllipse(QPointF(x, y), r, r)
            p.setBrush(QColor(STEEL_HIGH))
            p.drawEllipse(QPointF(x, y), r - 3, r - 3)
        held = self.holds()
        if held in PIECES:
            self.draw_piece(p, held, (hx, hy + {"chest": 8, "screen": 14, "antenna": 10}.get(held, 6)), False)
        elif held == "cloth":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#4f93c8"))
            p.drawRoundedRect(QRectF(hx - 12, hy + 4, 24, 8), 3, 3)
            p.setBrush(QColor(CLOTH))
            p.drawRoundedRect(QRectF(hx - 14, hy - 2, 28, 10), 3, 3)
        elif held == "wrench":
            p.save()
            p.translate(hx, hy)
            p.rotate(52 + 24 * math.sin((self.job.t - 0.75) * TAU * 1.6) * during(self.job.t, 0.75, 1.95, 0.15))
            link((0, -4), (0, 14), 5, "#2c313a")
            link((0, -4), (0, 14), 3, STEEL_HIGH)
            p.setPen(QPen(QColor(STEEL_HIGH), 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(-5, 13, 10, 10), 130 * 16, 280 * 16)
            p.restore()
        job = self.job
        shut = 4.0 if held or job is not None and job.what in ("follow", "knock") else 9.0
        if job is not None and job.what == "tickle":
            shut = 5.0 + 3.0 * math.sin(job.t * TAU * 4.2)
        for side in (-1, 1):
            link((hx + side * 3, hy - 11), (hx + side * shut, hy - 6), 3, STEEL_HIGH)
            link((hx + side * shut, hy - 6), (hx + side * (shut - 1), hy + 1), 3, STEEL_HIGH)

    def draw_sparks(self, p: QPainter) -> None:
        """A part clicks in: short lines round it."""
        for name, at in self.sparks:
            u = (self.t - at) / 0.36
            if not 0 < u < 1:
                continue
            x, y = self.spots[name]
            rx, ry = {"screen": (56, 30), "chest": (24, 16)}.get(name, (13, 13))
            p.setPen(QPen(QColor(232, 244, 255, round(230 * (1 - u))), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            for n in range(12 if name == "screen" else 8):
                a = TAU * (n + 0.5) / (12 if name == "screen" else 8)
                near, out = 1 + 0.18 * u, 1.10 + 0.30 * ease(u)
                p.drawLine(QPointF(x + math.cos(a) * rx * near, y + math.sin(a) * ry * near), QPointF(x + math.cos(a) * rx * out, y + math.sin(a) * ry * out))

    def draw_confetti(self, p: QPainter) -> None:
        """Off with the new version: a handful of small squares."""
        s = self.t - self.since
        if self.stage == "restarting" and self.lively and self.job is None and s < 2.4:
            colours = (QColor(*self.accent), QColor(CLOTH), QColor("#fac848"), QColor("#e6eaf0"))
            for n, (way, high, colour) in enumerate(self.bits):
                t = s - 0.12 - 0.01 * n
                if t > 0:
                    side = 4 if n % 3 else 3
                    self.square(p, BIT + way * 135 * (1 - math.exp(-2.2 * t)), 88 - 150 * high * t + 125 * t * t, side, colours[colour])

    @staticmethod
    def square(p: QPainter, x: float, y: float, side: float, colour: QColor) -> None:
        if y < FLOOR + 8:
            p.fillRect(QRectF(round(x), round(y), side, side), colour)
