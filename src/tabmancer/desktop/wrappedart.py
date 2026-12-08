"""Hi-Res Spotify-Wrapped-inspired Obsidian Glass Bento renderer for Claude Code Wrapped.

Renders all six Wrapped slides (you, tokens, time, sessions, tools, summary) in both wide (1200x675) and
story (1080x1920) shapes with:
- Bold per-slide kinetic colour ribbons, radar rings, and diagonal capsule stripes that gently drift over time
- High-contrast poster typography readable at both full resolution and compact preview/phone sizes
- Living animated Bit v2 (12-frame cached hop, squash-stretch, 3D turn, wave, blink/star-eyes, floating effects)
- Staggered Spotify Wrapped entrance choreography (counting figures, rippling bars, popping pills) + continuous idle
- Zero-dependency adaptive 256-colour GIF export (render_frames + encode_moving)

Pure-Python wrapped.py (card.Canvas) stays intact for headless CLI environments without Qt.
"""

from __future__ import annotations

import functools
import math
import re
from dataclasses import replace
from datetime import timedelta

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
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
BIT_CYCLE_STEPS = 12
BIT_CYCLE_HZ = 1.15  # full dance/wave loop every ~0.87s
ENTRANCE_SECONDS = 0.85

BG_TOP = QColor("#08090e")
BG_MID = QColor("#0d0e16")
BG_FOOT = QColor("#12111d")
CARD_BG = QColor(13, 14, 22, 228)
CARD_SUB_BG = QColor(21, 23, 34, 218)
CARD_BORDER = QColor(255, 255, 255, 38)
INK_DARK = QColor("#090a0f")
TEXT_BRIGHT = QColor("#f7f8fa")
TEXT_BODY = QColor("#e2e6f0")
TEXT_MUTED = QColor("#a6adc0")
TEXT_DIM = QColor("#7c8499")
GREEN = QColor("#1ed760")   # iconic Spotify Wrapped vibrant green
RED = QColor("#ff5c77")
CYAN = QColor("#18e0d0")
VIOLET = QColor("#a26bff")
AMBER = QColor("#ffc83d")
PINK = QColor("#ff4d9e")
SKY = QColor("#54b6ff")

TILE_HUES = (CYAN, VIOLET, GREEN, AMBER, PINK, SKY)
# Story summary showcases the 6 most iconic stats HUGE (readable on phones & thumbnails):
# Tokens, At Work, Sessions, Side by Side, Models, Top Tool
STORY_SUMMARY_TILES = (0, 1, 2, 3, 6, 9)


def _qcol(c: Colour, alpha: int = 255) -> QColor:
    return QColor(c[0], c[1], c[2], alpha)


def _slide_palette(slide: str, accent: Colour) -> tuple[QColor, QColor, QColor]:
    """Spotify Wrapped-inspired 3-colour kinetic world (primary, secondary, pop) per slide."""
    acc = _qcol(accent)
    if slide in ("you", "tokens"):
        return acc, PINK, AMBER
    if slide == "time":
        return CYAN, SKY, VIOLET
    if slide == "sessions":
        return VIOLET, PINK, SKY
    if slide == "tools":
        return GREEN, CYAN, AMBER
    return acc, PINK, GREEN


def _slide_qcol(slide: str, accent: Colour) -> QColor:
    return _slide_palette(slide, accent)[0]


def _clamp01(v: float) -> float:
    return max(0.0, min(v, 1.0))


def _ease_out_back(v: float) -> float:
    t = _clamp01(v)
    c1, c3 = 1.70158, 2.70158
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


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


def _animate_arm(arm: bitart.Arm, delta: float) -> bitart.Arm:
    if arm.kind in ("raise", "hang"):
        return replace(arm, angle=arm.angle + delta)
    return arm


def _animated_frame(persona_name: str, accent: Colour, step: int) -> bitart.Frame:
    """Build one lively frame of Bit's 12-step celebration dance / breathing cycle."""
    base_pose, base_effects = wrapped_poses.POSES.get(persona_name, wrapped_poses.GLAD)
    ang = 2.0 * math.pi * (step % BIT_CYCLE_STEPS) / BIT_CYCLE_STEPS
    s, c = math.sin(ang), math.cos(ang)

    if base_pose.sitting:
        # Resting persona: gentle rhythmic breathing + bobbing Z's
        pose = replace(
            base_pose,
            squash=1.0 + 0.035 * s,
            tilt=base_pose.tilt + 3.0 * s,
            antenna=base_pose.antenna + 7.0 * c,
            beacon=max(0.25, min(1.0, base_pose.beacon + 0.25 * (0.5 + 0.5 * s))),
            chest=max(0.25, min(1.0, base_pose.chest + 0.22 * (0.5 + 0.5 * s))),
        )
    else:
        hop = max(0.0, s)
        land = max(0.0, -s)
        eyes = base_pose.eyes
        if step == 10 and eyes not in ("closed", "blink"):
            eyes = "blink"
        elif step in (3, 4) and eyes == "happy":
            eyes = "star"
        elif step == 7 and eyes == "happy":
            eyes = "wink"
        pose = replace(
            base_pose,
            lift=base_pose.lift + hop * 6.5,
            squash=1.0 + 0.055 * hop - 0.045 * land,
            turn=base_pose.turn + 11.0 * math.sin(ang + 0.35),
            tilt=base_pose.tilt + 6.0 * c,
            head_y=base_pose.head_y - 1.6 * hop,
            antenna=base_pose.antenna + 14.0 * math.sin(ang - 0.6),
            left_foot=base_pose.left_foot + max(0.0, s) * 3.8,
            right_foot=base_pose.right_foot + max(0.0, -s) * 3.8,
            right=_animate_arm(base_pose.right, 22.0 * s),
            left=_animate_arm(base_pose.left, -16.0 * s),
            eyes=eyes,
            beacon=max(0.45, min(1.0, base_pose.beacon * (0.76 + 0.24 * abs(s)))),
            chest=max(0.45, min(1.0, base_pose.chest * (0.76 + 0.24 * abs(c)))),
        )

    effects = [
        bitart.Effect(
            ef.kind,
            ef.x + 2.6 * math.sin(ang + idx * 1.15),
            ef.y + 3.8 * math.cos(ang + idx * 0.9),
            ef.size * (0.88 + 0.22 * (0.5 + 0.5 * math.sin(ang + idx))),
            ef.alpha,
            ef.colour,
        )
        for idx, ef in enumerate(base_effects)
    ]
    return bitart.Frame(bitart.themed(pose, accent), effects)


@functools.lru_cache(maxsize=256)
def _bit_image(persona_name: str, accent: Colour, cell_w: int, step: int = 0) -> QImage:
    """Crisp pixel-art Bit v2 with dark silhouette rim and soft ground shadow, cached per animation step."""
    frame = _animated_frame(persona_name, accent, step)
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


