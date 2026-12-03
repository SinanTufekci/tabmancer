"""Hi-Res Option A ("Obsidian Glass Bento") renderer for Claude Code Wrapped (desktop window & README media).

Renders all six Wrapped slides (you, tokens, time, sessions, tools, summary) in both wide (1200x675) and
story (1080x1920) shapes using native antialiased Qt typography, true 24-bit gradients (no palette banding),
frosted Look 2 obsidian bento cards, smooth gradient bar/model/tool charts, and crisp HiDPI Bit v2 pixel art.

Pure-Python wrapped.py (card.Canvas) stays intact for headless CLI environments without Qt.
"""

from __future__ import annotations

import functools
import re
from datetime import timedelta

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    qBlue,
    qGreen,
    qRed,
    qRgb,
    qRgba,
)

from .. import bitart, card, wrapped, wrapped_poses
from ..bitart import Colour
from . import look

WIDE_SIZE = (wrapped.SHAPES["wide"][0] * wrapped.UNIT, wrapped.SHAPES["wide"][1] * wrapped.UNIT)    # 1200x675
STORY_SIZE = (wrapped.SHAPES["story"][0] * wrapped.UNIT, wrapped.SHAPES["story"][1] * wrapped.UNIT)  # 1080x1920

BG_TOP = QColor("#08090e")
BG_MID = QColor("#0d0e16")
BG_FOOT = QColor("#12111d")
CARD_BG = QColor(14, 15, 23, 226)
CARD_SUB_BG = QColor(22, 24, 35, 214)
CARD_BORDER = QColor(255, 255, 255, 34)
INK_DARK = QColor("#090a0f")
TEXT_BRIGHT = QColor("#f7f8fa")
TEXT_BODY = QColor("#dde1ea")
TEXT_MUTED = QColor("#9aa1b4")
TEXT_DIM = QColor("#747c90")
GREEN = QColor("#1ed760")       # iconic Spotify Wrapped vibrant green
RED = QColor("#ff5c77")
CYAN = QColor("#18e0d0")
VIOLET = QColor("#a26bff")
AMBER = QColor("#ffc83d")
PINK = QColor("#ff4d9e")
SKY = QColor("#54b6ff")

TILE_HUES = (CYAN, VIOLET, GREEN, AMBER, PINK, SKY)


def _slide_palette(slide: str, accent: Colour) -> tuple[QColor, QColor, QColor]:
    """Spotify Wrapped-inspired 3-colour kinetic world (primary, secondary, pop) per slide."""
    acc = _qcol(accent)
    if slide == "you":
        return acc, PINK, AMBER
    if slide == "tokens":
        return acc, PINK, AMBER
    if slide == "time":
        return CYAN, SKY, VIOLET
    if slide == "sessions":
        return VIOLET, PINK, SKY
    if slide == "tools":
        return GREEN, CYAN, AMBER
    return acc, PINK, GREEN  # summary: full multi-ribbon poster energy


def _qcol(c: Colour, alpha: int = 255) -> QColor:
    return QColor(c[0], c[1], c[2], alpha)


def _slide_qcol(slide: str, accent: Colour) -> QColor:
    return _qcol(wrapped.slide_colour(slide, accent))


