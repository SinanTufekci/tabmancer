"""What stands in Wrapped's window while there is no show yet: a night in which the sessions of that week lie asleep here
and there. Bit flies its figure eight through it, wakes each as it comes by, and they follow it. After a few rounds they
drop off again, so it can last two seconds or a minute and may end at any moment. A week in which nothing ran has Bit
asleep too; one that could not be read has it wondering. All of it watched already, it has the next one in its hands, and
cannot leave it alone."""

from __future__ import annotations

import functools
import math
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter

from ...bitart import Frame
from ...wrapstory import Face
from .. import bitacts, bitfine
from ..bitacts import eyes
from . import STAGE
from . import gamebit as bit
from . import pixels as px
from .game import UNIT, H, Scene, W
from .gamebit import mix, smooth
from .pixels import DARK, GOLD, INK, QUIET

READING, EMPTY, FAILED, WATCHED = "reading", "empty", "failed", "watched"
HOLDS, SHAKES = 3.4, 1.5  # seconds it keeps the present still, and shakes it
NIGHT: px.Tones = ("#10132e", "#232a66", "#43509c")
TINTS = ("#4db6ac", "#a08ce0", "#e8c268", "#4fc3f7", "#d48fbd", "#5ed6a0")
KINDS = ("claude", "codex", "agy", "claude", "agy", "codex")
ROUND = 4.4  # seconds an eight takes
MET = (0.12, 0.40, 0.77, 1.23, 1.63, 1.89)  # when Bit comes by each, in rounds; all of it anew after three
STILL = 2.12 * ROUND  # the moment to show where nothing may move: all six behind it
MIDDLE, WIDE, HIGH, BIT, R = (160.0, 74.0), 80.0, 26.0, 3.3, 8.2
CAST = tuple(Face(key=f"waiting-{n}", cli=cli, tint=tint, lead=n == 0) for n, (cli, tint) in enumerate(zip(KINDS, TINTS, strict=True)))


def eight(t: float) -> tuple[float, float]:
    a = t / ROUND * math.tau
    return MIDDLE[0] + WIDE * math.sin(a), MIDDLE[1] - HIGH * math.sin(2 * a)


def bed(n: int) -> tuple[float, float]:
    """Where one sleeps: beside the way, outside of the loop."""
    x, y = eight(MET[n] * ROUND)
    ox, oy = x - MIDDLE[0] - math.copysign(WIDE * 0.58, x - MIDDLE[0]), y - MIDDLE[1]
    far = math.hypot(ox, oy) or 1.0
    return x + 21 * ox / far, y + 19 * oy / far


def guards(now: float) -> Frame:
    """Bit with the next present: held, put down and shaken, and up with it again. It stays shut."""
    t = now % (HOLDS + SHAKES + 0.6)
    if t < HOLDS:
        return bit.between(bitacts.gift(bit.moment(0.2)), bitacts.gift(bit.moment(0.44)), 0.5 + 0.5 * math.sin(now * 2.2))
    if t < HOLDS + SHAKES:
        return bitacts.gift(bit.moment(0.45 + (t - HOLDS) / SHAKES * 1.28))
    return bitacts.gift(bit.moment(max(0.44, 0.95 - (t - HOLDS - SHAKES) / 0.6 * 0.5)))