def _draw_bg(p: QPainter, w: float, h: float, slide: str, accent: Colour, t: float = 0.0) -> None:
    """Animated Spotify Wrapped kinetic colour-ribbon poster backdrop with subtle halftone dots."""
    c1, c2, c3 = _slide_palette(slide, accent)
    s1 = math.sin(t * 2.1)
    c1_t = math.cos(t * 1.65)
    dy1 = h * 0.032 * s1
    dy2 = h * 0.028 * c1_t
    dx1 = w * 0.025 * c1_t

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

    # Breathing ambient colour pools
    p.setPen(Qt.PenStyle.NoPen)
    pools = [
        (w * 0.14 + dx1, h * 0.16 + dy1, min(w, h) * 0.62, c1, 88),
        (w * 0.88 - dx1, h * 0.22 + dy2, min(w, h) * 0.56, c2, 72),
        (w * 0.78 + dx1 * 0.7, h * 0.86 - dy1, min(w, h) * 0.58, c3, 64),
        (w * 0.18 - dx1 * 0.7, h * 0.88 - dy2, min(w, h) * 0.48, c2, 48),
    ]
    for cx, cy, rad, col, alpha in pools:
        g = QRadialGradient(QPointF(cx, cy), rad)
        g.setColorAt(0.0, QColor(col.red(), col.green(), col.blue(), alpha))
        g.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), rad, rad)

    # Animated per-slide Spotify Wrapped bold graphic waves / stripes / soundwave rings
    thick = min(w, h) * 0.16
    if slide == "you":
        _draw_ribbon(p, [(-w * 0.08, h * 0.88 + dy1), (w * 0.22, h * 0.52 - dy2),
                         (w * 0.56, h * 0.98 + dy2), (w * 1.08, h * 0.36 - dy1)],
                     thick * 1.15, c1, c2, 190)
        _draw_ribbon(p, [(-w * 0.06, h * 0.18 - dy2), (w * 0.34, -h * 0.04 + dy1),
                         (w * 0.72, h * 0.24 - dy1), (w * 1.08, h * 0.04 + dy2)],
                     thick * 0.82, c3, c1, 160)
        _draw_ribbon(p, [(-w * 0.05, h * 0.92 + dy1), (w * 0.26, h * 0.58 - dy2),
                         (w * 0.60, h * 1.02 + dy2), (w * 1.08, h * 0.42 - dy1)],
                     2.5, TEXT_BRIGHT, c3, 100)
    elif slide == "tokens":
        _draw_ribbon(p, [(-w * 0.10, h * 0.12 + dy1), (w * 0.28, h * 0.48 - dy2),
                         (w * 0.66, -h * 0.06 + dy2), (w * 1.08, h * 0.32 - dy1)],
                     thick * 1.2, c1, c2, 198)
        _draw_ribbon(p, [(-w * 0.08, h * 0.94 - dy2), (w * 0.36, h * 0.68 + dy1),
                         (w * 0.74, h * 0.98 - dy1), (w * 1.08, h * 0.62 + dy2)],
                     thick * 0.95, c3, c1, 170)
        _draw_ribbon(p, [(-w * 0.08, h * 0.16 + dy1), (w * 0.30, h * 0.52 - dy2),
                         (w * 0.68, -h * 0.02 + dy2), (w * 1.08, h * 0.36 - dy1)],
                     2.4, TEXT_BRIGHT, c3, 95)
    elif slide == "time":
        _draw_ribbon(p, [(-w * 0.08, h * 0.78 + dy1), (w * 0.26, h * 0.98 - dy2),
                         (w * 0.72, h * 0.26 + dy2), (w * 1.08, h * 0.10 - dy1)],
                     thick * 1.1, c1, c3, 185)
        p.setBrush(Qt.BrushStyle.NoBrush)
        pulse = (t * 0.22) % 0.12
        for k, base_frac in enumerate((0.20, 0.32, 0.44, 0.56)):
            frac = base_frac + pulse
            col = c1 if k % 2 == 0 else c2
            alpha = max(18, round(125 - (frac - 0.20) * 210))
            p.setPen(QPen(QColor(col.red(), col.green(), col.blue(), alpha), 6.0 - k))
            rad = min(w, h) * frac
            p.drawEllipse(QPointF(w * 0.88, h * 0.22), rad, rad)
        _draw_ribbon(p, [(-w * 0.06, h * 0.16 - dy2), (w * 0.24, h * 0.02 + dy1),
                         (w * 0.52, h * 0.18 - dy1), (w * 0.88, -h * 0.06 + dy2)],
                     thick * 0.65, c2, c1, 145)
    elif slide == "sessions":
        p.save()
        p.translate(w * 0.5, h * 0.5)
        p.rotate(-22.0 + 1.4 * s1)
        shift = 28.0 * s1
        stripes = [
            (-w * 0.75 + shift, -h * 0.56, w * 1.5, thick * 0.72, c1, c2, 180),
            (-w * 0.75 - shift, -h * 0.36, w * 1.5, thick * 0.44, c3, c1, 150),
            (-w * 0.75 + shift, h * 0.34, w * 1.5, thick * 0.78, c2, c3, 185),
            (-w * 0.75 - shift, h * 0.54, w * 1.5, thick * 0.42, c1, c3, 135),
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
        _draw_ribbon(p, [(-w * 0.08, h * 0.22 + dy1), (w * 0.32, -h * 0.06 - dy2),
                         (w * 0.68, h * 0.44 + dy2), (w * 1.08, h * 0.12 - dy1)],
                     thick * 1.25, c1, c2, 198)
        _draw_ribbon(p, [(-w * 0.08, h * 0.90 - dy2), (w * 0.28, h * 0.66 + dy1),
                         (w * 0.72, h * 0.98 - dy1), (w * 1.08, h * 0.72 + dy2)],
                     thick * 0.9, c3, c1, 165)
        _draw_ribbon(p, [(-w * 0.06, h * 0.28 + dy1), (w * 0.34, -dy2),
                         (w * 0.70, h * 0.48 + dy2), (w * 1.08, h * 0.18 - dy1)],
                     2.5, TEXT_BRIGHT, c1, 100)
    else:
        _draw_ribbon(p, [(-w * 0.10, h * 0.18 + dy1), (w * 0.22, -h * 0.06 - dy2),
                         (w * 0.74, h * 0.22 + dy2), (w * 1.08, -h * 0.02 - dy1)],
                     thick * 1.15, c1, c2, 208)
        _draw_ribbon(p, [(-w * 0.10, h * 0.88 - dy2), (w * 0.26, h * 0.66 + dy1),
                         (w * 0.68, h * 1.04 - dy1), (w * 1.10, h * 0.74 + dy2)],
                     thick * 1.25, VIOLET, c3, 198)
        _draw_ribbon(p, [(w * 0.84 + dx1, -h * 0.08), (w * 1.06 - dx1, h * 0.30),
                         (w * 0.82 + dx1, h * 0.64), (w * 1.08 - dx1, h * 1.02)],
                     thick * 0.78, c2, AMBER, 168)
        _draw_ribbon(p, [(-w * 0.06, h * 0.22 + dy1), (w * 0.26, -h * 0.02 - dy2),
                         (w * 0.76, h * 0.26 + dy2), (w * 1.08, h * 0.02 - dy1)],
                     2.4, TEXT_BRIGHT, AMBER, 110)

    # Subtle halftone dot texture
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 12))
    step = 30 if w >= 1000 else 28
    for gx in range(20, int(w), step):
        for gy in range(20, int(h), step):
            p.drawEllipse(QPointF(gx, gy), 0.95, 0.95)


