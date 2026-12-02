"""The window's signs, painted (look 2): a dot, a ring, a check, a cross, a bar pair, a triangle, a half disc, a
star, a turning arc for one at work, the tick boxes and a team's tree as hairlines. One style at any size and
scale, never a font's glyph (a glyph comes from whichever font has it, in its own size and weight).

The words come from rowwords as the terminal's (one copy): a part that starts with one of these signs and a space
has the sign painted and the rest written (pieces).
"""

from __future__ import annotations

import math
import re

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF

from .. import rowwords

WORKING = rowwords.STILL_STAR  # one at work: a ring with an arc going round it (TURN), never the star's frames
SIGNS = frozenset("●◦○◆✓‖▲×◐!★▾▸▶") | {WORKING}
TREE = frozenset("├└")
BOXES = frozenset({"[ ]", "[x]", "[-]"})
BAR = frozenset("▰▱")
COUNTER = re.compile(r"\+\d+")
TURN = 240.0  # the arc's degrees a second: a turn in 1.5 s, calm (24° a tick of the window's 100 ms)
STILL = 35.0  # the arc's angle where nothing moves
TRACK = 0.22  # how much of its colour the ring under the arc has
TREE_INK = "#3a3a42"  # a team's tree: hairlines, quieter than any words


def size_for(metrics: QFontMetricsF) -> float:
    """A sign's size beside words in these metrics."""
    return metrics.height() * 0.66


def room_for(metrics: QFontMetricsF) -> float:
    """The room a sign takes with the gap after it (the space its words had after it)."""
    return size_for(metrics) + 6


def phase_at(seconds: float) -> float:
    """The arc's angle at this moment (seconds on any steady clock)."""
    return (seconds * TURN) % 360.0


def pen(colour: QColor | str, width: float) -> QPen:
    return QPen(QColor(colour), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def poly(points: list[tuple[float, float]]) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in points])


