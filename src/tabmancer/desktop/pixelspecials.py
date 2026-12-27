"""Small pictures (pixelpictures) for what happens now and then: messages that become one on their way (SPECIALS, ways of
their own for the kinds of pixelflow) and the snail of a question nobody answers. Nothing plays them yet."""

from __future__ import annotations

import math
from collections.abc import Sequence

from PySide6.QtGui import QColor

from . import look
from .pixelflow import SIDE, Flow, Form, Kind, Line, Path, Point, Site
from .pixelpictures import Spot, Square, clamp, mix, smooth, stamp, tint

RUNS, WALKS = 11, 7  # steps of the cat in a second
QUICK, SLOW = 105.0, 14.0  # pixels a second: over it it runs, under it it stands


def _planted(gap: float, site: Site) -> Sequence[Point]:
    """One high leap onto the listener's hat, and it stands there."""
    h = min(40.0, 20 + 0.14 * gap)
    (x, up), (x1, up1) = site.beside(0, -site.hat), site.beside(0, -site.hat - 16)
    return [(0, 0, 0.7), (0.12 * gap, 0.6 * h, 1.1), (0.4 * gap, 1.2 * h, 0.95), (0.75 * gap, max(h, up1), 0.9), (x1, up1, 0.6),
            (x, up, 0.3, 1.75), (x, up, 2), (gap, 0, 4)]


def _flag(site: Site, path: Path, waits: list[tuple[float, float]]) -> list[Form]:
    start, stop = waits[0]
    return [Form("flag", start - 0.04, stop - 0.36, "fall", at=start + 0.1, dx=-14, flip=False)]


def _along_the_thread(gap: float, site: Site) -> Sequence[Point]:
    (x, up), (x1, up1) = site.beside(0, -site.hat), site.beside(0, -site.hat - 20)
    jump, half = gap - 30, 0.46 * gap
    return [(0, 0, 0.6), (0.2 * gap, 0, 0.55), (half - 8, 0, 0.4), (half, 0, 0.15, 1.0), (half + 10, 0, 0.5), (0.7 * gap, 0, 0.85),
            (jump - 14, 0, 0.8), (jump, 0, 0.12, 0.2), (jump + 3, 0.5 * up1, 1.1), (mix(jump, x1, 0.5), 1.05 * up1, 1.1), (x1, up1, 0.8),
            (x, up, 0.4, 0.95), (x, up, 0.5), (gap, 0, 1.4)]


def _cat(site: Site, path: Path, waits: list[tuple[float, float]]) -> list[Form]:
    half, crouch, hat = waits

    def sits(t: float) -> bool:
        return half[0] + 0.02 < t < half[1] - 0.02 or t > hat[0] + 0.08

    def frame(t: float) -> int:
        if sits(t):
            return 2 if math.sin(t * 7) > 0.1 else 3  # its tail
        speed = path.at(t)[4]
        return 1 if speed < SLOW or t > crouch[1] else math.floor(t * (RUNS if speed > QUICK else WALKS))

    def up(t: float) -> float:
        return 3 * abs(math.sin(t * 17)) if not sits(t) and t < crouch[0] and path.at(t)[4] > QUICK else 0.0

    return [Form("cat", path.out + 0.02, hat[1] - 0.14, "in", rise=0.34, sink=0.34, frame=frame, up=up)]


SPECIALS = {
    # a chequered flag on the listener's head, then confetti
    "done.flag": Kind("hop", "in", 0.36, (0.2, 0.2), 215, lambda gap: [], aimed=_planted, forms=_flag, like="done"),
    # walks along the thread, sits down half-way as cats do, trots on and jumps on the hat
    "own.cat": Kind("shot", "dive", 0.3, (0.24, 0.24), 170, lambda gap: [], aimed=_along_the_thread, forms=_cat, like="own"),
    # what the snail of a question waits for: straight along the link
    "answer.fetches": Kind("shot", "dive", 0.16, (0.26, 0.5), 170, lambda gap: [(0, 3, 1), (gap, 3, 1)], quicker=False, like="answer"),
}


