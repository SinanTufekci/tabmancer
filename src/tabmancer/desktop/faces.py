"""A session's face, the same in the Space, in a team's picture and on the Teams cards: a small head in its team's (or
its own) colour, in its CLI's shape (round, square, six-sided), whose eyes say how it stands. At work they look about,
wide open they need your OK, one raised asks you something, half shut its turn is over and it waits for you, closed it
rests, crossed out it stopped; a command in the background has them look aside. A lead has an antenna. Round it goes
the state's ring, on its shoulder the state's sign.

All vectors in the painter's own units: sharp at any zoom, and nothing glows. What moves (moves, the turning rings)
is apart from what stands still (head, ring, badge), so that a still picture can be kept."""

from __future__ import annotations

import functools
import math
import zlib

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF, QTransform

from . import look, signs
from .paint import ASK, ASK_PERIOD, NEEDS_PERIOD, clamp, ease_out, mixed, tinted

STATES = {"needs": look.RED, "asks": ASK, "waiting": look.GREEN, "stopped": look.AMBER, "aside": look.CYAN,
          "working": look.BLUE}  # each state's colour; idle has none
ALIVE = ("working", "aside", "needs", "asks")  # they move in full motion
TURNING = ("working", "aside")  # their rings go round
RING = 3.8  # the ring from the head, and a hexagon's corners a little more
FACE, EYE, DOZE = "#0c0e13", "#eef4ff", "#9fb0c4"
HOT, FULL, HIGH, HALF = "#e879c0", 0.85, 0.75, 0.5  # a context's colour and shares: nearly full, high, shown from
PLAIN, TINY = 6.5, 3.2  # a head smaller than this on the screen (pixels): its eyes larger and nothing else; none
GLANCE, BLINK, LONG = 1.15, 4.3, 0.18  # seconds: a look at one spot, from one blink to the next, a blink
LIGHT = 18  # the light comes from over it (shade)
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


def head_colour(tint: str, state: str) -> str:
    """A head's: its own colour, quieter while it rests."""
    return _head_colour(tint, state == "idle")


@functools.lru_cache(maxsize=256)
def _head_colour(tint: str, rests: bool) -> str:
    return mixed(tint, look.GROUND, 0.30).name() if rests else tint


def seed(key: str) -> int:
    """A number of its own for each session: no two blink or look about in step."""
    return zlib.crc32(key.encode())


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


# --- what stands still ---------------------------------------------------------------------------------------


def head(p: QPainter, at: QPointF, r: float, cli: str, tint: str, state: str, alpha: float = 255.0, *,
         lead: bool = False, seen: float = 99.0) -> None:
    """A head and its dark face, without eyes. seen: its radius in pixels on the screen."""
    own = head_colour(tint, state)
    begin(p, at, r)
    if lead and seen >= PLAIN:  # only a lead has an antenna
        p.setPen(line(own, alpha, 0.13))
        p.drawLine(QPointF(-0.18, -0.9), QPointF(-0.34, -1.34))
        p.setPen(NO)
        p.setBrush(tinted(mixed(tint, "#ffffff", 0.55).name(), alpha))
        p.drawEllipse(QPointF(-0.36, -1.42), 0.17, 0.17)
    p.setPen(NO)
    p.setBrush(tinted(own, alpha))
    p.drawPath(shape(cli))
    if seen >= PLAIN:
        p.setBrush(tinted(mixed(own, look.GROUND, 0.30).name(), alpha))
        p.drawPath(chin(cli))
    p.restore()


def closed(p: QPainter, at: QPointF, r: float, cli: str, ink: str, alpha: float, *, seen: float = 99.0) -> None:
    """One whose session is closed: its outline, its eyes two short lines."""
    begin(p, at, r)
    p.setBrush(tinted(FACE, 0.92 * alpha))
    p.setPen(QPen(tinted(ink, alpha), 1.4 / r))
    p.drawPath(shape(cli))
    if seen >= TINY:
        p.setPen(line(ink, alpha, 0.11))
        for side in (-1, 1):
            p.drawLine(QPointF(side * 0.31 - 0.14, 0.0), QPointF(side * 0.31 + 0.14, 0.0))
    p.restore()


def edge(p: QPainter, at: QPointF, r: float, cli: str, colour: str, alpha: float, width: float) -> None:
    begin(p, at, r)
    p.setBrush(NONE)
    p.setPen(QPen(tinted(colour, alpha), width / r))
    p.drawPath(shape(cli))
    p.restore()


def ring_at(r: float, cli: str, size: float = 1.0) -> float:
    """How far the state's ring is from a head's middle."""
    return r + (RING + (0.7 if cli == "codex" else 0.0)) * size