def _font_sans(pt: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(look.ui_font(pt))
    f.setStyleHint(QFont.StyleHint.SansSerif)
    f.setPointSizeF(pt)
    f.setWeight(weight)
    return f


def _font_mono(pt: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    f = QFont(look.font(pt))
    f.setPointSizeF(pt)
    f.setWeight(weight)
    return f


def _fit_font(text: str, max_w: float, start_pt: float, min_pt: float,
              weight: QFont.Weight = QFont.Weight.Bold, mono: bool = False) -> QFont:
    """Pick the largest font size in [min_pt, start_pt] whose horizontalAdvance fits max_w."""
    maker = _font_mono if mono else _font_sans
    pt = start_pt
    while pt > min_pt:
        f = maker(pt, weight)
        if QFontMetricsF(f).horizontalAdvance(text) <= max_w:
            return f
        pt -= 1.0
    return maker(min_pt, weight)


def _elide(text: str, font: QFont, max_w: float) -> str:
    return QFontMetricsF(font).elidedText(text, Qt.TextElideMode.ElideRight, max(10.0, max_w))


@functools.lru_cache(maxsize=64)
def _bit_image(persona_name: str, accent: Colour, cell_w: int) -> QImage:
    """Crisp pixel-art Bit v2 with dark silhouette rim and soft translucent ground shadow."""
    frame = wrapped_poses.pose(persona_name, accent)
    palette, rows = bitart.indexed(frame, (cell_w, cell_w * 2))
    h, w = len(rows), len(rows[0])
    shadow_idx = next((i for i, c in enumerate(palette) if c == bitart.SHADOW), -1)
    rim_idx = len(palette)
    blank = bytes(w)
    out = [bytearray(r) for r in rows]
    for y in range(h):
        row = rows[y]
        pr = rows[y - 1] if y > 0 else None
        nr = rows[y + 1] if y + 1 < h else None
        if row == blank and (pr is None or pr == blank) and (nr is None or nr == blank):
            continue
        out_y = out[y]
        for x in range(w):
            if row[x] == 0 and (
                (x > 0 and (nb := row[x - 1]) != 0 and nb != shadow_idx)
                or (x + 1 < w and (nb := row[x + 1]) != 0 and nb != shadow_idx)
                or (pr is not None and (nb := pr[x]) != 0 and nb != shadow_idx)
                or (nr is not None and (nb := nr[x]) != 0 and nb != shadow_idx)
            ):
                out_y[x] = rim_idx
    table = [
        qRgba(0, 0, 0, 0) if c is None else (qRgba(4, 6, 10, 110) if i == shadow_idx else qRgba(*c, 255))
        for i, c in enumerate(palette)
    ]
    table.append(qRgba(12, 15, 22, 195))
    idx_img = QImage(b"".join(out), w, h, w, QImage.Format.Format_Indexed8)
    idx_img.setColorTable(table)
    return idx_img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def _draw_ribbon(p: QPainter, pts: list[tuple[float, float]], thickness: float,
                 c0: QColor, c1: QColor, alpha: int = 215) -> None:
    """Draw a bold Spotify Wrapped curved graphic ribbon along cubic control points."""
    path = QPainterPath()
    path.moveTo(pts[0][0], pts[0][1])
    path.cubicTo(pts[1][0], pts[1][1], pts[2][0], pts[2][1], pts[3][0], pts[3][1])
    grad = QLinearGradient(pts[0][0], pts[0][1], pts[3][0], pts[3][1])
    grad.setColorAt(0.0, QColor(c0.red(), c0.green(), c0.blue(), alpha))
    grad.setColorAt(1.0, QColor(c1.red(), c1.green(), c1.blue(), alpha))
    pen = QPen(grad, thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(pen)
    p.drawPath(path)


def _draw_bg(p: QPainter, w: float, h: float, slide: str, accent: Colour) -> None:
    """Spotify Wrapped kinetic colour-ribbon poster backdrop with subtle halftone dots."""
    c1, c2, c3 = _slide_palette(slide, accent)
    bg = QLinearGradient(0, 0, w, h)
    bg.setColorAt(0.0, BG_TOP)
    bg.setColorAt(0.5, QColor(
        round(BG_MID.red() * 0.90 + c1.red() * 0.10),
        round(BG_MID.green() * 0.90 + c1.green() * 0.10),
        round(BG_MID.blue() * 0.90 + c1.blue() * 0.10),
    ))
    bg.setColorAt(1.0, QColor(
        round(BG_FOOT.red() * 0.84 + c2.red() * 0.16),
        round(BG_FOOT.green() * 0.84 + c2.green() * 0.16),
        round(BG_FOOT.blue() * 0.84 + c2.blue() * 0.16),
    ))
    p.fillRect(QRectF(0, 0, w, h), bg)

    # Rich ambient colour bloom
    p.setPen(Qt.PenStyle.NoPen)
    pools = [
        (w * 0.14, h * 0.16, min(w, h) * 0.62, c1, 88),
        (w * 0.88, h * 0.22, min(w, h) * 0.56, c2, 72),
        (w * 0.78, h * 0.86, min(w, h) * 0.58, c3, 62),
        (w * 0.18, h * 0.88, min(w, h) * 0.48, c2, 46),
    ]
    for cx, cy, rad, col, alpha in pools:
        g = QRadialGradient(QPointF(cx, cy), rad)
        g.setColorAt(0.0, QColor(col.red(), col.green(), col.blue(), alpha))
        g.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), rad, rad)

    # Per-slide Spotify Wrapped bold graphic waves / stripes / soundwave rings
    thick = min(w, h) * 0.16
    if slide == "you":
        _draw_ribbon(p, [(-w * 0.08, h * 0.88), (w * 0.22, h * 0.52), (w * 0.56, h * 0.98), (w * 1.08, h * 0.36)],
                     thick * 1.15, c1, c2, 185)
        _draw_ribbon(p, [(-w * 0.06, h * 0.18), (w * 0.34, -h * 0.04), (w * 0.72, h * 0.24), (w * 1.08, h * 0.04)],
                     thick * 0.82, c3, c1, 155)
        # Subtle bold white graphic contour line
        _draw_ribbon(p, [(-w * 0.05, h * 0.92), (w * 0.26, h * 0.58), (w * 0.60, h * 1.02), (w * 1.08, h * 0.42)],
                     2.5, TEXT_BRIGHT, c3, 95)
    elif slide == "tokens":
        _draw_ribbon(p, [(-w * 0.10, h * 0.12), (w * 0.28, h * 0.48), (w * 0.66, -h * 0.06), (w * 1.08, h * 0.32)],
                     thick * 1.2, c1, c2, 195)
        _draw_ribbon(p, [(-w * 0.08, h * 0.94), (w * 0.36, h * 0.68), (w * 0.74, h * 0.98), (w * 1.08, h * 0.62)],
                     thick * 0.95, c3, c1, 165)
        _draw_ribbon(p, [(-w * 0.08, h * 0.16), (w * 0.30, h * 0.52), (w * 0.68, -h * 0.02), (w * 1.08, h * 0.36)],
                     2.2, TEXT_BRIGHT, c3, 90)
    elif slide == "time":
        # Concentric audio/time soundwave rings + sweeping cyan ribbon
        _draw_ribbon(p, [(-w * 0.08, h * 0.78), (w * 0.26, h * 0.98), (w * 0.72, h * 0.26), (w * 1.08, h * 0.10)],
                     thick * 1.1, c1, c3, 180)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for k, frac in enumerate((0.24, 0.36, 0.48, 0.60)):
            col = c1 if k % 2 == 0 else c2
            p.setPen(QPen(QColor(col.red(), col.green(), col.blue(), 115 - k * 20), 6.0 - k))
            rad = min(w, h) * frac
            p.drawEllipse(QPointF(w * 0.88, h * 0.22), rad, rad)
        _draw_ribbon(p, [(-w * 0.06, h * 0.16), (w * 0.24, h * 0.02), (w * 0.52, h * 0.18), (w * 0.88, -h * 0.06)],
                     thick * 0.65, c2, c1, 140)
    elif slide == "sessions":
        # Iconic diagonal Spotify capsule stripes
        p.save()
        p.translate(w * 0.5, h * 0.5)
        p.rotate(-22.0)
        stripes = [
            (-w * 0.75, -h * 0.56, w * 1.5, thick * 0.72, c1, c2, 175),
            (-w * 0.75, -h * 0.36, w * 1.5, thick * 0.44, c3, c1, 145),
            (-w * 0.75, h * 0.34, w * 1.5, thick * 0.78, c2, c3, 180),
            (-w * 0.75, h * 0.54, w * 1.5, thick * 0.42, c1, c3, 130),
        ]
        p.setPen(Qt.PenStyle.NoPen)
        for sx, sy, sw, sh, sc0, sc1, al in stripes:
            g = QLinearGradient(sx, sy, sx + sw, sy)
            g.setColorAt(0.0, QColor(sc0.red(), sc0.green(), sc0.blue(), al))
            g.setColorAt(1.0, QColor(sc1.red(), sc1.green(), sc1.blue(), al))
            p.setBrush(g)
            p.drawRoundedRect(QRectF(sx, sy, sw, sh), sh / 2.0, sh / 2.0)
        p.restore()
    elif slide == "tools":
        # Classic Spotify green bold waves + electric cyan ribbon
        _draw_ribbon(p, [(-w * 0.08, h * 0.22), (w * 0.32, -h * 0.06), (w * 0.68, h * 0.44), (w * 1.08, h * 0.12)],
                     thick * 1.25, c1, c2, 195)
        _draw_ribbon(p, [(-w * 0.08, h * 0.90), (w * 0.28, h * 0.66), (w * 0.72, h * 0.98), (w * 1.08, h * 0.72)],
                     thick * 0.9, c3, c1, 160)
        _draw_ribbon(p, [(-w * 0.06, h * 0.28), (w * 0.34, 0.0), (w * 0.70, h * 0.48), (w * 1.08, h * 0.18)],
                     2.5, TEXT_BRIGHT, c1, 95)
    else:
        # Summary: signature multi-colour Spotify Wrapped poster ribbons wrapping all edges
        _draw_ribbon(p, [(-w * 0.10, h * 0.18), (w * 0.22, -h * 0.06), (w * 0.74, h * 0.22), (w * 1.08, -h * 0.02)],
                     thick * 1.15, c1, c2, 205)
        _draw_ribbon(p, [(-w * 0.10, h * 0.88), (w * 0.26, h * 0.66), (w * 0.68, h * 1.04), (w * 1.10, h * 0.74)],
                     thick * 1.25, VIOLET, c3, 195)
        _draw_ribbon(p, [(w * 0.84, -h * 0.08), (w * 1.06, h * 0.30), (w * 0.82, h * 0.64), (w * 1.08, h * 1.02)],
                     thick * 0.78, c2, AMBER, 165)
        _draw_ribbon(p, [(-w * 0.06, h * 0.22), (w * 0.26, -h * 0.02), (w * 0.76, h * 0.26), (w * 1.08, h * 0.02)],
                     2.4, TEXT_BRIGHT, AMBER, 105)

    # Subtle halftone dot grid for editorial print texture
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 13))
    step = 28 if w >= 1000 else 26
    for gx in range(20, int(w), step):
        for gy in range(20, int(h), step):
            p.drawEllipse(QPointF(gx, gy), 0.95, 0.95)