def _draw_card(p: QPainter, rect: QRectF, tint: QColor | None = None, radius: float = 18.0,
               sub: bool = False, stripe_col: QColor | None = None, stripe_h: float = 4.5) -> None:
    border_col = QColor(tint.red(), tint.green(), tint.blue(), 125) if tint is not None else CARD_BORDER
    p.setPen(QPen(border_col, 1.5 if tint is not None else 1.0))
    p.setBrush(CARD_SUB_BG if sub else CARD_BG)
    p.drawRoundedRect(rect, radius, radius)
    if tint is not None or stripe_col is not None:
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)
        if tint is not None:
            g = QRadialGradient(QPointF(rect.center().x(), rect.top() + rect.height() * 0.08), rect.width() * 0.78)
            g.setColorAt(0.0, QColor(tint.red(), tint.green(), tint.blue(), 58))
            g.setColorAt(1.0, QColor(tint.red(), tint.green(), tint.blue(), 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawRect(rect)
        if stripe_col is not None:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(stripe_col)
            p.drawRect(QRectF(rect.left(), rect.top(), rect.width(), stripe_h))
        p.restore()


def _draw_spotlight_bit(p: QPainter, cx: float, cy: float, radius: float, glow_col: QColor,
                        persona_name: str, accent: Colour, cell_w: int,
                        t: float = 0.0, progress: float = 1.0) -> None:
    """Living animated Bit v2 inside a spinning dashed orbit with twinkling editorial sparkles."""
    pulse = 0.88 + 0.16 * math.sin(t * 3.8)
    sp = QRadialGradient(QPointF(cx, cy), radius * pulse)
    sp.setColorAt(0.0, QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 128))
    sp.setColorAt(0.52, QColor(PINK.red(), PINK.green(), PINK.blue(), 46))
    sp.setColorAt(1.0, QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(sp)
    p.drawEllipse(QPointF(cx, cy), radius * pulse, radius * pulse)

    # Rotating dashed orbit ring
    p.save()
    p.translate(cx, cy)
    p.rotate(t * 42.0)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 110), 1.8, Qt.PenStyle.DashLine))
    p.drawEllipse(QPointF(0, 0), radius * 0.74, radius * 0.74)
    p.restore()

    # Twinkling & floating diamond sparkles
    p.setPen(Qt.PenStyle.NoPen)
    sparkles = (
        (-radius * 0.68, -radius * 0.44, 6.2, AMBER, 0.0),
        (radius * 0.66, -radius * 0.48, 5.2, CYAN, 1.5),
        (radius * 0.70, radius * 0.38, 5.8, PINK, 3.1),
        (-radius * 0.64, radius * 0.46, 4.8, GREEN, 4.4),
    )
    for dx, dy, sz, scol, ph in sparkles:
        twinkle = 0.65 + 0.48 * (0.5 + 0.5 * math.sin(t * 5.2 + ph))
        sx = cx + dx + 3.0 * math.cos(t * 2.4 + ph)
        sy = cy + dy + 4.0 * math.sin(t * 2.8 + ph)
        cur = sz * twinkle
        dm = QPainterPath()
        dm.moveTo(sx, sy - cur)
        dm.lineTo(sx + cur * 0.7, sy)
        dm.lineTo(sx, sy + cur)
        dm.lineTo(sx - cur * 0.7, sy)
        dm.closeSubpath()
        p.setBrush(scol)
        p.drawPath(dm)

    # Living cached Bit v2 frame with entrance spring-pop + gentle hover bob
    step = int(((t * BIT_CYCLE_HZ) % 1.0) * BIT_CYCLE_STEPS)
    bit_img = _bit_image(persona_name, accent, cell_w, step)
    pop = (0.72 + 0.28 * _ease_out_back(min(1.0, progress * 1.45))) if progress < 1.0 else 1.0
    bob_y = -4.0 * math.sin(t * 2.0 * math.pi * BIT_CYCLE_HZ)
    p.save()
    p.translate(cx, cy + bob_y)
    if abs(pop - 1.0) > 1e-3:
        p.scale(pop, pop)
    p.drawImage(QPointF(-bit_img.width() / 2.0, -bit_img.height() / 2.0), bit_img)
    p.restore()


def _draw_pill(p: QPainter, x: float, y: float, text: str, fg: QColor, bg: QColor, border: QColor,
               pt: float = 12.0, height: float = 34.0, max_w: float = 460.0, bold: bool = True) -> float:
    f = _font_mono(pt, QFont.Weight.Bold if bold else QFont.Weight.DemiBold)
    p.setFont(f)
    shown = _elide(text, f, max_w - 22)
    w = min(max_w, QFontMetricsF(f).horizontalAdvance(shown) + 28)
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
    return TEXT_BRIGHT, QColor(255, 255, 255, 28), QColor(255, 255, 255, 68)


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
                     slide_col: QColor, pt: float = 12.0, height: float = 34.0, max_rows: int = 2,
                     progress: float = 1.0) -> None:
    x, y, row = left, top, 0
    for idx, raw in enumerate(lines):
        text = raw.strip()
        if not text:
            continue
        pretty = _pretty_line(text)
        fg, bg, bd = _pill_style(text, slide_col)
        f = _font_mono(pt, QFont.Weight.Bold)
        est_w = QFontMetricsF(f).horizontalAdvance(pretty) + 30
        if x > left and x + est_w > max_right:
            row += 1
            if row >= max_rows:
                break
            x = left
            y += height + 10
        pill_p = _clamp01((progress * 1.45 - idx * 0.12) / 0.55) if progress < 1.0 else 1.0
        dy = (1.0 - wrapped.ease(pill_p)) * 12.0
        p.save()
        p.setOpacity(max(0.05, pill_p))
        w = _draw_pill(p, x, y + dy, pretty, fg, bg, bd, pt=pt, height=height, max_w=max_right - x)
        p.restore()
        x += w + 10


