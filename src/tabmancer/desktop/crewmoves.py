"""What moves in the New window: the faces breathe on one slow beat, and what changes goes there in a moment, each on
its own way (run). With calm motion they only breathe; with motion off nothing moves and every change is there at once."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QObject, QTimer, Slot

from . import teamgraph

BEAT_MS, STEP_MS = 66, 16  # the faces' breathing; a change on its way
TURNED = .30  # seconds: a head turns over


def turned(card: Any, before: str, u: float) -> None:
    """A head turning over: away with the CLI it had, back with the one it has, and glad of it."""
    card.turn = abs(1 - 2 * u)
    card.before = before if u < .5 else ""
    card.glad = max(0.0, 2 * u - 1) if u < 1 else 0.0
    card.update()


@dataclass
class Way:
    """A change on its way: step is told how far it is, 0 to 1; done when it is there."""

    begins: float
    seconds: float
    step: Callable[[float], None]
    done: Callable[[], None] | None = None


class Moves(QObject):
    """The window's one clock. beat: draws the faces at this moment."""

    def __init__(self, parent: QObject, beat: Callable[[float], None]) -> None:
        super().__init__(parent)
        self.mode = teamgraph.motion()
        self.beat = beat
        self.ways: dict[object, Way] = {}
        self.beaten = 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(BEAT_MS)
        self.clock.timeout.connect(self.tick)

    def start(self) -> None:
        if self.mode != "off":
            self.clock.start()

    @Slot()
    def stop(self) -> None:
        """Out of sight: all of it there, and the clock rests."""
        self.settle()
        self.clock.stop()

    def run(self, key: object, seconds: float, step: Callable[[float], None], delay: float = 0.0,
            done: Callable[[], None] | None = None) -> None:
        """step from 0 to 1 in so many seconds. One of the same key gives way, first brought to its end."""
        self.settle(key)
        if self.mode != "full" or not self.clock.isActive():
            step(1.0)
            if done is not None:
                done()
            return
        step(0.0)
        self.ways[key] = Way(time.monotonic() + delay, seconds, step, done)
        self.clock.setInterval(STEP_MS)

    def settle(self, key: object = None) -> None:
        """The change of that key at its end now; without one, all of them."""
        for name in [key] if key is not None else list(self.ways):
            way = self.ways.pop(name, None)
            if way is not None:
                way.step(1.0)
                if way.done is not None:
                    way.done()

    def tick(self) -> None:
        now = time.monotonic()
        for key, way in list(self.ways.items()):
            u = (now - way.begins) / way.seconds
            if u >= 1:
                self.settle(key)
            elif u > 0:
                way.step(u)
        if not self.ways and self.clock.interval() != BEAT_MS:
            self.clock.setInterval(BEAT_MS)
        if now - self.beaten >= BEAT_MS / 1000 - .004:
            self.beaten = now
            self.beat(now)