class Snail:
    """A question nobody answers: from the one who owes the answer a snail goes to the one who asked, a step now and
    then, dots behind it for how far it came. The answer, once under way, takes it along. A moment of it is worked out
    from the time alone; between two steps it stands, and nothing needs painting."""

    STEPS = 8  # and then it waits by the asker
    STEP = 0.52  # what one takes
    WAKES = 0.5  # to be built, and before its first step
    AHEAD = 15.0  # of the answer that pushes it

    def __init__(self, way: Sequence[Spot], rims: tuple[float, float], colour: str, start: float, every: float = STEP) -> None:
        """way: from the one who owes it to the one who asked; every: seconds from a step to the next."""
        self.line, self.rims, self.colour = Line(way), rims, colour
        self.start, self.every = start, max(self.STEP, every)
        self.first = rims[0] + 19
        self.last = max(self.first, self.line.long - rims[1] - 40)
        self.flip = self.line.rows[-1][0] < self.line.rows[0][0]
        self.dots = tint(QColor(colour), QColor(look.GROUND), 0.30)
        self.hit = self.end = math.inf  # when the answer reaches it, and when it is in the asker with it
        self.answer: Flow | None = None

    def answered(self, flow: Flow) -> None:
        """The answer is on its way: along the same link, from the snail's head to the asker."""
        self.answer = flow
        t = flow.start
        while t < flow.lands and self._nose(t) < self._walked(t) - self.AHEAD:
            t += 0.01
        self.hit = t
        inside = self.line.long - 0.4 * self.rims[1]
        while t < flow.end and self._nose(t) + self.AHEAD < inside:
            t += 0.01
        self.end = t

    def _nose(self, now: float) -> float:
        """How far along the link the answer is."""
        path = self.answer.bodies[0].path
        return path.at(now - self.answer.start - self.answer.bodies[0].out)[8] * self.line.long

    def _step(self, now: float) -> tuple[int, float]:
        """How many steps it has done, and for how long it has been at the next one."""
        since = max(0.0, now - self.start - self.WAKES)
        done = min(self.STEPS, int(since / self.every))
        return done, since - done * self.every

    def _walked(self, now: float) -> float:
        done, at = self._step(now)
        more = smooth(at / (0.6 * self.STEP)) if done < self.STEPS else 0.0
        return mix(self.first, self.last, (done + more) / self.STEPS)

    def moves(self, now: float) -> bool:
        """Whether it looks another way a moment later."""
        done, at = self._step(now)
        return now < self.end and (now - self.start < self.WAKES or self.answer is not None or (done < self.STEPS and at < self.STEP))

    def squares(self, now: float, ratio: float = 1.0) -> list[Square]:
        if not self.start <= now <= self.end:
            return []
        pushed = now - self.hit
        s = self._walked(now) if pushed < 0 else self._nose(now) + self.AHEAD
        x, y = self.line.at(s)[:2]
        out = []
        side = 0.8 * smooth((0.1 - pushed) / 0.3)  # of a square: they go as the answer comes
        far = self.first - 9
        while side >= 0.2 and far < min(s, self.last) - 14:
            dx, dy = self.line.at(far)[:2]
            out.append(Square(dx, dy + 4.5, SIDE * side, self.dots))
            far += 6
        if smooth((pushed + 0.28) / 0.14) >= 0.5:  # it hears it coming and goes into its shell
            hop = 7 * abs(math.sin(pushed * 9)) * smooth(pushed * 8) if pushed > 0 else 0.0
            return out + stamp("s-shell", x, y - 11 - hop, self.colour, frame=max(0, math.floor(pushed * 16)), flip=self.flip, ratio=ratio)
        done, at = self._step(now)
        stretched = done < self.STEPS and now - self.start > self.WAKES and at / self.STEP < 0.55
        return out + stamp("s-snail", x, y - 2, self.colour, frame=int(stretched), flip=self.flip, ratio=ratio,
                           built=clamp((now - self.start) / self.WAKES), home=lambda i: (x, y + 4))