def _draw_card(p: QPainter, rect: QRectF, tint: QColor | None = None, radius: float = 18.0,
               sub: bool = False, stripe_col: QColor | None = None) -> None:
    border_col = QColor(tint.red(), tint.green(), tint.blue(), 115) if tint is not None else CARD_BORDER
    p.setPen(QPen(border_col, 1.4 if tint is not None else 1.0))
    p.setBrush(CARD_SUB_BG if sub else CARD_BG)
    p.drawRoundedRect(rect, radius, radius)
    if tint is not None or stripe_col is not None:
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)
        if tint is not None:
            g = QRadialGradient(QPointF(rect.center().x(), rect.top() + rect.height() * 0.08), rect.width() * 0.78)
            g.setColorAt(0.0, QColor(tint.red(), tint.green(), tint.blue(), 54))
            g.setColorAt(1.0, QColor(tint.red(), tint.green(), tint.blue(), 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawRect(rect)
        if stripe_col is not None:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(stripe_col)
            p.drawRect(QRectF(rect.left(), rect.top(), rect.width(), 4.5))
        p.restore()


def _draw_spotlight_bit(p: QPainter, cx: float, cy: float, radius: float, glow_col: QColor,
                        persona_name: str, accent: Colour, cell_w: int) -> None:
    # Vibrant Spotify-style radiant halo + dashed orbit ring behind Bit
    sp = QRadialGradient(QPointF(cx, cy), radius)
    sp.setColorAt(0.0, QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 120))
    sp.setColorAt(0.52, QColor(PINK.red(), PINK.green(), PINK.blue(), 42))
    sp.setColorAt(1.0, QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(sp)
    p.drawEllipse(QPointF(cx, cy), radius, radius)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 95), 1.6, Qt.PenStyle.DashLine))
    p.drawEllipse(QPointF(cx, cy), radius * 0.74, radius * 0.74)
    # Four crisp editorial sparkle diamonds around Bit
    p.setPen(Qt.PenStyle.NoPen)
    sparkles = (
        (-radius * 0.68, -radius * 0.44, 5.5, AMBER),
        (radius * 0.66, -radius * 0.48, 4.5, CYAN),
        (radius * 0.70, radius * 0.38, 5.0, PINK),
        (-radius * 0.64, radius * 0.46, 4.0, GREEN),
    )
    for dx, dy, sz, scol in sparkles:
        sx, sy = cx + dx, cy + dy
        dm = QPainterPath()
        dm.moveTo(sx, sy - sz)
        dm.lineTo(sx + sz * 0.7, sy)
        dm.lineTo(sx, sy + sz)
        dm.lineTo(sx - sz * 0.7, sy)
        dm.closeSubpath()
        p.setBrush(scol)
        p.drawPath(dm)
    bit_img = _bit_image(persona_name, accent, cell_w)
    p.drawImage(QPointF(cx - bit_img.width() / 2.0, cy - bit_img.height() / 2.0), bit_img)


def _draw_pill(p: QPainter, x: float, y: float, text: str, fg: QColor, bg: QColor, border: QColor,
               pt: float = 10.0, height: float = 28.0, max_w: float = 420.0, bold: bool = True) -> float:
    f = _font_mono(pt, QFont.Weight.Bold if bold else QFont.Weight.DemiBold)
    p.setFont(f)
    shown = _elide(text, f, max_w - 20)
    w = min(max_w, QFontMetricsF(f).horizontalAdvance(shown) + 24)
    p.setPen(QPen(border, 1.0))
    p.setBrush(bg)
    p.drawRoundedRect(QRectF(x, y, w, height), height / 2.0, height / 2.0)
    p.setPen(fg)
    p.drawText(QRectF(x, y, w, height), int(Qt.AlignmentFlag.AlignCenter), shown)
    return w


def _pill_style(line: str, slide_col: QColor) -> tuple[QColor, QColor, QColor]:
    """High-contrast Spotify Wrapped pill badges: solid vibrant fill + dark ink for key callouts."""
    if line.startswith("+"):
        return INK_DARK, GREEN, GREEN
    if line.startswith("-"):
        return INK_DARK, RED, RED
    if "busiest" in line.lower() or "most" in line.lower() or "brought back" in line.lower():
        return INK_DARK, slide_col, slide_col
    return TEXT_BRIGHT, QColor(255, 255, 255, 24), QColor(255, 255, 255, 58)


_PROPER_WORDS = {
    "jan": "Jan", "feb": "Feb", "mar": "Mar", "apr": "Apr", "may": "May", "jun": "Jun",
    "jul": "Jul", "aug": "Aug", "sep": "Sep", "oct": "Oct", "nov": "Nov", "dec": "Dec",
    "opus": "Opus", "sonnet": "Sonnet", "haiku": "Haiku", "claude": "Claude",
    "codex": "Codex", "gemini": "Gemini", "mcp": "MCP", "bit": "Bit",
}
_WORD_RE = re.compile(r"\b(" + "|".join(_PROPER_WORDS) + r")\b")
_UNIT_RE = re.compile(r"(\d+\.\d+)(k|m|b)\b|(\d+)(k|b)\b")


def _pretty_line(raw: str) -> str:
    """Turn wrapped.py's uppercase subtitle into clean sentence case with proper nouns & token units."""
    text = raw.strip()
    if not text:
        return ""
    out = text[0].upper() + text[1:].lower() if text[0].isalpha() else text.lower()
    out = _WORD_RE.sub(lambda m: _PROPER_WORDS[m.group(1)], out)
    out = _UNIT_RE.sub(lambda m: (m.group(1) + m.group(2).upper()) if m.group(1) else (m.group(3) + m.group(4).upper()), out)
    return out


def _draw_pills_wrap(p: QPainter, left: float, top: float, max_right: float, lines: list[str],
                     slide_col: QColor, pt: float = 10.0, height: float = 28.0, max_rows: int = 2) -> None:
    x, y, row = left, top, 0
    for raw in lines:
        text = raw.strip()
        if not text:
            continue
        pretty = _pretty_line(text)
        fg, bg, bd = _pill_style(text, slide_col)
        f = _font_mono(pt, QFont.Weight.DemiBold)
        est_w = QFontMetricsF(f).horizontalAdvance(pretty) + 26
        if x > left and x + est_w > max_right:
            row += 1
            if row >= max_rows:
                break
            x = left
            y += height + 10
        w = _draw_pill(p, x, y, pretty, fg, bg, bd, pt=pt, height=height, max_w=max_right - x)
        x += w + 10


def _draw_bars(p: QPainter, rect: QRectF, values: list[float], labels: list[str],
               c0: QColor, c1: QColor, peak_idx: int | None = None, top_val: float | None = None,
               show_grid: bool = True) -> None:
    if not values:
        return
    top = top_val or max(values) or 1.0
    n = len(values)
    label_h = 22.0 if labels else 0.0
    plot = QRectF(rect.left(), rect.top() + 4, rect.width(), max(12.0, rect.height() - label_h - 4))
    if show_grid:
        p.setPen(QPen(QColor(255, 255, 255, 16), 1.0, Qt.PenStyle.DashLine))
        for frac in (0.33, 0.66):
            gy = plot.bottom() - plot.height() * frac
            p.drawLine(QPointF(plot.left(), gy), QPointF(plot.right(), gy))
    p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
    p.drawLine(QPointF(plot.left(), plot.bottom()), QPointF(plot.right(), plot.bottom()))

    gap = 12.0 if n <= 7 else (6.0 if n <= 16 else 4.0)
    bw = max(4.0, (plot.width() - gap * (n - 1)) / n)
    lit = (n - 1) if peak_idx is None else peak_idx

    for k, val in enumerate(values):
        bx = plot.left() + k * (bw + gap)
        bh = max(4.0, min(plot.height() - 4, (val / top) * (plot.height() - 6))) if val > 0 else 3.0
        by = plot.bottom() - bh
        is_lit = k == lit and val > 0
        bar_rect = QRectF(bx, by, bw, bh)
        p.setPen(Qt.PenStyle.NoPen)
        if val <= 0:
            p.setBrush(QColor(255, 255, 255, 22))
            p.drawRoundedRect(bar_rect, 2, 2)
        else:
            grad = QLinearGradient(bx, by, bx, plot.bottom())
            if is_lit:
                grad.setColorAt(0.0, c1.lighter(115))
                grad.setColorAt(1.0, c1)
                p.setBrush(QColor(c1.red(), c1.green(), c1.blue(), 42))
                p.drawRoundedRect(bar_rect.adjusted(-3, -3, 3, 0), 7, 7)
            else:
                t = k / max(1, n - 1)
                col = QColor(
                    round(c0.red() + (c1.red() - c0.red()) * t * 0.72),
                    round(c0.green() + (c1.green() - c0.green()) * t * 0.72),
                    round(c0.blue() + (c1.blue() - c0.blue()) * t * 0.72),
                    225,
                )
                grad.setColorAt(0.0, col.lighter(112))
                grad.setColorAt(1.0, col.darker(115))
            p.setBrush(grad)
            p.drawRoundedRect(bar_rect, min(6.0, bw / 2.5), min(6.0, bw / 2.5))
        if labels and k < len(labels) and labels[k]:
            p.setFont(_font_mono(9.0, QFont.Weight.DemiBold if is_lit else QFont.Weight.Normal))
            p.setPen(c1 if is_lit else TEXT_MUTED)
            p.drawText(QRectF(bx - 8, plot.bottom() + 4, bw + 16, 18), int(Qt.AlignmentFlag.AlignCenter), labels[k])