def _draw_bars(p: QPainter, rect: QRectF, values: list[float], labels: list[str],
               c0: QColor, c1: QColor, peak_idx: int | None = None, top_val: float | None = None,
               show_grid: bool = True, progress: float = 1.0, t: float = 0.0,
               label_pt: float = 12.0) -> None:
    if not values:
        return
    top = top_val or max(values) or 1.0
    n = len(values)
    label_h = max(24.0, label_pt * 2.0) if labels else 0.0
    plot = QRectF(rect.left(), rect.top() + 6, rect.width(), max(16.0, rect.height() - label_h - 6))
    if show_grid:
        p.setPen(QPen(QColor(255, 255, 255, 20), 1.0, Qt.PenStyle.DashLine))
        for frac in (0.33, 0.66):
            gy = plot.bottom() - plot.height() * frac
            p.drawLine(QPointF(plot.left(), gy), QPointF(plot.right(), gy))
    p.setPen(QPen(QColor(255, 255, 255, 34), 1.2))
    p.drawLine(QPointF(plot.left(), plot.bottom()), QPointF(plot.right(), plot.bottom()))

    gap = 12.0 if n <= 7 else (6.0 if n <= 16 else 4.5)
    bw = max(5.0, (plot.width() - gap * (n - 1)) / n)
    lit = (n - 1) if peak_idx is None else peak_idx
    pulse = 0.72 + 0.28 * math.sin(t * 4.2)

    for k, val in enumerate(values):
        bx = plot.left() + k * (bw + gap)
        # Staggered left-to-right Spotify Wrapped ripple during entrance
        bar_e = wrapped.ease(_clamp01((progress * 1.38 - (k / max(1, n)) * 0.34) / 0.66)) if progress < 1.0 else 1.0
        cur_val = val * bar_e
        bh = max(5.0, min(plot.height() - 4, (cur_val / top) * (plot.height() - 8))) if cur_val > 0 else 4.0
        by = plot.bottom() - bh
        is_lit = k == lit and val > 0
        bar_rect = QRectF(bx, by, bw, bh)
        p.setPen(Qt.PenStyle.NoPen)
        if cur_val <= 0:
            p.setBrush(QColor(255, 255, 255, 26))
            p.drawRoundedRect(bar_rect, 2, 2)
        else:
            grad = QLinearGradient(bx, by, bx, plot.bottom())
            if is_lit:
                grad.setColorAt(0.0, c1.lighter(120))
                grad.setColorAt(1.0, c1)
                glow_a = round(38 + 38 * pulse)
                p.setBrush(QColor(c1.red(), c1.green(), c1.blue(), glow_a))
                p.drawRoundedRect(bar_rect.adjusted(-4, -4, 4, 0), 9, 9)
            else:
                frac = k / max(1, n - 1)
                col = QColor(
                    round(c0.red() + (c1.red() - c0.red()) * frac * 0.72),
                    round(c0.green() + (c1.green() - c0.green()) * frac * 0.72),
                    round(c0.blue() + (c1.blue() - c0.blue()) * frac * 0.72),
                    235,
                )
                grad.setColorAt(0.0, col.lighter(114))
                grad.setColorAt(1.0, col.darker(112))
            p.setBrush(grad)
            p.drawRoundedRect(bar_rect, min(7.0, bw / 2.4), min(7.0, bw / 2.4))
            if is_lit and bh > 16:
                p.setBrush(QColor(255, 255, 255, round(150 + 80 * pulse)))
                p.drawRoundedRect(QRectF(bx + bw * 0.22, by + 4, bw * 0.56, 3.5), 1.8, 1.8)
        if labels and k < len(labels) and labels[k]:
            p.setFont(_font_mono(label_pt, QFont.Weight.Bold if is_lit else QFont.Weight.DemiBold))
            p.setPen(c1.lighter(115) if is_lit else TEXT_BODY)
            p.drawText(QRectF(bx - 16, plot.bottom() + 4, bw + 32, label_h),
                       int(Qt.AlignmentFlag.AlignCenter), labels[k])


def _draw_dots(p: QPainter, x_right: float, y: float, slide: str, accent_col: QColor,
               centred: bool = False, big: bool = False) -> None:
    dot_h = 10.0 if big else 7.0
    widths = [(34.0 if big else 26.0) if name == slide else (10.0 if big else 8.0) for name in wrapped.SLIDES]
    gap = 10.0 if big else 8.0
    total = sum(widths) + gap * (len(widths) - 1)
    left = x_right - total / 2.0 if centred else x_right - total
    pad_x, pad_y = (16.0, 8.0) if big else (12.0, 6.0)
    p.setPen(QPen(QColor(255, 255, 255, 36), 1.0))
    p.setBrush(QColor(10, 11, 17, 212))
    p.drawRoundedRect(QRectF(left - pad_x, y - pad_y, total + pad_x * 2, dot_h + pad_y * 2),
                      (dot_h + pad_y * 2) / 2.0, (dot_h + pad_y * 2) / 2.0)
    p.setPen(Qt.PenStyle.NoPen)
    for name, w in zip(wrapped.SLIDES, widths, strict=True):
        p.setBrush(accent_col if name == slide else QColor(255, 255, 255, 100))
        p.drawRoundedRect(QRectF(left, y, w, dot_h), dot_h / 2.0, dot_h / 2.0)
        left += w + gap


def _draw_chrome(p: QPainter, w: float, h: float, wk: wrapped.Week, accent_col: QColor,
                 slide: str, wide: bool) -> None:
    slide_col, _, _ = _slide_palette(slide, (accent_col.red(), accent_col.green(), accent_col.blue()))
    if wide:
        f_hd = _font_sans(13.5, QFont.Weight.Black)
        fm = QFontMetricsF(f_hd)
        p1, p2 = "◆  CLAUDE CODE ", "WRAPPED"
        bw = fm.horizontalAdvance(p1 + p2) + 32
        p.setPen(QPen(QColor(255, 255, 255, 48), 1.0))
        p.setBrush(QColor(10, 11, 17, 222))
        p.drawRoundedRect(QRectF(42, 18, bw, 38), 19, 19)
        p.setFont(f_hd)
        p.setPen(slide_col)
        p.drawText(QPointF(58, 42), "◆")
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(58 + fm.horizontalAdvance("◆  "), 42), "CLAUDE CODE ")
        p.setPen(slide_col)
        p.drawText(QPointF(58 + fm.horizontalAdvance(p1), 42), p2)

        span_txt = wrapped.span(wk).upper()
        f_sp = _font_mono(11.5, QFont.Weight.Bold)
        sw = QFontMetricsF(f_sp).horizontalAdvance(span_txt) + 30
        p.setPen(QPen(QColor(slide_col.red(), slide_col.green(), slide_col.blue(), 145), 1.2))
        p.setBrush(QColor(10, 11, 17, 222))
        p.drawRoundedRect(QRectF(w - 42 - sw, 19, sw, 36), 18, 18)
        p.setFont(f_sp)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(w - 42 - sw, 19, sw, 36), int(Qt.AlignmentFlag.AlignCenter), span_txt)

        f_ft = _font_mono(11.0, QFont.Weight.Bold)
        f_fm = _font_mono(11.0)
        tw = QFontMetricsF(f_ft).horizontalAdvance("tabmancer")
        rw = QFontMetricsF(f_fm).horizontalAdvance("  ·  " + wrapped.REPO.lower())
        fw_pill = tw + rw + 30
        p.setPen(QPen(QColor(255, 255, 255, 36), 1.0))
        p.setBrush(QColor(10, 11, 17, 212))
        p.drawRoundedRect(QRectF(42, h - 46, fw_pill, 30), 15, 15)
        p.setFont(f_ft)
        p.setPen(slide_col)
        p.drawText(QPointF(57, h - 26), "tabmancer")
        p.setFont(f_fm)
        p.setPen(TEXT_BODY)
        p.drawText(QPointF(57 + tw, h - 26), "  ·  " + wrapped.REPO.lower())
        _draw_dots(p, w - 42, h - 34, slide, slide_col, centred=False, big=False)
    else:
        # Story header poster stamps (BIG & crystal clear at phone or thumbnail sizes!)
        f_hd = _font_sans(27.0, QFont.Weight.Black)
        p.setFont(f_hd)
        fm = QFontMetricsF(f_hd)
        part1, part2 = "◆  CLAUDE CODE ", "WRAPPED"
        tot = fm.horizontalAdvance(part1 + part2)
        bw = tot + 56
        p.setPen(QPen(QColor(255, 255, 255, 56), 1.5))
        p.setBrush(QColor(10, 11, 17, 228))
        p.drawRoundedRect(QRectF((w - bw) / 2.0, 32, bw, 66), 33, 33)
        x0 = (w - tot) / 2.0
        p.setPen(slide_col)
        p.drawText(QPointF(x0, 76), "◆")
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(x0 + fm.horizontalAdvance("◆  "), 76), "CLAUDE CODE ")
        p.setPen(slide_col)
        p.drawText(QPointF(x0 + fm.horizontalAdvance(part1), 76), part2)

        span_txt = wrapped.span(wk).upper()
        f_sp = _font_mono(17.5, QFont.Weight.Bold)
        sw = QFontMetricsF(f_sp).horizontalAdvance(span_txt) + 42
        p.setPen(QPen(QColor(slide_col.red(), slide_col.green(), slide_col.blue(), 155), 1.4))
        p.setBrush(QColor(10, 11, 17, 222))
        p.drawRoundedRect(QRectF((w - sw) / 2.0, 108, sw, 42), 21, 21)
        p.setFont(f_sp)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF((w - sw) / 2.0, 108, sw, 42), int(Qt.AlignmentFlag.AlignCenter), span_txt)

        # Story footer (BIG & readable!)
        _draw_dots(p, w / 2.0, h - 144, slide, slide_col, centred=True, big=True)
        tag_w = QFontMetricsF(_font_mono(19.0, QFont.Weight.Bold)).horizontalAdvance(wrapped.TAG) + 44
        _draw_pill(p, (w - tag_w) / 2.0, h - 114, wrapped.TAG, INK_DARK, slide_col, slide_col,
                   pt=19.0, height=46.0, max_w=w - 84)
        f_ft = _font_mono(15.0, QFont.Weight.Bold)
        f_fm = _font_mono(15.0)
        left_w = QFontMetricsF(f_ft).horizontalAdvance("tabmancer")
        right_s = "  ·  " + wrapped.REPO.lower()
        right_w = QFontMetricsF(f_fm).horizontalAdvance(right_s)
        pill_w = left_w + right_w + 38
        p.setPen(QPen(QColor(255, 255, 255, 38), 1.0))
        p.setBrush(QColor(10, 11, 17, 218))
        p.drawRoundedRect(QRectF((w - pill_w) / 2.0, h - 56, pill_w, 38), 19, 19)
        fx = (w - (left_w + right_w)) / 2.0
        p.setFont(f_ft)
        p.setPen(slide_col)
        p.drawText(QPointF(fx, h - 31), "tabmancer")
        p.setFont(f_fm)
        p.setPen(TEXT_BODY)
        p.drawText(QPointF(fx + left_w, h - 31), right_s)