class Waiting(Scene):
    def __init__(self) -> None:  # no story yet
        pass

    def reading(self, p: QPainter, now: float) -> None:
        feet = 5.2 * BIT
        self.trail(p, lambda ago: eight(now - ago) if ago < now + 0.6 else None, BIT, feet)
        for n in reversed(range(len(CAST))):
            lag = 0.34 + 0.27 * n
            u = (now - MET[n] * ROUND) % (3 * ROUND) if now >= MET[n] * ROUND else -1.0  # since it was woken
            home, own = bed(n), n * 1.7
            sleeps = home[0] + 0.6 * math.sin(now * 0.7 + own), home[1] + 1.3 * math.sin(now * 1.1 + own)
            stays = (2 + MET[n] % 1) * ROUND + lag - MET[n] * ROUND  # till it comes by its own bed on the last round
            on = smooth(u / 0.55) * (1 - smooth((u - stays) / 0.7)) if u >= 0 else 0.0
            x, y = eight(now - lag)
            x, y = mix(sleeps[0], x, on), mix(sleeps[1], y, on)
            awake = on > 0.25
            self.face(p, x, y, R, CAST[n], now, state="working" if awake else "idle", glad=1.0 if awake else 0.0)
            px.burst(p, u, x, y - 4, TINTS[n], n, 7)
            if on == 0:
                self.breath(p, x + 5, y - 13, now, own)
        frame = self.flight(lambda ago: eight(now - ago), now, BIT)
        x, y = eight(now)
        bit.draw(p, x, y + feet, frame, BIT, 1 / UNIT, 1.12, now, False)

    @staticmethod
    def breath(p: QPainter, x: float, y: float, now: float, own: float) -> None:
        for i in range(2):
            u = (now * 0.33 + own + i / 2) % 1
            px.write(p, x + 6 * u, y - 13 * u, "z", 1, QUIET, "", 0.8 * math.sin(math.pi * u))

    @functools.cached_property
    def hill(self) -> px.Ground:
        return px.Ground([18 + 13 * smooth((110 - abs(x - 160)) / 70) + 0.8 * math.sin(x / 11) for x in range(W + 2)],
                         lambda _: (("#5c68a8", 0.45), ("#48539a", 0.55)))

    def alone(self, p: QPainter, now: float, mood: str) -> None:
        base = 138.0
        self.hill.draw(p, W, 0, base)
        floor = base - self.hill.at(160)
        if mood == EMPTY:
            px.moon(p, 236, 34, 13)
            frame = bitacts.sleep(bit.moment(now))
        elif mood == WATCHED:
            frame = guards(now)
        else:
            t = now % 5.2
            pose = bitfine.fine(bit.stand(now).pose)
            side = math.sin(now * 0.9)
            frame = Frame(replace(pose, turn=16 * side, body=8 * side, tilt=7 * smooth(math.sin(now * 0.9 + 0.6) * 2), look=(2.4 * side, -1.6),
                                  lids=eyes("focused") if t > 4 else eyes("open")))
            for n, (x, tint) in enumerate(((104, 0), (113, 1), (109, 2), (207, 3), (216, 4))):  # what it could not put together
                px.note(p, x, base - self.hill.at(x + 3) - 5 - (6 if n == 2 else 0), TINTS[tint])
            px.write(p, 190, floor - 52 + 1.6 * math.sin(now * 2.2), "?", 3, GOLD)
        bit.draw(p, 160, floor, frame, BIT, 1 / UNIT, 0.0, now)

    def words(self, p: QPainter, words: str, more: str) -> None:
        if px.wide(words, 2) > W - 16 and ". " in words:  # its first sentence large, the rest under it
            words, rest = words.split(". ", 1)
            more = f"{rest} {more}".strip()
        size = 2 if px.wide(words, 2) <= W - 16 else 1
        px.write(p, (W - px.wide(words, size)) / 2, 139, words, size, INK)
        room = W - 30
        while room > 100 and len(px.lines(more, room - 10)) <= len(px.lines(more, W - 30)):  # lines of about one length
            room -= 10
        told = px.lines(more, room)
        if more.count(". ") == 1 and all(px.wide(one) <= W - 30 for one in more.split(". ")):  # a sentence a line
            told = more.replace(". ", ".\n").split("\n")
        for n, line in enumerate(told[:2]):
            line = px.cut(line, W - 30)
            px.write(p, (W - px.wide(line)) / 2, 158 + 10 * n, line, 1, QUIET)


@functools.lru_cache(maxsize=1)
def _waiting() -> Waiting:
    return Waiting()


def paint(p: QPainter, now: float, words: str, more: str = "", mood: str = READING, sign: str = "") -> None:
    """The whole stage, in STAGE units. now: seconds since these words are there."""
    scene = _waiting()
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
    p.setClipRect(QRectF(0, 0, *STAGE), Qt.ClipOperation.IntersectClip)
    p.scale(UNIT, UNIT)
    p.drawImage(QPointF(0, 0), px.sky(NIGHT, W, H))
    if mood == READING:
        scene.reading(p, now)
    else:
        scene.alone(p, now, mood)
    if sign:
        px.board(p, 206, 108, sign, 16)
    scene.words(p, words, more)
    if now < 0.35:  # out of the dark
        tone = QColor(DARK)
        tone.setAlphaF(1 - smooth(now / 0.35))
        p.fillRect(QRectF(0, 0, W, H), tone)
    p.restore()