def _draw_dots(p: QPainter, x_right: float, y: float, slide: str, accent_col: QColor, centred: bool = False) -> None:
    widths = [24.0 if name == slide else 8.0 for name in wrapped.SLIDES]
    gap = 8.0
    total = sum(widths) + gap * (len(widths) - 1)
    left = x_right - total / 2.0 if centred else x_right - total
    pad_x, pad_y = 12.0, 6.0
    p.setPen(QPen(QColor(255, 255, 255, 32), 1.0))
    p.setBrush(QColor(10, 11, 17, 205))
    p.drawRoundedRect(QRectF(left - pad_x, y - pad_y, total + pad_x * 2, 6.0 + pad_y * 2), 9.0, 9.0)
    p.setPen(Qt.PenStyle.NoPen)
    for name, w in zip(wrapped.SLIDES, widths, strict=True):
        p.setBrush(accent_col if name == slide else QColor(255, 255, 255, 90))
        p.drawRoundedRect(QRectF(left, y, w, 6.0), 3.0, 3.0)
        left += w + gap


def _draw_chrome(p: QPainter, w: float, h: float, wk: wrapped.Week, accent_col: QColor,
                 slide: str, wide: bool) -> None:
    slide_col, _, _ = _slide_palette(slide, (accent_col.red(), accent_col.green(), accent_col.blue()))
    if wide:
        # Frosted obsidian brand stamp (stays crisp even over bright kinetic ribbons)
        f_hd = _font_sans(12.5, QFont.Weight.ExtraBold)
        fm = QFontMetricsF(f_hd)
        p1, p2 = "◆  CLAUDE CODE ", "WRAPPED"
        bw = fm.horizontalAdvance(p1 + p2) + 28
        p.setPen(QPen(QColor(255, 255, 255, 42), 1.0))
        p.setBrush(QColor(10, 11, 17, 215))
        p.drawRoundedRect(QRectF(42, 20, bw, 34), 17, 17)
        p.setFont(f_hd)
        p.setPen(slide_col)
        p.drawText(QPointF(56, 42), "◆")
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(56 + fm.horizontalAdvance("◆  "), 42), "CLAUDE CODE ")
        p.setPen(slide_col)
        p.drawText(QPointF(56 + fm.horizontalAdvance(p1), 42), p2)

        # Period pill stamp (top-right)
        span_txt = wrapped.span(wk).upper()
        f_sp = _font_mono(10.0, QFont.Weight.Bold)
        sw = QFontMetricsF(f_sp).horizontalAdvance(span_txt) + 26
        p.setPen(QPen(QColor(slide_col.red(), slide_col.green(), slide_col.blue(), 130), 1.1))
        p.setBrush(QColor(10, 11, 17, 215))
        p.drawRoundedRect(QRectF(w - 42 - sw, 21, sw, 32), 16, 16)
        p.setFont(f_sp)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(w - 42 - sw, 21, sw, 32), int(Qt.AlignmentFlag.AlignCenter), span_txt)

        # Footer pill + dots
        f_ft = _font_mono(10.0, QFont.Weight.Bold)
        f_fm = _font_mono(10.0)
        tw = QFontMetricsF(f_ft).horizontalAdvance("tabmancer")
        rw = QFontMetricsF(f_fm).horizontalAdvance("  ·  " + wrapped.REPO.lower())
        fw_pill = tw + rw + 28
        p.setPen(QPen(QColor(255, 255, 255, 32), 1.0))
        p.setBrush(QColor(10, 11, 17, 205))
        p.drawRoundedRect(QRectF(42, h - 42, fw_pill, 28), 14, 14)
        p.setFont(f_ft)
        p.setPen(slide_col)
        p.drawText(QPointF(56, h - 24), "tabmancer")
        p.setFont(f_fm)
        p.setPen(TEXT_BODY)
        p.drawText(QPointF(56 + tw, h - 24), "  ·  " + wrapped.REPO.lower())
        _draw_dots(p, w - 42, h - 31, slide, slide_col, centred=False)
    else:
        # Story header poster stamp
        f_hd = _font_sans(21.0, QFont.Weight.Black)
        p.setFont(f_hd)
        fm = QFontMetricsF(f_hd)
        part1, part2 = "◆  CLAUDE CODE ", "WRAPPED"
        tot = fm.horizontalAdvance(part1 + part2)
        bw = tot + 44
        p.setPen(QPen(QColor(255, 255, 255, 48), 1.2))
        p.setBrush(QColor(10, 11, 17, 222))
        p.drawRoundedRect(QRectF((w - bw) / 2.0, 34, bw, 52), 26, 26)
        x0 = (w - tot) / 2.0
        p.setPen(slide_col)
        p.drawText(QPointF(x0, 68), "◆")
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(x0 + fm.horizontalAdvance("◆  "), 68), "CLAUDE CODE ")
        p.setPen(slide_col)
        p.drawText(QPointF(x0 + fm.horizontalAdvance(part1), 68), part2)

        span_txt = wrapped.span(wk).upper()
        f_sp = _font_mono(12.0, QFont.Weight.Bold)
        sw = QFontMetricsF(f_sp).horizontalAdvance(span_txt) + 30
        p.setPen(QPen(QColor(slide_col.red(), slide_col.green(), slide_col.blue(), 130), 1.1))
        p.setBrush(QColor(10, 11, 17, 210))
        p.drawRoundedRect(QRectF((w - sw) / 2.0, 94, sw, 30), 15, 15)
        p.setFont(f_sp)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF((w - sw) / 2.0, 94, sw, 30), int(Qt.AlignmentFlag.AlignCenter), span_txt)

        # Story footer
        _draw_dots(p, w / 2.0, h - 114, slide, slide_col, centred=True)
        tag_w = QFontMetricsF(_font_mono(12.5, QFont.Weight.Bold)).horizontalAdvance(wrapped.TAG) + 32
        _draw_pill(p, (w - tag_w) / 2.0, h - 94, wrapped.TAG, INK_DARK, slide_col, slide_col,
                   pt=12.5, height=34.0, max_w=w - 100)
        f_ft = _font_mono(11.5, QFont.Weight.Bold)
        f_fm = _font_mono(11.5)
        left_w = QFontMetricsF(f_ft).horizontalAdvance("tabmancer")
        right_s = "  ·  " + wrapped.REPO.lower()
        right_w = QFontMetricsF(f_fm).horizontalAdvance(right_s)
        pill_w = left_w + right_w + 30
        p.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
        p.setBrush(QColor(10, 11, 17, 210))
        p.drawRoundedRect(QRectF((w - pill_w) / 2.0, h - 50, pill_w, 30), 15, 15)
        fx = (w - (left_w + right_w)) / 2.0
        p.setFont(f_ft)
        p.setPen(slide_col)
        p.drawText(QPointF(fx, h - 30), "tabmancer")
        p.setFont(f_fm)
        p.setPen(TEXT_BODY)
        p.drawText(QPointF(fx + left_w, h - 30), right_s)