def ring(p: QPainter, at: QPointF, reach: float, state: str, alpha: float = 255.0, now: float | None = None,
         size: float = 1.0) -> None:
    """The state's ring: an arc for one at work, dashes for a command in the background, else whole. now: the first
    two go round (None: they stand)."""
    if state not in STATES:
        return
    box = QRectF(at.x() - reach, at.y() - reach, 2 * reach, 2 * reach)
    p.setBrush(NONE)
    if state == "working":
        p.setPen(line(look.BLUE, 0.28 * alpha, 1.3 * size))
        p.drawEllipse(at, reach, reach)
        p.setPen(line(look.BLUE, alpha, 2.0 * size))
        p.drawArc(box, int((90 - (0.0 if now is None else signs.phase_at(now))) * 16), -100 * 16)
    elif state == "aside":
        pen = line(look.CYAN, 0.9 * alpha, 1.5 * size, [2.6, 3.4])
        pen.setDashOffset(0.0 if now is None else -(now * 3.0 % 6.0))
        p.setPen(pen)
        p.drawEllipse(at, reach, reach)
    else:
        width, much = (1.4, 0.62) if state == "waiting" else (1.8, 0.95)
        p.setPen(line(STATES[state], much * alpha, width * size))
        p.drawEllipse(at, reach, reach)


def badge(p: QPainter, at: QPointF, r: float, state: str, mark: str = "", alpha: float = 255.0, size: float = 1.0) -> None:
    """The state's sign on its shoulder: open and at rest, a command in the background, your OK, why it stopped."""
    spot = QPointF(at.x() + (r + 0.8) * 0.74, at.y() - (r + 0.8) * 0.74)
    p.save()
    p.translate(spot)
    p.scale(size, size)
    p.setPen(NO)
    p.setBrush(QColor(look.GROUND))
    middle = QPointF(0, 0)
    if state == "stopped":
        across = max(8.0, min(14.0, r / size * 0.95))
        p.drawEllipse(middle, across * 0.62, across * 0.62)
        p.setOpacity(p.opacity() * clamp(alpha / 255.0))
        signs.draw(p, mark or "◐", 0.0, 0.0, across, look.AMBER)
    elif state in ("idle", "waiting", "aside", "needs"):
        large = 2.7 if state in ("idle", "waiting") else 4.4
        p.drawEllipse(middle, large + 1.4, large + 1.4)
        p.setBrush(tinted(STATES.get(state, look.GREEN), alpha))
        p.drawEllipse(middle, large, large)
        if state == "aside":
            p.setBrush(QColor(look.GROUND))
            p.drawPolygon(QPolygonF([QPointF(-1.3, -2.0), QPointF(2.1, 0.0), QPointF(-1.3, 2.0)]))
        elif state == "needs":  # a '!' drawn, not written: sharp at any size
            p.setBrush(QColor("#ffffff"))
            p.drawRoundedRect(QRectF(-0.75, -2.8, 1.5, 3.6), 0.7, 0.7)
            p.drawEllipse(QPointF(0, 2.2), 0.85, 0.85)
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


# --- its eyes, and what moves --------------------------------------------------------------------------------


def looking(key: str, now: float) -> tuple[float, float]:
    """Where one at work looks (-1 to 1 each way): quick from one spot to another, then a while there."""
    own = seed(key)
    step, part = divmod(now / GLANCE + own % 997 / 97.0, 1.0)

    def spot(i: int) -> tuple[float, float]:
        h = zlib.crc32(f"{own}:{i}".encode())
        return h % 7 / 3.0 - 1.0, h // 7 % 5 / 2.0 - 1.0

    a, b, go = spot(int(step) - 1), spot(int(step)), ease_out(part / 0.16)
    return a[0] + (b[0] - a[0]) * go, a[1] + (b[1] - a[1]) * go


def openness(key: str, now: float) -> float:
    """How open its eyes are: shut for a moment every few seconds, each at a time of its own."""
    since = (now + seed(key) % 4300 / 1000.0) % BLINK
    return abs(since - LONG / 2) / (LONG / 2) if since < LONG else 1.0