def _format_figure(what: str, figure: str) -> str:
    """Format wrapped figure cleanly for modern display typography (e.g. '14H 14M' -> '14h 14m')."""
    if what in ("AT WORK", "LONGEST SESSION"):
        return figure.lower()
    if what in ("MODELS", "TOP TOOL", "BUSIEST DAY", "STREAK"):
        return figure.title()
    return figure


def _draw_kpi_card(p: QPainter, rect: QRectF, tile: tuple[str, str, str], col: QColor,
                   tint_card: bool = False, big_pt: float = 46.0, story: bool = False) -> None:
    _draw_card(p, rect, col if tint_card else None, radius=20.0 if story else 18.0,
               stripe_col=col, stripe_h=6.0 if story else 4.5)
    what, raw_fig, raw_note = tile
    fig = _format_figure(what, raw_fig)
    note = raw_note.strip()
    pad_x = 28.0 if story else 24.0

    # Accent pip + bold uppercase mono label
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(col)
    pip_y = rect.top() + (40 if story else 30)
    p.drawEllipse(QPointF(rect.left() + pad_x + 5, pip_y), 6.0 if story else 4.5, 6.0 if story else 4.5)
    p.setFont(_font_mono(17.5 if story else 12.5, QFont.Weight.Bold))
    p.setPen(col)
    p.drawText(QPointF(rect.left() + pad_x + (22 if story else 18), pip_y + (7 if story else 5)), what)

    # Big chunky Spotify-style display number
    f_big = _fit_font(fig, rect.width() - pad_x * 2, big_pt, 30.0 if story else 24.0, QFont.Weight.Black)
    p.setFont(f_big)
    p.setPen(TEXT_BRIGHT)
    fig_y = rect.top() + (136 if story else 104)
    p.drawText(QPointF(rect.left() + pad_x - 2, fig_y), _elide(fig, f_big, rect.width() - pad_x * 2))

    # Subtitle or bold solid Spotify-style growth pill
    if note:
        pretty = _pretty_line(note)
        if note.startswith(("+", "-")):
            fg, bg, bd = _pill_style(note, col)
            pill_h = 42.0 if story else 31.0
            _draw_pill(p, rect.left() + pad_x - 2, rect.bottom() - (pill_h + 18 if story else pill_h + 12),
                       pretty, fg, bg, bd, pt=16.5 if story else 11.5, height=pill_h,
                       max_w=rect.width() - pad_x * 2)
        else:
            f_sub = _font_sans(19.0 if story else 13.5, QFont.Weight.Medium)
            p.setFont(f_sub)
            p.setPen(TEXT_BODY)
            p.drawText(QPointF(rect.left() + pad_x, rect.bottom() - (28 if story else 20)),
                       _elide(pretty, f_sub, rect.width() - pad_x * 2))


def _draw_tools_viz(p: QPainter, rect: QRectF, shown: wrapped.Week, full: wrapped.Week,
                    slide_col: QColor, accent_col: QColor, progress: float, wide: bool) -> None:
    """Segmented rounded model share bar + Spotify 'Top Songs' numbered tool bars."""
    _draw_card(p, rect, radius=22.0 if not wide else 18.0)
    pad = 30.0 if wide else 36.0
    x, w, y = rect.left() + pad, rect.width() - pad * 2, rect.top() + (34 if wide else 46)

    p.setFont(_font_mono(12.5 if wide else 18.0, QFont.Weight.Bold))
    p.setPen(TEXT_MUTED)
    p.drawText(QPointF(x, y), "MODELS")

    bar_y = y + (14 if wide else 22)
    bar_h = 22.0 if wide else 34.0
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 20))
    p.drawRoundedRect(QRectF(x, bar_y, w, bar_h), bar_h / 2.0, bar_h / 2.0)

    hues = (slide_col, CYAN, VIOLET, accent_col, AMBER, PINK)
    left = x
    legend_x = x
    legend_y = bar_y + bar_h + (24 if wide else 36)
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
        lbl = f"{mname.title()} {round(share * 100)}%"
        f_leg = _font_mono(12.0 if wide else 17.5, QFont.Weight.Bold)
        lw = QFontMetricsF(f_leg).horizontalAdvance(lbl)
        if legend_x + lw + 32 <= x + w:
            p.setBrush(hue)
            p.drawEllipse(QPointF(legend_x + 6, legend_y - (5 if wide else 7)), 5.0 if wide else 7.0,
                          5.0 if wide else 7.0)
            p.setFont(f_leg)
            p.setPen(hue)
            p.drawText(QPointF(legend_x + (18 if wide else 24), legend_y), lbl)
            legend_x += lw + (34 if wide else 46)

    tools_y = legend_y + (32 if wide else 64)
    p.setFont(_font_mono(12.5 if wide else 18.0, QFont.Weight.Bold))
    p.setPen(TEXT_MUTED)
    p.drawText(QPointF(x, tools_y), "TOP TOOLS")

    top_calls = max((n for _, n in full.top_tools), default=0) or 1
    row_h = 34.0 if wide else 74.0
    rank_w = 42.0 if wide else 68.0
    label_w = 136.0 if wide else 196.0
    count_w = 88.0 if wide else 128.0
    track_w = max(80.0, w - rank_w - label_w - count_w - 30)
    for k, ((tname, _full_n), (_, cur_n)) in enumerate(zip(full.top_tools[:3], shown.top_tools[:3], strict=False)):
        ry = tools_y + (16 if wide else 28) + k * row_h
        if ry + 26 > rect.bottom() - 10:
            break
        col = hues[k % len(hues)]
        row_h_box = 26 if wide else 42
        p.setFont(_font_mono(14.5 if wide else 23.0, QFont.Weight.Black))
        p.setPen(col)
        p.drawText(QRectF(x, ry, rank_w, row_h_box), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   f"{k + 1:02d}")
        clean = tname.replace(" (MCP)", "")
        f_tn = _font_sans(14.5 if wide else 23.0, QFont.Weight.Bold)
        p.setFont(f_tn)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(x + rank_w, ry, label_w, row_h_box),
                   int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
                   _elide(clean, f_tn, label_w - 6))
        tx = x + rank_w + label_w + 10
        th = 12.0 if wide else 20.0
        ty = ry + (row_h_box - th) / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 24))
        p.drawRoundedRect(QRectF(tx, ty, track_w, th), th / 2.0, th / 2.0)
        fill_w = max(th, track_w * (cur_n / top_calls)) if cur_n > 0 else 0.0
        if fill_w > 0:
            grad = QLinearGradient(tx, ty, tx + fill_w, ty)
            grad.setColorAt(0.0, col)
            grad.setColorAt(1.0, col.lighter(118))
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(tx, ty, fill_w, th), th / 2.0, th / 2.0)
        p.setFont(_font_mono(13.0 if wide else 20.0, QFont.Weight.Bold))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(tx + track_w + 10, ry, count_w, row_h_box),
                   int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight), f"{cur_n:,}")