def _format_figure(what: str, figure: str) -> str:
    """Format wrapped figure cleanly for modern display typography (e.g. '14H 14M' -> '14h 14m')."""
    if what in ("AT WORK", "LONGEST SESSION"):
        return figure.lower()
    if what in ("MODELS", "TOP TOOL", "BUSIEST DAY", "STREAK"):
        return figure.title()
    return figure


def _draw_kpi_card(p: QPainter, rect: QRectF, tile: tuple[str, str, str], col: QColor,
                   tint_card: bool = False, big_pt: float = 36.0, story: bool = False) -> None:
    _draw_card(p, rect, col if tint_card else None, radius=18.0, stripe_col=col)
    what, raw_fig, raw_note = tile
    fig = _format_figure(what, raw_fig)
    note = raw_note.strip()
    pad_x = 24.0 if not story else 26.0

    # Accent pip + uppercase mono label
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(col)
    p.drawEllipse(QPointF(rect.left() + pad_x + 4, rect.top() + 30), 4.5, 4.5)
    p.setFont(_font_mono(10.0 if not story else 11.0, QFont.Weight.Bold))
    p.setPen(col)
    p.drawText(QPointF(rect.left() + pad_x + 17, rect.top() + 35), what)

    # Big chunky Spotify-style figure (auto-fitted so it never clips)
    f_big = _fit_font(fig, rect.width() - pad_x * 2, big_pt, 18.0, QFont.Weight.Black)
    p.setFont(f_big)
    p.setPen(TEXT_BRIGHT)
    fig_y = rect.top() + (102 if not story else 104)
    p.drawText(QPointF(rect.left() + pad_x - 2, fig_y), _elide(fig, f_big, rect.width() - pad_x * 2))

    # Subtitle or bold solid Spotify-style growth pill
    if note:
        pretty = _pretty_line(note)
        if note.startswith(("+", "-")):
            fg, bg, bd = _pill_style(note, col)
            _draw_pill(p, rect.left() + pad_x - 2, rect.bottom() - 44, pretty, fg, bg, bd,
                       pt=9.5 if not story else 10.5, height=26.0, max_w=rect.width() - pad_x * 2)
        else:
            f_sub = _font_sans(11.0 if not story else 12.0, QFont.Weight.Medium)
            p.setFont(f_sub)
            p.setPen(TEXT_BODY)
            p.drawText(QPointF(rect.left() + pad_x, rect.bottom() - 24),
                       _elide(pretty, f_sub, rect.width() - pad_x * 2))


def _draw_tools_viz(p: QPainter, rect: QRectF, shown: wrapped.Week, full: wrapped.Week,
                    slide_col: QColor, accent_col: QColor, progress: float, wide: bool) -> None:
    """Segmented rounded model share bar + ranked horizontal top-tools progress bars."""
    _draw_card(p, rect)
    x = rect.left() + 30
    w = rect.width() - 60
    y = rect.top() + 32

    p.setFont(_font_mono(10.5 if wide else 12.0, QFont.Weight.DemiBold))
    p.setPen(TEXT_MUTED)
    p.drawText(QPointF(x, y), "MODELS")

    bar_y = y + 14
    bar_h = 20.0 if wide else 26.0
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 18))
    p.drawRoundedRect(QRectF(x, bar_y, w, bar_h), bar_h / 2.0, bar_h / 2.0)

    hues = (slide_col, CYAN, VIOLET, accent_col, AMBER, PINK)
    left = x
    legend_x = x
    legend_y = bar_y + bar_h + (20 if wide else 24)
    total_w = w * max(0.02, min(1.0, progress))
    for k, (mname, share) in enumerate(full.models):
        seg_w = total_w * share
        if seg_w < 3.0:
            continue
        hue = hues[k % len(hues)]
        p.setBrush(hue)
        gap = 3.0 if k < len(full.models) - 1 and seg_w > 8 else 0.0
        p.drawRoundedRect(QRectF(left, bar_y, max(2.0, seg_w - gap), bar_h),
                          min(bar_h / 2.0, (seg_w - gap) / 2.0), bar_h / 2.0)
        left += seg_w
        # Inline legend dot + percentage
        lbl = f"{mname.title()} {round(share * 100)}%"
        f_leg = _font_mono(10.0 if wide else 11.5, QFont.Weight.DemiBold)
        lw = QFontMetricsF(f_leg).horizontalAdvance(lbl)
        if legend_x + lw + 26 <= x + w:
            p.setBrush(hue)
            p.drawEllipse(QPointF(legend_x + 5, legend_y - 4), 4.5, 4.5)
            p.setFont(f_leg)
            p.setPen(hue)
            p.drawText(QPointF(legend_x + 16, legend_y), lbl)
            legend_x += lw + 34

    # Ranked Top Tools bars (Spotify Wrapped "Top Songs" numbered style: 01 / 02 / 03)
    tools_y = legend_y + (28 if wide else 46)
    p.setFont(_font_mono(10.5 if wide else 12.0, QFont.Weight.Bold))
    p.setPen(TEXT_MUTED)
    p.drawText(QPointF(x, tools_y), "TOP TOOLS")

    top_calls = max((n for _, n in full.top_tools), default=0) or 1
    row_h = 34.0 if wide else 52.0
    rank_w = 34.0 if wide else 46.0
    label_w = 120.0 if wide else 148.0
    count_w = 78.0 if wide else 96.0
    track_w = max(80.0, w - rank_w - label_w - count_w - 28)
    for k, ((tname, _full_n), (_, cur_n)) in enumerate(zip(full.top_tools[:3], shown.top_tools[:3], strict=False)):
        ry = tools_y + 18 + k * row_h
        if ry + 20 > rect.bottom() - 10:
            break
        col = hues[k % len(hues)]
        p.setFont(_font_mono(12.0 if wide else 15.0, QFont.Weight.Black))
        p.setPen(col)
        p.drawText(QRectF(x, ry, rank_w, 22), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   f"{k + 1:02d}")
        clean = tname.replace(" (MCP)", "")
        f_tn = _font_sans(12.0 if wide else 14.0, QFont.Weight.Bold)
        p.setFont(f_tn)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(x + rank_w, ry, label_w, 22), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   _elide(clean, f_tn, label_w - 6))
        tx = x + rank_w + label_w + 10
        th = 11.0 if wide else 15.0
        ty = ry + (22 - th) / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 22))
        p.drawRoundedRect(QRectF(tx, ty, track_w, th), th / 2.0, th / 2.0)
        fill_w = max(th, track_w * (cur_n / top_calls)) if cur_n > 0 else 0.0
        if fill_w > 0:
            grad = QLinearGradient(tx, ty, tx + fill_w, ty)
            grad.setColorAt(0.0, col)
            grad.setColorAt(1.0, col.lighter(118))
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(tx, ty, fill_w, th), th / 2.0, th / 2.0)
        p.setFont(_font_mono(10.5 if wide else 12.5, QFont.Weight.Bold))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(tx + track_w + 10, ry, count_w, 22),
                   int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight), f"{cur_n:,}")