def draw(p: QPainter, sign: str, cx: float, cy: float, s: float, colour: str, phase: float = STILL) -> None:
    """sign painted centred on (cx, cy), s across, in colour; WORKING's arc at phase degrees."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QColor(colour)
    stroke = max(1.5, s * 0.14)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if sign == "●":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(cx, cy), s * 0.29, s * 0.29)
    elif sign in ("◦", "○"):
        p.setPen(pen(c, stroke * 0.9))
        r = s * (0.25 if sign == "◦" else 0.32)
        p.drawEllipse(QPointF(cx, cy), r, r)
    elif sign == "◆":
        p.setPen(pen(c, 1))
        p.setBrush(c)
        d = s * 0.32
        p.drawPolygon(poly([(cx, cy - d), (cx + d, cy), (cx, cy + d), (cx - d, cy)]))
    elif sign == "✓":
        p.setPen(pen(c, stroke))
        p.drawPolyline(poly([(cx - s * 0.33, cy + s * 0.02), (cx - s * 0.09, cy + s * 0.26),
                             (cx + s * 0.35, cy - s * 0.27)]))
    elif sign == "‖":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        w, h = s * 0.17, s * 0.58
        for left in (cx - s * 0.22, cx + s * 0.05):
            p.drawRoundedRect(QRectF(left, cy - h / 2, w, h), 1, 1)
    elif sign == "▲":
        p.setPen(pen(c, 1.4))
        p.setBrush(c)
        p.drawPolygon(poly([(cx, cy - s * 0.33), (cx + s * 0.35, cy + s * 0.27), (cx - s * 0.35, cy + s * 0.27)]))
    elif sign == "×":
        p.setPen(pen(c, stroke))
        a = s * 0.24
        p.drawLine(QPointF(cx - a, cy - a), QPointF(cx + a, cy + a))
        p.drawLine(QPointF(cx - a, cy + a), QPointF(cx + a, cy - a))
    elif sign == "◐":
        r = s * 0.31
        p.setPen(pen(c, stroke * 0.85))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPie(QRectF(cx - r, cy - r, 2 * r, 2 * r), 90 * 16, 180 * 16)
    elif sign == "!":  # a disc with the mark cut out of it
        r = s * 0.38
        shape = QPainterPath()
        shape.addEllipse(QPointF(cx, cy), r, r)
        bar = QPainterPath()
        bar.addRoundedRect(QRectF(cx - s * 0.055, cy - r * 0.62, s * 0.11, r * 0.78), s * 0.05, s * 0.05)
        dot = QPainterPath()
        dot.addEllipse(QPointF(cx, cy + r * 0.47), s * 0.065, s * 0.065)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPath(shape.subtracted(bar).subtracted(dot))
    elif sign == "★":
        outer, inner = s * 0.40, s * 0.17
        points = []
        for i in range(10):
            radius = outer if i % 2 == 0 else inner
            angle = math.radians(-90 + i * 36)
            points.append((cx + radius * math.cos(angle), cy + s * 0.03 + radius * math.sin(angle)))
        p.setPen(pen(c, 1))
        p.setBrush(c)
        p.drawPolygon(poly(points))
    elif sign == "▾":
        p.setPen(pen(c, stroke))
        p.drawPolyline(poly([(cx - s * 0.26, cy - s * 0.11), (cx, cy + s * 0.15), (cx + s * 0.26, cy - s * 0.11)]))
    elif sign == "▸":
        p.setPen(pen(c, stroke))
        p.drawPolyline(poly([(cx - s * 0.11, cy - s * 0.26), (cx + s * 0.15, cy), (cx - s * 0.11, cy + s * 0.26)]))
    elif sign == "▶":
        p.setPen(pen(c, 1.2))
        p.setBrush(c)
        p.drawPolygon(poly([(cx - s * 0.2, cy - s * 0.28), (cx + s * 0.28, cy), (cx - s * 0.2, cy + s * 0.28)]))
    elif sign == WORKING:  # an arc going round a faint ring
        r, w = s * 0.33, max(1.8, s * 0.15)
        track = QColor(c)
        track.setAlphaF(TRACK)
        p.setPen(QPen(track, w))
        p.drawEllipse(QPointF(cx, cy), r, r)
        p.setPen(pen(c, w))
        p.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), int((90 - phase) * 16), -110 * 16)
    p.restore()


def draw_box(p: QPainter, words: str, cx: float, cy: float, s: float, colour: str, ground: str) -> None:
    """A tick box: '[ ]' an outline, '[x]' filled with a check, '[-]' filled with a dash (in ground)."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    side = s * 0.92
    box = QRectF(cx - side / 2, cy - side / 2, side, side)
    if words == "[ ]":
        p.setPen(QPen(QColor(colour), 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box.adjusted(0.65, 0.65, -0.65, -0.65), 2.5, 2.5)
    else:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(colour))
        p.drawRoundedRect(box, 2.5, 2.5)
        p.setPen(pen(ground, 1.7))
        if words == "[x]":
            p.drawPolyline(poly([(cx - side * 0.27, cy), (cx - side * 0.07, cy + side * 0.2),
                                 (cx + side * 0.28, cy - side * 0.2)]))
        else:
            p.drawLine(QPointF(cx - side * 0.24, cy), QPointF(cx + side * 0.24, cy))
    p.restore()


def draw_tree(p: QPainter, ch: str, x: float, row: QRectF, s: float) -> None:
    """├ and └ as hairlines that join from row to row: a team's members under its lead."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    cx, cy = x + s / 2, row.center().y()
    p.setPen(QPen(QColor(TREE_INK), 1.2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    path = QPainterPath(QPointF(cx, row.top()))
    if ch == "├":
        path.lineTo(cx, row.bottom())
        path.moveTo(cx, cy)
    else:
        path.lineTo(cx, cy - 3)
        path.quadTo(cx, cy, cx + 3, cy)
    path.lineTo(x + s + 2, cy)
    p.drawPath(path)
    p.restore()


def pieces(words: str) -> list[tuple[str, str]]:
    """A part's words as they are drawn, in order: ('gap', spaces), ('box', '[x]'), ('bar', '▰▰▱'),
    ('counter', '+2'), ('tree', '├'), ('sign', '●'), ('text', words)."""
    out: list[tuple[str, str]] = []
    stripped = words.lstrip(" ")
    if len(stripped) < len(words):
        out.append(("gap", words[: len(words) - len(stripped)]))
    words = stripped
    if not words:
        return out
    if words in BOXES:
        return [*out, ("box", words)]
    if set(words) <= BAR:
        return [*out, ("bar", words)]
    if COUNTER.fullmatch(words):
        return [*out, ("counter", words)]
    if words[0] in TREE and (len(words) == 1 or words[1] == " "):
        return [*out, ("tree", words[0])]
    if words[0] in SIGNS and (len(words) == 1 or words[1] == " "):
        out.append(("sign", words[0]))
        words = words[2:]
        if not words:
            return out
    return [*out, ("text", words)]
