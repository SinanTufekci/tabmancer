"""A session's face, the same in the Space, in a team's picture and on the Teams cards: a small head in its team's (or
its own) colour, in its CLI's shape (round, square, six-sided), with marks of its own (facemarks), whose eyes say how
it stands. At work they read, wide open they need your OK, one raised asks you something, half shut its turn is over and it waits for you, closed it
rests, crossed out it stopped; a command in the background has them look aside. A lead has an antenna. Round it goes
the state's ring in the head's own shape, in a gap of it the state's sign.

All vectors in the painter's own units: sharp at any zoom, and nothing glows; the eyes of a small head are whole pixels
of the screen. How it holds itself is poses.py's: without a pose it stands still. What moves is apart from what stands
still (track, a ring that does not turn), so that a still picture can be kept."""

from __future__ import annotations

import functools
import math
import time
from collections.abc import Callable
from dataclasses import dataclass, replace

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
    QTransform,
)

from .. import facemarks
from ..facemarks import PLAIN as NOBODY
from ..facemarks import Own
from . import jobgear, look, signs
from .paint import ASK, ASK_PERIOD, NEEDS_PERIOD, clamp, ease_out, mixed, tinted
from .poses import (
    Pose,
    gaze_at,
    openness,  # noqa: F401  (Wrapped's shows ask when all eyes are open)
    pose,
    seed,  # noqa: F401
    smooth,
    still,
    turned_to,
    zed,
)

STATES = {"needs": look.RED, "asks": ASK, "waiting": look.GREEN, "stopped": look.AMBER, "aside": look.CYAN,
          "working": look.BLUE}  # each state's colour; idle has none
ALIVE = ("working", "aside", "needs", "asks")  # they move in full motion
TURNING = ("working", "aside")  # their rings go round
RING = 3.8  # the ring from the head, and a hexagon's corners a little more
FACE, EYE, DOZE = "#0c0e13", "#eef4ff", "#9fb0c4"
HOT, FULL, HIGH, HALF = "#e879c0", 0.85, 0.75, 0.5  # a context's colour and shares: nearly full, high, shown from
PLAIN, STEM, TINY = 10.0, 6.5, 3.2  # a head smaller than this on the screen (pixels): eyes of whole pixels; no antenna; no eyes
KEPT = 200.0  # a moving head up to this size is a kept picture, turned and squashed
MOST_KEPT = 48e6  # bytes of them
NEW = 0.006  # seconds of a frame that may go on new ones (framed)
EDGED, FINE, FINEST = 16.0, 20.0, 34.0  # from these on: a dark line round it; its ears and the frame of its glass; its seams
MORPH = 0.34  # seconds its eyes take from one state's to the next's
NO, NONE, ROUND = Qt.PenStyle.NoPen, Qt.BrushStyle.NoBrush, Qt.PenCapStyle.RoundCap


@functools.cache
def shape(cli: str) -> QPainterPath:
    """A CLI's shape round (0, 0), as large to the eye as a circle of radius 1: a disc, a square, a hexagon."""
    out = QPainterPath()
    if cli == "agy":
        out.addRoundedRect(QRectF(-0.9, -0.9, 1.8, 1.8), 0.5, 0.5)
    elif cli == "codex":
        spots = [QPointF(1.12 * math.cos(math.radians(90 + 60 * k)), 1.12 * math.sin(math.radians(90 + 60 * k)))
                 for k in range(6)]
        for k in range(6):  # its corners a little rounded
            a, b, c = spots[k - 1], spots[k], spots[(k + 1) % 6]
            start, end = b + (a - b) * 0.2, b + (c - b) * 0.2
            if k:
                out.lineTo(start)
            else:
                out.moveTo(start)
            out.quadTo(b, end)
        out.closeSubpath()
    else:
        out.addEllipse(QPointF(0, 0), 1.0, 1.0)
    return out


@functools.lru_cache(maxsize=512)
def shades(tint: str, state: str) -> tuple[str, str, str, str]:
    """A head's colours: itself, its top, its chin, the lip round its face. At rest darker in its own hue, never grey."""
    own = top = QColor(tint)
    if state in ("idle", "closed"):
        h, s, v, _ = own.getHsvF()
        full = s if 0.08 < h < 0.2 else min(1.0, s * 1.12)  # a yellow stays sand: any fuller, and it is orange
        own = QColor.fromHsvF(max(0.0, h), full, v * (0.66 if state == "idle" else 0.36))
        top = QColor(mixed(own.name(), tint, 0.38))
    else:
        top = QColor(mixed(tint, "#ffffff", 0.20))
    return own.name(), top.name(), mixed(own.name(), look.GROUND, 0.34).name(), mixed(own.name(), look.GROUND, 0.52).name()


def head_colour(tint: str, state: str) -> str:
    """A head's: its own colour, darker while it rests."""
    return shades(tint, state)[0]


def begin(p: QPainter, at: QPointF, r: float) -> None:
    """Into a head's own space: its middle at (0, 0), its radius 1."""
    p.save()
    p.translate(at)
    p.scale(r, r)


def line(colour: str, alpha: float, width: float, dash: list[float] | None = None) -> QPen:
    out = QPen(tinted(colour, alpha), width, Qt.PenStyle.SolidLine, ROUND, Qt.PenJoinStyle.RoundJoin)
    if dash:
        out.setDashPattern(dash)
    return out


def mark_of(label: str, tone: str) -> str:
    """The table's sign for why a session stopped; '' for one that did not."""
    return label[:1] if tone.startswith("to-continue") and label[:1] in "◐▲○×" else ""


@functools.cache
def visor(cli: str, plain: bool) -> QPainterPath:
    """The dark face: in a disc rounder, in a square squarer, in a hexagon with its corners cut."""
    out = QPainterPath()
    w, h = (0.80, 0.54) if plain else (0.735, 0.455)
    if cli == "codex" and not plain:
        spots = [(-w - 0.03, 0), (-w + 0.17, -h), (w - 0.17, -h), (w + 0.03, 0), (w - 0.17, h), (-w + 0.17, h)]
        spots = [QPointF(*s) for s in spots]
        for k in range(6):
            a, b, c = spots[k - 1], spots[k], spots[(k + 1) % 6]
            la, lc = math.hypot(a.x() - b.x(), a.y() - b.y()), math.hypot(c.x() - b.x(), c.y() - b.y())
            start, end = b + (a - b) * (0.19 / la), b + (c - b) * (0.19 / lc)
            out.lineTo(start) if k else out.moveTo(start)
            out.quadTo(b, end)
        out.closeSubpath()
    else:
        round_ = 0.44 if cli == "claude" else 0.26
        out.addRoundedRect(QRectF(-w, -h, 2 * w, 2 * h), round_, round_)
    return out.translated(0.0, -0.03)