def _draw_slide_chart(p: QPainter, rect: QRectF, shown: wrapped.Week, full: wrapped.Week,
                      slide: str, slide_col: QColor, accent_col: QColor, progress: float, wide: bool) -> None:
    if slide == "tools":
        _draw_tools_viz(p, rect, shown, full, slide_col, accent_col, progress, wide)
        return
    _draw_card(p, rect)
    x, y, w, h = rect.left() + 30, rect.top() + 32, rect.width() - 60, rect.height() - 52
    if slide == "tokens":
        what, values, labels, top = wrapped.trend(shown, full)
        peak_i = max(range(len(values)), key=lambda i: full.daily[i] if i < len(full.daily) else values[i]) if values else None
        c0, c1 = VIOLET, accent_col
    elif slide == "time":
        what = "when i worked"
        values = list(shown.hours)
        labels = [f"{hr:02d}" if hr % 6 == 0 else "" for hr in range(24)]
        peak_i = max(range(24), key=lambda hr: full.hours[hr]) if any(full.hours) else None
        top = full.hours[peak_i] if peak_i is not None else 1.0
        c0, c1 = VIOLET, slide_col
    else:  # sessions
        values = list(shown.day_sessions)
        top = max(full.day_sessions, default=0) or 1
        if shown.days <= 31:
            labels = ["MTWTFSS"[(shown.first + timedelta(days=k)).weekday()] if shown.days <= 7 else
                      (str((shown.first + timedelta(days=k)).day) if k % 7 == 0 else "") for k in range(shown.days)]
            what = "sessions a day"
        else:
            months: dict[tuple[int, int], int] = {}
            for k, val in enumerate(shown.day_sessions):
                day = shown.first + timedelta(days=k)
                months[(day.year, day.month)] = max(months.get((day.year, day.month), 0), val)
            values, labels = list(months.values()), ["JFMAMJJASOND"[m - 1] for _, m in months]
            what = "most sessions in a day, by month"
        peak_i = max(range(len(values)), key=lambda i: values[i]) if values else None
        c0, c1 = SKY, slide_col

    p.setFont(_font_mono(10.5 if wide else 12.0, QFont.Weight.DemiBold))
    p.setPen(TEXT_MUTED)
    p.drawText(QPointF(x, y), what.upper())
    _draw_bars(p, QRectF(x, y + 16, w, h - 18), values, labels, c0, c1, peak_idx=peak_i, top_val=top)


def _draw_you_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                    accent: Colour, wide: bool) -> None:
    accent_col = _qcol(accent)
    name, why = wrapped.persona(full)
    opening = (f"SINCE {wrapped.MONTHS[full.first.month - 1].upper()} {full.first.year} I'VE BEEN"
               if full.whole else f"THIS {wrapped.period(full).upper()} I WAS")
    facts = [
        ("DAYS", f"{shown.days_worked}", f"of {full.days} days", accent_col),
        ("SESSIONS", f"{shown.sessions:,}", "active runs", VIOLET),
        ("PROJECTS", f"{shown.projects}", "workspaces", CYAN),
    ]
    if wide:
        left_card = QRectF(42, 72, 430, 540)
        _draw_card(p, left_card, accent_col, stripe_col=accent_col)
        _draw_spotlight_bit(p, left_card.center().x(), left_card.center().y() - 10, 165, accent_col, name, accent, 26)
        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QRectF(left_card.left() + 20, left_card.bottom() - 48, left_card.width() - 40, 24),
                   int(Qt.AlignmentFlag.AlignCenter), "BIT · YOUR CODING COMPANION")

        right_card = QRectF(492, 72, w - 42 - 492, 540)
        _draw_card(p, right_card)
        _draw_pill(p, right_card.left() + 36, 108, opening, INK_DARK, accent_col, accent_col,
                   pt=10.0, height=26.0, max_w=right_card.width() - 72)

        title = name.title()
        f_title = _fit_font(title, right_card.width() - 72, 50.0, 28.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(right_card.left() + 34, 214), title)

        p.setFont(_font_sans(15.5, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(right_card.left() + 36, 238, right_card.width() - 72, 60),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap),
                   why.capitalize())

        p.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
        p.drawLine(QPointF(right_card.left() + 36, 352), QPointF(right_card.right() - 36, 352))

        fw = (right_card.width() - 72 - 32) / 3.0
        for idx, (lbl, fig, sub, col) in enumerate(facts):
            fr = QRectF(right_card.left() + 36 + idx * (fw + 16), 382, fw, 194)
            _draw_card(p, fr, col if idx == 0 else None, radius=16.0, sub=True, stripe_col=col)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(fr.left() + 22, fr.top() + 28), 4.0, 4.0)
            p.setFont(_font_mono(10.0, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QPointF(fr.left() + 34, fr.top() + 33), lbl)
            f_num = _fit_font(fig, fr.width() - 36, 40.0, 22.0, QFont.Weight.Black)
            p.setFont(f_num)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QPointF(fr.left() + 18, fr.top() + 114), fig)
            p.setFont(_font_sans(11.0))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(fr.left() + 20, fr.bottom() - 24), sub)
    else:
        hero = QRectF(42, 148, w - 84, 1120)
        _draw_card(p, hero, accent_col, radius=22.0, stripe_col=accent_col)
        _draw_spotlight_bit(p, hero.center().x(), 470, 240, accent_col, name, accent, 38)
        op_w = QFontMetricsF(_font_mono(13.0, QFont.Weight.Bold)).horizontalAdvance(opening) + 32
        _draw_pill(p, hero.center().x() - op_w / 2.0, 764, opening, INK_DARK, accent_col, accent_col,
                   pt=13.0, height=34.0, max_w=hero.width() - 80)
        title = name.title()
        f_title = _fit_font(title, hero.width() - 80, 58.0, 32.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(hero.left() + 40, 822, hero.width() - 80, 96), int(Qt.AlignmentFlag.AlignCenter), title)
        p.setFont(_font_sans(19.0))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(hero.left() + 60, 940, hero.width() - 120, 80),
                   int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap),
                   why.capitalize())

        fw = (w - 84 - 36) / 3.0
        for idx, (lbl, fig, sub, col) in enumerate(facts):
            fr = QRectF(42 + idx * (fw + 18), 1300, fw, 450)
            _draw_card(p, fr, col if idx == 0 else None, radius=20.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(fr.center().x(), fr.top() + 56), 6.0, 6.0)
            p.setFont(_font_mono(13.0, QFont.Weight.DemiBold))
            p.setPen(col)
            p.drawText(QRectF(fr.left() + 16, fr.top() + 80, fr.width() - 32, 30),
                       int(Qt.AlignmentFlag.AlignCenter), lbl)
            f_num = _fit_font(fig, fr.width() - 36, 56.0, 28.0, QFont.Weight.Bold)
            p.setFont(f_num)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QRectF(fr.left() + 16, fr.top() + 170, fr.width() - 32, 100),
                       int(Qt.AlignmentFlag.AlignCenter), fig)
            p.setFont(_font_sans(14.0))
            p.setPen(TEXT_MUTED)
            p.drawText(QRectF(fr.left() + 16, fr.bottom() - 74, fr.width() - 32, 34),
                       int(Qt.AlignmentFlag.AlignCenter), sub)