def eyes(p: QPainter, at: QPointF, r: float, state: str, alpha: float = 255.0, *, key: str = "", now: float | None = None,
         seen: float = 99.0, gaze: tuple[float, float, float] | None = None, smile: float = 0.0) -> None:
    """Its dark face and its two eyes. now: they blink, and look about at work (None: still, the right ones for the
    state). gaze: a message comes from there (a unit step), and how glad it is of it (0 to 1): then every head looks,
    a sleeping one too. smile: how much of one shows, its face a little higher for it."""
    if seen < TINY:
        return
    begin(p, at, r)
    plain = seen < PLAIN
    if smile > 0.05 and not plain:
        p.setBrush(NONE)
        p.setPen(line(FACE, alpha, 0.11))
        r_ = 0.27 * smile
        p.drawArc(QRectF(-r_, 0.42 - r_, 2 * r_, 2 * r_), -27 * 16, -126 * 16)
        p.translate(0.0, -0.12 * smile)
    p.setPen(NO)
    p.setBrush(tinted(FACE, alpha))
    if plain:
        p.drawRoundedRect(QRectF(-0.76, -0.52, 1.52, 0.98), 0.4, 0.4)
        p.translate(0.0, -0.03)
        p.scale(1.25, 1.25)
        p.translate(0.0, 0.03)
    else:
        p.drawRoundedRect(QRectF(-0.70, -0.46, 1.40, 0.86), 0.36, 0.36)
    y, apart, shut = -0.03, 0.31, 1.0 if now is None else max(0.15, openness(key, now))
    p.setBrush(tinted(EYE, alpha))
    if gaze is not None and gaze[2] > 0.35:  # glad: its eyes two small arches
        p.setBrush(NONE)
        p.setPen(line(EYE, alpha, 0.14))
        for side in (-1, 1):
            p.drawArc(QRectF(side * apart - 0.17, y - 0.12, 0.34, 0.34), 20 * 16, 140 * 16)
    elif gaze is not None:
        for side in (-1, 1):
            p.drawEllipse(QPointF(side * apart + gaze[0] * 0.16, y + gaze[1] * 0.14), 0.16, 0.20 * (1.0 - gaze[2]))
    elif state == "stopped":  # crossed out
        p.setPen(line(look.AMBER, alpha, 0.13))
        for side in (-1, 1):
            x, d = side * apart, 0.14
            p.drawLine(QPointF(x - d, y - d), QPointF(x + d, y + d))
            p.drawLine(QPointF(x - d, y + d), QPointF(x + d, y - d))
    elif state == "waiting":  # half shut
        for side in (-1, 1):
            half = QPainterPath(QPointF(side * apart - 0.18, y))
            half.arcTo(QRectF(side * apart - 0.18, y - 0.20, 0.36, 0.40), 180, 180)
            half.closeSubpath()
            p.drawPath(half)
    elif state == "needs":  # wide open
        for side in (-1, 1):
            p.setBrush(tinted(EYE, alpha))
            p.drawEllipse(QPointF(side * apart, y - 0.02), 0.235, 0.265 * shut)
            p.setBrush(tinted(FACE, alpha))
            p.drawEllipse(QPointF(side * apart, y - 0.02), 0.09, 0.10 * shut)
    elif state == "asks":  # one raised
        p.drawEllipse(QPointF(-apart, y + 0.07), 0.13, 0.13 * shut)
        p.drawEllipse(QPointF(apart, y - 0.05), 0.18, 0.20 * shut)
        if not plain:
            p.setBrush(NONE)
            p.setPen(line(EYE, alpha, 0.10))
            p.drawArc(QRectF(apart - 0.23, y - 0.37, 0.46, 0.34), 35 * 16, 110 * 16)
    elif state == "aside":  # on what runs beside it: its sign
        for side in (-1, 1):
            p.drawEllipse(QPointF(side * apart + 0.13, y - 0.12), 0.13, 0.15 * shut)
    elif state == "working":  # looking about; still: down at its work
        dx, dy = (0.0, 0.6) if now is None else looking(key, now)
        for side in (-1, 1):
            p.drawEllipse(QPointF(side * apart + dx * 0.15, y + dy * 0.12), 0.14, 0.18 * shut)
    else:  # asleep
        p.setBrush(NONE)
        p.setPen(line(DOZE, alpha, 0.12))
        for side in (-1, 1):
            p.drawArc(QRectF(side * apart - 0.16, y - 0.12, 0.32, 0.24), 200 * 16, 140 * 16)
    p.restore()


def pulse(p: QPainter, at: QPointF, reach: float, state: str, alpha: float, now: float, size: float = 1.0) -> None:
    """The ring going out from one that wants something of you: a permission's quicker, a question's softer."""
    if state not in ("needs", "asks"):
        return
    period, most, far = (NEEDS_PERIOD, 0.8, 11.0) if state == "needs" else (ASK_PERIOD, 0.55, 9.0)
    share = (now / period) % 1
    out = reach + ease_out(share) * far * size
    p.setBrush(NONE)
    p.setPen(line(STATES[state], most * alpha * (1 - share) ** 1.4, 1.4))
    p.drawEllipse(at, out, out)