def large(path: QPainterPath) -> QPainterPath:
    """To cut one shape out of another: cut large, its curves stay curves."""
    return QTransform.fromScale(100, 100).map(path)


def back(path: QPainterPath) -> QPainterPath:
    return QTransform.fromScale(0.01, 0.01).map(path)


@functools.cache
def frame(cli: str) -> QPainterPath:
    """What its glass sits in."""
    pen = QPainterPathStroker()
    pen.setWidth(19)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    glass = large(visor(cli, False))
    return back(glass.united(pen.createStroke(glass)).simplified())


def left_of(path: QPainterPath, dx: float, dy: float) -> QPainterPath:
    """What of a shape is left beside itself moved so far: a crisp edge of light or of shade."""
    whole = large(path)
    return back(whole.subtracted(whole.translated(100 * dx, 100 * dy)))


@functools.cache
def beside(cli: str, what: str, dx: float, dy: float) -> QPainterPath:
    return left_of({"head": shape, "glass": lambda c: visor(c, False), "frame": frame}[what](cli), dx, dy)


@functools.cache
def slants(cli: str, at: int) -> tuple[QPainterPath, QPainterPath]:
    """The shine across its glass: it stays where it is while the face looks about."""
    glass, out = large(visor(cli, False)), []
    for x, wide in ((-52 - at, 11), (-35 - at, 4)):
        band = QPainterPath(QPointF(x, -60))
        for spot in ((x + wide, -60), (x + wide - 34, -2), (x - 34, -2)):
            band.lineTo(*spot)
        band.closeSubpath()
        out.append(back(band.intersected(glass)))
    return out[0], out[1]


@functools.cache
def mark_path(cli: str, mark: str) -> QPainterPath:
    """Its own mark, as far as it is on its head."""
    out = QPainterPath()
    if mark == "half":
        out.addPolygon(QPolygonF([QPointF(130, -130), QPointF(130, 130), QPointF(-30, 130), QPointF(30, -130)]))
    elif mark == "cheeks":
        for side in (-1, 1):
            for x, y in ((0, 0), (12, 0), (6, 12)):
                out.addRect(QRectF(side * 40 - 11 + x, 62 + y, 11, 11))
    else:
        for x, y, w, h in {"stripe": [(-15, -130, 30, 260)], "two": [(-34, -130, 17, 260), (17, -130, 17, 260)],
                           "side": [(34, -130, 26, 260)], "chin": [(-130, 62, 260, 90)]}.get(mark, ()):
            out.addRect(QRectF(x, y, w, h))
    return back(out.intersected(large(shape(cli))))


def block(x: float, y: float, w: float, h: float, round_: float) -> QPainterPath:
    """A box round its middle, half as wide and half as high as said."""
    out = QPainterPath()
    out.addRoundedRect(QRectF(x - w, y - h, 2 * w, 2 * h), round_, round_)
    return out


SIDE = {"claude": 1.0, "agy": 0.88, "codex": 0.97}  # how far its side is


@functools.cache
def worn(cli: str, top: str) -> tuple[tuple[QPainterPath, QPainterPath], ...]:
    """What stands on its head, each with its shaded edge: no higher than its ring lets it (RING, at a lead's size)."""
    parts: tuple[QPainterPath, ...] = ()
    if top == "nubs":
        y = {"claude": -0.87, "agy": -0.84, "codex": -0.88}[cli]
        parts = tuple(block(side * (0.34 if cli == "claude" else 0.40), y, 0.09, 0.17, 0.06) for side in (-1, 1))
    elif top == "fin":
        y, wide = {"claude": (-0.94, 0.33), "agy": (-0.87, 0.34), "codex": (-1.10, 0.20)}[cli]
        parts = (block(0.0, y, wide, 0.13, 0.09),)
    return tuple((one, left_of(one, -0.03, -0.05)) for one in parts)


@functools.cache
def cap(cli: str) -> tuple[QPainterPath, QPainterPath]:
    """A cap, and its rim."""
    whole = large(shape(cli))
    cloth, rim = block(0, -1.05, 1.3, 0.47, 0.01), block(0, -0.60, 1.2, 0.035, 0.0)
    return back(whole.intersected(large(cloth))), back(whole.intersected(large(rim)))


@functools.cache
def ears(cli: str, band: bool) -> tuple[tuple[QPainterPath, QPainterPath], ...]:
    """Its two ears, each with its lit edge; larger, with a shaded one, under a band."""
    out = []
    for side in (-1, 1):
        out_, w, h, round_ = (0.01, 0.105, 0.27, 0.09) if band else (0.01, 0.10, 0.25, 0.08)
        one = block(side * (SIDE[cli] + out_), -0.03, w, h, round_)
        out.append((one, left_of(one, *((-0.03, -0.05) if band else (0.02, 0.04)))))
    return tuple(out)


@functools.lru_cache(maxsize=512)
def second_of(tint: str, state: str) -> str:
    """The lighter shade its marks are in."""
    if state in ("idle", "closed"):
        return mixed(mixed(tint, "#fff6e6", 0.42).name(), look.GROUND, 0.30 if state == "idle" else 0.66).name()
    return mixed(tint, "#fff6e6", 0.70).name()


# --- the head -----------------------------------------------------------------------------------------------


def hold(p: QPainter, q: Pose) -> None:
    """A head's space, held so: it leans and squashes on its chin."""
    p.translate(q.x, q.y + 0.92)
    p.rotate(q.tilt)
    p.scale(q.wide, q.tall)
    p.translate(0.0, -0.92)