def _draw_summary_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                        accent: Colour, wide: bool) -> None:
    accent_col = _qcol(accent)
    name, why = wrapped.persona(full)
    every = wrapped.tiles(shown, full)
    colours = (accent_col, *TILE_HUES)

    if wide:
        hero = QRectF(42, 72, 376, 540)
        _draw_card(p, hero, accent_col, stripe_col=accent_col)
        _draw_spotlight_bit(p, hero.center().x(), 202, 130, accent_col, name, accent, 20)

        tag_txt = "THIS WEEK I WAS" if not full.whole else "ALL-TIME PERSONA"
        tag_w = QFontMetricsF(_font_mono(9.5, QFont.Weight.Bold)).horizontalAdvance(tag_txt) + 22
        _draw_pill(p, hero.center().x() - tag_w / 2.0, 304, tag_txt, INK_DARK, accent_col, accent_col,
                   pt=9.5, height=22.0, max_w=hero.width() - 40)
        title = name.title()
        f_title = _fit_font(title, hero.width() - 36, 26.0, 16.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(hero.left() + 18, 332, hero.width() - 36, 42), int(Qt.AlignmentFlag.AlignCenter), title)
        f_why = _font_sans(11.0)
        p.setFont(f_why)
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(hero.left() + 20, 376, hero.width() - 40, 24), int(Qt.AlignmentFlag.AlignCenter),
                   _elide(why.capitalize(), f_why, hero.width() - 40))

        what_t, vals, lbls, top = wrapped.trend(shown, full)
        p.setFont(_font_mono(9.5, QFont.Weight.DemiBold))
        p.setPen(TEXT_DIM)
        p.drawText(QPointF(hero.left() + 26, 434), what_t.upper())
        peak_i = max(range(len(vals)), key=lambda i: full.daily[i] if i < len(full.daily) else vals[i]) if vals else None
        _draw_bars(p, QRectF(hero.left() + 26, 444, hero.width() - 52, 144), vals, lbls,
                   VIOLET, accent_col, peak_idx=peak_i, top_val=top)

        gx0 = 438.0
        gw = (w - 42 - gx0 - 18) / 2.0
        gh = (540 - 36) / 3.0
        for idx, tile_idx in enumerate(wrapped.WIDE_TILES):
            r = QRectF(gx0 + (idx % 2) * (gw + 18), 72 + (idx // 2) * (gh + 18), gw, gh)
            _draw_kpi_card(p, r, every[tile_idx], colours[idx % len(colours)], tint_card=(idx == 0))
    else:
        # Story Summary: Hero card + 2x5 KPI Bento Grid + 24h Activity chart
        hero = QRectF(42, 138, w - 84, 416)
        _draw_card(p, hero, accent_col, radius=22.0, stripe_col=accent_col)
        _draw_spotlight_bit(p, hero.center().x(), 274, 158, accent_col, name, accent, 26)
        tag_txt = "THIS WEEK I WAS" if not full.whole else "ALL-TIME PERSONA"
        tag_w = QFontMetricsF(_font_mono(11.0, QFont.Weight.Bold)).horizontalAdvance(tag_txt) + 28
        _draw_pill(p, hero.center().x() - tag_w / 2.0, 398, tag_txt, INK_DARK, accent_col, accent_col,
                   pt=11.0, height=28.0, max_w=hero.width() - 80)
        title = name.title()
        f_title = _fit_font(title, hero.width() - 60, 40.0, 24.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(hero.left() + 30, 434, hero.width() - 60, 56), int(Qt.AlignmentFlag.AlignCenter), title)
        p.setFont(_font_sans(14.5))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(hero.left() + 30, 498, hero.width() - 60, 30), int(Qt.AlignmentFlag.AlignCenter),
                   why.capitalize())

        # 2x5 KPI Bento Grid (all 10 tiles)
        grid_top = 574.0
        gw = (w - 84 - 18) / 2.0
        gh = 164.0
        gap_y = 16.0
        for idx, tile in enumerate(every[:10]):
            r = QRectF(42 + (idx % 2) * (gw + 18), grid_top + (idx // 2) * (gh + gap_y), gw, gh)
            _draw_kpi_card(p, r, tile, colours[idx % len(colours)], tint_card=(idx == 0), big_pt=32.0, story=True)

        # 24h Activity chart card at bottom
        chart_y = grid_top + 5 * (gh + gap_y) + 4
        chart_card = QRectF(42, chart_y, w - 84, (h - 128) - chart_y)
        _draw_card(p, chart_card, radius=18.0)
        p.setFont(_font_mono(11.5, QFont.Weight.DemiBold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(chart_card.left() + 28, chart_card.top() + 34), "WHEN I WORKED")
        peak_h = max(range(24), key=lambda hr: full.hours[hr]) if any(full.hours) else None
        top_h = full.hours[peak_h] if peak_h is not None else 1.0
        _draw_bars(p, chart_card.adjusted(28, 48, -28, -16), list(shown.hours),
                   [f"{hr:02d}" if hr % 6 == 0 else "" for hr in range(24)],
                   VIOLET, accent_col, peak_idx=peak_h, top_val=top_h)


def _draw_metric_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                       accent: Colour, slide: str, names: bool, progress: float, wide: bool) -> None:
    accent_col = _qcol(accent)
    slide_col, _, _ = _slide_palette(slide, accent)
    name, _ = wrapped.persona(full)
    what, raw_fig, lines = wrapped._slide_words(shown, full, slide, names)
    fig = _format_figure(what, raw_fig)
    lines = [ln for ln in lines if ln]

    if wide:
        top_card = QRectF(42, 72, w - 84, 248)
        _draw_card(p, top_card, slide_col, stripe_col=slide_col)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(slide_col)
        p.drawEllipse(QPointF(76, 110), 5.5, 5.5)
        p.setFont(_font_mono(11.0, QFont.Weight.Bold))
        p.setPen(slide_col)
        p.drawText(QPointF(92, 115), what)

        f_big = _fit_font(fig, 760.0, 68.0, 34.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(70, 208), _elide(fig, f_big, 760.0))

        _draw_pills_wrap(p, 74.0, 234.0, 880.0, lines, slide_col, pt=10.0, height=28.0, max_rows=2)
        _draw_spotlight_bit(p, 1020, 196, 114, slide_col, name, accent, 17)

        chart_card = QRectF(42, 338, w - 84, 274)
        _draw_slide_chart(p, chart_card, shown, full, slide, slide_col, accent_col, progress, wide=True)
    else:
        hero = QRectF(42, 148, w - 84, 820)
        _draw_card(p, hero, slide_col, radius=22.0, stripe_col=slide_col)
        _draw_spotlight_bit(p, hero.center().x(), 320, 170, slide_col, name, accent, 28)

        p.setFont(_font_mono(14.0, QFont.Weight.Bold))
        p.setPen(slide_col)
        p.drawText(QRectF(hero.left() + 40, 480, hero.width() - 80, 30), int(Qt.AlignmentFlag.AlignCenter), what)

        f_big = _fit_font(fig, hero.width() - 80, 88.0, 42.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(hero.left() + 40, 520, hero.width() - 80, 130), int(Qt.AlignmentFlag.AlignCenter),
                   _elide(fig, f_big, hero.width() - 80))

        # Centered stacked pills
        pill_y = 682.0
        for raw in lines[:4]:
            pretty = _pretty_line(raw)
            fg, bg, bd = _pill_style(raw, slide_col)
            f = _font_mono(12.5, QFont.Weight.DemiBold)
            pw = min(hero.width() - 100, QFontMetricsF(f).horizontalAdvance(pretty) + 32)
            _draw_pill(p, hero.center().x() - pw / 2.0, pill_y, pretty, fg, bg, bd,
                       pt=12.5, height=38.0, max_w=hero.width() - 100)
            pill_y += 50.0

        chart_card = QRectF(42, 994, w - 84, 756)
        _draw_slide_chart(p, chart_card, shown, full, slide, slide_col, accent_col, progress, wide=False)


def render_image(week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
                 progress: float = 1.0, names: bool = False, scale: float = 1.0) -> QImage:
    """Render one Wrapped slide to a crisp 24-bit QImage at native size * scale."""
    base_w, base_h = WIDE_SIZE if shape == "wide" else STORY_SIZE
    w, h = max(1, round(base_w * scale)), max(1, round(base_h * scale))
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    if abs(scale - 1.0) > 1e-4:
        p.scale(scale, scale)

    accent_col = _qcol(accent)
    wide = shape == "wide"
    eased = wrapped.ease(progress)
    shown = wrapped.scaled(week, eased)

    _draw_bg(p, base_w, base_h, slide, accent)
    _draw_chrome(p, base_w, base_h, week, accent_col, slide, wide)
    if slide == "you":
        _draw_you_slide(p, base_w, base_h, shown, week, accent, wide)
    elif slide == "summary":
        _draw_summary_slide(p, base_w, base_h, shown, week, accent, wide)
    else:
        _draw_metric_slide(p, base_w, base_h, shown, week, accent, slide, names, eased, wide)
    p.end()
    return img


def png_bytes(image: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, "PNG")
    return bytes(buf.data().data())


def _median_cut(buckets: list[tuple[int, int, int, int]], target: int) -> list[Colour]:
    """Split weighted RGB buckets into up to target representative colours."""
    if not buckets or target <= 0:
        return []
    boxes = [buckets]
    while len(boxes) < target:
        best_idx = -1
        best_score = 0
        for idx, box in enumerate(boxes):
            if len(box) < 2:
                continue
            r_span = max(c[0] for c in box) - min(c[0] for c in box)
            g_span = max(c[1] for c in box) - min(c[1] for c in box)
            b_span = max(c[2] for c in box) - min(c[2] for c in box)
            span = max(r_span, g_span, b_span)
            if span == 0:
                continue
            score = span * sum(c[3] for c in box)
            if score > best_score:
                best_score, best_idx = score, idx
        if best_idx < 0:
            break
        box = boxes.pop(best_idx)
        r_span = max(c[0] for c in box) - min(c[0] for c in box)
        g_span = max(c[1] for c in box) - min(c[1] for c in box)
        b_span = max(c[2] for c in box) - min(c[2] for c in box)
        chan = 0 if r_span >= g_span and r_span >= b_span else (1 if g_span >= b_span else 2)
        box.sort(key=lambda c: c[chan])
        half = sum(c[3] for c in box) / 2.0
        acc = 0
        cut = 1
        for i, item in enumerate(box[:-1], start=1):
            acc += item[3]
            cut = i
            if acc >= half:
                break
        boxes.append(box[:cut])
        boxes.append(box[cut:])
    colours: list[Colour] = []
    for box in boxes:
        total = sum(c[3] for c in box) or 1
        colours.append((
            round(sum(c[0] * c[3] for c in box) / total),
            round(sum(c[1] * c[3] for c in box) / total),
            round(sum(c[2] * c[3] for c in box) / total),
        ))
    return colours


def _build_palette(image: QImage, pinned: list[Colour] | None = None) -> list[int]:
    """Build an adaptive 256-colour table tailored to a dark obsidian Wrapped card."""
    thumb = image.scaled(160, 160, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
    thumb = thumb.convertToFormat(QImage.Format.Format_RGB32)
    raw = bytes(thumb.constBits())
    w, h, stride = thumb.width(), thumb.height(), thumb.bytesPerLine()
    counts: dict[int, int] = {}
    for y in range(h):
        row = raw[y * stride:y * stride + w * 4]
        for x in range(0, w * 4, 4):
            key = ((row[x + 2] >> 2) << 12) | ((row[x + 1] >> 2) << 6) | (row[x] >> 2)
            counts[key] = counts.get(key, 0) + 1
    buckets = [
        (((k >> 12) & 63) * 4 + 2, ((k >> 6) & 63) * 4 + 2, (k & 63) * 4 + 2, n)
        for k, n in counts.items()
    ]
    seeds: list[Colour] = [
        (8, 9, 14), (13, 14, 22), (14, 15, 23), (22, 24, 35), (9, 10, 15),
        (247, 248, 250), (221, 225, 234), (154, 161, 180), (116, 124, 144),
        (30, 215, 96), (255, 92, 119), (24, 224, 208), (162, 107, 255),
        (255, 200, 61), (255, 77, 158), (84, 182, 255),
    ]
    if pinned:
        seeds.extend(pinned)
    unique: list[Colour] = []
    seen: set[Colour] = set()
    for col in seeds:
        if col not in seen:
            seen.add(col)
            unique.append(col)
    for col in _median_cut(buckets, max(1, 256 - len(unique))):
        if col not in seen and len(unique) < 256:
            seen.add(col)
            unique.append(col)
    return [qRgb(r, g, b) for r, g, b in unique]


def to_canvas(image: QImage, color_table: list[int] | None = None, dither: bool = False) -> card.Canvas:
    """Quantize a 24-bit QImage into a 256-colour card.Canvas using an adaptive palette."""
    table = color_table or _build_palette(image)
    flags = Qt.ImageConversionFlag.OrderedDither if dither else Qt.ImageConversionFlag.ThresholdDither
    idx = image.convertToFormat(QImage.Format.Format_Indexed8, table, flags)
    w, h, stride = idx.width(), idx.height(), idx.bytesPerLine()
    actual = idx.colorTable()
    palette = [(qRed(c), qGreen(c), qBlue(c)) for c in actual] or [(10, 11, 15)]
    raw = bytes(idx.constBits())
    canvas = card.Canvas(w, h, palette[0])
    canvas.palette = palette
    canvas.index = {c: i for i, c in enumerate(palette)}
    canvas.rows = [bytearray(raw[y * stride:y * stride + w]) for y in range(h)]
    return canvas


class RenderedCanvas(card.Canvas):
    """A card.Canvas backed by a full 24-bit QImage: card.save() writes lossless 24-bit PNG bytes directly."""

    def __init__(self, image: QImage) -> None:
        self.width, self.height = image.width(), image.height()
        self.image = image
        self._quantized: card.Canvas | None = None

    def _as_quantized(self) -> card.Canvas:
        if self._quantized is None:
            self._quantized = to_canvas(self.image)
        return self._quantized

    @property
    def palette(self) -> list[Colour]:
        return self._as_quantized().palette

    @property
    def index(self) -> dict[Colour, int]:
        return self._as_quantized().index

    @property
    def rows(self) -> list[bytearray]:
        return self._as_quantized().rows

    def png(self) -> bytes:
        return png_bytes(self.image)

    def rgb(self, x: int, y: int) -> Colour:
        c = self.image.pixelColor(x, y)
        return c.red(), c.green(), c.blue()


def draw_canvas(week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
                progress: float = 1.0, names: bool = False) -> RenderedCanvas:
    return RenderedCanvas(render_image(week, accent, shape, slide, progress, names))


def render_frames(week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
                  names: bool = False, frames: int = 20, scale: float | None = None) -> list[QImage]:
    """Render every frame of an animated Option A slide on the caller's thread (GUI thread for Qt fonts)."""
    actual_scale = (2.0 / 3.0 if shape == "wide" else 0.5) if scale is None else scale
    return [
        render_image(week, accent, shape, slide, k / max(1, frames - 1), names, scale=actual_scale)
        for k in range(frames)
    ]


def encode_moving(images: list[QImage], accent: Colour, slide: str = "summary") -> bytes:
    """Quantize rendered QImage frames into one adaptive 256-colour palette and encode as looping GIF."""
    slide_col = _slide_qcol(slide, accent)
    pinned = [accent, (slide_col.red(), slide_col.green(), slide_col.blue())]
    table = _build_palette(images[-1], pinned=pinned)
    canvases = [to_canvas(img, color_table=table, dither=False) for img in images]
    return card.gif(canvases, [5] * (len(canvases) - 1) + [450])


def moving(week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
           names: bool = False, frames: int = 20, scale: float | None = None) -> bytes:
    """Animated Option A slide as a looping GIF (zero external dependencies: adaptive Qt palette + card.gif)."""
    images = render_frames(week, accent, shape, slide, names, frames, scale)
    return encode_moving(images, accent, slide)
