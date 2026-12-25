"""A session's face, the same in the Space, in a team's picture and on the Teams cards: a small head in its team's (or
its own) colour, in its CLI's shape (round, square, six-sided), whose eyes say how it stands. At work they read, wide
open they need your OK, one raised asks you something, half shut its turn is over and it waits for you, closed it
rests, crossed out it stopped; a command in the background has them look aside. A lead has an antenna. Round it goes
the state's ring in the head's own shape, in a gap of it the state's sign.

All vectors in the painter's own units: sharp at any zoom, and nothing glows; the eyes of a small head are whole pixels
of the screen. How it holds itself is poses.py's: without a pose it stands still. What moves is apart from what stands
still (track, a ring that does not turn), so that a still picture can be kept."""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, replace

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTransform

from . import look, signs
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
KEPT = 26.0  # a moving head up to this size is a kept picture, turned and squashed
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


@functools.cache
def chin(cli: str) -> QPainterPath:
    """The part of a head in its own shade, under its face."""
    whole = QTransform.fromScale(100, 100).map(shape(cli))  # cut large: its curves stay curves
    return QTransform.fromScale(0.01, 0.01).map(whole.subtracted(QTransform.fromTranslate(0, -26).map(whole)))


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
def crown(cli: str) -> QPainterPath:
    """The top of a head, a little lighter: a plane, not a light."""
    whole = QTransform.fromScale(100, 100).map(shape(cli))
    return QTransform.fromScale(0.01, 0.01).map(whole.subtracted(QTransform.fromTranslate(0, 13).map(whole)))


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


# --- the head -----------------------------------------------------------------------------------------------


def hold(p: QPainter, q: Pose) -> None:
    """A head's space, held so: it leans and squashes on its chin."""
    p.translate(q.x, q.y + 0.92)
    p.rotate(q.tilt)
    p.scale(q.wide, q.tall)
    p.translate(0.0, -0.92)


def head(p: QPainter, at: QPointF, r: float, cli: str, tint: str, state: str, alpha: float = 255.0, *, lead: bool = False,
         seen: float = 99.0, q: Pose | None = None, before: str = "", part: float = 1.0) -> bool:
    """A head and its dark face, without eyes. seen: its radius in pixels on the screen. q: how it holds itself (None: it
    stands still). before, part: the state its colour comes from, and how far it has come. True when its eyes are there
    too: a kept picture of one whose eyes rest somewhere has them."""
    own, top, under, lip = shades(tint, state)
    if before and part < 1 and shades(tint, before) != shades(tint, state):
        own, top, under, lip = (mixed(a, b, part).name() for a, b in zip(shades(tint, before), (own, top, under, lip)))
    else:
        part = 1.0
    plain = seen < PLAIN
    kept = q is not None and part >= 1 and PLAIN <= seen < KEPT
    if q is None:
        q = still(state, seen)
    begin(p, at, r)
    hold(p, q)
    if lead and seen >= STEM:  # only a lead has an antenna
        tip = QPointF(-0.30 + q.wag, -1.38 + 0.35 * abs(q.wag))
        stem = QPainterPath(QPointF(-0.16, -0.86))
        stem.quadTo(QPointF(-0.26, -1.12), tip)
        p.setBrush(NONE)
        p.setPen(line(under if state in ("idle", "closed") else own, alpha, 0.13))
        p.drawPath(stem)
        p.setPen(NO)
        p.setBrush(tinted(mixed(own, "#ffffff", 0.55).name(), alpha))
        p.drawEllipse(tip, 0.17, 0.17)
    if kept:
        t = p.combinedTransform()
        gaze = gaze_at(q) if state != "closed" else None
        size = round(4 * math.hypot(t.m21(), t.m22()) / q.tall)  # its radius, in quarters of the screen's pixels
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(p.opacity() * clamp(alpha / 255.0))
        p.drawPixmap(QRectF(-1.25, -1.25, 2.5, 2.5), stamp(cli, tint, state, size, gaze), QRectF(0, 0, 0.625 * size, 0.625 * size))
        p.restore()
        return gaze is not None
    p.setPen(NO)
    for colour, path in ((own, shape(cli)), (under, chin(cli))) + (() if plain else ((top, crown(cli)),)):
        p.setBrush(tinted(colour, alpha))
        p.drawPath(path)
    p.translate(q.look_x * 0.065, q.look_y * 0.05)
    face = visor(cli, plain)
    if not plain:  # set in: a darker lip over it, a lighter one under it
        p.setBrush(tinted(lip, alpha))
        p.drawPath(face.translated(0.0, -0.05))
        p.setBrush(tinted(top, alpha))
        p.drawPath(face.translated(0.0, 0.045))
    p.setBrush(tinted(FACE, alpha))
    p.drawPath(face)
    p.restore()
    return False


