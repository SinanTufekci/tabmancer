"""The snail of a question nobody answers, and the way its answer goes. Nothing plays it yet."""

from __future__ import annotations

import math
from collections.abc import Sequence

from PySide6.QtGui import QColor

from . import look
from .pixelflow import SIDE, Flow, Kind, Line
from .pixelpictures import Spot, Square, clamp, mix, smooth, stamp, tint

SPECIALS = {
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
    BOX = (-24.0, -26.0, 24.0, 1.0)  # all of it, round where it is on the link

    def __init__(self, way: Sequence[Spot], rims: tuple[float, float], colour: str, start: float, every: float = STEP,
                 words: Sequence[tuple[float, float, float, float]] = (), others: Sequence[tuple[float, float, float, float]] = (),
                 scale: float = 1.0) -> None:
        """way: from the one who owes it to the one who asked; every: seconds from a step to the next; words: the boxes
        (left, top, right, bottom) it must not stand on; others: those of the heads it passes, which it keeps off where
        there is room to; scale: of all of it, on a small map."""
        self.line, self.rims, self.colour, self.scale = Line(way), rims, colour, scale
        self.start, self.every = start, max(self.STEP, every)
        self.first = rims[0] + 19 * scale
        self.last = max(self.first, self.line.long - rims[1] - 40 * scale)
        while self.first < self.last and self._covers(self.first, words):
            self.first += 3
        while self.last > self.first and self._covers(self.last, words):
            self.last -= 3
        self.stops = self._stops([*words, *others])
        self.flip = self.line.rows[-1][0] < self.line.rows[0][0]
        self.dots = tint(QColor(colour), QColor(look.GROUND), 0.30)
        self.hit = self.end = math.inf  # when the answer reaches it, and when it is in the asker with it
        self.answer: Flow | None = None

    @property
    def room(self) -> float:
        """How far it has to go."""
        return self.last - self.first

    def _stops(self, taken: Sequence[tuple[float, float, float, float]]) -> list[float]:
        """Where it stands after each step: evenly along its way, or as near that as it is on nothing."""
        out: list[float] = []
        for k in range(self.STEPS + 1):
            even, least = mix(self.first, self.last, k / self.STEPS), out[-1] if out else self.first
            tries = (even + way * far for far in range(0, math.ceil(self.room) + 3, 3) for way in (-1, 1))
            free = next((s for s in tries if least <= s <= self.last and not self._covers(s, taken)), None)
            if free is None:  # no room farther on: rather a step left out
                free = max(least, even) if self._covers(least, taken) else least
            out.append(free)
        return out

    def _covers(self, s: float, words: Sequence[tuple[float, float, float, float]]) -> bool:
        x, y = self.line.at(s)[:2]
        left, top, right, bottom = (at + by * self.scale for at, by in zip((x, y, x, y), self.BOX))
        return any(left < r and l < right and top < b and t < bottom for l, t, r, b in words)

    def answered(self, flow: Flow) -> None:
        """The answer is on its way: along the same link, from the snail's head to the asker."""
        self.answer = flow
        t = flow.start
        while t < flow.lands and self._nose(t) < self._walked(t) - self.AHEAD * self.scale:
            t += 0.01
        self.hit = t
        inside = self.line.long - 0.4 * self.rims[1]
        while t < flow.end and self._nose(t) + self.AHEAD * self.scale < inside:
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
        return mix(self.stops[done], self.stops[done + 1], smooth(at / (0.6 * self.STEP))) if done < self.STEPS else self.stops[-1]

    def moves(self, now: float) -> bool:
        """Whether it looks another way a moment later."""
        done, at = self._step(now)
        return now < self.end and (now - self.start < self.WAKES or self.answer is not None or (done < self.STEPS and at < self.STEP))

    def box(self, now: float) -> tuple[float, float, float, float]:
        """Where it is as it goes or waits: left, top, right, bottom."""
        x, y = self.line.at(self._walked(now))[:2]
        left, top, right, bottom = (by * self.scale for by in self.BOX)
        return x + left, y + top, x + right, y + bottom

    def squares(self, now: float, ratio: float = 1.0) -> list[Square]:
        if not self.start <= now <= self.end:
            return []
        pushed = now - self.hit
        s = self._walked(now) if pushed < 0 else self._nose(now) + self.AHEAD * self.scale
        x, y = self.line.at(s)[:2]
        out, k = [], self.scale
        side = 0.8 * k * smooth((0.1 - pushed) / 0.3)  # of a square: they go as the answer comes
        far = self.first - 9 * k
        while side >= 0.2 * k and far < min(s, self.last) - 14 * k:
            dx, dy = self.line.at(far)[:2]
            out.append(Square(dx, dy + 4.5 * k, SIDE * side, self.dots))
            far += 6 * k
        if smooth((pushed + 0.28) / 0.14) >= 0.5:  # it hears it coming and goes into its shell
            hop = 7 * k * abs(math.sin(pushed * 9)) * smooth(pushed * 8) if pushed > 0 else 0.0
            return out + stamp("s-shell", x, y - 11 * k - hop, self.colour, frame=max(0, math.floor(pushed * 16)), flip=self.flip, ratio=ratio, scale=k)
        done, at = self._step(now)
        stretched = done < self.STEPS and now - self.start > self.WAKES and at / self.STEP < 0.55
        return out + stamp("s-snail", x, y - 2 * k, self.colour, frame=int(stretched), flip=self.flip, ratio=ratio, scale=k,
                           built=clamp((now - self.start) / self.WAKES), home=lambda i: (x, y + 4 * k))