def head(p: QPainter, at: QPointF, r: float, cli: str, tint: str, state: str, alpha: float = 255.0, *, lead: bool = False,
         seen: float = 99.0, q: Pose | None = None, before: str = "", part: float = 1.0, key: str = "",
         own: Own | None = None, kept: bool | None = None) -> bool:
    """A head and its dark face, without eyes. seen: its radius in pixels on the screen. q: how it holds itself (None: it
    stands still). before, part: the state its colour comes from, and how far it has come. key: whose it is, "team/member"
    or a session's id, for the marks it has of its own (own: these instead). kept: as a kept picture, where many are drawn
    again and again (None: when it holds itself in some way). True when its eyes are there too: a kept picture of one
    whose eyes rest somewhere has them."""
    cli = cli if cli in SIDE else "claude"  # a later version's: as shape has it, a disc
    own = own or facemarks.of(key)
    base, top, under, lip = shades(tint, state)
    second = second_of(tint, state)
    if before and part < 1 and shades(tint, before) != shades(tint, state):
        was = *shades(tint, before), second_of(tint, before)
        base, top, under, lip, second = (mixed(a, b, part).name() for a, b in zip(was, (base, top, under, lip, second)))
    else:
        part = 1.0
    if kept and seen >= 99:
        t = p.combinedTransform()
        seen = r * math.hypot(t.m21(), t.m22())
    kept = (q is not None if kept is None else kept) and part >= 1 and PLAIN <= seen < KEPT
    gaze = gaze_at(q) if q is not None and state != "closed" else None
    gear, work = geared(own, lead), state in jobgear.AT_WORK
    turns = q is not None and gear != "" and seen >= PLAIN and before != "" and (before in jobgear.AT_WORK) != work and q.since < jobgear.LONG
    puts: list[jobgear.Put] = []  # what it wears, where that moves; else it is in the picture
    if turns or q is not None and work and gear in jobgear.LOOPS and seen >= PLAIN:
        puts = jobgear.WEAR[gear](cli, float(work), q.since if turns else 99.0, work, q.look_x, q.look_y, q.now)
        gaze = None  # its eyes come after it
    if q is None:
        q = still(state, seen)
    rests = state in ("idle", "closed")
    begin(p, at, r)
    hold(p, q)
    if puts:
        jobgear.draw(p, puts, cli, base, second, seen, True, moving=True)
    if lead and seen >= STEM and jobgear.LEAD == "beacon":  # only a lead has an antenna
        draw_antenna(p, cli, base, under, rests, seen, alpha, q)
    own = replace(own, top="" if puts else gear or own.top)
    if kept:
        t = p.combinedTransform()
        size = round(4 * math.hypot(t.m21(), t.m22()) / q.tall)  # its radius, in quarters of the screen's pixels
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(p.opacity() * clamp(alpha / 255.0))
        size, picture = STAMPS.take((cli, tint, state, gaze, own), size)
        room = room_of(own)
        p.drawPixmap(QRectF(-room, -room, 2 * room, 2 * room), picture, QRectF(0, 0, room * size / 2, room * size / 2))
        if puts:
            jobgear.draw(p, puts, cli, base, second, seen, False, moving=True)
        p.restore()
        return gaze is not None
    p.setOpacity(p.opacity() * clamp(alpha / 255.0))
    draw_head(p, cli, (base, top, under, lip, second), state, seen, own, q)
    if puts:
        jobgear.draw(p, puts, cli, base, second, seen, False, moving=True)
    p.restore()
    return False


def fill(p: QPainter, path: QPainterPath, colour: str | QColor | QLinearGradient) -> None:
    p.setPen(NO)
    p.setBrush(QColor(colour) if isinstance(colour, str) else colour)
    p.drawPath(path)