@functools.lru_cache(maxsize=512)
def stamp(cli: str, tint: str, state: str, size: int, gaze: tuple[float, float] | None) -> QPixmap:
    """A head of size / 4 pixels and its face (gaze: and its eyes, looking there), standing straight, kept: only turning
    it costs."""
    out = QPixmap(math.ceil(0.625 * size), math.ceil(0.625 * size))
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    middle, q = QPointF(0.3125 * size, 0.3125 * size), Pose(look_x=gaze[0], look_y=gaze[1]) if gaze else Pose()
    head(p, middle, size / 4, cli, tint, state, q=q)
    if gaze is not None:
        eyes(p, middle, size / 4, state, q=q)
    p.end()
    return out


def closed(p: QPainter, at: QPointF, r: float, cli: str, ink: str, alpha: float, *, seen: float = 99.0, lead: bool = False) -> None:
    """One whose session is closed: the same head switched off, dark in its own colour (ink), its eyes two short lines."""
    head(p, at, r, cli, ink, "closed", alpha, seen=seen, lead=lead)
    eyes(p, at, r, "closed", alpha * 0.8, seen=seen, ink=ink)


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


def draw_eye(p: QPainter, e: Eye, alpha: float) -> None:
    """An eye, with its pupil and its brow."""
    pen = line(e.ink, alpha, e.thick)
    if e.cross > 0.02:
        p.setPen(pen)
        for way in (-1, 1):
            a = way * e.cross * math.pi / 4
            p.drawLine(QPointF(e.x - e.w * math.cos(a), e.y - e.w * math.sin(a)), QPointF(e.x + e.w * math.cos(a), e.y + e.w * math.sin(a)))
        return
    c = 4 / 3
    path = QPainterPath(QPointF(e.x - e.w, e.y))
    path.cubicTo(QPointF(e.x - e.w, e.y + c * e.up), QPointF(e.x + e.w, e.y + c * e.up), QPointF(e.x + e.w, e.y))
    path.cubicTo(QPointF(e.x + e.w, e.y + c * e.down), QPointF(e.x - e.w, e.y + c * e.down), QPointF(e.x - e.w, e.y))
    p.setBrush(tinted(e.ink, alpha) if e.down - e.up > 0.02 else NONE)
    p.setPen(pen)
    p.drawPath(path)
    if e.black > 0.01 and e.down - e.up > 2.2 * e.black:
        p.setPen(NO)
        p.setBrush(tinted(FACE, alpha))
        p.drawEllipse(QPointF(e.x, e.y + (e.up + e.down) / 2), e.black, min(e.black * 1.1, (e.down - e.up) / 2))
    if e.brow > 0.05:
        p.setBrush(NONE)
        p.setPen(line(EYE, alpha * clamp(e.brow), 0.095))
        p.drawArc(QRectF(e.x - 0.22, e.y - 0.34 - 0.04 * e.brow, 0.44, 0.30), 35 * 16, 110 * 16)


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


def eyes(p: QPainter, at: QPointF, r: float, state: str, alpha: float = 255.0, *, key: str = "", now: float | None = None,
         seen: float = 99.0, gaze: tuple[float, float, float] | None = None, smile: float = 0.0, q: Pose | None = None,
         before: str = "", since: float = 99.0, ink: str = "") -> None:
    """Its two eyes, over its face. q: the pose its head is drawn in. Without one the head stands still, and now has the
    eyes alone move: they blink, and look about (None: still). gaze: something is there (a unit step), and how glad it is
    of it (0 to 1): then every head looks, a sleeping one too. smile: how much of one shows. before, since: the state
    whose eyes these were, and how many seconds ago. ink: a colour of its own for them."""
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
        p.drawArc(QRectF(-s, 0.50 - s * 0.7, 2 * s, 1.4 * s), -20 * 16, -140 * 16)
    p.translate(q.look_x * 0.18, q.look_y * 0.13)
    was = EYES.get(before) if since < MORPH else None
    for k, one in enumerate(EYES.get(state, EYES["idle"])):
        if ink:
            one = replace(one, ink=ink)
        if was is not None:  # from one to the other through a half blink
            one = lidded(between(was[k], one, smooth(since / MORPH)), 1 - 0.55 * math.sin(math.pi * clamp(since / 0.30)))
        one = lidded(between(one, EYES["working"][k], awake), q.lid)
        draw_eye(p, between(one, GLAD[k], q.glad), alpha)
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