def _draw_slide_chart(p: QPainter, rect: QRectF, shown: wrapped.Week, full: wrapped.Week,
                      slide: str, slide_col: QColor, accent_col: QColor, progress: float,
                      wide: bool, t: float = 0.0) -> None:
    if slide == "tools":
        _draw_tools_viz(p, rect, shown, full, slide_col, accent_col, progress, wide)
        return
    _draw_card(p, rect, radius=22.0 if not wide else 18.0)
    pad = 30.0 if wide else 36.0
    x, y, w, h = rect.left() + pad, rect.top() + (34 if wide else 46), rect.width() - pad * 2, rect.height() - (54 if wide else 72)
    if slide == "tokens":
        what, values, labels, top = wrapped.trend(full, full)
        peak_i = max(range(len(values)), key=lambda i: full.daily[i] if i < len(full.daily) else values[i]) if values else None
        c0, c1 = VIOLET, accent_col
    elif slide == "time":
        what = "when i worked"
        values = list(full.hours)
        labels = [f"{hr:02d}" if hr % 6 == 0 else "" for hr in range(24)]
        peak_i = max(range(24), key=lambda hr: full.hours[hr]) if any(full.hours) else None
        top = full.hours[peak_i] if peak_i is not None else 1.0
        c0, c1 = VIOLET, slide_col
    else:  # sessions
        values = list(full.day_sessions)
        top = max(full.day_sessions, default=0) or 1
        if full.days <= 31:
            labels = ["MTWTFSS"[(full.first + timedelta(days=k)).weekday()] if full.days <= 7 else
                      (str((full.first + timedelta(days=k)).day) if k % 7 == 0 else "") for k in range(full.days)]
            what = "sessions a day"
        else:
            months: dict[tuple[int, int], int] = {}
            for k, val in enumerate(full.day_sessions):
                day = full.first + timedelta(days=k)
                months[(day.year, day.month)] = max(months.get((day.year, day.month), 0), val)
            values, labels = list(months.values()), ["JFMAMJJASOND"[m - 1] for _, m in months]
            what = "most sessions in a day, by month"
        peak_i = max(range(len(values)), key=lambda i: values[i]) if values else None
        c0, c1 = SKY, slide_col

    p.setFont(_font_mono(12.5 if wide else 18.0, QFont.Weight.Bold))
    p.setPen(TEXT_MUTED)
    p.drawText(QPointF(x, y), what.upper())
    _draw_bars(p, QRectF(x, y + (16 if wide else 24), w, h - (18 if wide else 26)),
               values, labels, c0, c1, peak_idx=peak_i, top_val=top,
               progress=progress, t=t, label_pt=12.0 if wide else 17.5)


def _draw_you_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                    accent: Colour, wide: bool, progress: float = 1.0, t: float = 0.0) -> None:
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
        left_card = QRectF(42, 72, 424, 540)
        _draw_card(p, left_card, accent_col, stripe_col=accent_col)
        _draw_spotlight_bit(p, left_card.center().x(), left_card.center().y() - 12, 168,
                            accent_col, name, accent, 27, t=t, progress=progress)
        p.setFont(_font_mono(11.5, QFont.Weight.Bold))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(left_card.left() + 20, left_card.bottom() - 48, left_card.width() - 40, 26),
                   int(Qt.AlignmentFlag.AlignCenter), "BIT · YOUR CODING COMPANION")

        right_card = QRectF(486, 72, w - 42 - 486, 540)
        _draw_card(p, right_card)
        _draw_pill(p, right_card.left() + 36, 106, opening, INK_DARK, accent_col, accent_col,
                   pt=12.0, height=34.0, max_w=right_card.width() - 72)

        title = name.title()
        f_title = _fit_font(title, right_card.width() - 72, 54.0, 32.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(right_card.left() + 34, 218), title)

        p.setFont(_font_sans(18.5, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(right_card.left() + 36, 242, right_card.width() - 72, 64),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap),
                   why.capitalize())

        p.setPen(QPen(QColor(255, 255, 255, 24), 1.0))
        p.drawLine(QPointF(right_card.left() + 36, 352), QPointF(right_card.right() - 36, 352))

        fw = (right_card.width() - 72 - 32) / 3.0
        for idx, (lbl, fig, sub, col) in enumerate(facts):
            fr = QRectF(right_card.left() + 36 + idx * (fw + 16), 378, fw, 200)
            _draw_card(p, fr, col if idx == 0 else None, radius=16.0, sub=True, stripe_col=col)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(fr.left() + 22, fr.top() + 30), 4.5, 4.5)
            p.setFont(_font_mono(12.0, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QPointF(fr.left() + 34, fr.top() + 35), lbl)
            f_num = _fit_font(fig, fr.width() - 36, 46.0, 26.0, QFont.Weight.Black)
            p.setFont(f_num)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QPointF(fr.left() + 18, fr.top() + 122), fig)
            p.setFont(_font_sans(13.5, QFont.Weight.Medium))
            p.setPen(TEXT_BODY)
            p.drawText(QPointF(fr.left() + 20, fr.bottom() - 22), sub)
    else:
        hero = QRectF(42, 174, w - 84, 1080)
        _draw_card(p, hero, accent_col, radius=24.0, stripe_col=accent_col, stripe_h=6.0)
        _draw_spotlight_bit(p, hero.center().x(), 490, 250, accent_col, name, accent, 40, t=t, progress=progress)
        op_w = QFontMetricsF(_font_mono(18.0, QFont.Weight.Bold)).horizontalAdvance(opening) + 42
        _draw_pill(p, hero.center().x() - op_w / 2.0, 778, opening, INK_DARK, accent_col, accent_col,
                   pt=18.0, height=44.0, max_w=hero.width() - 80)
        title = name.title()
        f_title = _fit_font(title, hero.width() - 80, 68.0, 38.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(hero.left() + 40, 846, hero.width() - 80, 110), int(Qt.AlignmentFlag.AlignCenter), title)
        p.setFont(_font_sans(25.0, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(hero.left() + 60, 976, hero.width() - 120, 100),
                   int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap),
                   why.capitalize())

        fw = (w - 84 - 36) / 3.0
        for idx, (lbl, fig, sub, col) in enumerate(facts):
            fr = QRectF(42 + idx * (fw + 18), 1286, fw, 456)
            _draw_card(p, fr, col if idx == 0 else None, radius=22.0, stripe_col=col, stripe_h=6.0)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(fr.center().x(), fr.top() + 58), 8.0, 8.0)
            p.setFont(_font_mono(18.5, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QRectF(fr.left() + 14, fr.top() + 86, fr.width() - 28, 38),
                       int(Qt.AlignmentFlag.AlignCenter), lbl)
            f_num = _fit_font(fig, fr.width() - 32, 74.0, 36.0, QFont.Weight.Black)
            p.setFont(f_num)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QRectF(fr.left() + 14, fr.top() + 178, fr.width() - 28, 120),
                       int(Qt.AlignmentFlag.AlignCenter), fig)
            p.setFont(_font_sans(20.0, QFont.Weight.Medium))
            p.setPen(TEXT_BODY)
            p.drawText(QRectF(fr.left() + 14, fr.bottom() - 82, fr.width() - 28, 40),
                       int(Qt.AlignmentFlag.AlignCenter), sub)


