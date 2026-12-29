"""Tabmancer's small spells, now and then when nothing is going on: its staff goes up, a line of harmless code is written over
its head in squares, it swings the staff, the letters come apart, fly down to it and are something. What it does meanwhile
(act), and what is seen round it (Show, which Glow draws in the window's pixels). Nothing in it glows, nothing stays."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRect
from PySide6.QtGui import QPainter

from ..bitart import Effect, Frame
from . import bitfine
from .bitacts import _stand, during, ease, eyes, hang, mix, reach
from .bitfine import Fine, Mark
from .bitlooks import raising
from .shows.pixels import DARK, LETTERS, wide
from .stafflight import LIGHT, LIT, SHADES, _box

if TYPE_CHECKING:
    from .bitacts import Now

WRITES, WRITTEN, SWINGS, APART, BORN = 0.26, 0.92, 1.36, 1.46, 1.78  # seconds: the first letter, the last, the staff, the letters go, something is there
UNIT = 2  # pixels a square of a letter
HIGH = 8 * UNIT


@dataclass(frozen=True)
class Spell:
    code: str
    long: float  # seconds
    to: tuple[float, float]  # where its letters fly, in design pixels
    pose: Callable[[float, float, Now], Frame]  # so many seconds since it is there, and still to go


# --- what it does -----------------------------------------------------------------------------------------------

def act(kind: str, n: Now) -> Frame:
    spell = SPELLS[kind]
    if n.t >= BORN - 0.12:
        return spell.pose(n.t - BORN, spell.long - n.t, n)
    up = ease(n.t / 0.24) * (1 - 0.75 * ease((n.t - SWINGS) / 0.12))
    writing = during(n.t, WRITES, WRITTEN, 0.1)
    swing = 34 * ease((n.t - SWINGS) / 0.11) - 20 * during(n.t, SWINGS - 0.22, SWINGS + 0.03, 0.12)
    pose = raising(up, n.t)
    return Frame(replace(pose, aim=swing + 7 * math.sin(n.t * 15) * writing, flare=1 + 0.7 * up + 0.5 * during(n.t, SWINGS, SWINGS + 0.3, 0.08),
                         lids=eyes("happy") if WRITTEN + 0.1 < n.t < SWINGS - 0.1 else pose.lids,
                         turn=10 * math.sin((n.t - WRITES) / (WRITTEN - WRITES) * math.pi - math.pi / 2) * writing))


def _cup(s: float, left: float, n: Now) -> Frame:
    sip = during(s, 0.42, 1.02, 0.2)
    x, y = mix(71.5, 65.5, sip), mix(66.5, 55.5, sip)
    steam = [Effect("steam", x + 0.6 + math.sin((n.lived + i) * 3.1) * 1.6 * a, y - 6 - 15 * a, size=0.6 + 0.9 * a, alpha=0.7 * math.sin(math.pi * a) * (1 - sip))
             for i in range(3) for a in ((n.lived * 0.8 + i / 3) % 1,)] if s > 0.05 else []
    there = s > 0
    return Frame(replace(_stand(n), prop="cup" if there else None, prop_at=(x + 0.5, y - 1.5), prop_turn=-24 * sip, right=reach(x, y), tilt=-6 * sip,
                         head_y=-1.2 * sip, blush=s > 1.0, lids=eyes("closed") if sip > 0.75 else eyes("happy") if s > 0.9 or s < 0.35 else eyes("soft")), steam)


def _boo(s: float, left: float, n: Now) -> Frame:
    if s < 0.08:
        return Frame(replace(_stand(n), staff=1.0, look=(-2.6, 0.0), lids=eyes("open")))
    start = during(s, 0.08, 0.62, 0.08)
    laugh = ease((s - 0.72) / 0.15) * ease(left / 0.2)
    if start > 0:
        return Frame(replace(_stand(n), staff=1.0, lift=5 * math.sin(math.pi * min(1.0, (s - 0.08) / 0.3)), lean=7 * start, tilt=6 * start, turn=-12 * start, squash=1 + 0.05 * start,
                             left=hang(70 * start), eyes="surprised", look=(-2.6, 0.0)),
                     [Mark("bang", 80, -2, size=1.3, alpha=start, turn=8, colour=bitfine.SPIRIT)])
    return Frame(_laughs(n, laugh, look=-2.0))


def _laughs(n: Now, much: float, look: float = 0.0) -> Fine:
    shake = abs(math.sin(n.t * 15))
    return replace(_stand(n), staff=1.0, head_y=-1.4 * shake * much, squash=1 - 0.035 * shake * much, tilt=-4 * much, left=reach(47, 67) if much > 0.3 else hang(12),
                   lids=eyes("happy") if much > 0.2 else eyes("open"), blush=much > 0.2, look=(look, 0.0))


def _blames(s: float, left: float, n: Now) -> Frame:
    points = during(s, 0.05, 0.75, 0.12)
    if points > 0.3:
        jab = 2 * math.sin(s * 14)
        return Frame(replace(_stand(n), staff=1.0, left=reach(12 + jab, 50, front=False), turn=-14 * points, tilt=-4 * points, lids=eyes("small", "big"), look=(-2.8, 0.0)))
    return Frame(_laughs(n, ease((s - 0.75) / 0.15) * ease(left / 0.2), look=-2.0))


def _reads(s: float, left: float, n: Now) -> Frame:
    if s < 0:
        return Frame(replace(_stand(n), left=reach(44, 66), right=reach(66, 66), look=(0.0, 2.4)))
    page = 0.0 if s < 0.3 else ease((s - 0.3) / 0.3) if s < 0.75 else 1 + ease((s - 0.8) / 0.3)
    line = math.sin(s * 9)
    return Frame(replace(_stand(n), prop="book", prop_at=(55.0, 63.5), prop_turn=page, left=reach(36, 67), right=reach(74, 67),
                         look=(2.2 * line, 2.4), turn=4 * line, head_y=1.4, lids=eyes("happy") if left < 0.35 else eyes("wide") if page > 1.6 else eyes("soft")))


def _sleeps(s: float, left: float, n: Now) -> Frame:
    down = ease(s / 0.35) * (1 - ease((0.62 - left) / 0.08))
    if left < 0.6:  # it shakes it off
        shake = math.sin((0.6 - left) * 2 * math.pi * 4.5) * ease(left / 0.2)
        return Frame(replace(_stand(n), staff=1.0, turn=22 * shake, body=5 * shake, tilt=4 * shake, lids=eyes("squint") if left > 0.25 else eyes("open"), left=hang(26)))
    zs = [Mark("z", 78 + 18 * a, 17 - 26 * a, size=0.6 + 0.6 * a, alpha=min(1.0, 5 * a) * (1 - a) ** 0.7, turn=9 * math.sin(a * 7))
          for i in range(2) for a in ((s * 0.9 - 0.35 - 0.45 * i),) if 0 < a < 1]
    b = math.sin(s * 5)
    return Frame(replace(_stand(n), staff=1.0, squash=1 - 0.05 * down + 0.012 * b, head_y=4.4 * down + 0.5 * b * down, tilt=10 * down, lean=4 * down,
                         lids=eyes("closed") if s > 0.28 else eyes("sleepy"), chest=0.35), zs)


def _lifts(s: float, left: float, n: Now) -> Frame:
    on = during(s, 0.0, s + left - 0.22, 0.24)
    kick = math.sin(s * 13)
    return Frame(replace(_stand(n), staff=1.0, wings=on, lift=(23 + 2.5 * math.sin(s * 11)) * during(s, 0.12, s + left - 0.2, 0.3), left=hang(14 + 48 * on), left_foot=(2 + 1.5 * kick) * on,
                         right_foot=(2 - 1.5 * kick) * on, steps=(2 * kick * on, -2 * kick * on), eyes="surprised" if 0.05 < s < 0.6 else "open",
                         lids=None if 0.05 < s < 0.6 else eyes("happy"), look=(-1.5 * on, 2.6 * on), blush=s > 0.6))


GHOST = (-13.0, 34.0)  # where one stands, on its other side than the staff
SPELLS = {
    "coffee": Spell("while tired: coffee()", 3.2, (71.0, 64.0), _cup),
    "boo": Spell('print("boo")', 3.1, GHOST, _boo),
    "blame": Spell("git blame ghost", 3.2, GHOST, _blames),
    "book": Spell("import this", 3.2, (55.0, 65.0), _reads),
    "sleep": Spell("sleep(5)", 3.4, (55.0, 26.0), _sleeps),
    "cape": Spell("chmod +x cape", 3.3, (55.0, 66.0), _lifts),
}


# --- what is seen round it --------------------------------------------------------------------------------------

def size(kind: str) -> tuple[int, int]:
    """How much room its line takes, in pixels."""
    return wide(SPELLS[kind].code, UNIT) + 4 * UNIT, HIGH


class Show:
    """One spell being cast: its line at a place in the window, over Tabmancer's own box."""

    def __init__(self, kind: str, at: QPointF, box: QRect) -> None:
        self.kind, self.spell, self.at, self.box, self.t = kind, SPELLS[kind], at, QRect(box), 0.0
        self.squares: list[tuple[int, int, int, bool]] = []  # across, down, which letter, whether it is a sign
        self.ends: list[int] = []
        x = 0
        for n, letter in enumerate(self.spell.code):
            for i, column in enumerate(LETTERS[letter]):
                self.squares += [(x + i * UNIT, j * UNIT, n, not letter.isalnum()) for j in range(8) if column >> j & 1]
            x += (len(LETTERS[letter]) + 1) * UNIT
            self.ends.append(x)

    def place(self, across: float, down: float) -> QPointF:
        """A design point of it, in the window."""
        k = self.box.width() / bitfine.BOX[0]
        return QPointF(self.box.left() + (bitfine.BOX[0] / 2 + (across - 55) * bitfine.SX) * k, self.box.top() + (bitfine.BOX[1] - 1 + (down - bitfine.GROUND) * bitfine.SY) * k)

    def area(self) -> QRect:
        line = QRect(round(self.at.x()) - 12, round(self.at.y()) - 12, self.ends[-1] + 34, HIGH + 24)
        return line.united(self.box.adjusted(-90, -80, 50, 6))

    def draw(self, p: QPainter) -> None:
        """In pixels, with no smoothing on."""
        t = self.t
        if t < WRITES:
            return
        if t < APART + 0.45:
            self.line(p, t)
        if self.kind in ("boo", "blame") and t >= BORN - 0.1:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self.ghost(p, t - BORN)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    def line(self, p: QPainter, t: float) -> None:
        many = len(self.ends)
        written = min(many, int((t - WRITES) / (WRITTEN - WRITES) * many) + 1)
        ox, oy = round(self.at.x()), round(self.at.y())
        to = self.place(*self.spell.to)
        whole = t < APART
        if whole:
            dark = bitfine._q(tuple(int(DARK[i:i + 2], 16) for i in (1, 3, 5)))
            for x, y, n, _ in self.squares:
                if n < written:
                    p.fillRect(ox + x + 1, oy + y + 1, UNIT, UNIT, dark)
            for x, y, n, sign in self.squares:
                if n < written:
                    p.fillRect(ox + x, oy + y, UNIT, UNIT, LIT if n >= written - 2 and written < many else SHADES[3] if sign else LIGHT)
            if written < many or int(t * 6) % 2:  # its cursor
                p.fillRect(ox + self.ends[written - 1] + UNIT, oy, 2 * UNIT, 7 * UNIT, LIT)
            return
        for i, (x, y, n, _) in enumerate(self.squares):
            if i % 3 == 1:  # not all of them get there
                k = (t - APART) / 0.2
                if k < 1:
                    _box(p, ox + x + 14 * k * math.sin(i * 2.4), oy + y + 12 * k * math.cos(i * 1.7), UNIT * (1 - k) + 0.6, SHADES[min(6, 2 + int(4 * k))])
                continue
            k = (t - APART - 0.10 * n / many - (i % 5) * 0.012) / 0.30
            if k >= 1:
                continue
            k = max(0.0, k)
            go, bend = k * k * (3 - 2 * k), 26 * math.sin(math.pi * k) * math.sin(i * 1.9)
            ax, ay = ox + x, oy + y
            dx, dy = to.x() - ax, to.y() - ay
            far = math.hypot(dx, dy) or 1.0
            _box(p, ax + dx * go - dy / far * bend, ay + dy * go + dx / far * bend, UNIT + 1.6 * math.sin(math.pi * k), LIT if i % 4 == 0 else SHADES[min(6, 2 + int(3 * k))])

    def ghost(self, p: QPainter, s: float) -> None:
        """One comes out of the letters: it says boo and runs, or it is to blame, and would rather not be seen."""
        born, x, y, lean = ease((s + 0.1) / 0.2) * (1 + 0.25 * during(s, 0.02, 0.2, 0.08)), *GHOST, 0.0
        if self.kind == "boo":
            says, off = during(s, 0.1, 0.72, 0.08), ease((s - 0.72) / 0.55)
            share, face = 1.4 * born + 0.6 * says, "boo" if says > 0.2 else ""
            x, y, lean = x + 5 * says + 1.2 * math.sin(s * 45) * says - 74 * off, y - 58 * off * off + 5 * math.sin(s * 13) * off, 9 * says - 16 * off
            share *= 1 - ease((s - 0.95) / 0.35)
        else:
            shy = ease((s - 0.25) / 0.2)
            share, face = 1.6 * born * (1 - 0.18 * shy) * (1 - ease((s - 1.0) / 0.3)), "shy" if shy > 0.3 else ""
            x, y, lean = x - 5 * shy + 1.1 * math.sin(s * 22) * shy, y + 7 * shy, -10 * shy
        if share <= 0.05:
            return
        at, k = self.place(x, y), self.box.width() / bitfine.BOX[0]
        p.save()
        p.translate(at)
        p.scale(bitfine.SX * k, bitfine.SY * k)
        bitfine.ghost(p, 0, 0, s * 5, False, lean, share, face)
        p.restore()