def trace(p: QPainter, path: QPainterPath, colour: str | QColor, width: float) -> None:
    p.setBrush(NONE)
    p.setPen(QPen(QColor(colour), width, Qt.PenStyle.SolidLine, ROUND, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(path)


def darker(colour: str, share: float) -> QColor:
    return mixed(colour, look.GROUND, share)


def white(alpha: int) -> QColor:
    return QColor(255, 255, 255, alpha)


def dark(alpha: int) -> QColor:
    return QColor(9, 9, 11, alpha)


COOL = "#a9bde0"  # the lower edge of an eye
EDGE = QColor(14, 17, 23, 190)  # the line round it


def draw_antenna(p: QPainter, cli: str, base: str, under: str, rests: bool, seen: float, alpha: float, q: Pose) -> None:
    """A lead's: it swings, so it is never in a kept picture."""
    p.save()
    p.setOpacity(p.opacity() * clamp(alpha / 255.0))
    tip = QPointF(-0.30 + q.wag, -1.38 + 0.35 * abs(q.wag))
    stem = QPainterPath(QPointF(-0.16, -0.86))
    stem.quadTo(QPointF(-0.26, -1.12), tip)
    if seen >= EDGED:
        trace(p, stem, EDGE, 0.20)
        p.setPen(NO)
        p.setBrush(EDGE)
        p.drawEllipse(tip, 0.225, 0.225)
    trace(p, stem, under if rests or seen >= FINE else base, 0.12)
    if seen >= FINE:  # what it stands on
        foot = block(-0.17, {"claude": -0.985, "agy": -0.91, "codex": -1.0}[cli], 0.15, 0.075, 0.05)
        trace(p, foot, EDGE, 0.07)
        fill(p, foot, darker(base, 0.22))
    lamp = mixed(base, "#ffffff", 0.55)
    p.setPen(NO)
    if seen >= EDGED:
        for colour, x, y, wide, high in ((mixed(base, "#ffffff", 0.18), 0.0, 0.0, 0.175, 0.175), (lamp, -0.02, -0.025, 0.14, 0.14),
                                         (white(90 if rests else 230), -0.055, -0.065, 0.045, 0.04)):
            p.setBrush(colour)
            p.drawEllipse(tip + QPointF(x, y), wide, high)
    else:
        p.setBrush(lamp)
        p.drawEllipse(tip, 0.17, 0.17)
    p.restore()


def draw_head(p: QPainter, cli: str, colours: tuple[str, ...], state: str, seen: float, own: Own, q: Pose) -> None:
    """The head itself, in its own space: what it wears, its shell lit from the upper left in crisp planes, its glass."""
    base, top, _, lip, second = colours
    rests, plain, edged, fine = state in ("idle", "closed"), seen < PLAIN, seen >= EDGED, seen >= FINE
    whole, wears = shape(cli), own.top
    puts = jobgear.WEAR[wears](cli, float(state in jobgear.AT_WORK), 99.0, False, q.look_x, q.look_y, 0.0) if wears in jobgear.WEAR else []
    if puts:
        jobgear.draw(p, puts, cli, base, second, seen, True)
    if not plain:
        for one, rim in worn(cli, wears):
            if edged:
                trace(p, one, EDGE, 0.07)
            fill(p, one, second)
            if edged:
                fill(p, rim, darker(second, 0.28))
    band = wears == "band" and edged
    if fine or band:
        for side, (one, rim) in zip((-1, 1), ears(cli, band)):
            trace(p, one, EDGE, 0.07)
            fill(p, one, second if band else darker(base, 0.16 if side < 0 else 0.34))
            fill(p, rim, darker(second, 0.28) if band else mixed(base, "#ffffff", 0.30 if side < 0 else 0.08))
    if band:  # over its top, from ear to ear
        p.save()
        p.setClipRect(QRectF(-2, -2, 4, 1.97))
        trace(p, whole, EDGE, 0.24)
        trace(p, whole, second, 0.17)
        p.restore()
    if edged:
        trace(p, whole, EDGE, 0.075)
    if plain:
        fill(p, whole, base)
    else:
        light = QLinearGradient(-0.55, -0.95, 0.55, 0.95)
        light.setColorAt(0, mixed(top, "#ffffff", 0.06 if rests else 0.12))
        light.setColorAt(0.45, QColor(base))
        light.setColorAt(1, darker(base, 0.10))
        fill(p, whole, light)
    if own.mark and (fine or own.mark != "cheeks"):
        fill(p, mark_path(cli, own.mark), second)
    if wears == "cap":
        whole_cap, rim = cap(cli)
        fill(p, whole_cap, second)
        if edged:
            fill(p, rim, darker(second, 0.40))
    if plain:
        fill(p, beside(cli, "head", 0.0, -0.26), dark(84))
        fill(p, beside(cli, "head", 0.02, 0.15), white(34 if rests else 66))
    else:
        fill(p, beside(cli, "head", -0.08, -0.25), dark(44))
        fill(p, beside(cli, "head", -0.045, -0.13), dark(52))
        fill(p, beside(cli, "head", 0.022, 0.055), white(66 if rests else 150))
    if seen >= FINEST:
        draw_seams(p, cli, base, rests)
    p.save()
    p.translate(q.look_x * 0.065, q.look_y * 0.05)
    draw_glass(p, cli, (base, top, lip), state, seen, q.look_x)
    p.restore()
    if puts:
        jobgear.draw(p, puts, cli, base, second, seen, False)


def draw_glass(p: QPainter, cli: str, colours: tuple[str, str, str], state: str, seen: float, look_x: float) -> None:
    """Its dark face, set into the head."""
    base, top, lip = colours
    rests, plain, edged, fine = state in ("idle", "closed"), seen < PLAIN, seen >= EDGED, seen >= FINE
    glass = visor(cli, plain)
    if plain:
        fill(p, glass, FACE)
        return
    if fine:
        fill(p, frame(cli).translated(0.012, 0.035), dark(120))
        light = QLinearGradient(-0.5, -0.6, 0.5, 0.6)
        light.setColorAt(0, mixed(top, "#ffffff", 0.05 if rests else 0.16))
        light.setColorAt(0.5, QColor(base))
        light.setColorAt(1, darker(base, 0.22))
        fill(p, frame(cli), light)
        fill(p, beside(cli, "frame", 0.012, 0.028), white(55 if rests else 135))
        fill(p, glass.translated(-0.008, -0.03), darker(base, 0.62))
        fill(p, glass.translated(0.006, 0.022), mixed(base, "#ffffff", 0.10 if rests else 0.30))
    else:  # set in: a darker lip over it, a lighter one under it
        fill(p, glass.translated(0.0, -0.05), lip)
        fill(p, glass.translated(0.0, 0.045), top)
    fill(p, glass, FACE)
    if edged:
        fill(p, beside(cli, "glass", 0.0, 0.034), QColor(30, 38, 48))
        fill(p, beside(cli, "glass", 0.0, -0.028), QColor(40, 49, 62))
    if state != "closed":
        for one, alpha in zip(slants(cli, round(9 * look_x)), (255, 150)):
            fill(p, one, QColor(58, 70, 88, alpha))


def draw_seams(p: QPainter, cli: str, base: str, rests: bool) -> None:
    """Near: the seam of its crown, two bolts, the seams of its jaw."""
    x, y = {"claude": 0.74, "agy": 0.9, "codex": 0.79}[cli], -0.665
    seam = QPainterPath(QPointF(-x, y + 0.045))
    seam.quadTo(0, y - 0.05, x, y + 0.045)
    p.save()
    p.setClipPath(shape(cli), Qt.ClipOperation.IntersectClip)
    trace(p, seam.translated(0, 0.022), white(26 if rests else 60), 0.016)
    trace(p, seam, dark(120), 0.022)
    p.restore()
    across, down = {"claude": (0.40, -0.785), "agy": (0.68, -0.765), "codex": (0.36, -0.80)}[cli]
    jaw_x = {"claude": 0.46, "agy": 0.52, "codex": 0.44}[cli]
    for side in (-1, 1):
        jaw = QPainterPath(QPointF(side * jaw_x, 0.56))
        jaw.lineTo(side * (jaw_x - 0.05), 0.885 if cli == "claude" else 0.90)
        trace(p, jaw, dark(105), 0.022)
        p.setPen(NO)
        for colour, dy, r in ((dark(120), 0.008, 0.046), (mixed(base, "#ffffff", 0.10 if rests else 0.28), 0.0, 0.036)):
            p.setBrush(colour)
            p.drawEllipse(QPointF(side * across, down + dy), r, r)
        slot = QPainterPath(QPointF(side * across - 0.02, down + 0.012))
        slot.lineTo(side * across + 0.02, down - 0.012)
        trace(p, slot, dark(150), 0.012)


def geared(own: Own, lead: bool) -> str:
    """What it wears by its work, or as a lead; "" for one whose work is not known."""
    return jobgear.LEAD if lead else own.top if own.top in jobgear.WEAR else ""


ROOM, WIDE = 1.4, 1.72  # half as wide as a kept picture is, in heads: with its ears, and with what it wears by its work


def room_of(own: Own) -> float:
    return WIDE if own.top in jobgear.WEAR else ROOM


def reach(key: str, lead: bool, turning: bool = False) -> float:
    """How far a face goes with what it wears, in heads, for who paints only round it: a hat, also one in the air (turning:
    its work began or ended a moment ago). 0 for one that wears nothing."""
    return 0.0 if not geared(facemarks.of(key), lead) else 2.3 if turning else 1.66


def stamp(cli: str, tint: str, state: str, size: int, gaze: tuple[float, float] | None, own: Own = NOBODY) -> QPixmap:
    """A head of size / 4 pixels and its face (gaze: and its eyes, looking there), standing straight, kept: only turning
    it costs."""
    room = room_of(own)
    out = QPixmap(math.ceil(room * size / 2), math.ceil(room * size / 2))
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    try:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        middle, q = QPointF(room * size / 4, room * size / 4), Pose(look_x=gaze[0], look_y=gaze[1]) if gaze else Pose()
        seen = max(PLAIN, size / 4)
        begin(p, middle, size / 4)
        draw_head(p, cli, (*shades(tint, state), second_of(tint, state)), state, seen, own, q)
        p.restore()
        if gaze is not None:
            eyes(p, middle, size / 4, state, q=q, seen=seen, own=own)
    finally:  # left open, it would end the program with the picture
        p.end()
    return out.copy()  # without what it was drawn with, which stays with it else: several times the picture


class Asked:
    """What a window that is drawn frame after frame (framed) asked for: its own, as two may be drawn by turns."""

    def __init__(self) -> None:
        self.now: dict[tuple, set[int]] = {}  # by what is on the picture: the sizes, in this frame
        self.last: dict[tuple, set[int]] = {}  # ...and in the one before


class Stamps:
    """The kept pictures, each of the size it is seen in. In a window that is drawn frame after frame (framed) only a few
    new ones are made in a frame: until its own is there a head is the nearest other size of it, larger or smaller."""

    def __init__(self) -> None:
        self.kept: dict[tuple, dict[int, QPixmap]] = {}  # by what is on it, then by size
        self.weight = 0
        self.asked: Asked | None = None  # the window whose frame this is; None: a picture drawn once
        self.left: float | None = None  # seconds this frame may still spend on new ones; None: as many as it takes
        self.owing = False  # one was shown in another size than its own

    def take(self, what: tuple, size: int) -> tuple[int, QPixmap]:
        """The picture to show, and the size it was made for."""
        sizes = self.kept.pop(what, {})
        self.kept[what] = sizes  # the last used come last
        best = size
        if self.asked is not None:
            if size not in sizes and sizes:
                best = self.meanwhile(sizes, size, self.asked.last.get(what, set()))
            self.asked.now.setdefault(what, set()).add(size)
        self.owing |= best != size
        if best not in sizes:
            start = time.perf_counter()
            sizes[best] = one = stamp(*what[:3], best, *what[3:])
            self.weight += 4 * one.width() * one.height()
            if self.left is not None:
                self.left -= time.perf_counter() - start
            while self.weight > MOST_KEPT and len(self.kept) > 1:
                oldest = next(iter(self.kept))
                self.weight -= sum(4 * one.width() * one.height() for one in self.kept.pop(oldest).values())
        return best, sizes[best]

    def meanwhile(self, sizes: dict[int, QPixmap], size: int, lately: set[int]) -> int:
        """Which size to show where its own is not there: one of about it while it changes, else its own as soon as this
        frame has time for it."""
        near = min(sizes, key=lambda one: (not size < one <= size * 1.5, abs(one - size)))
        if self.left <= 0 or size not in lately and size < near <= size * 1.5:
            return near
        return round(size * 1.25) if lately and size > max(lately) else size  # growing: one that does for a while

    def clear(self) -> None:
        self.kept.clear()
        self.weight = 0


STAMPS = Stamps()


def framed(paint: Callable) -> Callable:
    """For the paintEvent of a window that zooms or plays: a few new pictures of heads a frame, and another frame after
    one in which a head was not in its own size yet."""
    @functools.wraps(paint)
    def event(widget, asked) -> None:
        asks = widget.__dict__.setdefault("heads_asked", Asked())
        asks.last, asks.now = asks.now, {}
        STAMPS.asked, STAMPS.left, STAMPS.owing = asks, NEW, False
        try:
            paint(widget, asked)
        finally:
            STAMPS.asked = STAMPS.left = None
        if STAMPS.owing:
            widget.update()
    return event


def closed(p: QPainter, at: QPointF, r: float, cli: str, ink: str, alpha: float, *, seen: float = 99.0, lead: bool = False,
           key: str = "", own: Own | None = None) -> None:
    """One whose session is closed: the same head switched off, dark in its own colour (ink), its eyes two short lines."""
    head(p, at, r, cli, ink, "closed", alpha, seen=seen, lead=lead, key=key, own=own)
    eyes(p, at, r, "closed", alpha * 0.8, seen=seen, ink=ink, key=key, own=own)


def edge(p: QPainter, at: QPointF, r: float, cli: str, colour: str, alpha: float, width: float, *,
         q: Pose | None = None) -> None:
    """A line along a head's edge. q: the pose the head is drawn in (None: upright)."""
    begin(p, at, r)
    if q is not None:
        hold(p, q)
    p.setBrush(NONE)
    p.setPen(QPen(tinted(colour, alpha), width / r))
    p.drawPath(shape(cli))
    p.restore()


def ring_at(r: float, cli: str, size: float = 1.0) -> float:
    """How far the state's ring is from a head's middle."""
    return r + (RING + (0.7 if cli == "codex" else 0.0)) * size


# --- its eyes -----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Eye:
    """One eye, any of them: from its corners a line up and a line down (up is less), its ends rounded by its own
    width. cross: how far its line has opened to an x. black: its pupil's."""
    x: float
    y: float
    w: float
    up: float
    down: float
    thick: float
    cross: float = 0.0
    black: float = 0.0
    brow: float = 0.0
    ink: str = EYE


def pair(one: Eye) -> tuple[Eye, Eye]:
    """The left one and the right one, both alike."""
    return replace(one, x=-one.x), one


EYES = {
    "working": pair(Eye(0.31, -0.03, 0.115, -0.165, 0.165, 0.075)),
    "aside": pair(Eye(0.29, -0.03, 0.11, -0.135, 0.135, 0.07)),
    "needs": pair(Eye(0.325, -0.045, 0.205, -0.245, 0.245, 0.07, black=0.105)),
    "asks": (Eye(-0.31, 0.03, 0.10, -0.105, 0.105, 0.07), Eye(0.31, -0.03, 0.15, -0.185, 0.185, 0.07, brow=1.0)),
    "waiting": pair(Eye(0.31, -0.015, 0.145, -0.035, 0.165, 0.075)),
    "idle": pair(Eye(0.31, -0.01, 0.15, 0.10, 0.10, 0.115, ink=DOZE)),
    "stopped": pair(Eye(0.31, -0.03, 0.19, 0.0, 0.0, 0.13, cross=1.0, ink=look.AMBER)),
    "closed": pair(Eye(0.31, -0.01, 0.13, 0.0, 0.0, 0.11)),
}
GLAD = pair(Eye(0.31, 0.03, 0.15, -0.19, -0.19, 0.13))


def between(a: Eye, b: Eye, u: float) -> Eye:
    """An eye on its way from one to another."""
    if u <= 0:
        return a
    if u >= 1:
        return b

    def go(one: float, other: float) -> float:
        return one + (other - one) * u

    return Eye(go(a.x, b.x), go(a.y, b.y), go(a.w, b.w), go(a.up, b.up), go(a.down, b.down), go(a.thick, b.thick),
               go(a.cross, b.cross), go(a.black, b.black), go(a.brow, b.brow), mixed(a.ink, b.ink, u).name())


def lidded(e: Eye, lid: float) -> Eye:
    """Its lid down: what is open of it comes to a line."""
    if lid >= 1 or e.down - e.up < 0.05:
        return e
    rest = 0.35 * e.down
    return replace(e, up=rest + (e.up - rest) * lid, down=rest + (e.down - rest) * lid, black=e.black * lid)


def curve(e: Eye) -> QPainterPath:
    """From one corner over its upper line to the other, and back along the lower one."""
    c = 4 / 3
    path = QPainterPath(QPointF(e.x - e.w, e.y))
    path.cubicTo(QPointF(e.x - e.w, e.y + c * e.up), QPointF(e.x + e.w, e.y + c * e.up), QPointF(e.x + e.w, e.y))
    path.cubicTo(QPointF(e.x + e.w, e.y + c * e.down), QPointF(e.x - e.w, e.y + c * e.down), QPointF(e.x - e.w, e.y))
    return path


def draw_brow(p: QPainter, e: Eye, alpha: float) -> None:
    if e.brow > 0.05:
        p.setBrush(NONE)
        p.setPen(line(EYE, alpha * clamp(e.brow), 0.095))
        p.drawArc(QRectF(e.x - 0.22, e.y - 0.34 - 0.04 * e.brow, 0.44, 0.30), 35 * 16, 110 * 16)


def draw_eye(p: QPainter, e: Eye, alpha: float) -> None:
    """An eye, with its pupil and its brow."""
    pen = line(e.ink, alpha, e.thick)
    if e.cross > 0.02:
        p.setPen(pen)
        for way in (-1, 1):
            a = way * e.cross * math.pi / 4
            p.drawLine(QPointF(e.x - e.w * math.cos(a), e.y - e.w * math.sin(a)), QPointF(e.x + e.w * math.cos(a), e.y + e.w * math.sin(a)))
        return
    path = curve(e)
    p.setBrush(tinted(e.ink, alpha) if e.down - e.up > 0.02 else NONE)
    p.setPen(pen)
    p.drawPath(path)
    if e.black > 0.01 and e.down - e.up > 2.2 * e.black:
        p.setPen(NO)
        p.setBrush(tinted(FACE, alpha))
        p.drawEllipse(QPointF(e.x, e.y + (e.up + e.down) / 2), e.black, min(e.black * 1.1, (e.down - e.up) / 2))
    draw_brow(p, e, alpha)


SMALL = {  # each eye in whole pixels, rows from the top; the second where it is not the first's like; from the middle: down
    "working": (("##", "##", "##"), None, 0), "aside": (("##", "##"), None, -1), "needs": (("###", "#.#", "###"), None, 0),
    "asks": (("##", "##"), ("###", "###", "###", "###"), 1), "waiting": (("###", "###"), None, 1), "idle": (("#.#", ".#."), None, 1),
    "stopped": (("#.#", ".#.", "#.#"), None, 0), "closed": (("###",), None, 0),
    "glad": ((".#.", "#.#"), None, 0)}


def pixel_eyes(p: QPainter, state: str, alpha: float, ink: str) -> None:
    """The eyes of a small head: whole pixels of the screen, so that they are sharp however small."""
    t = p.combinedTransform()
    k = abs(t.m11()) or 1.0  # a head's radius in the screen's pixels
    u = max(1, round(k / 7.5))
    mid = t.map(QPointF(0.0, -0.03))
    left, right, down = SMALL.get(state, SMALL["idle"])
    cx, cy = round(mid.x()), round(mid.y())
    p.save()
    p.setWorldTransform(QTransform())
    dpr = p.device().devicePixelRatioF()
    p.scale(1 / dpr, 1 / dpr)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    p.setPen(NO)
    p.setBrush(tinted(ink, alpha))
    gap = max(1, round(k * 0.17))
    for side, rows in ((-1, left), (1, right or left)):
        w, h = len(rows[0]), len(rows)
        x0 = cx - gap - w * u if side < 0 else cx + gap
        if state == "aside":
            x0 += u
        y0 = cy - (h * u) // 2 + down * max(1, u // 2)
        if state == "asks" and side > 0:
            y0 -= u
        for j, row in enumerate(rows):
            for i, one in enumerate(row):
                if one == "#":
                    p.drawRect(QRectF(x0 + i * u, y0 + j * u, u, u))
    p.restore()


WAYS = {"oval": (1.0, 1.0), "round": (1.28, 0.92), "tall": (0.80, 1.26), "square": (1.12, 0.92)}  # an eye's own width and height


def own_eye(e: Eye, kind: str) -> Eye:
    """An eye as wide and as high as its own kind is; a line or a cross stays as it is."""
    if e.cross >= 0.02:
        return e
    wide, tall = WAYS[kind]
    if e.down - e.up <= 0.2:
        tall = 1.0
    return replace(e, w=e.w * (1 + (wide - 1) * (0.5 if e.black > 0.01 else 1)), up=e.up * tall, down=e.down * tall)


def eye_path(e: Eye, square: bool) -> QPainterPath:
    """An open eye with its own edge."""
    t = e.thick / 2
    if square:
        out, w, high = QPainterPath(), e.w + t, e.down - e.up + e.thick
        round_ = min(0.055, high / 2)
        out.addRoundedRect(QRectF(e.x - w, e.y + e.up - t, 2 * w, high), round_, round_)
        return out
    return curve(replace(e, w=e.w + t, up=e.up - t, down=e.down + t))


def draw_open(p: QPainter, e: Eye, alpha: float, square: bool, near: bool) -> None:
    """An eye with what is finer about it: a square one's own shape; near, its lower edge a shade cooler, a spark on its pupil."""
    wide = e.cross < 0.02 and e.down - e.up > 0.09
    lit = near and wide and e.down - e.up > 0.12
    if lit:  # the cooler edge is a whole eye under one that ends a little higher
        fill(p, eye_path(e, square), tinted(COOL, alpha))
        whole, e = e, replace(e, down=e.down - 0.045)
    if wide and (square or lit):
        fill(p, eye_path(e, square), tinted(e.ink, alpha))
        e = whole if lit else e
        if e.black > 0.01:
            p.setBrush(tinted(FACE, alpha))
            if square:
                p.drawRoundedRect(QRectF(e.x - e.black, e.y - e.black, 2 * e.black, 2 * e.black), 0.03, 0.03)
            else:
                p.drawEllipse(QPointF(e.x, e.y + (e.up + e.down) / 2), e.black, min(e.black * 1.1, (e.down - e.up) / 2))
        draw_brow(p, e, alpha)
    else:
        draw_eye(p, e, alpha)
    if lit and e.black > 0.05:
        p.setBrush(tinted(EYE, alpha))
        p.drawEllipse(QPointF(e.x - 0.035, e.y - 0.045), 0.032, 0.032)


def eyes(p: QPainter, at: QPointF, r: float, state: str, alpha: float = 255.0, *, key: str = "", now: float | None = None,
         seen: float = 99.0, gaze: tuple[float, float, float] | None = None, smile: float = 0.0, q: Pose | None = None,
         before: str = "", since: float = 99.0, ink: str = "", own: Own | None = None) -> None:
    """Its two eyes, over its face. q: the pose its head is drawn in. Without one the head stands still, and now has the
    eyes alone move: they blink, and look about (None: still). gaze: something is there (a unit step), and how glad it is
    of it (0 to 1): then every head looks, a sleeping one too. smile: how much of one shows. before, since: the state
    whose eyes these were, and how many seconds ago. ink: a colour of its own for them. key: whose they are, as head's, for
    their shape (own: these marks instead)."""
    if seen < TINY:
        return
    if q is None:
        q = still(state, seen)
        if now is not None:
            moves = pose(state, key, now)
            q = replace(q, look_x=moves.look_x, look_y=moves.look_y, lid=moves.lid)
    if gaze is not None or smile:
        q = turned_to(q, gaze, smile)
    awake = q.woken if state in ("idle", "stopped") else 0.0
    begin(p, at, r)
    hold(p, q)
    if seen < PLAIN:
        p.translate(q.look_x * 0.065, q.look_y * 0.05)
        shown = "glad" if q.glad > 0.35 else "working" if awake > 0.5 else state
        pixel_eyes(p, shown, alpha, ink or (look.AMBER if shown == "stopped" else DOZE if shown == "idle" else EYE))
        p.restore()
        return
    if q.glad > 0.05:  # its smile, under its face
        p.setBrush(NONE)
        p.setPen(line(FACE, alpha, 0.10))
        s = 0.21 * q.glad
        p.drawArc(QRectF(-s, 0.53 - s * 0.7, 2 * s, 1.4 * s), -20 * 16, -140 * 16)
    p.translate(q.look_x * 0.18, q.look_y * 0.13)
    was = EYES.get(before) if since < MORPH else None
    own = own or facemarks.of(key)
    kind, near = own.eye, jobgear.eye_in(own.top, state, before, since)
    for k, one in enumerate(EYES.get(state, EYES["idle"])):
        if ink:
            one = replace(one, ink=ink)
        if was is not None:  # from one to the other through a half blink
            one = lidded(between(was[k], one, smooth(since / MORPH)), 1 - 0.55 * math.sin(math.pi * clamp(since / 0.30)))
        one = lidded(between(one, EYES["working"][k], awake), q.lid)
        one = own_eye(between(one, GLAD[k], q.glad), kind)
        if k and near > 1:  # behind its magnifier
            one = replace(one, w=one.w * near, up=one.up * near, down=one.down * near, black=one.black * near)
        draw_open(p, one, alpha, kind == "square", seen >= FINE)
    p.restore()


def zs(p: QPainter, at: QPointF, r: float, key: str, now: float, alpha: float = 255.0) -> None:
    """Asleep: now and then a z of pixels goes up from it, one breath long."""
    u = zed(key, now)
    if u > 1:
        return
    cell = max(1.0, r * 0.09) * (0.75 + 0.35 * u)
    x, y = at.x() + r * (0.62 + 0.45 * u + 0.08 * math.sin(u * 6)), at.y() - r * (0.85 + 0.85 * u)
    p.save()
    p.setPen(NO)
    p.setBrush(tinted(DOZE, alpha * smooth(u / 0.15) * (1 - smooth((u - 0.65) / 0.35))))
    for j, row in enumerate(("####", "..#.", ".#..", "####")):
        for i, one in enumerate(row):
            if one == "#":
                p.drawRect(QRectF(x + i * cell, y + j * cell, cell * 1.02, cell * 1.02))
    p.restore()


# --- its ring and its sign -----------------------------------------------------------------------------------


@functools.cache
def outline(cli: str) -> tuple[float, ...]:
    """How far a shape's edge is from its middle, for each of 360 degrees (0 up, clockwise)."""
    poly = QTransform.fromScale(100, 100).map(shape(cli)).toFillPolygon()
    spots = sorted((math.degrees(math.atan2(s.x(), -s.y())) % 360, math.hypot(s.x(), s.y()) / 100) for s in poly)
    spots = [(spots[-1][0] - 360, spots[-1][1]), *spots, (spots[0][0] + 360, spots[0][1])]
    out, k = [], 0
    for a in range(360):
        while spots[k + 1][0] < a:
            k += 1
        (a0, d0), (a1, d1) = spots[k], spots[k + 1]
        # where the ray at that angle meets the line between the two
        x0, y0 = d0 * math.sin(math.radians(a0)), d0 * math.cos(math.radians(a0))
        x1, y1 = d1 * math.sin(math.radians(a1)), d1 * math.cos(math.radians(a1))
        sx, sy = math.sin(math.radians(a)), math.cos(math.radians(a))
        under = sx * (y1 - y0) - sy * (x1 - x0)
        out.append((x0 * (y1 - y0) - y0 * (x1 - x0)) / under if abs(under) > 1e-9 else d0)
    return tuple(out)


@functools.cache
def corners(cli: str) -> tuple[tuple[float, float], ...]:
    """The angles at which a shape's outline bends, and how far it is there."""
    poly = QTransform.fromScale(100, 100).map(shape(cli)).toFillPolygon()
    return tuple(sorted({(round(math.degrees(math.atan2(s.x(), -s.y())) % 360, 2), math.hypot(s.x(), s.y()) / 100) for s in poly}))


def add_arc(path: QPainterPath, cli: str, a0: float, a1: float) -> None:
    """Part of a ring of radius 1, from one angle to another (0 up, clockwise), put into a path."""
    if a1 - a0 < 1:
        return
    if cli == "claude":
        box = QRectF(-1, -1, 2, 2)
        path.arcMoveTo(box, 90 - a0)
        path.arcTo(box, 90 - a0, a0 - a1)
        return
    far = outline(cli)

    def edge_at(a: float) -> tuple[float, float]:
        i = math.floor(a)
        return a, far[i % 360] + (far[(i + 1) % 360] - far[i % 360]) * (a - i)

    ways = [edge_at(a0), *((a + turn, d) for turn in (-360, 0, 360) for a, d in corners(cli) if a0 < a + turn < a1), edge_at(a1)]
    spots = [QPointF(d * math.sin(math.radians(a)), -d * math.cos(math.radians(a))) for a, d in ways]
    path.addPolygon(QPolygonF(spots))


@functools.lru_cache(maxsize=2048)
def arcs(cli: str, parts: tuple[tuple[int, int], ...], ways: tuple[tuple[int, int], ...]) -> QPainterPath:
    """These parts of a ring of radius 1 as far as they are in the ways it goes (whole degrees), kept: a ring that turns
    comes by the same places again and again."""
    path = QPainterPath()
    for a0, a1 in parts:
        for turn in (-360, 0, 360):
            for a, b in ways:
                add_arc(path, cli, max(a0, a + turn), min(a1, b + turn))
    return path


ALL_ROUND = ((0, 360),)


def draw_arcs(p: QPainter, at: QPointF, reach: float, colour: str, alpha: float, width: float, path: QPainterPath) -> None:
    begin(p, at, reach)
    p.setBrush(NONE)
    p.setPen(line(colour, alpha, width / reach))
    p.drawPath(path)
    p.restore()


def free(reach: float, lead: bool, sign: float) -> list[tuple[float, float]]:
    """Where a ring goes: not through the antenna, nor through the sign on its shoulder."""
    gaps = []
    if sign:
        half = math.degrees((sign + 2.4) / reach)
        gaps.append((45 - half, 45 + half))
    if lead:
        half = math.degrees(4.6 / reach)
        gaps.append((346 - half, 346 + half))
    out, start = [], 0.0
    for a, b in sorted(gaps):
        out.append((start, a))
        start = b
    out.append((start, 360.0))
    return out


def sign_size(state: str) -> float:
    """Half as wide as a state's sign is (0: it has none)."""
    return {"stopped": 4.6, "needs": 3.9, "aside": 3.9, "idle": 2.5, "waiting": 2.5}.get(state, 0.0)


@functools.lru_cache(maxsize=512)
def ways_of(state: str, reach: float, size: float, lead: bool, sign: bool) -> tuple[tuple[int, int], ...]:
    """The parts of a ring that are drawn (free), in whole degrees, the one over the top in one piece."""
    ways = [(round(a), round(b)) for a, b in free(reach, lead, sign_size(state) * size if sign else 0.0)]
    return ((ways[-1][0], ways[0][1] + 360), *ways[1:-1]) if len(ways) > 1 else ALL_ROUND


def track(p: QPainter, at: QPointF, reach: float, state: str, alpha: float = 255.0, size: float = 1.0, *,
          cli: str = "claude", lead: bool = False, sign: bool = True) -> None:
    """Under the arc of one at work, all the way round it: this does not turn."""
    if state == "working":
        ways = ways_of(state, reach, size, lead, sign)
        draw_arcs(p, at, reach, look.BLUE, 0.22 * alpha, 1.2 * size, arcs(cli, ways, ways))


def ring(p: QPainter, at: QPointF, reach: float, state: str, alpha: float = 255.0, now: float | None = None,
         size: float = 1.0, *, cli: str = "claude", lead: bool = False, sign: bool = True) -> None:
    """The state's ring, in its head's shape: an arc for one at work, dashes for a command in the background, else whole.
    now: the first two go round, without the track, which stands (None: they stand, with it). sign: with a gap for it."""
    if state not in STATES:
        return
    if now is None:
        track(p, at, reach, state, alpha, size, cli=cli, lead=lead, sign=sign)
    ways = ways_of(state, reach, size, lead, sign)
    if state == "working":
        turn = 0 if now is None else int(signs.phase_at(now))
        parts, width, much = ((turn, turn + 100),), 1.9, 1.0
    elif state == "aside":
        turn = 0 if now is None else int(now * 24 % 30)
        parts, width, much = tuple((turn + k * 30, turn + k * 30 + 14) for k in range(12)), 1.5, 0.9
    else:
        parts, width, much = ways, *((1.3, 0.62) if state == "waiting" else (1.7, 0.95))
    draw_arcs(p, at, reach, STATES[state], much * alpha, width * size, arcs(cli, parts, ways))


def pulse(p: QPainter, at: QPointF, reach: float, state: str, alpha: float, now: float, size: float = 1.0, *,
          cli: str = "claude") -> None:
    """The ring, in its head's shape, going out from one that wants something of you: a permission's quicker, a question's softer."""
    if state not in ("needs", "asks"):
        return
    period, most, far = (NEEDS_PERIOD, 0.8, 11.0) if state == "needs" else (ASK_PERIOD, 0.55, 9.0)
    share = (now / period) % 1
    draw_arcs(p, at, reach + ease_out(share) * far * size, STATES[state], most * alpha * (1 - share) ** 1.4, 1.4,
              arcs(cli, ALL_ROUND, ALL_ROUND))


def badge(p: QPainter, at: QPointF, r: float, state: str, mark: str = "", alpha: float = 255.0, size: float = 1.0, *,
          cli: str = "claude") -> None:
    """Its sign: on its ring, in the ring's own gap, so that the face under it is free."""
    much = sign_size(state)
    if not much:
        return
    reach = ring_at(r, cli, size) * outline(cli)[45]
    if state == "idle":
        reach -= 2.4 * size
    p.save()
    p.translate(at.x() + reach * 0.7071, at.y() - reach * 0.7071)
    p.scale(size, size)
    p.setPen(NO)
    if state == "stopped":
        p.setOpacity(p.opacity() * clamp(alpha / 255.0))
        signs.draw(p, mark or "◐", 0.0, 0.0, 2 * much, look.AMBER)
        p.restore()
        return
    p.setBrush(tinted(STATES.get(state, look.GREEN), alpha))
    p.drawEllipse(QPointF(0, 0), much, much)
    if state == "aside":
        p.setBrush(QColor(look.GROUND))
        p.drawPolygon(QPolygonF([QPointF(-1.2, -1.9), QPointF(2.0, 0.0), QPointF(-1.2, 1.9)]))
    elif state == "needs":
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(-0.7, -2.6, 1.4, 3.3), 0.7, 0.7)
        p.drawEllipse(QPointF(0, 2.0), 0.8, 0.8)
    p.restore()


def bar_box(at: QPointF, r: float, lead: bool) -> QRectF:
    """Where the context's bar goes: over the head, over a lead's antenna."""
    wide = max(20.0, r * 2.0)
    return QRectF(at.x() - wide / 2, at.y() - r - (18.1 if lead else 10.1), wide, 2.6)


def bar(p: QPainter, box: QRectF, share: float, tint: str, alpha: float) -> None:
    """How full its context is (never red: that is your turn)."""
    colour = HOT if share >= FULL else look.AMBER if share >= HIGH else mixed(tint, look.TEXT, 0.35).name()
    p.setPen(NO)
    for wide, ink in ((box.width(), "#2b2e38"), (max(box.height(), box.width() * clamp(share)), colour)):
        p.setBrush(tinted(ink, alpha))
        p.drawRoundedRect(QRectF(box.left(), box.top(), wide, box.height()), box.height() / 2, box.height() / 2)


def you(p: QPainter, at: QPointF, r: float, alpha: float) -> None:
    """You in the Space: no head, a clean ring with a full middle."""
    p.setBrush(QColor(look.GROUND))
    p.setPen(QPen(tinted("#ffffff", 0.9 * alpha), 1.8))
    p.drawEllipse(at, r, r)
    p.setPen(NO)
    p.setBrush(tinted("#ffffff", 0.95 * alpha))
    p.drawEllipse(at, r * 0.45, r * 0.45)