def _draw_summary_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                        accent: Colour, wide: bool, progress: float = 1.0, t: float = 0.0) -> None:
    accent_col = _qcol(accent)
    name, why = wrapped.persona(full)
    every = wrapped.tiles(shown, full)
    colours = (accent_col, *TILE_HUES)

    if wide:
        hero = QRectF(42, 72, 396, 540)
        _draw_card(p, hero, accent_col, stripe_col=accent_col)
        _draw_spotlight_bit(p, hero.center().x(), 196, 126, accent_col, name, accent, 20, t=t, progress=progress)

        tag_txt = "THIS WEEK I WAS" if not full.whole else "ALL-TIME PERSONA"
        tag_w = QFontMetricsF(_font_mono(11.0, QFont.Weight.Bold)).horizontalAdvance(tag_txt) + 26
        _draw_pill(p, hero.center().x() - tag_w / 2.0, 296, tag_txt, INK_DARK, accent_col, accent_col,
                   pt=11.0, height=26.0, max_w=hero.width() - 40)
        title = name.title()
        f_title = _fit_font(title, hero.width() - 36, 29.0, 18.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(hero.left() + 18, 326, hero.width() - 36, 46), int(Qt.AlignmentFlag.AlignCenter), title)
        f_why = _font_sans(13.5, QFont.Weight.Medium)
        p.setFont(f_why)
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(hero.left() + 20, 372, hero.width() - 40, 28), int(Qt.AlignmentFlag.AlignCenter),
                   _elide(why.capitalize(), f_why, hero.width() - 40))

        what_t, vals, lbls, top = wrapped.trend(full, full)
        p.setFont(_font_mono(11.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(hero.left() + 24, 430), what_t.upper())
        peak_i = max(range(len(vals)), key=lambda i: full.daily[i] if i < len(full.daily) else vals[i]) if vals else None
        _draw_bars(p, QRectF(hero.left() + 24, 440, hero.width() - 48, 152), vals, lbls,
                   VIOLET, accent_col, peak_idx=peak_i, top_val=top, progress=progress, t=t, label_pt=11.0)

        gx0 = 456.0
        gw = (w - 42 - gx0 - 16) / 2.0
        gh = (540 - 32) / 3.0
        for idx, tile_idx in enumerate(wrapped.WIDE_TILES):
            r = QRectF(gx0 + (idx % 2) * (gw + 16), 72 + (idx // 2) * (gh + 16), gw, gh)
            _draw_kpi_card(p, r, every[tile_idx], colours[idx % len(colours)],
                           tint_card=(idx == 0), big_pt=46.0, story=False)
    else:
        # Story Summary: Bold Spotify Wrapped poster — Giant Hero + 6 HUGE Readable KPI Cards + 24h Equalizer!
        hero = QRectF(42, 174, w - 84, 460)
        _draw_card(p, hero, accent_col, radius=24.0, stripe_col=accent_col, stripe_h=6.0)
        _draw_spotlight_bit(p, hero.center().x(), 322, 176, accent_col, name, accent, 30, t=t, progress=progress)
        tag_txt = "THIS WEEK I WAS" if not full.whole else "ALL-TIME PERSONA"
        tag_w = QFontMetricsF(_font_mono(16.5, QFont.Weight.Bold)).horizontalAdvance(tag_txt) + 38
        _draw_pill(p, hero.center().x() - tag_w / 2.0, 456, tag_txt, INK_DARK, accent_col, accent_col,
                   pt=16.5, height=38.0, max_w=hero.width() - 80)
        title = name.title()
        f_title = _fit_font(title, hero.width() - 60, 56.0, 32.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(hero.left() + 30, 502, hero.width() - 60, 74), int(Qt.AlignmentFlag.AlignCenter), title)
        p.setFont(_font_sans(21.5, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(hero.left() + 30, 576, hero.width() - 60, 38), int(Qt.AlignmentFlag.AlignCenter),
                   why.capitalize())

        # 2x3 HUGE Spotify-poster KPI Bento Grid (every label, figure & pill readable even at 20% thumbnail!)
        grid_top = 656.0
        gw = (w - 84 - 20) / 2.0
        gh = 230.0
        gap_y = 20.0
        for idx, tile_idx in enumerate(STORY_SUMMARY_TILES):
            r = QRectF(42 + (idx % 2) * (gw + 20), grid_top + (idx // 2) * (gh + gap_y), gw, gh)
            _draw_kpi_card(p, r, every[tile_idx], colours[idx % len(colours)],
                           tint_card=(idx == 0), big_pt=62.0, story=True)

        # Bottom 24h Activity equalizer chart
        chart_y = grid_top + 3 * (gh + gap_y) + 2
        chart_card = QRectF(42, chart_y, w - 84, (h - 166) - chart_y)
        _draw_card(p, chart_card, radius=22.0)
        p.setFont(_font_mono(17.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(chart_card.left() + 32, chart_card.top() + 44), "WHEN I WORKED")
        peak_h = max(range(24), key=lambda hr: full.hours[hr]) if any(full.hours) else None
        top_h = full.hours[peak_h] if peak_h is not None else 1.0
        _draw_bars(p, chart_card.adjusted(32, 62, -32, -18), list(full.hours),
                   [f"{hr:02d}" if hr % 6 == 0 else "" for hr in range(24)],
                   VIOLET, accent_col, peak_idx=peak_h, top_val=top_h,
                   progress=progress, t=t, label_pt=17.0)


def _draw_metric_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                       accent: Colour, slide: str, names: bool, progress: float,
                       wide: bool, t: float = 0.0) -> None:
    accent_col = _qcol(accent)
    slide_col, _, _ = _slide_palette(slide, accent)
    name, _ = wrapped.persona(full)
    what, raw_fig, lines = wrapped._slide_words(shown, full, slide, names)
    fig = _format_figure(what, raw_fig)
    lines = [ln for ln in lines if ln]

    if wide:
        top_card = QRectF(42, 72, w - 84, 266)
        _draw_card(p, top_card, slide_col, stripe_col=slide_col)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(slide_col)
        p.drawEllipse(QPointF(76, 110), 6.0, 6.0)
        p.setFont(_font_mono(13.5, QFont.Weight.Bold))
        p.setPen(slide_col)
        p.drawText(QPointF(94, 116), what)

        f_big = _fit_font(fig, 760.0, 82.0, 44.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(70, 214), _elide(fig, f_big, 760.0))

        _draw_pills_wrap(p, 74.0, 238.0, 868.0, lines, slide_col, pt=12.0, height=34.0,
                         max_rows=2, progress=progress)
        _draw_spotlight_bit(p, 1018, 206, 118, slide_col, name, accent, 19, t=t, progress=progress)

        chart_card = QRectF(42, 354, w - 84, 258)
        _draw_slide_chart(p, chart_card, shown, full, slide, slide_col, accent_col, progress, wide=True, t=t)
    else:
        hero = QRectF(42, 174, w - 84, 830)
        _draw_card(p, hero, slide_col, radius=24.0, stripe_col=slide_col, stripe_h=6.0)
        _draw_spotlight_bit(p, hero.center().x(), 350, 186, slide_col, name, accent, 31, t=t, progress=progress)

        p.setFont(_font_mono(20.0, QFont.Weight.Bold))
        p.setPen(slide_col)
        p.drawText(QRectF(hero.left() + 40, 520, hero.width() - 80, 38), int(Qt.AlignmentFlag.AlignCenter), what)

        f_big = _fit_font(fig, hero.width() - 80, 118.0, 56.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(hero.left() + 40, 566, hero.width() - 80, 156), int(Qt.AlignmentFlag.AlignCenter),
                   _elide(fig, f_big, hero.width() - 80))

        # Big centered stacked pills (readable on phones & thumbnails!)
        pill_y = 746.0
        for idx, raw in enumerate(lines[:3]):
            pretty = _pretty_line(raw)
            fg, bg, bd = _pill_style(raw, slide_col)
            f = _font_mono(19.0, QFont.Weight.Bold)
            pw = min(hero.width() - 80, QFontMetricsF(f).horizontalAdvance(pretty) + 44)
            pill_p = _clamp01((progress * 1.45 - idx * 0.14) / 0.55) if progress < 1.0 else 1.0
            dy = (1.0 - wrapped.ease(pill_p)) * 16.0
            p.save()
            p.setOpacity(max(0.05, pill_p))
            _draw_pill(p, hero.center().x() - pw / 2.0, pill_y + dy, pretty, fg, bg, bd,
                       pt=19.0, height=52.0, max_w=hero.width() - 80)
            p.restore()
            pill_y += 66.0

        chart_card = QRectF(42, 1028, w - 84, 718)
        _draw_slide_chart(p, chart_card, shown, full, slide, slide_col, accent_col, progress, wide=False, t=t)


def paint_card(p: QPainter, week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
               progress: float = 1.0, names: bool = False, t: float = 0.0) -> None:
    """Paint one Wrapped slide directly onto an active QPainter in native card coordinates."""
    base_w, base_h = WIDE_SIZE if shape == "wide" else STORY_SIZE
    accent_col = _qcol(accent)
    wide = shape == "wide"
    eased = wrapped.ease(_clamp01(progress))
    shown = wrapped.scaled(week, eased)

    _draw_bg(p, base_w, base_h, slide, accent, t=t)
    _draw_chrome(p, base_w, base_h, week, accent_col, slide, wide)
    if slide == "you":
        _draw_you_slide(p, base_w, base_h, shown, week, accent, wide, progress=progress, t=t)
    elif slide == "summary":
        _draw_summary_slide(p, base_w, base_h, shown, week, accent, wide, progress=progress, t=t)
    else:
        _draw_metric_slide(p, base_w, base_h, shown, week, accent, slide, names, progress, wide, t=t)


def render_image(week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
                 progress: float = 1.0, names: bool = False, scale: float = 1.0, t: float = 0.12) -> QImage:
    """Render one Wrapped slide to a crisp 24-bit QImage at native size * scale."""
    base_w, base_h = WIDE_SIZE if shape == "wide" else STORY_SIZE
    w, h = max(1, round(base_w * scale)), max(1, round(base_h * scale))
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    if abs(scale - 1.0) > 1e-4:
        p.scale(scale, scale)
    paint_card(p, week, accent, shape, slide, progress=progress, names=names, t=t)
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
        (8, 9, 14), (13, 14, 22), (21, 23, 34), (9, 10, 15),
        (247, 248, 250), (226, 230, 240), (166, 173, 192), (124, 132, 153),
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
                progress: float = 1.0, names: bool = False, t: float = 0.12) -> RenderedCanvas:
    return RenderedCanvas(render_image(week, accent, shape, slide, progress, names, t=t))


def draw_canvas_if_active(week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
                          progress: float = 1.0, names: bool = False, t: float = 0.12) -> RenderedCanvas | None:
    if QGuiApplication.instance() is None:
        return None
    return draw_canvas(week, accent, shape=shape, slide=slide, progress=progress, names=names, t=t)


def render_frames(week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
                  names: bool = False, frames: int = 30, scale: float | None = None) -> list[QImage]:
    """Render a living animated slide: rapid count-up entrance followed by non-stop Bit dance & motion."""
    actual_scale = (2.0 / 3.0 if shape == "wide" else 0.5) if scale is None else scale
    reveal_n = max(2, round(frames * 0.44))
    out: list[QImage] = []
    t_now = 0.0
    for k in range(frames):
        progress = min(1.0, k / max(1, reveal_n - 1))
        out.append(render_image(week, accent, shape, slide, progress, names, scale=actual_scale, t=t_now))
        t_now += 0.06 if k < reveal_n else 0.09
    return out


def encode_moving(images: list[QImage], accent: Colour, slide: str = "summary") -> bytes:
    """Quantize rendered QImage frames into one adaptive 256-colour palette and encode as a lively looping GIF."""
    slide_col = _slide_qcol(slide, accent)
    pinned = [accent, (slide_col.red(), slide_col.green(), slide_col.blue())]
    table = _build_palette(images[-1], pinned=pinned)
    canvases = [to_canvas(img, color_table=table, dither=False) for img in images]
    n = len(canvases)
    reveal_n = max(2, round(n * 0.44))
    delays = [6 if k < reveal_n else 9 for k in range(n)]
    return card.gif(canvases, delays)


def moving(week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
           names: bool = False, frames: int = 30, scale: float | None = None) -> bytes:
    """Animated slide as a lively looping GIF (zero external dependencies: adaptive Qt palette + card.gif)."""
    images = render_frames(week, accent, shape, slide, names, frames, scale)
    return encode_moving(images, accent, slide)
