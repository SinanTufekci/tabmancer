"""Wrapped v2: Spotify-Wrapped / Arcade-Poster Hi-Res renderer with HiDPI SDF Bit animations
and unified Story Reel (.mp4 / animated GIF) + All-in-One Story Poster (.png) export.

Eight distinct, themed slide compositions (in both 1200x675 wide and 1080x1920 vertical story):
  1. you        - Holographic Collector Persona Card with giant HiDPI Bit, Chronotype & RPG badges
  2. tokens     - Cosmic Fuel, Token Anatomy (cache/input/output), Novel Scale & Jetpack Bit
  3. time       - 24-Hour Chronotype Radar Dial + Weekday Rhythm & Day/Night themed Bit
  4. sessions   - Multitasking Orbit Constellation, Session Depth & Daily Pulse
  5. tools      - RPG Builder Skill Sheet with Top 5 XP bars, Model Affinity & File Types
  6. projects   - Top Projects Distribution (privacy-safe with `n` reveal), Stack & Multi-CLI Mix
  7. highlights - Earned Milestones, Cache Efficiency & Weekday Intensity Heatmap
  8. summary    - All-in-One Shareable Poster uniting Persona, Victory Bit, 6 KPIs & 24h wave

Pure-Python wrapped.py (card.Canvas) stays intact for headless CLI environments without Qt.
"""

from __future__ import annotations

import math
import re
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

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
    QPolygonF,
    QRadialGradient,
    qRgb,
)

from .. import bitart, bitmoves, card, wrapped
from ..bitart import Colour
from ..tokens import duration, human
from . import bitpet, look

WIDE_SIZE = (wrapped.SHAPES["wide"][0] * wrapped.UNIT, wrapped.SHAPES["wide"][1] * wrapped.UNIT)    # 1200x675
STORY_SIZE = (wrapped.SHAPES["story"][0] * wrapped.UNIT, wrapped.SHAPES["story"][1] * wrapped.UNIT)  # 1080x1920
BIT_FPS = 20
BIT_BLEND_FRAMES = 6
ENTRANCE_SECONDS = 0.85

BG_TOP = QColor("#07080e")
BG_MID = QColor("#0d0f1a")
BG_FOOT = QColor("#141224")
CARD_BG = QColor(14, 16, 26, 232)
CARD_SUB_BG = QColor(22, 25, 38, 224)
CARD_BORDER = QColor(255, 255, 255, 42)
INK_DARK = QColor("#08090e")
TEXT_BRIGHT = QColor("#f8f9fc")
TEXT_BODY = QColor("#e3e7f2")
TEXT_MUTED = QColor("#a5aec4")
TEXT_DIM = QColor("#78819a")

GREEN = QColor("#1ed760")
RED = QColor("#ff5c77")
CYAN = QColor("#18e0d0")
VIOLET = QColor("#a26bff")
AMBER = QColor("#ffc83d")
PINK = QColor("#ff4d9e")
SKY = QColor("#54b6ff")

TILE_HUES = (CYAN, VIOLET, GREEN, AMBER, PINK, SKY)
STORY_SUMMARY_TILES = (0, 1, 2, 3, 6, 9)


def _qcol(c: Colour, alpha: int = 255) -> QColor:
    return QColor(c[0], c[1], c[2], alpha)


def _alpha(c: QColor, a: int) -> QColor:
    return QColor(c.red(), c.green(), c.blue(), max(0, min(255, a)))


def _clamp01(v: float) -> float:
    return max(0.0, min(v, 1.0))


def _ease_out_back(v: float) -> float:
    t = _clamp01(v)
    c1, c3 = 1.70158, 2.70158
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def _slide_palette(slide: str, accent: Colour) -> tuple[QColor, QColor, QColor]:
    """Distinct 3-colour poster world (primary, secondary, pop) per slide."""
    acc = _qcol(accent)
    if slide == "you":
        return acc, PINK, AMBER
    if slide == "tokens":
        return AMBER, acc, PINK
    if slide == "time":
        return CYAN, SKY, VIOLET
    if slide == "sessions":
        return VIOLET, PINK, SKY
    if slide == "tools":
        return GREEN, CYAN, AMBER
    if slide == "projects":
        return SKY, CYAN, VIOLET
    if slide == "highlights":
        return AMBER, GREEN, PINK
    return acc, CYAN, GREEN


def _slide_qcol(slide: str, accent: Colour) -> QColor:
    return _slide_palette(slide, accent)[0]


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


# --- Copy & playful badges ------------------------------------------------------------------------


def _pretty_line(line: str) -> str:
    """Convert wrapped.py's ALL-CAPS detail strings into crisp readable mixed-case copy."""
    raw = line.strip()
    if not raw:
        return ""
    parts = [p.strip() for p in raw.split("·")]
    out = []
    for idx, part in enumerate(parts):
        if not part:
            continue
        low = part.lower()
        low = re.sub(r"\bclaude\b", "Claude", low)
        low = re.sub(r"\bopus\b", "Opus", low)
        low = re.sub(r"\bsonnet\b", "Sonnet", low)
        low = re.sub(r"\bhaiku\b", "Haiku", low)
        low = re.sub(r"\bfable\b", "Fable", low)
        low = re.sub(r"\bmythos\b", "Mythos", low)
        low = re.sub(r"\bcodex\b", "Codex", low)
        low = re.sub(r"\bantigravity\b", "Antigravity", low)
        low = re.sub(r"\b(\d+(?:\.\d+)?)([kmb])\b", lambda m: m.group(1) + m.group(2).upper(), low)
        low = re.sub(r"\b(\d+h\s+\d+)M\b", r"\1m", low)
        low = re.sub(r"\b(\d+)M(\s+(?:a day|each|long|in a|avg))\b", r"\1m\2", low)
        low = re.sub(
            r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|mon|tue|wed|thu|fri|sat|sun|"
            r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            lambda m: m.group(1).capitalize(),
            low,
        )
        if idx == 0:
            low = low[0].upper() + low[1:]
        out.append(low)
    return " · ".join(out)


def _chronotype(hours: list[float]) -> tuple[str, str, bool]:
    """(badge, tagline, is_night) derived from 24-hour work distribution."""
    total = sum(hours)
    if total <= 0:
        return "QUIET RHYTHM", "Waiting for your next burst of focus", False
    peak_h = max(range(24), key=lambda h: hours[h])
    night_share = sum(hours[h] for h in wrapped.NIGHT) / total
    early_share = sum(hours[h] for h in wrapped.EARLY) / total
    if night_share >= 0.35 or peak_h in wrapped.NIGHT:
        return "NIGHT OWL", f"Peak energy strikes at {peak_h:02d}:00 after dark", True
    if early_share >= 0.35 or peak_h in wrapped.EARLY:
        return "EARLY BIRD", f"Shipping clean code at {peak_h:02d}:00 before the world wakes", False
    if 12 <= peak_h <= 17:
        return "AFTERNOON SURGE", f"Unstoppable flow peaking right at {peak_h:02d}:00", False
    if 18 <= peak_h <= 21:
        return "EVENING BUILDER", f"Golden-hour momentum peaking at {peak_h:02d}:00", True
    return "MORNING ENGINE", f"Locked in and shipping at {peak_h:02d}:00", False


def _rpg_class(tool_name: str) -> tuple[str, str]:
    """Playful RPG class title derived from top tool."""
    low = (tool_name or "").lower()
    if "bash" in low or "command" in low or "shell" in low:
        return "SHELL ALCHEMIST", "Turning terminal spells into shipping code"
    if "edit" in low or "replace" in low or "write" in low:
        return "CODE ARCHITECT", "Sculpting diffs with surgical precision"
    if "read" in low or "view" in low or "grep" in low or "glob" in low or "search" in low:
        return "DEEP EXPLORER", "Mapping every corner of the codebase first"
    if "agent" in low or "task" in low or "team" in low:
        return "SWARM COMMANDER", "Orchestrating parallel agent squads"
    if "web" in low or "fetch" in low:
        return "SIGNAL HUNTER", "Pulling fresh intel straight into the build"
    return "POLYGLOT BUILDER", "Mastering every tool in the belt"


def _token_comparison(week: wrapped.Week) -> str:
    """Fun real-world scale comparison for tokens / output."""
    if week.output >= wrapped.TOKENS_A_NOVEL:
        novels = max(1, round(week.output / wrapped.TOKENS_A_NOVEL))
        return f"≈ {novels} {'NOVEL' if novels == 1 else 'NOVELS'} WRITTEN BY CLAUDE"
    if week.tokens >= wrapped.TOKENS_A_NOVEL:
        novels = max(1, round(week.tokens / wrapped.TOKENS_A_NOVEL))
        return f"≈ {novels} {'NOVEL' if novels == 1 else 'NOVELS'} OF CONTEXT PROCESSED"
    if week.tokens > 0:
        pages = max(1, round(week.tokens / wrapped.TOKENS_A_PAGE))
        return f"≈ {pages} PAGES OF CODE & CONVERSATION"
    return "FRESH TANK · READY TO LAUNCH"


def _delta_pill(now_val: float, prev_val: float | None) -> tuple[str, QColor] | None:
    if prev_val is None or prev_val <= 0 or now_val <= 0:
        return None
    pct = round(((now_val - prev_val) / prev_val) * 100)
    if pct > 0:
        return f"▲ +{pct}% vs prior period", GREEN
    if pct < 0:
        return f"▼ {pct}% vs prior period", AMBER
    return "• Same pace as prior period", TEXT_MUTED


# --- Crisp 2x HiDPI SDF Bit renderer using real bitmoves + bitpet choreography --------------------

_PERSONA_ROUTINES: dict[str, tuple[tuple[str, int], ...]] = {
    "THE NIGHT OWL": (("coffee", 56), ("idle", 38), ("look", 30), ("idle", 30)),
    "THE EARLY BIRD": (("coffee", 52), ("stretch", 40), ("wave", 36), ("idle", 34)),
    "THE CONDUCTOR": (("whistle", 56), ("wave", 36), ("idle", 34), ("spin", 30)),
    "THE TOOLSMITH": (("fix", 48), ("think", 46), ("idle", 34)),
    "THE BUILDER": (("work", 56), ("idea", 32), ("wave", 36), ("idle", 34)),
    "THE STEADY HAND": (("read", 60), ("idle", 38), ("wave", 36)),
    "THE WEEKEND WARRIOR": (("wave", 36), ("spin", 30), ("cheer", 34), ("idle", 38)),
    "THE MARATHONER": (("stretch", 40), ("wave", 36), ("idle", 38)),
    "THE WELL RESTED": (("sleep", 96), ("nod", 45)),
}
_DEFAULT_YOU_ROUTINE: tuple[tuple[str, int], ...] = (("wave", 38), ("idle", 42), ("spin", 30), ("idle", 40))


def _slide_routine(slide: str, persona_name: str, night: bool) -> tuple[tuple[str, int], ...]:
    if slide == "time":
        if night:
            return (("coffee", 56), ("idle", 38), ("whistle", 48), ("idle", 34))
        return (("idea", 34), ("whistle", 48), ("wave", 36), ("idle", 36))
    if slide == "sessions":
        return (("think", 52), ("idea", 32), ("wave", 36), ("idle", 38))
    if slide == "tools":
        return (("work", 68), ("fix", 42), ("work", 56), ("idea", 30))
    if slide == "projects":
        return (("read", 58), ("think", 44), ("idea", 34), ("idle", 34))
    if slide == "highlights":
        return (("cheer", 40), ("wave", 36), ("dance", 48), ("idle", 32))
    if slide == "summary":
        return (("wave", 36), ("idle", 28), ("dance", 48), ("idle", 34), ("spin", 30))
    return _PERSONA_ROUTINES.get(persona_name, _DEFAULT_YOU_ROUTINE)


def _bitmoves_ctx(action: str, beat: int, tick: int) -> bitmoves.Context:
    """Build a natural bitmoves.Context with occasional blinks (never rapid jitter)."""
    eyes = "blink" if (tick % 78) in (62, 63, 64) else "normal"
    if action == "look":
        eyes = "left" if (beat // 15) % 2 == 0 else "right"
    height = 0.0
    if action == "cheer":
        # Gentle celebratory hop on beats 6..16 and 22..32
        sub = beat % 16
        if 4 <= sub <= 12:
            height = 0.7 * math.sin(math.pi * (sub - 4) / 8.0)
    return bitmoves.Context(beat=beat, frame=tick, height=height, eyes=eyes, beacon=0.85, chest=0.85)


def _jetpack_hover_frame(accent: Colour, tick: int) -> tuple[bitart.Frame, tuple[float, int, int], bool]:
    """Authentic weightless desktop Bit jetpack hover (matches bitpet.py lines 1714-1751)."""
    bob = math.sin(tick * 0.14)  # calm ~0.45 Hz gentle hover, never frantic shaking
    gx = round(math.sin(tick * 0.055) * 4) / 4
    waving = 54 <= (tick % 110) <= 78
    blink = (tick % 78) in (62, 63, 64)
    right_arm = (bitart.Arm("raise", 18.0 + math.sin(tick * 0.45) * 14.0)
                 if waving else bitart.Arm("hang", 22.0 - bob * 4.0))
    eyes = "blink" if blink else ("happy" if waving else "open")
    pose = bitmoves.steady(bitart.Pose(
        lift=9.5 + bob * 1.4,
        squash=1.02 + bob * 0.015,
        turn=gx * 18.0,
        lean=gx * 3.0,
        tilt=gx * 4.0,
        tucked=False,
        left_foot=1.8 + bob * 0.8,
        right_foot=1.8 - bob * 0.8,
        left=bitart.Arm("hang", 22.0 + bob * 4.0),
        right=right_arm,
        eyes=eyes,
        look=(gx * 2.8, 0.2),
        antenna=gx * 5.0,
        beacon=0.95,
        chest=0.9,
    ))
    return bitart.Frame(bitart.themed(pose, accent), []), (1.0, tick % 4, -1), True


def _slide_bit_frame(slide: str, persona_name: str, accent: Colour, tick: int,
                     *, night: bool = False) -> tuple[bitart.Frame, tuple[float, int, int] | None, bool]:
    """Advance real bitmoves choreography with smooth pose blending between actions."""
    if slide == "tokens":
        return _jetpack_hover_frame(accent, tick)

    routine = _slide_routine(slide, persona_name, night)
    total = sum(dur for _, dur in routine)
    pos = tick % max(1, total)
    acc_frames = 0
    idx = 0
    beat = 0
    for i, (_act, dur) in enumerate(routine):
        if pos < acc_frames + dur:
            idx = i
            beat = pos - acc_frames
            break
        acc_frames += dur

    action, _dur = routine[idx]
    cur = bitmoves.frame(action, _bitmoves_ctx(action, beat, tick))
    pose = cur.pose
    effects = cur.effects

    # Smooth pose blend across the first BIT_BLEND_FRAMES of each move transition (zero snapping)
    if tick >= BIT_BLEND_FRAMES and beat < BIT_BLEND_FRAMES and len(routine) > 1:
        prev_action, prev_dur = routine[(idx - 1) % len(routine)]
        prev = bitmoves.frame(prev_action, _bitmoves_ctx(prev_action, max(0, prev_dur - 1), tick - beat - 1))
        k = bitmoves.ease((beat + 1) / (BIT_BLEND_FRAMES + 1))
        pose = bitmoves.steady(bitart.between(prev.pose, pose, k))

    return bitart.Frame(bitart.themed(pose, accent), effects), None, False


_BIT_CACHE: dict[tuple, QImage] = {}
_BIT_CACHE_MAX = 512


def _hidpi_bit_image(slide: str, persona_name: str, accent: Colour, tick: int, night: bool = False) -> QImage:
    """Render Bit using the crisp 2x HiDPI desktop SDF engine (rim, eye catchlights, glows & jetpack)."""
    frame, jetpack, airborne = _slide_bit_frame(slide, persona_name, accent, tick, night=night)
    key = (frame.pose, bitpet.effects_key(frame), jetpack, airborne)
    cached = _BIT_CACHE.get(key)
    if cached is not None:
        return cached
    base_img, _ = bitpet._base_sprite(frame, airborne)
    if jetpack is not None:
        img = base_img.copy()
        bitpet._paint_jetpack(img, frame.pose, jetpack)
    else:
        img = base_img
    if len(_BIT_CACHE) >= _BIT_CACHE_MAX:
        _BIT_CACHE.pop(next(iter(_BIT_CACHE)))
    _BIT_CACHE[key] = img
    return img


def _draw_hidpi_bit(p: QPainter, cx: float, cy: float, radius: float, slide: str, persona_name: str,
                    accent: Colour, ring_col: QColor, *, t: float = 0.0, progress: float = 1.0,
                    night: bool = False, show_ring: bool = True) -> None:
    """Draw grounded HiDPI animated Bit inside a glowing neon stage medallion (zero artificial wobble)."""
    tick = int(max(0.0, t) * BIT_FPS)
    img = _hidpi_bit_image(slide, persona_name, accent, tick, night=night)
    # Gentle one-time settle on slide entrance; rock-steady 1.0 afterwards
    pop = 0.84 + 0.16 * _ease_out_back(_clamp01(progress / 0.45)) if progress < 0.45 else 1.0

    p.save()
    p.setPen(Qt.PenStyle.NoPen)

    # Ambient radiant glow behind Bit
    glow = QRadialGradient(QPointF(cx, cy), radius * 1.38)
    glow.setColorAt(0.0, _alpha(ring_col, 108))
    glow.setColorAt(0.55, _alpha(ring_col, 32))
    glow.setColorAt(1.0, _alpha(ring_col, 0))
    p.setBrush(glow)
    p.drawEllipse(QPointF(cx, cy), radius * 1.38, radius * 1.38)

    if show_ring:
        # Dark glossy medallion with crisp neon rim
        p.setBrush(QColor(13, 15, 24, 232))
        p.setPen(QPen(_alpha(ring_col, 180), 2.4))
        p.drawEllipse(QPointF(cx, cy), radius * 0.96, radius * 0.96)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_alpha(ring_col, 52), 1.4, Qt.PenStyle.DashLine))
        p.drawEllipse(QPointF(cx, cy), radius * 1.08, radius * 1.08)

    # Draw 2x HiDPI SDF Bit anchored cleanly inside the medallion (all motion comes from bitmoves!)
    aspect = img.width() / max(1.0, float(img.height()))
    target_h = radius * 1.56 * pop
    target_w = target_h * aspect
    if target_w > radius * 1.72 * pop:
        target_w = radius * 1.72 * pop
        target_h = target_w / aspect
    dst = QRectF(cx - target_w / 2.0, cy - target_h / 2.0, target_w, target_h)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.drawImage(dst, img)

    # Slow ambient sparkles around the medallion rim
    for k, (ang0, dist_f, sz_f, col) in enumerate((
        (0.55, 1.06, 0.09, AMBER),
        (2.35, 1.02, 0.075, TEXT_BRIGHT),
        (4.15, 1.08, 0.085, ring_col),
    )):
        a = ang0 + t * 0.35 * (1 if k % 2 == 0 else -1)
        sx = cx + math.cos(a) * radius * dist_f
        sy = cy + math.sin(a) * radius * dist_f
        tw = 0.6 + 0.4 * math.sin(t * 2.8 + k * 2.1)
        _draw_sparkle(p, QPointF(sx, sy), radius * sz_f * tw, _alpha(col, int(230 * tw)))

    p.restore()


def _draw_sparkle(p: QPainter, pt: QPointF, arm: float, colour: QColor) -> None:
    if arm <= 0.6:
        return
    thin = arm * 0.24
    poly = QPolygonF([
        QPointF(pt.x(), pt.y() - arm), QPointF(pt.x() + thin, pt.y() - thin),
        QPointF(pt.x() + arm, pt.y()), QPointF(pt.x() + thin, pt.y() + thin),
        QPointF(pt.x(), pt.y() + arm), QPointF(pt.x() - thin, pt.y() + thin),
        QPointF(pt.x() - arm, pt.y()), QPointF(pt.x() - thin, pt.y() - thin),
    ])
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(colour)
    p.drawPolygon(poly)


# --- Shared poster chrome, backgrounds & cards ----------------------------------------------------


def _draw_bg(p: QPainter, w: float, h: float, slide: str, accent: Colour, t: float = 0.0) -> None:
    c1, c2, c3 = _slide_palette(slide, accent)
    bg = QLinearGradient(0, 0, w * 0.35, h)
    bg.setColorAt(0.0, BG_TOP)
    bg.setColorAt(0.55, BG_MID)
    bg.setColorAt(1.0, BG_FOOT)
    p.fillRect(QRectF(0, 0, w, h), bg)

    # Drifting neon mesh blobs
    drift_x = math.sin(t * 0.7) * 32.0
    drift_y = math.cos(t * 0.6) * 24.0
    p.setPen(Qt.PenStyle.NoPen)
    for cx, cy, rad, col, alpha in (
        (w * 0.16 + drift_x, h * 0.14 + drift_y, max(w, h) * 0.56, c1, 84),
        (w * 0.86 - drift_x, h * 0.26 - drift_y, max(w, h) * 0.50, c2, 72),
        (w * 0.52 + drift_y, h * 0.88 - drift_x * 0.5, max(w, h) * 0.52, c3, 62),
    ):
        g = QRadialGradient(QPointF(cx, cy), rad)
        g.setColorAt(0.0, _alpha(col, alpha))
        g.setColorAt(0.5, _alpha(col, alpha // 4))
        g.setColorAt(1.0, _alpha(col, 0))
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), rad, rad)

    # Slide-specific geometric backdrop accents
    p.save()
    if slide == "you":
        # Diagonal holographic foil ribbons
        for i in range(5):
            shift = ((t * 48.0 + i * 240.0) % (w + h)) - h * 0.4
            ribbon = QLinearGradient(shift, 0, shift + 140, h)
            col = (c1, c2, c3, CYAN, VIOLET)[i % 5]
            ribbon.setColorAt(0.0, _alpha(col, 0))
            ribbon.setColorAt(0.5, _alpha(col, 24))
            ribbon.setColorAt(1.0, _alpha(col, 0))
            p.setBrush(ribbon)
            poly = QPolygonF([
                QPointF(shift, 0), QPointF(shift + 90, 0),
                QPointF(shift - h * 0.25 + 90, h), QPointF(shift - h * 0.25, h),
            ])
            p.drawPolygon(poly)
    elif slide == "tokens":
        # Speed lines sweeping upward-right like rocket velocity streaks
        p.setPen(QPen(_alpha(c1, 26), 1.6))
        for i in range(10):
            off = ((t * 90.0 + i * 165.0) % (w + 300)) - 150
            p.drawLine(QPointF(off, h), QPointF(off + 240, 0))
    elif slide == "time":
        # Concentric subtle radar grid rings
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_alpha(c1, 20), 1.2))
        rcx, rcy = w * 0.5, h * 0.52
        for mult in (0.28, 0.44, 0.62, 0.80):
            rr = min(w, h) * mult
            p.drawEllipse(QPointF(rcx, rcy), rr, rr)
    elif slide == "sessions":
        # Subtle starfield dot grid
        p.setBrush(QColor(255, 255, 255, 28))
        for i in range(36):
            sx = ((i * 197 + 41) % 997) / 997.0 * w
            sy = ((i * 313 + 73) % 991) / 991.0 * h
            r = 1.2 + (i % 3) * 0.6
            p.drawEllipse(QPointF(sx, sy), r, r)
    elif slide == "tools":
        # Crisp arcade grid floor lines
        p.setPen(QPen(_alpha(c1, 18), 1.0))
        step = 64.0
        x = (t * 14.0) % step
        while x < w:
            p.drawLine(QPointF(x, 0), QPointF(x, h))
            x += step
        y = 0.0
        while y < h:
            p.drawLine(QPointF(0, y), QPointF(w, y))
            y += step
    elif slide == "projects":
        # Architectural blueprint isometric diagonals
        p.setPen(QPen(_alpha(c1, 20), 1.2))
        step = 96.0
        off = (t * 18.0) % step
        x = -h + off
        while x < w + h:
            p.drawLine(QPointF(x, 0), QPointF(x + h * 0.55, h))
            x += step
    elif slide == "highlights":
        # Celebratory radial rays from upper center + floating stars
        rcx, rcy = w * 0.5, h * 0.34
        p.setPen(QPen(_alpha(c1, 18), 2.0))
        for k in range(16):
            ang = math.radians(k * 22.5 + t * 5.0)
            p.drawLine(QPointF(rcx + math.cos(ang) * 70, rcy + math.sin(ang) * 70),
                       QPointF(rcx + math.cos(ang) * max(w, h), rcy + math.sin(ang) * max(w, h)))
        for i in range(14):
            sx = ((i * 211 + 67) % 997) / 997.0 * w
            sy = ((i * 349 + 43) % 991) / 991.0 * h
            tw = 0.55 + 0.45 * math.sin(t * 2.4 + i)
            _draw_sparkle(p, QPointF(sx, sy), (5.0 + (i % 3) * 2.0) * tw, _alpha(c1 if i % 2 == 0 else c3, int(110 * tw)))
    else:
        # Summary: celebratory subtle confetti motes
        for i in range(28):
            col = (c1, c2, c3, AMBER, PINK, VIOLET)[i % 6]
            sx = ((i * 233 + 53) % 997) / 997.0 * w
            sy = (((i * 389 + 29) % 991) / 991.0 * h + t * (16 + (i % 5) * 6)) % h
            p.setBrush(_alpha(col, 68))
            p.drawRoundedRect(QRectF(sx, sy, 6 + (i % 3) * 2, 3), 1.5, 1.5)
    p.restore()


def _draw_card(p: QPainter, rect: QRectF, border: QColor | None = None, *,
               radius: float = 18.0, fill: QColor | None = None,
               stripe_col: QColor | None = None, stripe_h: float = 4.0) -> None:
    p.save()
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    p.fillPath(path, fill or CARD_BG)
    if stripe_col is not None:
        p.setClipPath(path)
        p.fillRect(QRectF(rect.left(), rect.top(), rect.width(), stripe_h), stripe_col)
    p.setClipping(False)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_alpha(border, 120) if border is not None else CARD_BORDER, 1.5))
    p.drawPath(path)
    p.restore()


def _draw_badge_icon(p: QPainter, kind: str, cx: float, cy: float, r: float, col: QColor) -> None:
    """Crisp cross-platform vector icons inside pills/badges (zero font-glyph tofu)."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(col)
    if kind == "star":
        pts = []
        for i in range(10):
            ang = math.radians(-90.0 + i * 36.0)
            rad = r if i % 2 == 0 else r * 0.44
            pts.append(QPointF(cx + math.cos(ang) * rad, cy + math.sin(ang) * rad))
        p.drawPolygon(QPolygonF(pts))
    elif kind == "spark":
        _draw_sparkle(p, QPointF(cx, cy), r, col)
    elif kind == "moon":
        outer = QPainterPath()
        outer.addEllipse(QPointF(cx, cy), r * 0.92, r * 0.92)
        cut = QPainterPath()
        cut.addEllipse(QPointF(cx + r * 0.42, cy - r * 0.25), r * 0.78, r * 0.78)
        p.drawPath(outer.subtracted(cut))
    elif kind == "sun":
        p.drawEllipse(QPointF(cx, cy), r * 0.48, r * 0.48)
        p.setPen(QPen(col, max(1.4, r * 0.2), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for k in range(8):
            a = math.radians(k * 45.0)
            p.drawLine(QPointF(cx + math.cos(a) * r * 0.68, cy + math.sin(a) * r * 0.68),
                       QPointF(cx + math.cos(a) * r * 1.0, cy + math.sin(a) * r * 1.0))
    elif kind == "bolt":
        poly = QPolygonF([
            QPointF(cx + r * 0.15, cy - r),
            QPointF(cx - r * 0.55, cy + r * 0.08),
            QPointF(cx - r * 0.02, cy + r * 0.08),
            QPointF(cx - r * 0.22, cy + r),
            QPointF(cx + r * 0.58, cy - r * 0.12),
            QPointF(cx + r * 0.04, cy - r * 0.12),
        ])
        p.drawPolygon(poly)
    elif kind == "sword":
        p.setPen(QPen(col, max(1.6, r * 0.24), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(cx - r * 0.7, cy + r * 0.7), QPointF(cx + r * 0.75, cy - r * 0.75))
        p.drawLine(QPointF(cx - r * 0.55, cy + r * 0.1), QPointF(cx - r * 0.1, cy + r * 0.55))
    elif kind == "layers":
        for dy in (-r * 0.48, 0.0, r * 0.48):
            p.drawRoundedRect(QRectF(cx - r * 0.85, cy + dy - r * 0.16, r * 1.7, r * 0.32), 1.5, 1.5)
    elif kind == "trophy":
        cup = QPolygonF([
            QPointF(cx - r * 0.68, cy - r * 0.72),
            QPointF(cx + r * 0.68, cy - r * 0.72),
            QPointF(cx + r * 0.38, cy + r * 0.18),
            QPointF(cx - r * 0.38, cy + r * 0.18),
        ])
        p.drawPolygon(cup)
        p.drawRect(QRectF(cx - r * 0.16, cy + r * 0.18, r * 0.32, r * 0.42))
        p.drawRoundedRect(QRectF(cx - r * 0.52, cy + r * 0.58, r * 1.04, r * 0.24), 1.5, 1.5)
    p.restore()


def _draw_pill(p: QPainter, x: float, y: float, text: str, fg: QColor, bg: QColor, bd: QColor, *,
               pt: float = 12.0, height: float = 34.0, max_w: float = 600.0, icon: str | None = None) -> float:
    f = _font_mono(pt, QFont.Weight.Bold)
    fm = QFontMetricsF(f)
    pad_x = max(14.0, height * 0.40)
    icon_room = (height * 0.58) if icon else 0.0
    shown = _elide(text, f, max(40.0, max_w - pad_x * 2.0 - icon_room))
    pw = min(max_w, fm.horizontalAdvance(shown) + pad_x * 2.0 + icon_room)
    rect = QRectF(x, y, pw, height)
    p.save()
    p.setBrush(bg)
    p.setPen(QPen(bd, 1.3))
    p.drawRoundedRect(rect, height / 2.0, height / 2.0)
    if icon:
        _draw_badge_icon(p, icon, x + pad_x + height * 0.20, rect.center().y(), height * 0.24, fg)
    p.setFont(f)
    p.setPen(fg)
    text_rect = rect.adjusted(icon_room, 0, 0, 0) if icon else rect
    p.drawText(text_rect, int(Qt.AlignmentFlag.AlignCenter), shown)
    p.restore()
    return pw


def _period_label(week: wrapped.Week) -> str:
    if week.whole:
        return f"ALL TIME · {week.first.strftime('%b %Y').upper()} – {week.last.strftime('%b %Y').upper()}"
    if week.days >= 28:
        return f"LAST {week.days} DAYS · {week.first.strftime('%d %b').upper()} – {week.last.strftime('%d %b').upper()}"
    return f"WEEK OF {week.first.strftime('%d %b').upper()} – {week.last.strftime('%d %b').upper()}"


def _draw_chrome(p: QPainter, w: float, h: float, week: wrapped.Week, accent_col: QColor,
                 slide: str, wide: bool) -> None:
    """Crisp top brand/period header, slide progress dots, and subtle footer watermark."""
    pad = 42.0 if wide else 46.0
    top_y = 26.0 if wide else 52.0
    slide_col = _slide_qcol(slide, (accent_col.red(), accent_col.green(), accent_col.blue()))

    # Brand mark + title
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(accent_col)
    p.drawEllipse(QPointF(pad + 6, top_y + 12), 5.5 if wide else 8.0, 5.5 if wide else 8.0)

    p.setFont(_font_mono(13.0 if wide else 18.5, QFont.Weight.Bold))
    p.setPen(TEXT_BRIGHT)
    p.drawText(QPointF(pad + (22 if wide else 28), top_y + (17 if wide else 19)), "TABMANCER WRAPPED")

    # Right period badge
    period_txt = _period_label(week)
    f_per = _font_mono(11.5 if wide else 16.0, QFont.Weight.Bold)
    p.setFont(f_per)
    p.setPen(TEXT_MUTED)
    p.drawText(QRectF(pad, top_y, w - pad * 2.0, 26 if wide else 34),
               int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), period_txt)

    # Top slide progress segments (Instagram Story style!)
    if not wide:
        seg_y = 24.0
        seg_gap = 10.0
        n = len(wrapped.SLIDES)
        seg_w = (w - pad * 2.0 - seg_gap * (n - 1)) / n
        cur_idx = wrapped.SLIDES.index(slide) if slide in wrapped.SLIDES else 0
        for idx in range(n):
            sx = pad + idx * (seg_w + seg_gap)
            col = slide_col if idx == cur_idx else (_alpha(TEXT_BRIGHT, 145) if idx < cur_idx else _alpha(TEXT_BRIGHT, 42))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(sx, seg_y, seg_w, 5.0), 2.5, 2.5)

    # Bottom footer (plus crisp wide slide indicator dots centered)
    foot_y = h - (24.0 if wide else 52.0)
    p.setFont(_font_mono(11.0 if wide else 16.0))
    p.setPen(TEXT_DIM)
    p.drawText(QPointF(pad, foot_y), wrapped.TAG)
    if wide:
        n = len(wrapped.SLIDES)
        cur_idx = wrapped.SLIDES.index(slide) if slide in wrapped.SLIDES else 0
        total_w = sum(20.0 if i == cur_idx else 8.0 for i in range(n)) + 6.0 * (n - 1)
        dx = w / 2.0 - total_w / 2.0
        dy = foot_y - 7.0
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(n):
            dw = 20.0 if i == cur_idx else 8.0
            p.setBrush(slide_col if i == cur_idx else _alpha(TEXT_BRIGHT, 52))
            p.drawRoundedRect(QRectF(dx, dy, dw, 5.0), 2.5, 2.5)
            dx += dw + 6.0
    p.setPen(TEXT_DIM)
    p.drawText(QRectF(pad, foot_y - (18 if wide else 26), w - pad * 2.0, 24 if wide else 32),
               int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), wrapped.REPO)


# --- Slide 1: YOU — Holographic Collector Persona Card --------------------------------------------


def _draw_you_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                    accent: Colour, wide: bool, progress: float, t: float) -> None:
    name, why = wrapped.persona(full)
    c1, c2, c3 = _slide_palette("you", accent)
    rarity = "ALL-TIME LEGEND" if full.whole else ("MONTHLY ARCHETYPE" if full.days >= 28 else "WEEKLY ARCHETYPE")
    chrono_badge, _, is_night = _chronotype(full.hours)
    top_tool_name = full.tool[0] if full.tool else "Claude"
    rpg_title, _ = _rpg_class(top_tool_name)
    earned = wrapped.milestones(full)

    vitals = [
        ("TOKENS", human(shown.tokens), c1),
        ("AT WORK", duration(shown.seconds), CYAN),
        ("SESSIONS", f"{shown.sessions:,}", VIOLET),
        ("BEST STREAK" if full.best_streak >= 2 else "PROJECTS",
         f"{full.best_streak}d" if full.best_streak >= 2 else str(full.projects), GREEN),
    ]

    if wide:
        card_r = QRectF(42, 68, w - 84, h - 116)
        _draw_card(p, card_r, c1, radius=24.0, stripe_col=c1, stripe_h=6.0)

        # Holographic inner foil glow strip
        holo = QLinearGradient(card_r.left(), card_r.top(), card_r.right(), card_r.bottom())
        holo.setColorAt(0.0, _alpha(c1, 24))
        holo.setColorAt(0.5, _alpha(c2, 18))
        holo.setColorAt(1.0, _alpha(c3, 22))
        p.save()
        hp = QPainterPath()
        holo_r = 22.0
        hp.addRoundedRect(card_r.adjusted(2, 6, -2, -2), holo_r, holo_r)
        p.fillPath(hp, holo)
        p.restore()

        # Left side: Giant HiDPI Bit on glowing pedestal
        _draw_hidpi_bit(p, 248, card_r.center().y() - 6, 146, "you", name, accent, c1, t=t, progress=progress)
        p.setFont(_font_mono(11.0, QFont.Weight.Bold))
        p.setPen(TEXT_DIM)
        p.drawText(QRectF(72, card_r.bottom() - 56, 352, 26), int(Qt.AlignmentFlag.AlignCenter),
                   f"COLLECTOR CARD · {full.days_worked} ACTIVE DAYS")

        # Right side: Rarity + Chronotype pills, persona title, tagline, RPG + milestone badges, 4 vitals
        tx = 446.0
        tw = card_r.right() - tx - 38.0
        pw = _draw_pill(p, tx, card_r.top() + 38, rarity, INK_DARK, c3, c3, pt=11.5, height=32.0, icon="star")
        _draw_pill(p, tx + pw + 10.0, card_r.top() + 38, chrono_badge, TEXT_BRIGHT, _alpha(CYAN, 36),
                   _alpha(CYAN, 150), pt=11.5, height=32.0, icon="moon" if is_night else "sun")

        f_title = _fit_font(name.upper(), tw, 64.0, 36.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(tx, card_r.top() + 82, tw, 118),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap),
                   name.upper())

        p.setFont(_font_sans(18.0, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(tx, card_r.top() + 206, tw, 62),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap),
                   why.capitalize())

        # Sub-identity + earned badge row
        bx = tx
        by = card_r.top() + 280
        bw = _draw_pill(p, bx, by, rpg_title, TEXT_BRIGHT, _alpha(c2, 38), _alpha(c2, 160),
                        pt=11.0, height=32.0, max_w=240.0, icon="sword")
        bx += bw + 10.0
        for m_title, _ in earned[:2]:
            if bx + 130 > card_r.right() - 36:
                break
            mw = _draw_pill(p, bx, by, m_title, AMBER, _alpha(AMBER, 26), _alpha(AMBER, 130),
                            pt=10.5, height=32.0, max_w=card_r.right() - 36 - bx, icon="trophy")
            bx += mw + 10.0

        # Divider + 4-column vital stat strip
        p.setPen(QPen(_alpha(TEXT_BRIGHT, 28), 1.0))
        p.drawLine(QPointF(tx, card_r.top() + 334), QPointF(card_r.right() - 38, card_r.top() + 334))

        vw = (tw - 36.0) / 4.0
        vy = card_r.top() + 356.0
        vh = card_r.bottom() - vy - 34.0
        for idx, (lbl, val, col) in enumerate(vitals):
            vr = QRectF(tx + idx * (vw + 12.0), vy, vw, vh)
            _draw_card(p, vr, radius=14.0, fill=CARD_SUB_BG, stripe_col=col, stripe_h=3.5)
            p.setFont(_font_mono(10.5, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QPointF(vr.left() + 14, vr.top() + 28), lbl)
            f_v = _fit_font(val, vw - 24, 30.0, 17.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QRectF(vr.left() + 14, vr.top() + 44, vw - 24, vh - 56),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       _elide(val, f_v, vw - 24))
    else:
        card_r = QRectF(46, 124, w - 92, h - 224)
        _draw_card(p, card_r, c1, radius=30.0, stripe_col=c1, stripe_h=8.0)

        # Centered rarity pill
        f_r = _font_mono(18.0, QFont.Weight.Bold)
        rw = QFontMetricsF(f_r).horizontalAdvance(rarity) + 48.0 + 28.0
        _draw_pill(p, w / 2.0 - rw / 2.0, card_r.top() + 50, rarity, INK_DARK, c3, c3,
                   pt=18.0, height=48.0, icon="star")

        # Giant HiDPI Bit centerpiece
        _draw_hidpi_bit(p, w / 2.0, card_r.top() + 340, 210, "you", name, accent, c1, t=t, progress=progress)

        # Giant persona title
        f_title = _fit_font(name.upper(), card_r.width() - 72, 88.0, 46.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(card_r.left() + 36, card_r.top() + 576, card_r.width() - 72, 180),
                   int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                   name.upper())

        # Playful explanation
        p.setFont(_font_sans(26.0, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(card_r.left() + 52, card_r.top() + 772, card_r.width() - 104, 120),
                   int(Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap),
                   why.capitalize())

        # Sub-identity pills (Chronotype + RPG Class)
        fm_sub = QFontMetricsF(_font_mono(16.5, QFont.Weight.Bold))
        w1 = min(380.0, fm_sub.horizontalAdvance(chrono_badge) + 64.0)
        w2 = min(380.0, fm_sub.horizontalAdvance(rpg_title) + 64.0)
        sx = w / 2.0 - (w1 + w2 + 16.0) / 2.0
        _draw_pill(p, sx, card_r.top() + 920, chrono_badge, TEXT_BRIGHT, _alpha(CYAN, 38), _alpha(CYAN, 160),
                   pt=16.5, height=46.0, max_w=380.0, icon="moon" if is_night else "sun")
        _draw_pill(p, sx + w1 + 16.0, card_r.top() + 920, rpg_title, TEXT_BRIGHT, _alpha(c2, 38), _alpha(c2, 160),
                   pt=16.5, height=46.0, max_w=380.0, icon="sword")

        # 2x2 vital stat cards
        cell_w = (card_r.width() - 124) / 2.0
        base_y = card_r.top() + 1018
        for idx, (lbl, val, col) in enumerate(vitals):
            row, cc = divmod(idx, 2)
            vr = QRectF(card_r.left() + 52 + cc * (cell_w + 20), base_y + row * 196, cell_w, 174)
            _draw_card(p, vr, radius=20.0, fill=CARD_SUB_BG, stripe_col=col, stripe_h=5.0)
            p.setFont(_font_mono(16.5, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QPointF(vr.left() + 24, vr.top() + 44), lbl)
            f_v = _fit_font(val, cell_w - 48, 52.0, 28.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QRectF(vr.left() + 24, vr.top() + 66, cell_w - 48, 88),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       _elide(val, f_v, cell_w - 48))

        # Earned milestone badges footer
        p.setFont(_font_mono(16.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        foot_txt = ("  ·  ".join(title for title, _ in earned[:3]) if earned
                    else f"{full.days_worked} ACTIVE DAYS")
        p.drawText(QRectF(card_r.left() + 48, card_r.bottom() - 104, card_r.width() - 96, 44),
                   int(Qt.AlignmentFlag.AlignCenter),
                   _elide(foot_txt, _font_mono(16.0, QFont.Weight.Bold), card_r.width() - 96))


# --- Slide 2: TOKENS — Cosmic Fuel, Novel Scale & Jetpack Bit -------------------------------------


def _draw_power_bars(p: QPainter, rect: QRectF, values: list[float], labels: list[str],
                     c_base: QColor, c_peak: QColor, *, progress: float, t: float,
                     label_pt: float = 11.0, show_crown: bool = True) -> None:
    n = len(values)
    if n == 0:
        return
    peak_i = max(range(n), key=lambda i: values[i]) if any(values) else None
    top = max(values) if any(values) else 1.0
    gap = max(6.0, min(14.0, rect.width() / max(1, n * 4.5)))
    bw = max(6.0, (rect.width() - gap * (n - 1)) / n)
    foot_h = label_pt * 1.9 + 8.0
    head_h = (label_pt * 1.6 + 8.0) if show_crown else 4.0
    max_bh = max(16.0, rect.height() - foot_h - head_h)

    for i, val in enumerate(values):
        x = rect.left() + i * (bw + gap)
        wave = _clamp01((progress * 1.4 - (i / max(1, n)) * 0.35) / 0.65) if progress < 1.0 else 1.0
        frac = (val / top) * wrapped.ease(wave) if top > 0 else 0.0
        bh = max(4.0, max_bh * frac) if val > 0 else 3.0
        y = rect.bottom() - foot_h - bh
        is_peak = i == peak_i and val > 0

        # Background slot track
        bar_r = min(6.0, bw / 2.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 12))
        p.drawRoundedRect(QRectF(x, rect.top() + head_h, bw, max_bh), bar_r, bar_r)

        # Glowing bar fill
        grad = QLinearGradient(x, y, x, y + bh)
        col = c_peak if is_peak else c_base
        grad.setColorAt(0.0, col)
        grad.setColorAt(1.0, _alpha(col, 130))
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(x, y, bw, bh), bar_r, bar_r)

        if is_peak and show_crown:
            pulse = 0.78 + 0.22 * math.sin(t * 4.0)
            p.setFont(_font_mono(label_pt, QFont.Weight.Bold))
            p.setPen(_alpha(c_peak, int(255 * pulse)))
            p.drawText(QRectF(x - 24, y - head_h, bw + 48, head_h),
                       int(Qt.AlignmentFlag.AlignCenter), f"★ {human(int(val))}")

        if labels[i]:
            p.setFont(_font_mono(label_pt, QFont.Weight.Bold if is_peak else QFont.Weight.Normal))
            p.setPen(TEXT_BRIGHT if is_peak else TEXT_MUTED)
            p.drawText(QRectF(x - 10, rect.bottom() - foot_h + 4, bw + 20, foot_h),
                       int(Qt.AlignmentFlag.AlignCenter), labels[i])


def _token_series(full: wrapped.Week) -> tuple[str, list[float], list[str]]:
    """Full-period token series without truncating Month or All-Time windows."""
    n = len(full.daily)
    if n <= 7:
        labels = [(full.first + timedelta(days=i)).strftime("%a")[:2] for i in range(n)]
        return "DAILY FUEL BURN", [float(v) for v in full.daily], labels
    if n <= 31:
        step = 5 if n > 14 else 2
        labels = [str((full.first + timedelta(days=i)).day) if (i % step == 0 or i == n - 1) else ""
                  for i in range(n)]
        return f"{n}-DAY FUEL BURN", [float(v) for v in full.daily], labels
    if n <= 112:
        vals: list[float] = []
        labels = []
        for idx in range(0, n, 7):
            vals.append(float(sum(full.daily[idx:idx + 7])))
            d = full.first + timedelta(days=idx)
            labels.append(f"{d.day} {wrapped.MONTHS[d.month - 1]}" if (idx // 7) % 2 == 0 else "")
        return "WEEKLY FUEL BURN", vals, labels
    months: dict[tuple[int, int], float] = {}
    for k, val in enumerate(full.daily):
        d = full.first + timedelta(days=k)
        months[(d.year, d.month)] = months.get((d.year, d.month), 0.0) + val
    items = list(months.items())[-16:]
    return "MONTHLY FUEL BURN", [v for _, v in items], [wrapped.MONTHS[m - 1] for (_, m), _ in items]


def _draw_token_anatomy(p: QPainter, rect: QRectF, full: wrapped.Week, *,
                        progress: float, legend_pt: float) -> None:
    """Stacked breakdown of Cache Read, Cache Write, Fresh Input, and Output."""
    parts = [
        ("Cache read", full.cache_read, CYAN),
        ("Cache write", full.cache_write, AMBER),
        ("Input", full.input_tokens, SKY),
        ("Output", full.output, GREEN),
    ]
    split_sum = sum(v for _, v, _ in parts)
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 16))
    p.drawRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0)

    if split_sum <= 0:
        p.setFont(_font_mono(legend_pt))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(rect.left(), rect.bottom() + legend_pt * 1.7),
                   "All-time unsplit history tokens")
        p.restore()
        return

    clip = QPainterPath()
    clip.addRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0)
    p.setClipPath(clip)
    x = rect.left()
    total_w = rect.width() * wrapped.ease(progress)
    for _lbl, val, col in parts:
        if val <= 0:
            continue
        sw = max(3.0, total_w * (val / split_sum))
        p.setBrush(col)
        p.drawRect(QRectF(x, rect.top(), sw, rect.height()))
        x += sw
    p.setClipping(False)

    lx = rect.left()
    ly = rect.bottom() + legend_pt * 1.6 + 3.0
    f = _font_mono(legend_pt, QFont.Weight.Bold)
    fm = QFontMetricsF(f)
    p.setFont(f)
    for lbl, val, col in parts:
        if val <= 0:
            continue
        txt = f"{lbl} {human(val)}"
        tw = fm.horizontalAdvance(txt)
        if lx + tw + 22 > rect.right():
            break
        p.setBrush(col)
        p.drawEllipse(QPointF(lx + 4.5, ly - legend_pt * 0.35), 4.0, 4.0)
        p.setPen(TEXT_BODY)
        p.drawText(QPointF(lx + 14, ly), txt)
        lx += tw + 26
    p.restore()


def _draw_tokens_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                       accent: Colour, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("tokens", accent)
    persona_name, _ = wrapped.persona(full)
    comp = _token_comparison(full)
    delta = _delta_pill(full.tokens, full.before)
    big_num = human(shown.tokens)
    rate = wrapped.cache_hit_rate(full)
    avg_day = full.tokens / max(1, full.days_worked or full.days)

    chart_title, series_vals, series_labels = _token_series(full)
    # Keep chart bar width readable for 30-day series
    show_crown = len(series_vals) <= 16

    if wide:
        hero = QRectF(42, 68, w - 84, 294)
        _draw_card(p, hero, c1, radius=22.0, stripe_col=c1, stripe_h=5.0)
        _draw_pill(p, 74, 90, comp, INK_DARK, c1, c1, pt=11.5, height=32.0, max_w=560.0, icon="bolt")

        f_big = _fit_font(f"{big_num} TOKENS", 760.0, 76.0, 42.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(72, 206), f"{big_num} TOKENS")

        px = 74.0
        if delta is not None:
            pw = _draw_pill(p, px, 224, delta[0], delta[1], _alpha(delta[1], 32), _alpha(delta[1], 150),
                            pt=11.5, height=34.0)
            px += pw + 10.0
        if full.output > 0:
            pw = _draw_pill(p, px, 224, f"Claude wrote {human(shown.output)}", TEXT_BRIGHT,
                            _alpha(c3, 36), _alpha(c3, 150), pt=11.5, height=34.0)
            px += pw + 10.0
        if rate is not None:
            _draw_pill(p, px, 224, f"{round(rate * 100)}% cache hit", CYAN,
                       _alpha(CYAN, 28), _alpha(CYAN, 140), pt=11.5, height=34.0)

        _draw_token_anatomy(p, QRectF(74, 280, 760, 14), full, progress=progress, legend_pt=11.0)

        # Flying Jetpack Bit soaring on the right!
        _draw_hidpi_bit(p, 1002, 214, 114, "tokens", persona_name, accent, c1, t=t, progress=progress)

        chart_card = QRectF(42, 378, w - 84, 244)
        _draw_card(p, chart_card, radius=22.0)
        p.setFont(_font_mono(12.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(72, 410), f"{chart_title} · AVG {human(avg_day)}/DAY")
        if full.peak is not None:
            p.setPen(c1)
            p.drawText(QRectF(72, 390, chart_card.width() - 60, 28),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"PEAK DAY · {full.peak[0].strftime('%d %b').upper()} ({human(full.peak[1])})")
        _draw_power_bars(p, chart_card.adjusted(34, 48, -34, -14), series_vals, series_labels,
                         c2, c1, progress=progress, t=t, label_pt=11.5, show_crown=show_crown)
    else:
        hero = QRectF(46, 124, w - 92, 870)
        _draw_card(p, hero, c1, radius=28.0, stripe_col=c1, stripe_h=7.0)
        _draw_hidpi_bit(p, w / 2.0, hero.top() + 196, 164, "tokens", persona_name, accent, c1, t=t, progress=progress)

        f_c = _font_mono(17.0, QFont.Weight.Bold)
        cw = min(hero.width() - 80, QFontMetricsF(f_c).horizontalAdvance(comp) + 74.0)
        _draw_pill(p, w / 2.0 - cw / 2.0, hero.top() + 388, comp, INK_DARK, c1, c1,
                   pt=17.0, height=48.0, max_w=hero.width() - 80, icon="bolt")

        f_big = _fit_font(f"{big_num}", hero.width() - 80, 120.0, 60.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(hero.left() + 40, hero.top() + 452, hero.width() - 80, 140),
                   int(Qt.AlignmentFlag.AlignCenter), big_num)

        p.setFont(_font_mono(21.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        sub_tok = f"TOTAL TOKENS · AVG {human(avg_day)}/DAY"
        p.drawText(QRectF(hero.left() + 40, hero.top() + 586, hero.width() - 80, 40),
                   int(Qt.AlignmentFlag.AlignCenter), sub_tok)

        py = hero.top() + 650
        pills_row = []
        if delta is not None:
            pills_row.append((delta[0], delta[1]))
        if rate is not None:
            pills_row.append((f"{round(rate * 100)}% cache hit", CYAN))
        elif full.output > 0:
            pills_row.append((f"Wrote {human(shown.output)}", c3))
        if pills_row:
            fm_p = QFontMetricsF(_font_mono(17.0, QFont.Weight.Bold))
            widths_p = [min(420.0, fm_p.horizontalAdvance(t_) + 44.0) for t_, _ in pills_row]
            px = w / 2.0 - (sum(widths_p) + 14.0 * (len(widths_p) - 1)) / 2.0
            for (ptxt, pcol), pw_ in zip(pills_row, widths_p):
                _draw_pill(p, px, py, ptxt, pcol, _alpha(pcol, 34), _alpha(pcol, 160),
                           pt=17.0, height=48.0, max_w=420.0)
                px += pw_ + 14.0

        _draw_token_anatomy(p, QRectF(hero.left() + 48, hero.top() + 748, hero.width() - 96, 22),
                            full, progress=progress, legend_pt=16.0)

        chart_card = QRectF(46, 1020, w - 92, 774)
        _draw_card(p, chart_card, radius=28.0)
        p.setFont(_font_mono(18.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(84, 1070), chart_title)
        if full.peak is not None:
            p.setPen(c1)
            p.drawText(QRectF(84, 1044, chart_card.width() - 76, 36),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"PEAK {full.peak[0].strftime('%d %b').upper()} · {human(full.peak[1])}")
        _draw_power_bars(p, chart_card.adjusted(40, 82, -40, -30), series_vals, series_labels,
                         c2, c1, progress=progress, t=t, label_pt=16.5, show_crown=show_crown)


# --- Slide 3: TIME — 24-Hour Chronotype Radar Dial ------------------------------------------------


def _draw_radial_clock(p: QPainter, cx: float, cy: float, outer_r: float, hours: list[float],
                       c1: QColor, c2: QColor, c3: QColor, *, progress: float, t: float,
                       label_pt: float = 11.5) -> None:
    """24-hour glowing circular chronotype dial (00 at top, clockwise)."""
    inner_r = outer_r * 0.36
    top_v = max(hours) if any(hours) else 1.0
    peak_h = max(range(24), key=lambda h: hours[h]) if any(hours) else None

    # Guide rings
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    for frac, alpha in ((0.36, 48), (0.64, 24), (0.92, 34)):
        p.setPen(QPen(_alpha(c1, alpha), 1.3))
        rr = outer_r * frac
        p.drawEllipse(QPointF(cx, cy), rr, rr)

    # 24 radial petal bars
    for hr in range(24):
        ang = math.radians(-90.0 + hr * 15.0)
        wave = _clamp01((progress * 1.4 - (hr / 24.0) * 0.35) / 0.65) if progress < 1.0 else 1.0
        val = hours[hr] if hr < len(hours) else 0.0
        frac = (val / top_v) * wrapped.ease(wave) if top_v > 0 else 0.0
        bar_len = (outer_r * 0.90 - inner_r) * max(0.06, frac) if val > 0 else 4.0
        is_peak = hr == peak_h and val > 0
        is_night = hr in wrapped.NIGHT
        col = AMBER if is_peak else (c3 if is_night else c1)
        x0, y0 = cx + math.cos(ang) * inner_r, cy + math.sin(ang) * inner_r
        x1, y1 = cx + math.cos(ang) * (inner_r + bar_len), cy + math.sin(ang) * (inner_r + bar_len)

        pen_w = max(5.0, outer_r * (0.075 if is_peak else 0.055))
        if is_peak:
            p.setPen(QPen(_alpha(col, 90), pen_w + 6.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        p.setPen(QPen(_alpha(col, 245 if val > 0 else 45), pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))

    # Sweeping subtle radar hand
    sweep_a = math.radians(-90.0 + ((t * 28.0) % 360.0))
    p.setPen(QPen(_alpha(TEXT_BRIGHT, 55), 1.6))
    p.drawLine(QPointF(cx, cy), QPointF(cx + math.cos(sweep_a) * outer_r * 0.90, cy + math.sin(sweep_a) * outer_r * 0.90))

    # Center hub with peak hour callout
    p.setPen(QPen(_alpha(c1, 140), 1.6))
    p.setBrush(QColor(11, 13, 22, 242))
    p.drawEllipse(QPointF(cx, cy), inner_r * 0.88, inner_r * 0.88)
    p.setFont(_font_mono(label_pt * 1.45, QFont.Weight.Black))
    p.setPen(TEXT_BRIGHT)
    mid_txt = f"{peak_h:02d}:00" if peak_h is not None else "--:--"
    p.drawText(QRectF(cx - inner_r, cy - inner_r * 0.55, inner_r * 2, inner_r * 0.7),
               int(Qt.AlignmentFlag.AlignCenter), mid_txt)
    p.setFont(_font_mono(label_pt * 0.82, QFont.Weight.Bold))
    p.setPen(AMBER)
    p.drawText(QRectF(cx - inner_r, cy + inner_r * 0.08, inner_r * 2, inner_r * 0.45),
               int(Qt.AlignmentFlag.AlignCenter), "PEAK")

    # Cardinal 24h clock labels (00, 06, 12, 18)
    p.setFont(_font_mono(label_pt, QFont.Weight.Bold))
    p.setPen(TEXT_MUTED)
    lbl_r = outer_r * 1.07
    for hr, txt in ((0, "00"), (6, "06"), (12, "12"), (18, "18")):
        a = math.radians(-90.0 + hr * 15.0)
        lx, ly = cx + math.cos(a) * lbl_r, cy + math.sin(a) * lbl_r
        p.drawText(QRectF(lx - 26, ly - 14, 52, 28), int(Qt.AlignmentFlag.AlignCenter), txt)
    p.restore()


def _draw_time_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                     accent: Colour, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("time", accent)
    persona_name, _ = wrapped.persona(full)
    chrono_badge, chrono_line, is_night = _chronotype(full.hours)
    delta = _delta_pill(full.seconds, full.before_seconds)
    avg_s = full.seconds / max(1, full.days_worked)
    consistency = round(full.days_worked / max(1, full.days) * 100)
    busiest = (f"{wrapped.WEEKDAYS[full.busiest[0]].capitalize()} · {duration(full.busiest[1])}"
               if full.busiest else f"{full.days_worked} active days")
    wd_labels = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
    wd_vals = [v / 3600.0 for v in full.weekdays]

    if wide:
        left_card = QRectF(42, 68, 536, h - 116)
        right_card = QRectF(598, 68, w - 640, h - 116)
        _draw_card(p, left_card, c1, radius=24.0, stripe_col=c1, stripe_h=5.0)
        _draw_card(p, right_card, c3, radius=24.0, stripe_col=c3, stripe_h=5.0)

        p.setFont(_font_mono(12.0, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(left_card.left() + 28, left_card.top() + 36), "24-HOUR CHRONOTYPE DIAL")
        _draw_radial_clock(p, left_card.center().x(), left_card.top() + 226, 158.0,
                           full.hours, c1, c2, c3, progress=progress, t=t, label_pt=11.5)

        p.setFont(_font_mono(10.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(left_card.left() + 28, left_card.bottom() - 122), "WEEKDAY RHYTHM")
        _draw_power_bars(p, QRectF(left_card.left() + 28, left_card.bottom() - 112, left_card.width() - 56, 96),
                         wd_vals, wd_labels, c3, c1, progress=progress, t=t, label_pt=10.0, show_crown=False)

        # Right card: Chronotype badge, delta pill, huge time figure, Bit, 4 metric rows
        rx = right_card.left() + 34
        rw = right_card.width() - 68
        bw = _draw_pill(p, rx, right_card.top() + 30, chrono_badge, INK_DARK, c1, c1,
                        pt=11.5, height=32.0, icon="moon" if is_night else "sun")
        if delta is not None:
            _draw_pill(p, rx + bw + 10.0, right_card.top() + 30, delta[0], delta[1],
                       _alpha(delta[1], 32), _alpha(delta[1], 145), pt=10.5, height=32.0, max_w=rw - bw - 10.0)

        f_big = _fit_font(duration(shown.seconds), rw - 170, 70.0, 40.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(rx, right_card.top() + 148), duration(shown.seconds))

        p.setFont(_font_sans(15.5, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(rx, right_card.top() + 166, rw - 178, 66),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap), chrono_line)

        _draw_hidpi_bit(p, right_card.right() - 102, right_card.top() + 144, 84, "time", persona_name,
                        accent, c1, t=t, progress=progress, night=is_night)

        # 2x2 crisp metric cards at bottom of right card
        tiles = [
            ("ACTIVE DAYS", f"{full.days_worked}/{full.days} ({consistency}%)", c1),
            ("DAILY PACE", f"{duration(avg_s)} / day", c2),
            ("BUSIEST DAY", busiest, AMBER),
            ("STREAK · LONGEST",
             f"{full.best_streak}d streak · {duration(full.longest)}" if full.best_streak >= 2 else
             f"{duration(full.longest)} longest" if full.longest > 0 else "—", VIOLET),
        ]
        tw_ = (rw - 14.0) / 2.0
        for idx, (lbl, val, col) in enumerate(tiles):
            tr = QRectF(rx + (idx % 2) * (tw_ + 14.0), right_card.top() + 266 + (idx // 2) * 124.0, tw_, 108.0)
            _draw_card(p, tr, radius=14.0, fill=CARD_SUB_BG, stripe_col=col, stripe_h=3.5)
            p.setFont(_font_mono(10.5, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QPointF(tr.left() + 16, tr.top() + 30), lbl)
            f_val = _fit_font(val, tw_ - 30, 22.0, 14.0, QFont.Weight.Bold)
            p.setFont(f_val)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QRectF(tr.left() + 16, tr.top() + 44, tw_ - 30, 52),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       _elide(val, f_val, tw_ - 30))
    else:
        top_card = QRectF(46, 124, w - 92, 650)
        dial_card = QRectF(46, 800, w - 92, 996)
        _draw_card(p, top_card, c1, radius=28.0, stripe_col=c1, stripe_h=7.0)
        _draw_card(p, dial_card, c3, radius=28.0, stripe_col=c3, stripe_h=7.0)

        _draw_hidpi_bit(p, w / 2.0, top_card.top() + 172, 134, "time", persona_name, accent, c1,
                        t=t, progress=progress, night=is_night)
        bw = QFontMetricsF(_font_mono(17.5, QFont.Weight.Bold)).horizontalAdvance(chrono_badge) + 74.0
        _draw_pill(p, w / 2.0 - bw / 2.0, top_card.top() + 330, chrono_badge, INK_DARK, c1, c1,
                   pt=17.5, height=46.0, icon="moon" if is_night else "sun")

        f_big = _fit_font(duration(shown.seconds), top_card.width() - 80, 100.0, 54.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(top_card.left() + 40, top_card.top() + 390, top_card.width() - 80, 118),
                   int(Qt.AlignmentFlag.AlignCenter), duration(shown.seconds))

        p.setFont(_font_sans(22.0, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(top_card.left() + 48, top_card.top() + 514, top_card.width() - 96, 56),
                   int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), chrono_line)

        if delta is not None:
            dw = QFontMetricsF(_font_mono(16.0, QFont.Weight.Bold)).horizontalAdvance(delta[0]) + 48.0
            _draw_pill(p, w / 2.0 - dw / 2.0, top_card.top() + 578, delta[0], delta[1],
                       _alpha(delta[1], 32), _alpha(delta[1], 145), pt=16.0, height=42.0)

        p.setFont(_font_mono(18.5, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QRectF(dial_card.left(), dial_card.top() + 30, dial_card.width(), 40),
                   int(Qt.AlignmentFlag.AlignCenter), "24-HOUR CHRONOTYPE DIAL")
        _draw_radial_clock(p, dial_card.center().x(), dial_card.top() + 370, 266.0,
                           full.hours, c1, c2, c3, progress=progress, t=t, label_pt=17.0)

        p.setFont(_font_mono(16.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(dial_card.left() + 56, dial_card.bottom() - 282), "WEEKDAY RHYTHM")
        _draw_power_bars(p, QRectF(dial_card.left() + 56, dial_card.bottom() - 266, dial_card.width() - 112, 160),
                         wd_vals, wd_labels, c3, c1, progress=progress, t=t, label_pt=15.0, show_crown=False)

        p.setFont(_font_mono(17.5, QFont.Weight.Bold))
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(dial_card.left() + 40, dial_card.bottom() - 88, dial_card.width() - 80, 62),
                   int(Qt.AlignmentFlag.AlignCenter),
                   f"{full.days_worked}/{full.days} days ({consistency}%) · Busiest: {busiest}")


# --- Slide 4: SESSIONS — Multitasking Orbit Constellation -----------------------------------------


def _draw_orbit_constellation(p: QPainter, cx: float, cy: float, max_r: float, at_once: int,
                              c1: QColor, c2: QColor, c3: QColor, *, progress: float, t: float) -> None:
    """Glowing Canvas-Space-style orbital diagram showing peak parallel sessions."""
    n_orbits = max(1, min(6, at_once))
    p.save()
    # Ambient core glow
    g = QRadialGradient(QPointF(cx, cy), max_r * 0.65)
    g.setColorAt(0.0, _alpha(c1, 90))
    g.setColorAt(1.0, _alpha(c1, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(QPointF(cx, cy), max_r * 0.65, max_r * 0.65)

    # Orbit rings + glowing parallel session nodes
    ring_colors = (c1, c2, c3, CYAN, AMBER, GREEN)
    for idx in range(n_orbits):
        ring_r = max_r * (0.34 + 0.62 * (idx / max(1, n_orbits - 1))) if n_orbits > 1 else max_r * 0.56
        col = ring_colors[idx % len(ring_colors)]
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(_alpha(col, 72), 1.6, Qt.PenStyle.DashLine))
        p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        speed = (0.65 - idx * 0.08) * (1 if idx % 2 == 0 else -1)
        ang = idx * 1.35 + t * speed
        nx = cx + math.cos(ang) * ring_r * wrapped.ease(progress)
        ny = cy + math.sin(ang) * ring_r * wrapped.ease(progress)

        # Glowing spoke to center
        p.setPen(QPen(_alpha(col, 110), 1.6))
        p.drawLine(QPointF(cx, cy), QPointF(nx, ny))

        # Bioluminescent planet node
        nr = max(8.0, max_r * 0.075)
        ng = QRadialGradient(QPointF(nx, ny), nr * 2.6)
        ng.setColorAt(0.0, _alpha(col, 170))
        ng.setColorAt(1.0, _alpha(col, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ng)
        p.drawEllipse(QPointF(nx, ny), nr * 2.6, nr * 2.6)

        cg = QRadialGradient(QPointF(nx, ny), nr)
        cg.setColorAt(0.0, TEXT_BRIGHT)
        cg.setColorAt(0.55, col)
        cg.setColorAt(1.0, _alpha(col, 210))
        p.setBrush(cg)
        p.drawEllipse(QPointF(nx, ny), nr, nr)

    # Central YOU nucleus
    cr = max(14.0, max_r * 0.12)
    p.setBrush(QColor("#141724"))
    p.setPen(QPen(TEXT_BRIGHT, 2.6))
    p.drawEllipse(QPointF(cx, cy), cr, cr)
    p.setBrush(TEXT_BRIGHT)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(cx, cy), cr * 0.42, cr * 0.42)
    p.restore()


def _session_pulse_series(full: wrapped.Week) -> tuple[list[float], list[str]]:
    n = len(full.day_sessions)
    if n <= 7:
        return [float(v) for v in full.day_sessions], [(full.first + timedelta(days=i)).strftime("%a")[:2] for i in range(n)]
    if n <= 31:
        vals = [float(v) for v in full.day_sessions[-14:]]
        start = full.last - timedelta(days=max(0, len(vals) - 1))
        return vals, [str((start + timedelta(days=i)).day) if i % 3 == 0 or i == len(vals) - 1 else ""
                      for i in range(len(vals))]
    months: dict[tuple[int, int], int] = {}
    for k, val in enumerate(full.day_sessions):
        d = full.first + timedelta(days=k)
        months[(d.year, d.month)] = max(months.get((d.year, d.month), 0), val)
    items = list(months.items())[-12:]
    return [float(v) for _, v in items], [wrapped.MONTHS[m - 1] for (_, m), _ in items]


def _draw_sessions_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                         accent: Colour, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("sessions", accent)
    persona_name, _ = wrapped.persona(full)
    delta = _delta_pill(full.sessions, full.before_sessions)
    longest = duration(full.longest) if full.longest > 0 else "—"
    avg_dur = duration(full.avg_session) if full.avg_session > 0 else "—"
    reopened = (f"{full.brought_back} back ({full.carried_on} auto)" if full.carried_on
                else f"{full.brought_back} resumed" if full.brought_back > 0
                else f"{full.projects} active projects")
    multi_pct = round(full.parallel_seconds / full.seconds * 100) if full.seconds > 0 and full.parallel_seconds > 0 else 0
    pulse_vals, pulse_labels = _session_pulse_series(full)

    if wide:
        left_card = QRectF(42, 68, 592, h - 116)
        right_card = QRectF(654, 68, w - 696, h - 116)
        _draw_card(p, left_card, c1, radius=24.0, stripe_col=c1, stripe_h=5.0)
        _draw_card(p, right_card, c2, radius=24.0, stripe_col=c2, stripe_h=5.0)

        lx = left_card.left() + 34
        pw = _draw_pill(p, lx, left_card.top() + 30, f"UP TO {full.at_once} AT ONCE",
                        INK_DARK, c1, c1, pt=11.5, height=32.0, icon="layers")
        if delta is not None:
            _draw_pill(p, lx + pw + 10.0, left_card.top() + 30, delta[0], delta[1],
                       _alpha(delta[1], 32), _alpha(delta[1], 145), pt=10.5, height=32.0,
                       max_w=left_card.width() - 68 - pw - 10)

        f_big = _fit_font(f"{shown.sessions} SESSIONS", 354.0, 68.0, 40.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(lx, left_card.top() + 148), f"{shown.sessions} SESSIONS")

        p.setFont(_font_sans(15.0, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        depth_txt = (f"{full.turns:,} turns · avg {avg_dur}/session" if full.turns
                     else f"{full.projects} {'project' if full.projects == 1 else 'projects'}")
        p.drawText(QRectF(lx, left_card.top() + 166, left_card.width() - 246, 54),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap), depth_txt)

        _draw_hidpi_bit(p, left_card.right() - 102, left_card.top() + 144, 84, "sessions", persona_name,
                        accent, c1, t=t, progress=progress)

        # 2x2 highlight cards with deeper metrics
        team_lbl = f"{full.teams_used} {'team' if full.teams_used == 1 else 'teams'}"
        tiles = [
            ("PEAK PARALLEL", f"{full.at_once} at once" + (f" ({multi_pct}%)" if multi_pct else ""), c2),
            ("LONGEST · DEEP", f"{longest} · {full.deep_sessions} deep" if full.deep_sessions else longest, AMBER),
            ("PROJECTS" + (" · TEAMS" if full.teams_used else ""),
             f"{full.projects} proj · {team_lbl}" if full.teams_used else str(full.projects), c3),
            ("BROUGHT BACK", reopened if full.brought_back else "Fresh runs", GREEN),
        ]
        tw = (left_card.width() - 84) / 2.0
        for idx, (lbl, val, col) in enumerate(tiles):
            tr = QRectF(lx + (idx % 2) * (tw + 16), left_card.top() + 264 + (idx // 2) * 124, tw, 108)
            _draw_card(p, tr, radius=16.0, fill=CARD_SUB_BG, stripe_col=col, stripe_h=3.5)
            p.setFont(_font_mono(10.5, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QPointF(tr.left() + 16, tr.top() + 30), lbl)
            f_v = _fit_font(val, tw - 32, 26.0, 15.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QRectF(tr.left() + 16, tr.top() + 46, tw - 32, 50),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       _elide(val, f_v, tw - 32))

        # Right card: Orbit Constellation + Daily Sessions Pulse strip
        p.setFont(_font_mono(12.0, QFont.Weight.Bold))
        p.setPen(c2)
        p.drawText(QRectF(right_card.left(), right_card.top() + 24, right_card.width(), 28),
                   int(Qt.AlignmentFlag.AlignCenter), "PARALLEL ORBIT CONSTELLATION")
        orbit_count = full.at_once if full.at_once >= 2 else max(1, min(4, full.projects))
        _draw_orbit_constellation(p, right_card.center().x(), right_card.top() + 228, 156.0,
                                  orbit_count, c1, c2, c3, progress=progress, t=t)

        p.setFont(_font_mono(10.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(right_card.left() + 28, right_card.bottom() - 122), "SESSIONS PULSE")
        _draw_power_bars(p, QRectF(right_card.left() + 28, right_card.bottom() - 110, right_card.width() - 56, 94),
                         pulse_vals, pulse_labels, c1, c2, progress=progress, t=t, label_pt=10.0, show_crown=False)
    else:
        hero = QRectF(46, 124, w - 92, 720)
        orbit_card = QRectF(46, 870, w - 92, 926)
        _draw_card(p, hero, c1, radius=28.0, stripe_col=c1, stripe_h=7.0)
        _draw_card(p, orbit_card, c2, radius=28.0, stripe_col=c2, stripe_h=7.0)

        _draw_hidpi_bit(p, w / 2.0, hero.top() + 178, 142, "sessions", persona_name, accent, c1, t=t, progress=progress)

        f_big = _fit_font(f"{shown.sessions} SESSIONS", hero.width() - 80, 92.0, 50.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(hero.left() + 40, hero.top() + 344, hero.width() - 80, 114),
                   int(Qt.AlignmentFlag.AlignCenter), f"{shown.sessions} SESSIONS")

        badge_txt = f"UP TO {full.at_once} AT ONCE · LONGEST {longest}"
        bw = min(hero.width() - 80, QFontMetricsF(_font_mono(17.0, QFont.Weight.Bold)).horizontalAdvance(badge_txt) + 74)
        _draw_pill(p, w / 2.0 - bw / 2.0, hero.top() + 478, badge_txt, INK_DARK, c1, c1,
                   pt=17.0, height=48.0, max_w=hero.width() - 80, icon="layers")

        p.setFont(_font_sans(21.0, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(hero.left() + 48, hero.top() + 550, hero.width() - 96, 52),
                   int(Qt.AlignmentFlag.AlignCenter),
                   f"{full.turns:,} turns · avg {avg_dur}/session · {reopened}")

        if delta is not None:
            dw = QFontMetricsF(_font_mono(16.0, QFont.Weight.Bold)).horizontalAdvance(delta[0]) + 48.0
            _draw_pill(p, w / 2.0 - dw / 2.0, hero.top() + 616, delta[0], delta[1],
                       _alpha(delta[1], 32), _alpha(delta[1], 145), pt=16.0, height=42.0)

        p.setFont(_font_mono(18.5, QFont.Weight.Bold))
        p.setPen(c2)
        p.drawText(QRectF(orbit_card.left(), orbit_card.top() + 32, orbit_card.width(), 40),
                   int(Qt.AlignmentFlag.AlignCenter), "PARALLEL ORBIT CONSTELLATION")
        orbit_count = full.at_once if full.at_once >= 2 else max(1, min(4, full.projects))
        _draw_orbit_constellation(p, orbit_card.center().x(), orbit_card.top() + 348, 250.0,
                                  orbit_count, c1, c2, c3, progress=progress, t=t)

        p.setFont(_font_mono(16.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(orbit_card.left() + 56, orbit_card.bottom() - 250), "SESSIONS PULSE")
        _draw_power_bars(p, QRectF(orbit_card.left() + 56, orbit_card.bottom() - 232, orbit_card.width() - 112, 180),
                         pulse_vals, pulse_labels, c1, c2, progress=progress, t=t, label_pt=15.0, show_crown=False)


# --- Slide 5: TOOLS — RPG Builder Skill Sheet -----------------------------------------------------


def _draw_tools_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                      accent: Colour, names: bool, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("tools", accent)
    persona_name, _ = wrapped.persona(full)
    top_tool_name = full.tool[0] if full.tool else "Claude"
    rpg_title, rpg_sub = _rpg_class(top_tool_name)
    tools_list = list(full.top_tools[:5]) or ([full.tool] if full.tool else [])
    max_calls = max((cnt for _, cnt in tools_list), default=1)
    total_tool_calls = sum(cnt for _, cnt in tools_list) or full.calls or 1
    bar_cols = (c1, c2, c3, VIOLET, PINK)

    if wide:
        left_card = QRectF(42, 68, 444, h - 116)
        right_card = QRectF(506, 68, w - 548, h - 116)
        _draw_card(p, left_card, c1, radius=24.0, stripe_col=c1, stripe_h=5.0)
        _draw_card(p, right_card, c2, radius=24.0, stripe_col=c2, stripe_h=5.0)

        # Left RPG character sheet card
        _draw_pill(p, left_card.left() + 28, left_card.top() + 30, "RPG CLASS", INK_DARK, c1, c1,
                   pt=11.5, height=32.0, icon="sword")
        _draw_hidpi_bit(p, left_card.center().x(), left_card.top() + 190, 112, "tools", persona_name,
                        accent, c1, t=t, progress=progress)

        f_cls = _fit_font(rpg_title, left_card.width() - 56, 32.0, 22.0, QFont.Weight.Black)
        p.setFont(f_cls)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(left_card.left() + 28, left_card.top() + 322, left_card.width() - 56, 48),
                   int(Qt.AlignmentFlag.AlignCenter), rpg_title)

        p.setFont(_font_sans(14.5, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(left_card.left() + 30, left_card.top() + 372, left_card.width() - 60, 52),
                   int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), rpg_sub)

        # File extensions pills if present
        if full.top_extensions:
            ex = left_card.left() + 28
            ey = left_card.top() + 434
            for ext, cnt in full.top_extensions[:3]:
                txt = f"{ext} {cnt}"
                if ex + 100 > left_card.right() - 24:
                    break
                pw = _draw_pill(p, ex, ey, txt, TEXT_BRIGHT, _alpha(c2, 30), _alpha(c2, 130),
                                pt=10.5, height=28.0, max_w=132.0)
                ex += pw + 8.0

        stat_txt = f"{full.calls:,} calls · {full.files:,} files edited"
        if names and full.top_project is not None:
            stat_txt = f"Top project: {full.top_project[0]} ({round(full.top_project[1] * 100)}%)"
        p.setFont(_font_mono(11.5, QFont.Weight.Bold))
        p.setPen(c3)
        p.drawText(QRectF(left_card.left() + 24, left_card.bottom() - 56, left_card.width() - 48, 32),
                   int(Qt.AlignmentFlag.AlignCenter),
                   _elide(stat_txt, _font_mono(11.5, QFont.Weight.Bold), left_card.width() - 48))

        # Right card: Top 5 XP Skill Bars + Model Affinity Power Bar
        rx = right_card.left() + 32
        rw = right_card.width() - 64
        p.setFont(_font_mono(12.0, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(rx, right_card.top() + 36), "TOP TOOL XP BARS")

        sy = right_card.top() + 56
        for idx, (tname, cnt) in enumerate(tools_list):
            col = bar_cols[idx % len(bar_cols)]
            wave = _clamp01((progress * 1.4 - idx * 0.10) / 0.6) if progress < 1.0 else 1.0
            frac = (cnt / max(1, max_calls)) * wrapped.ease(wave)
            share_pct = round(cnt / total_tool_calls * 100)
            p.setFont(_font_mono(12.0, QFont.Weight.Bold))
            p.setPen(TEXT_BRIGHT)
            p.drawText(QPointF(rx, sy + 15), _elide(tname, _font_mono(12.0, QFont.Weight.Bold), rw - 120))
            p.setPen(col)
            p.drawText(QRectF(rx, sy, rw, 20), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"{cnt:,}× · {share_pct}%")
            track = QRectF(rx, sy + 24, rw, 14)
            bar_r = track.height() / 2.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 18))
            p.drawRoundedRect(track, bar_r, bar_r)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(rx, sy + 24, max(12.0, rw * frac), 14), bar_r, bar_r)
            sy += 56

        # Model Affinity stacked bar
        my = right_card.bottom() - 114
        p.setFont(_font_mono(12.0, QFont.Weight.Bold))
        p.setPen(c2)
        p.drawText(QPointF(rx, my), "MODEL AFFINITY")
        _draw_model_bar(p, QRectF(rx, my + 14, rw, 24), full.models, progress=progress, legend_pt=11.5)
    else:
        top_card = QRectF(46, 124, w - 92, 620)
        skill_card = QRectF(46, 774, w - 92, 1020)
        _draw_card(p, top_card, c1, radius=28.0, stripe_col=c1, stripe_h=7.0)
        _draw_card(p, skill_card, c2, radius=28.0, stripe_col=c2, stripe_h=7.0)

        _draw_hidpi_bit(p, w / 2.0, top_card.top() + 184, 146, "tools", persona_name, accent, c1, t=t, progress=progress)

        bw = QFontMetricsF(_font_mono(17.5, QFont.Weight.Bold)).horizontalAdvance("RPG BUILDER CLASS") + 74
        _draw_pill(p, w / 2.0 - bw / 2.0, top_card.top() + 356, "RPG BUILDER CLASS", INK_DARK, c1, c1,
                   pt=17.5, height=46.0, icon="sword")

        f_cls = _fit_font(rpg_title, top_card.width() - 80, 68.0, 38.0, QFont.Weight.Black)
        p.setFont(f_cls)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(top_card.left() + 40, top_card.top() + 420, top_card.width() - 80, 96),
                   int(Qt.AlignmentFlag.AlignCenter), rpg_title)

        p.setFont(_font_sans(23.0, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(top_card.left() + 48, top_card.top() + 528, top_card.width() - 96, 68),
                   int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), rpg_sub)

        rx = skill_card.left() + 48
        rw = skill_card.width() - 96
        p.setFont(_font_mono(19.0, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(rx, skill_card.top() + 56), "TOP TOOL XP BARS")

        sy = skill_card.top() + 98
        for idx, (tname, cnt) in enumerate(tools_list):
            col = bar_cols[idx % len(bar_cols)]
            wave = _clamp01((progress * 1.4 - idx * 0.10) / 0.6) if progress < 1.0 else 1.0
            frac = (cnt / max(1, max_calls)) * wrapped.ease(wave)
            share_pct = round(cnt / total_tool_calls * 100)
            p.setFont(_font_mono(19.0, QFont.Weight.Bold))
            p.setPen(TEXT_BRIGHT)
            p.drawText(QPointF(rx, sy + 24), _elide(tname, _font_mono(19.0, QFont.Weight.Bold), rw - 170))
            p.setPen(col)
            p.drawText(QRectF(rx, sy, rw, 32), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"{cnt:,}× · {share_pct}%")
            bar_r = 24.0 / 2.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 18))
            p.drawRoundedRect(QRectF(rx, sy + 40, rw, 24), bar_r, bar_r)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(rx, sy + 40, max(20.0, rw * frac), 24), bar_r, bar_r)
            sy += 106

        my = skill_card.bottom() - 220
        p.setFont(_font_mono(19.0, QFont.Weight.Bold))
        p.setPen(c2)
        p.drawText(QPointF(rx, my), "MODEL AFFINITY")
        _draw_model_bar(p, QRectF(rx, my + 28, rw, 38), full.models, progress=progress, legend_pt=17.5)


def _draw_model_bar(p: QPainter, rect: QRectF, models: list[tuple[str, float]], *,
                    progress: float, legend_pt: float) -> None:
    cols = (VIOLET, CYAN, AMBER, PINK, GREEN)
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 16))
    p.drawRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0)

    if not models:
        p.setFont(_font_mono(legend_pt))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(rect.left(), rect.bottom() + legend_pt * 1.8), "No model breakdown yet")
        p.restore()
        return

    clip = QPainterPath()
    clip.addRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0)
    p.setClipPath(clip)
    x = rect.left()
    total_w = rect.width() * wrapped.ease(progress)
    for idx, (_fam, share) in enumerate(models[:5]):
        sw = max(4.0, total_w * max(0.0, share))
        p.setBrush(cols[idx % len(cols)])
        p.drawRect(QRectF(x, rect.top(), sw, rect.height()))
        x += sw
    p.setClipping(False)

    # Crisp model legend underneath
    lx = rect.left()
    ly = rect.bottom() + legend_pt * 1.7 + 4.0
    f = _font_mono(legend_pt, QFont.Weight.Bold)
    fm = QFontMetricsF(f)
    p.setFont(f)
    for idx, (fam, share) in enumerate(models[:4]):
        col = cols[idx % len(cols)]
        txt = f"{fam.capitalize()} {round(share * 100)}%"
        tw = fm.horizontalAdvance(txt)
        if lx + tw + 24 > rect.right():
            break
        p.setBrush(col)
        p.drawEllipse(QPointF(lx + 5, ly - legend_pt * 0.35), 4.5, 4.5)
        p.setPen(TEXT_BODY)
        p.drawText(QPointF(lx + 15, ly), txt)
        lx += tw + 30
    p.restore()


# --- Slide 6: PROJECTS — Workspace, File Types & Multi-CLI Mix -------------------------------------


def _cli_label(cli_id: str) -> str:
    return {"claude": "Claude Code", "codex": "Codex", "agy": "Antigravity"}.get(cli_id, cli_id.capitalize())


def _draw_projects_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                         accent: Colour, names: bool, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("projects", accent)
    persona_name, _ = wrapped.persona(full)
    projects = list(full.top_projects[:5])
    max_tok = max((tok for _, _, tok in projects), default=1) or 1
    cli_rows = list(full.clis[:3])
    cli_total = sum(tok for _, tok, _, _ in cli_rows) or 1
    bar_cols = (c1, c2, c3, AMBER, PINK)
    privacy_txt = "NAMES SHOWN · n" if names else "PRIVACY MODE · press n"

    if wide:
        left_card = QRectF(42, 68, 434, h - 116)
        right_card = QRectF(496, 68, w - 538, h - 116)
        _draw_card(p, left_card, c1, radius=24.0, stripe_col=c1, stripe_h=5.0)
        _draw_card(p, right_card, c2, radius=24.0, stripe_col=c2, stripe_h=5.0)

        lx = left_card.left() + 30
        _draw_pill(p, lx, left_card.top() + 30, "WORKSPACE & STACK", INK_DARK, c1, c1,
                   pt=11.5, height=32.0, icon="layers")
        _draw_hidpi_bit(p, left_card.center().x(), left_card.top() + 178, 96, "projects", persona_name,
                        accent, c1, t=t, progress=progress)

        f_big = _fit_font(f"{shown.projects} PROJECTS", left_card.width() - 60, 44.0, 26.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(lx, left_card.top() + 286, left_card.width() - 60, 56),
                   int(Qt.AlignmentFlag.AlignCenter), f"{shown.projects} PROJECTS")

        team_txt = f" · {full.teams_used} {'team' if full.teams_used == 1 else 'teams'}" if full.teams_used else ""
        p.setFont(_font_sans(14.5, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(lx, left_card.top() + 344, left_card.width() - 60, 32),
                   int(Qt.AlignmentFlag.AlignCenter),
                   f"{full.files:,} files edited{team_txt}")

        # Multi-CLI Mix breakdown at bottom of left card
        p.setFont(_font_mono(11.0, QFont.Weight.Bold))
        p.setPen(c2)
        p.drawText(QPointF(lx, left_card.top() + 408), "CLI MIX")
        cy = left_card.top() + 426
        if not cli_rows:
            p.setFont(_font_mono(11.5))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(lx, cy + 20), "No active CLI sessions yet")
        else:
            for idx, (cid, tok, sess, _sec) in enumerate(cli_rows):
                col = bar_cols[idx % len(bar_cols)]
                pct = round(tok / cli_total * 100) if cli_total else round(100 / len(cli_rows))
                p.setFont(_font_mono(11.5, QFont.Weight.Bold))
                p.setPen(TEXT_BRIGHT)
                p.drawText(QPointF(lx, cy + 16), f"{_cli_label(cid)} ({sess})")
                p.setPen(col)
                p.drawText(QRectF(lx, cy, left_card.width() - 60, 20),
                           int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), f"{pct}%")
                mix_r = 10.0 / 2.0
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 16))
                p.drawRoundedRect(QRectF(lx, cy + 24, left_card.width() - 60, 10), mix_r, mix_r)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(lx, cy + 24, max(8.0, (left_card.width() - 60) * (pct / 100.0) * wrapped.ease(progress)), 10),
                                  mix_r, mix_r)
                cy += 44

        # Right card: Top Projects + File Types
        rx = right_card.left() + 32
        rw = right_card.width() - 64
        p.setFont(_font_mono(12.0, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(rx, right_card.top() + 40), "TOP PROJECTS BY TOKENS")
        fm_p = QFontMetricsF(_font_mono(10.5, QFont.Weight.Bold))
        pw_priv = min(240.0, fm_p.horizontalAdvance(privacy_txt) + 32.0)
        _draw_pill(p, right_card.right() - 32 - pw_priv, right_card.top() + 20, privacy_txt,
                   c1 if names else TEXT_MUTED, _alpha(c1 if names else TEXT_MUTED, 26),
                   _alpha(c1 if names else TEXT_MUTED, 120), pt=10.5, height=28.0, max_w=240.0)

        py = right_card.top() + 68
        if not projects:
            p.setFont(_font_sans(17.0))
            p.setPen(TEXT_MUTED)
            p.drawText(QRectF(rx, py + 60, rw, 60), int(Qt.AlignmentFlag.AlignCenter), "No project activity in this window")
        else:
            for idx, (pname, share, tok) in enumerate(projects):
                col = bar_cols[idx % len(bar_cols)]
                label = pname if names else f"Project #{idx + 1}"
                wave = _clamp01((progress * 1.4 - idx * 0.10) / 0.6) if progress < 1.0 else 1.0
                frac = (tok / max_tok) * wrapped.ease(wave)
                p.setFont(_font_mono(13.0, QFont.Weight.Bold))
                p.setPen(TEXT_BRIGHT)
                p.drawText(QPointF(rx, py + 16), _elide(label, _font_mono(13.0, QFont.Weight.Bold), rw - 170))
                p.setPen(col)
                p.drawText(QRectF(rx, py, rw, 22), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                           f"{human(tok)} · {round(share * 100)}%")
                proj_r = 15.0 / 2.0
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 18))
                p.drawRoundedRect(QRectF(rx, py + 26, rw, 15), proj_r, proj_r)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(rx, py + 26, max(12.0, rw * frac), 15), proj_r, proj_r)
                py += 60

        # File extensions strip at bottom
        ey = right_card.bottom() - 104
        p.setFont(_font_mono(11.5, QFont.Weight.Bold))
        p.setPen(c3)
        p.drawText(QPointF(rx, ey), "LANGUAGES & FILE TYPES")
        ex = rx
        for idx, (ext, cnt) in enumerate(full.top_extensions[:5]):
            col = bar_cols[idx % len(bar_cols)]
            txt = f"{ext} · {cnt}"
            if ex + 120 > right_card.right() - 28:
                break
            ew = _draw_pill(p, ex, ey + 14, txt, TEXT_BRIGHT, _alpha(col, 32), _alpha(col, 150),
                            pt=11.5, height=34.0, max_w=160.0)
            ex += ew + 10.0
        if not full.top_extensions:
            p.setFont(_font_mono(11.5))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(rx, ey + 34), "No file edits recorded in this window")
    else:
        top_card = QRectF(46, 124, w - 92, 660)
        proj_card = QRectF(46, 810, w - 92, 986)
        _draw_card(p, top_card, c1, radius=28.0, stripe_col=c1, stripe_h=7.0)
        _draw_card(p, proj_card, c2, radius=28.0, stripe_col=c2, stripe_h=7.0)

        _draw_hidpi_bit(p, w / 2.0, top_card.top() + 168, 134, "projects", persona_name, accent, c1, t=t, progress=progress)
        f_big = _fit_font(f"{shown.projects} PROJECTS", top_card.width() - 80, 86.0, 48.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(top_card.left() + 40, top_card.top() + 318, top_card.width() - 80, 108),
                   int(Qt.AlignmentFlag.AlignCenter), f"{shown.projects} PROJECTS")

        team_txt = f" · {full.teams_used} {'team' if full.teams_used == 1 else 'teams'}" if full.teams_used else ""
        p.setFont(_font_sans(22.0, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(top_card.left() + 48, top_card.top() + 432, top_card.width() - 96, 48),
                   int(Qt.AlignmentFlag.AlignCenter),
                   f"{full.files:,} files edited{team_txt}")

        # CLI mix centered pills
        if cli_rows:
            fm_cli = QFontMetricsF(_font_mono(16.5, QFont.Weight.Bold))
            cli_items = []
            for idx, (cid, tok, sess, _sec) in enumerate(cli_rows):
                pct = round(tok / cli_total * 100) if cli_total else round(100 / len(cli_rows))
                txt = f"{_cli_label(cid)} {pct}% ({sess})"
                pw_est = min(320.0, fm_cli.horizontalAdvance(txt) + 48.0 * 0.80)
                cli_items.append((idx, txt, pw_est))
            cx = w / 2.0 - (sum(item[2] for item in cli_items) + 12.0 * (len(cli_items) - 1)) / 2.0
            cy = top_card.top() + 520
            for idx, txt, _ in cli_items:
                col = bar_cols[idx % len(bar_cols)]
                pw = _draw_pill(p, cx, cy, txt, TEXT_BRIGHT, _alpha(col, 38), _alpha(col, 160),
                                pt=16.5, height=48.0, max_w=320.0)
                cx += pw + 12.0

        rx = proj_card.left() + 48
        rw = proj_card.width() - 96
        p.setFont(_font_mono(18.5, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(rx, proj_card.top() + 56), "TOP PROJECTS")
        p.setFont(_font_mono(14.5, QFont.Weight.Bold))
        p.setPen(c1 if names else TEXT_MUTED)
        p.drawText(QRectF(rx, proj_card.top() + 28, rw, 36),
                   int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), privacy_txt)

        py = proj_card.top() + 104
        for idx, (pname, share, tok) in enumerate(projects):
            col = bar_cols[idx % len(bar_cols)]
            label = pname if names else f"Project #{idx + 1}"
            wave = _clamp01((progress * 1.4 - idx * 0.10) / 0.6) if progress < 1.0 else 1.0
            frac = (tok / max_tok) * wrapped.ease(wave)
            p.setFont(_font_mono(19.0, QFont.Weight.Bold))
            p.setPen(TEXT_BRIGHT)
            p.drawText(QPointF(rx, py + 24), _elide(label, _font_mono(19.0, QFont.Weight.Bold), rw - 220))
            p.setPen(col)
            p.drawText(QRectF(rx, py, rw, 32), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"{human(tok)} · {round(share * 100)}%")
            proj_r = 24.0 / 2.0
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 18))
            p.drawRoundedRect(QRectF(rx, py + 42, rw, 24), proj_r, proj_r)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(rx, py + 42, max(20.0, rw * frac), 24), proj_r, proj_r)
            py += 112

        ey = proj_card.bottom() - 180
        p.setFont(_font_mono(18.0, QFont.Weight.Bold))
        p.setPen(c3)
        p.drawText(QPointF(rx, ey), "LANGUAGES & FILE TYPES")
        ex = rx
        for idx, (ext, cnt) in enumerate(full.top_extensions[:4]):
            col = bar_cols[idx % len(bar_cols)]
            ew = _draw_pill(p, ex, ey + 24, f"{ext} · {cnt}", TEXT_BRIGHT,
                            _alpha(col, 34), _alpha(col, 155), pt=17.0, height=48.0, max_w=240.0)
            ex += ew + 14.0


# --- Slide 7: HIGHLIGHTS — Milestones, Cache Efficiency & Weekday Rhythm -------------------------


def _draw_highlights_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                           accent: Colour, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("highlights", accent)
    persona_name, _ = wrapped.persona(full)
    earned = wrapped.milestones(full)
    rate = wrapped.cache_hit_rate(full)
    wd_labels = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
    wd_vals = [v / 3600.0 for v in full.weekdays]
    badge_cols = (c1, CYAN, c2, VIOLET, c3, SKY)

    if wide:
        left_card = QRectF(42, 68, 636, h - 116)
        right_card = QRectF(698, 68, w - 740, h - 116)
        _draw_card(p, left_card, c1, radius=24.0, stripe_col=c1, stripe_h=5.0)
        _draw_card(p, right_card, c2, radius=24.0, stripe_col=c2, stripe_h=5.0)

        lx = left_card.left() + 30
        _draw_pill(p, lx, left_card.top() + 30, f"{len(earned)} MILESTONES UNLOCKED",
                   INK_DARK, c1, c1, pt=11.5, height=32.0, icon="trophy")

        if not earned:
            p.setFont(_font_sans(18.0, QFont.Weight.Medium))
            p.setPen(TEXT_MUTED)
            p.drawText(QRectF(lx, left_card.top() + 180, left_card.width() - 60, 120),
                       int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                       "Run your first sessions in this period to unlock achievements and rhythm milestones.")
        else:
            gw = (left_card.width() - 76) / 2.0
            gh = 128.0
            for idx, (m_title, m_val) in enumerate(earned[:6]):
                col = badge_cols[idx % len(badge_cols)]
                mr = QRectF(lx + (idx % 2) * (gw + 16), left_card.top() + 88 + (idx // 2) * (gh + 14), gw, gh)
                _draw_card(p, mr, radius=16.0, fill=CARD_SUB_BG, stripe_col=col, stripe_h=3.5)
                _draw_badge_icon(p, "star" if idx % 2 == 0 else "bolt", mr.left() + 24, mr.top() + 34, 8.5, col)
                p.setFont(_font_mono(12.0, QFont.Weight.Bold))
                p.setPen(col)
                p.drawText(QPointF(mr.left() + 42, mr.top() + 39), _elide(m_title, _font_mono(12.0, QFont.Weight.Bold), gw - 58))
                f_v = _fit_font(m_val, gw - 34, 24.0, 14.0, QFont.Weight.Black)
                p.setFont(f_v)
                p.setPen(TEXT_BRIGHT)
                p.drawText(QRectF(mr.left() + 18, mr.top() + 56, gw - 34, 54),
                           int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                           _elide(m_val, f_v, gw - 34))

        # Right card: Celebration Bit + Weekday Intensity + Cache/Streak footer
        _draw_hidpi_bit(p, right_card.center().x(), right_card.top() + 140, 86, "highlights", persona_name,
                        accent, c1, t=t, progress=progress)
        rx = right_card.left() + 28
        rw = right_card.width() - 56
        p.setFont(_font_mono(11.5, QFont.Weight.Bold))
        p.setPen(c2)
        p.drawText(QPointF(rx, right_card.top() + 258), "WEEKDAY INTENSITY (HOURS)")
        _draw_power_bars(p, QRectF(rx, right_card.top() + 274, rw, 152), wd_vals, wd_labels,
                         VIOLET, c1, progress=progress, t=t, label_pt=10.5, show_crown=False)

        # Bottom 2-stat efficiency strip
        sr1 = QRectF(rx, right_card.bottom() - 102, (rw - 12) / 2.0, 74)
        sr2 = QRectF(sr1.right() + 12, right_card.bottom() - 102, (rw - 12) / 2.0, 74)
        _draw_card(p, sr1, radius=14.0, fill=CARD_SUB_BG, stripe_col=CYAN, stripe_h=3.0)
        _draw_card(p, sr2, radius=14.0, fill=CARD_SUB_BG, stripe_col=AMBER, stripe_h=3.0)
        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(CYAN)
        p.drawText(QPointF(sr1.left() + 14, sr1.top() + 26), "CACHE HIT RATE")
        p.setPen(AMBER)
        p.drawText(QPointF(sr2.left() + 14, sr2.top() + 26), "BEST STREAK")
        p.setFont(_font_sans(20.0, QFont.Weight.Black))
        p.setPen(TEXT_BRIGHT)
        p.drawText(QPointF(sr1.left() + 14, sr1.top() + 56), f"{round(rate * 100)}%" if rate is not None else "—")
        p.drawText(QPointF(sr2.left() + 14, sr2.top() + 56), f"{full.best_streak} days")
    else:
        top_card = QRectF(46, 124, w - 92, 470)
        mid_card = QRectF(46, 620, w - 92, 700)
        bot_card = QRectF(46, 1346, w - 92, 450)
        _draw_card(p, top_card, c1, radius=28.0, stripe_col=c1, stripe_h=7.0)
        _draw_card(p, mid_card, c2, radius=28.0, stripe_col=c2, stripe_h=7.0)
        _draw_card(p, bot_card, c3, radius=28.0, stripe_col=c3, stripe_h=7.0)

        _draw_hidpi_bit(p, w / 2.0, top_card.top() + 156, 128, "highlights", persona_name, accent, c1, t=t, progress=progress)
        bw = QFontMetricsF(_font_mono(18.0, QFont.Weight.Bold)).horizontalAdvance(f"{len(earned)} MILESTONES UNLOCKED") + 74
        _draw_pill(p, w / 2.0 - bw / 2.0, top_card.top() + 308, f"{len(earned)} MILESTONES UNLOCKED",
                   INK_DARK, c1, c1, pt=18.0, height=48.0, icon="trophy")

        p.setFont(_font_mono(18.0, QFont.Weight.Bold))
        p.setPen(TEXT_BODY)
        cache_txt = f"{round(rate * 100)}% cache hit" if rate is not None else f"{full.turns:,} replies"
        p.drawText(QRectF(top_card.left() + 40, top_card.top() + 380, top_card.width() - 80, 56),
                   int(Qt.AlignmentFlag.AlignCenter), f"{cache_txt}  ·  Best streak {full.best_streak}d")

        # 2x3 Milestone cards
        gw = (mid_card.width() - 104) / 2.0
        gh = 178.0
        for idx, (m_title, m_val) in enumerate(earned[:6]):
            col = badge_cols[idx % len(badge_cols)]
            mr = QRectF(mid_card.left() + 42 + (idx % 2) * (gw + 20), mid_card.top() + 46 + (idx // 2) * (gh + 20), gw, gh)
            _draw_card(p, mr, radius=20.0, fill=CARD_SUB_BG, stripe_col=col, stripe_h=5.0)
            _draw_badge_icon(p, "star" if idx % 2 == 0 else "bolt", mr.left() + 32, mr.top() + 46, 11.0, col)
            p.setFont(_font_mono(16.5, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QPointF(mr.left() + 56, mr.top() + 52), _elide(m_title, _font_mono(16.5, QFont.Weight.Bold), gw - 74))
            f_v = _fit_font(m_val, gw - 44, 34.0, 20.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QRectF(mr.left() + 24, mr.top() + 76, gw - 44, 80),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       _elide(m_val, f_v, gw - 44))

        p.setFont(_font_mono(18.0, QFont.Weight.Bold))
        p.setPen(c3)
        p.drawText(QPointF(bot_card.left() + 44, bot_card.top() + 50), "WEEKDAY INTENSITY (HOURS)")
        _draw_power_bars(p, bot_card.adjusted(44, 76, -44, -24), wd_vals, wd_labels,
                         VIOLET, c1, progress=progress, t=t, label_pt=16.5, show_crown=False)


# --- Slide 8: SUMMARY — All-in-One Shareable Poster (Wide & 1080x1920 Vertical Story!) -----------


def _draw_summary_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                        accent: Colour, wide: bool, progress: float, t: float) -> None:
    c1, c2, _c3 = _slide_palette("summary", accent)
    name, why = wrapped.persona(full)
    chrono_badge, _, is_night = _chronotype(full.hours)
    top_model = f"{full.models[0][0].capitalize()} {round(full.models[0][1] * 100)}%" if full.models else "—"
    top_tool = full.tool[0] if full.tool else "—"

    kpis = [
        ("TOKENS", human(shown.tokens), c1),
        ("AT WORK", duration(shown.seconds), CYAN),
        ("SESSIONS", str(shown.sessions), VIOLET),
        ("PEAK PARALLEL", f"{full.at_once} at once", PINK),
        ("TOP MODEL", top_model, AMBER),
        ("TOP TOOL", top_tool, GREEN),
    ]

    cache_rate = wrapped.cache_hit_rate(full)
    cli_names = " + ".join(_cli_label(c) for c, _, _, _ in full.clis[:3])
    summary_badges: list[tuple[str, QColor, str]] = []
    if cache_rate is not None and cache_rate >= 50:
        summary_badges.append((f"CACHE SHIELD · {round(cache_rate)}%", CYAN, "star"))
    if len(full.clis) > 1:
        summary_badges.append((f"{len(full.clis)} CLIs · {cli_names}", VIOLET, "layers"))

    if wide:
        # Left column: Hero Persona + HiDPI Victory Bit
        left = QRectF(42, 68, 396, h - 116)
        _draw_card(p, left, c1, radius=24.0, stripe_col=c1, stripe_h=6.0)
        _draw_hidpi_bit(p, left.center().x(), left.top() + 178, 122, "summary", name, accent, c1,
                        t=t, progress=progress)

        f_n = _fit_font(name.upper(), left.width() - 48, 36.0, 22.0, QFont.Weight.Black)
        p.setFont(f_n)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(left.left() + 24, left.top() + 318, left.width() - 48, 72),
                   int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), name.upper())

        p.setFont(_font_sans(14.0, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(left.left() + 26, left.top() + 394, left.width() - 52, 54),
                   int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), why.capitalize())

        bw = QFontMetricsF(_font_mono(11.0, QFont.Weight.Bold)).horizontalAdvance(chrono_badge) + 52
        chrono_y = left.bottom() - (88 if summary_badges else 56)
        _draw_pill(p, left.center().x() - bw / 2.0, chrono_y, chrono_badge,
                   INK_DARK, c2, c2, pt=11.0, height=32.0, icon="moon" if is_night else "sun")
        if summary_badges:
            fm_b = QFontMetricsF(_font_mono(9.5, QFont.Weight.Bold))
            widths = [min(190.0, fm_b.horizontalAdvance(lbl) + 42.0) for lbl, _, _ in summary_badges]
            row_w = sum(widths) + 8.0 * (len(widths) - 1)
            if row_w > left.width() - 32.0:
                summary_badges = summary_badges[:1]
                widths = widths[:1]
                row_w = widths[0]
            bx = left.center().x() - row_w / 2.0
            for idx, (lbl, col, ic) in enumerate(summary_badges):
                pw = _draw_pill(p, bx, left.bottom() - 46, lbl, TEXT_BRIGHT, _alpha(col, 34), _alpha(col, 155),
                                pt=9.5, height=28.0, max_w=widths[idx], icon=ic)
                bx += pw + 8.0

        # Right column: 3x2 vibrant KPI Bento + bottom 24h mini equalizer
        rx = 456.0
        rw = w - rx - 42.0
        gw = (rw - 24.0) / 3.0
        gh = 154.0
        for idx, (lbl, val, col) in enumerate(kpis):
            tr = QRectF(rx + (idx % 3) * (gw + 12.0), 68.0 + (idx // 3) * (gh + 14.0), gw, gh)
            _draw_card(p, tr, col if idx == 0 else None, radius=18.0,
                       fill=_alpha(col, 32) if idx == 0 else CARD_BG, stripe_col=col, stripe_h=4.0)
            p.setFont(_font_mono(11.0, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QPointF(tr.left() + 18, tr.top() + 34), lbl)
            f_v = _fit_font(val, gw - 32, 38.0, 20.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QRectF(tr.left() + 16, tr.top() + 56, gw - 32, 82),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), _elide(val, f_v, gw - 32))

        eq_r = QRectF(rx, 404.0, rw, h - 452.0)
        _draw_card(p, eq_r, radius=18.0)
        p.setFont(_font_mono(11.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(eq_r.left() + 20, eq_r.top() + 30), "24-HOUR ACTIVITY WAVE")
        p.setPen(AMBER)
        p.drawText(QRectF(eq_r.left() + 20, eq_r.top() + 14, eq_r.width() - 40, 24),
                   int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                   _elide(_token_comparison(full), _font_mono(10.5, QFont.Weight.Bold), eq_r.width() * 0.54))
        _draw_power_bars(p, eq_r.adjusted(20, 40, -20, -10), list(full.hours),
                         [f"{hr:02d}" if hr % 6 == 0 else "" for hr in range(24)],
                         VIOLET, c1, progress=progress, t=t, label_pt=10.5, show_crown=False)
    else:
        # Vertical 1080x1920 All-in-One Shareable Story Poster!
        hero = QRectF(46, 120, w - 92, 474)
        _draw_card(p, hero, c1, radius=28.0, stripe_col=c1, stripe_h=7.0)
        _draw_hidpi_bit(p, hero.left() + 188, hero.center().y() + 8, 150, "summary", name, accent, c1,
                        t=t, progress=progress)

        tx = hero.left() + 370
        tw = hero.right() - tx - 36
        cw = _draw_pill(p, tx, hero.top() + 48, chrono_badge, INK_DARK, c2, c2, pt=15.5, height=40.0,
                        icon="moon" if is_night else "sun")
        bx = tx + cw + 10
        for lbl, col, ic in summary_badges:
            avail = hero.right() - 28 - bx
            if avail < 150:
                break
            pw = _draw_pill(p, bx, hero.top() + 48, lbl, TEXT_BRIGHT, _alpha(col, 34), _alpha(col, 155),
                            pt=13.0, height=40.0, max_w=avail, icon=ic)
            bx += pw + 10

        f_n = _fit_font(name.upper(), tw, 64.0, 34.0, QFont.Weight.Black)
        p.setFont(f_n)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(tx, hero.top() + 106, tw, 176),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap),
                   name.upper())

        p.setFont(_font_sans(22.0, QFont.Weight.Medium))
        p.setPen(TEXT_BODY)
        p.drawText(QRectF(tx, hero.top() + 294, tw, 146),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap), why.capitalize())

        # 2x3 HUGE high-contrast KPI Bento Grid (readable even at phone thumbnail size!)
        grid_top = 622.0
        gw = (w - 92 - 22) / 2.0
        gh = 248.0
        for idx, (lbl, val, col) in enumerate(kpis):
            tr = QRectF(46 + (idx % 2) * (gw + 22), grid_top + (idx // 2) * (gh + 20), gw, gh)
            _draw_card(p, tr, col if idx == 0 else None, radius=24.0,
                       fill=_alpha(col, 36) if idx == 0 else CARD_BG, stripe_col=col, stripe_h=6.0)
            p.setFont(_font_mono(18.0, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QPointF(tr.left() + 28, tr.top() + 54), lbl)
            f_v = _fit_font(val, gw - 52, 62.0, 32.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QRectF(tr.left() + 26, tr.top() + 88, gw - 52, 128),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), _elide(val, f_v, gw - 52))

        # Bottom 24h Chronotype Equalizer + Novel comparison strip
        eq_top = grid_top + 3 * (gh + 20) + 4
        eq_card = QRectF(46, eq_top, w - 92, (h - 110) - eq_top)
        _draw_card(p, eq_card, c2, radius=24.0)
        p.setFont(_font_mono(17.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(eq_card.left() + 34, eq_card.top() + 44), "24-HOUR RHYTHM")
        p.setPen(AMBER)
        p.drawText(QRectF(eq_card.left() + 34, eq_card.top() + 18, eq_card.width() - 68, 36),
                   int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                   _elide(_token_comparison(full), _font_mono(15.0, QFont.Weight.Bold), eq_card.width() * 0.56))
        _draw_power_bars(p, eq_card.adjusted(34, 62, -34, -18), list(full.hours),
                         [f"{hr:02d}" if hr % 6 == 0 else "" for hr in range(24)],
                         VIOLET, c1, progress=progress, t=t, label_pt=16.5, show_crown=False)


# --- Public painting & image / GIF / Story Reel export API ----------------------------------------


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
    elif slide == "tokens":
        _draw_tokens_slide(p, base_w, base_h, shown, week, accent, wide, progress=progress, t=t)
    elif slide == "time":
        _draw_time_slide(p, base_w, base_h, shown, week, accent, wide, progress=progress, t=t)
    elif slide == "sessions":
        _draw_sessions_slide(p, base_w, base_h, shown, week, accent, wide, progress=progress, t=t)
    elif slide == "tools":
        _draw_tools_slide(p, base_w, base_h, shown, week, accent, names, wide, progress=progress, t=t)
    elif slide == "projects":
        _draw_projects_slide(p, base_w, base_h, shown, week, accent, names, wide, progress=progress, t=t)
    elif slide == "highlights":
        _draw_highlights_slide(p, base_w, base_h, shown, week, accent, wide, progress=progress, t=t)
    else:
        _draw_summary_slide(p, base_w, base_h, shown, week, accent, wide, progress=progress, t=t)


def render_image(week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
                 progress: float = 1.0, names: bool = False, scale: float = 1.0, t: float = 0.35) -> QImage:
    """Render one Wrapped slide to a crisp 24-bit QImage at native size * scale."""
    base_w, base_h = WIDE_SIZE if shape == "wide" else STORY_SIZE
    w, h = max(1, round(base_w * scale)), max(1, round(base_h * scale))
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    if abs(scale - 1.0) > 1e-4 or (w, h) != (base_w, base_h):
        p.scale(w / base_w, h / base_h)
    paint_card(p, week, accent, shape, slide, progress=progress, names=names, t=t)
    p.end()
    return img


def png_bytes(image: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, "PNG")
    return bytes(buf.data().data())


def _median_cut(buckets: list[tuple[int, int, int, int]], target: int) -> list[Colour]:
    if not buckets or target <= 0:
        return []
    boxes = [buckets]
    while len(boxes) < target:
        splittable = [b for b in boxes if len(b) > 1]
        if not splittable:
            break
        box = max(splittable, key=lambda b: (
            max(max(x[c] for x in b) - min(x[c] for x in b) for c in range(3)),
            sum(x[3] for x in b),
        ))
        boxes.remove(box)
        ch = max(range(3), key=lambda c: max(x[c] for x in box) - min(x[c] for x in box))
        box.sort(key=lambda x: x[ch])
        mid = len(box) // 2
        boxes.extend((box[:mid], box[mid:]))
    out: list[Colour] = []
    for box in boxes:
        total = sum(x[3] for x in box) or 1
        out.append((
            round(sum(x[0] * x[3] for x in box) / total),
            round(sum(x[1] * x[3] for x in box) / total),
            round(sum(x[2] * x[3] for x in box) / total),
        ))
    return out


def _build_palette(image: QImage, pinned: list[Colour] | None = None, limit: int = 256) -> list[Colour]:
    rgb_img = image.convertToFormat(QImage.Format.Format_RGB888)
    w, h, stride = rgb_img.width(), rgb_img.height(), rgb_img.bytesPerLine()
    raw = bytes(rgb_img.constBits())
    hist: dict[tuple[int, int, int], int] = {}
    step = 2 if w * h > 300_000 else 1
    for y in range(0, h, step):
        row_off = y * stride
        for x in range(0, w, step):
            i = row_off + x * 3
            key = (raw[i] >> 3, raw[i + 1] >> 3, raw[i + 2] >> 3)
            hist[key] = hist.get(key, 0) + 1
    buckets = [(r * 8 + 4, g * 8 + 4, b * 8 + 4, cnt) for (r, g, b), cnt in hist.items()]
    fixed = list(pinned or []) + [(8, 9, 14), (248, 249, 252)]
    cut = _median_cut(buckets, max(2, limit - len(fixed)))
    seen: set[Colour] = set()
    palette: list[Colour] = []
    for col in fixed + cut:
        if col not in seen and len(palette) < limit:
            seen.add(col)
            palette.append(col)
    return palette


def to_canvas(image: QImage, color_table: list[Colour] | None = None, dither: bool = False) -> card.Canvas:
    pal = color_table if color_table is not None else _build_palette(image)
    flags = Qt.ImageConversionFlag.DiffuseDither if dither else Qt.ImageConversionFlag.ThresholdDither
    idx = image.convertToFormat(QImage.Format.Format_Indexed8, [qRgb(r, g, b) for r, g, b in pal], flags)
    w, h, stride = idx.width(), idx.height(), idx.bytesPerLine()
    raw = bytes(idx.constBits())
    canvas = card.Canvas(w, h, pal[0])
    canvas.palette = list(pal)
    canvas.index = {c: i for i, c in enumerate(pal)}
    canvas.rows = [bytearray(raw[y * stride:y * stride + w]) for y in range(h)]
    return canvas


class RenderedCanvas(card.Canvas):
    """card.Canvas backed by a full 24-bit QImage: crisp PNG export + indexed fallback for GIF."""

    def __init__(self, image: QImage) -> None:
        self.image = image
        self.width = image.width()
        self.height = image.height()
        self._quantized: card.Canvas | None = None

    def _as_quantized(self) -> card.Canvas:
        if self._quantized is None:
            self._quantized = to_canvas(self.image)
        return self._quantized

    @property
    def palette(self) -> list[Colour]:
        return self._as_quantized().palette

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
    """Render one animated slide: rapid count-up entrance followed by living HiDPI Bit motion."""
    actual_scale = (2.0 / 3.0 if shape == "wide" else 0.5) if scale is None else scale
    reveal_n = max(2, round(frames * 0.44))
    out: list[QImage] = []
    t_now = 0.0
    for k in range(frames):
        progress = min(1.0, k / max(1, reveal_n - 1))
        out.append(render_image(week, accent, shape, slide, progress, names, scale=actual_scale, t=t_now))
        t_now += 0.06 if k < reveal_n else 0.09
    return out


def encode_moving(images: list[QImage], accent: Colour, slide: str = "summary",
                  delays: list[int] | None = None) -> bytes:
    """Quantize rendered QImage frames into one adaptive 256-colour palette and encode as a looping GIF."""
    slide_col = _slide_qcol(slide, accent)
    pinned = [accent, (slide_col.red(), slide_col.green(), slide_col.blue()),
              (24, 224, 208), (162, 107, 255), (30, 215, 96), (255, 200, 61), (255, 77, 158)]
    table = _build_palette(images[-1], pinned=pinned)
    canvases = [to_canvas(img, color_table=table, dither=False) for img in images]
    if delays is None:
        n = len(canvases)
        reveal_n = max(2, round(n * 0.44))
        delays = [6 if k < reveal_n else 9 for k in range(n)]
    return card.gif(canvases, delays)


def moving(week: wrapped.Week, accent: Colour, shape: str = "wide", slide: str = "summary",
           names: bool = False, frames: int = 30, scale: float | None = None) -> bytes:
    """Single animated slide as a looping GIF (zero external dependencies)."""
    images = render_frames(week, accent, shape, slide, names, frames, scale)
    return encode_moving(images, accent, slide)


# --- Whole-Story Reel Export (all slides stitched into 1 vertical Story MP4 or animated GIF) ----


def _blend_images(a: QImage, b: QImage, alpha: float) -> QImage:
    out = a.copy()
    p = QPainter(out)
    p.setOpacity(_clamp01(alpha))
    p.drawImage(0, 0, b)
    p.end()
    return out


def render_reel_frames(week: wrapped.Week, accent: Colour, shape: str = "story",
                       names: bool = False, *, fps: int = 15,
                       per_slide_frames: int = 30, scale: float | None = None) -> list[QImage]:
    """Render all Wrapped slides in sequence with smooth crossfade transitions."""
    actual_scale = (2.0 / 3.0 if shape == "story" else 0.75) if scale is None else scale
    dt = 1.0 / max(1, fps)
    reveal_n = max(2, round(per_slide_frames * 0.36))
    fade_n = min(4, max(2, per_slide_frames // 8))
    all_frames: list[QImage] = []
    prev_tail: QImage | None = None

    for s_idx, slide in enumerate(wrapped.SLIDES):
        count = per_slide_frames + (12 if slide == "summary" else 0)
        slide_frames: list[QImage] = []
        for k in range(count):
            prog = min(1.0, k / max(1, reveal_n - 1))
            slide_frames.append(render_image(week, accent, shape, slide, progress=prog,
                                             names=names, scale=actual_scale, t=k * dt))
        if prev_tail is not None and slide_frames:
            for fi in range(fade_n):
                frac = (fi + 1) / (fade_n + 1)
                all_frames.append(_blend_images(prev_tail, slide_frames[min(fi, len(slide_frames) - 1)], frac))
        all_frames.extend(slide_frames)
        prev_tail = slide_frames[-1] if slide_frames else None
        if s_idx == len(wrapped.SLIDES) - 1:
            break
    return all_frames


def export_story_reel(images: list[QImage], week: wrapped.Week, accent: Colour,
                      shape: str = "story", *, fps: int = 15,
                      folder: Path | None = None) -> tuple[Path, str]:
    """Save the full 6-slide Wrapped Story Reel as an Instagram-ready H.264 .mp4 when ffmpeg is
    available, or as a multi-slide animated .gif fallback otherwise. Returns (path, format_label)."""
    if not images:
        raise OSError("No frames to export")
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        name = wrapped.filename(week, shape, "reel", "mp4")
        dest_dir = folder or card.downloads()
        dest_dir.mkdir(parents=True, exist_ok=True)
        out_path = dest_dir / name
        w, h = images[0].width(), images[0].height()
        cmd = [
            ffmpeg, "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast", "-crf", "20",
            "-movflags", "+faststart", str(out_path),
        ]
        proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        assert proc.stdin is not None
        try:
            for img in images:
                rgb = img.convertToFormat(QImage.Format.Format_RGB888)
                stride = rgb.bytesPerLine()
                raw = bytes(rgb.constBits())
                row_bytes = w * 3
                if stride == row_bytes:
                    proc.stdin.write(raw[:row_bytes * h])
                else:
                    for y in range(h):
                        proc.stdin.write(raw[y * stride:y * stride + row_bytes])
            proc.stdin.close()
            proc.communicate(timeout=90)
            if proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0:
                return out_path, "MP4 Story Video"
        except (OSError, subprocess.SubprocessError):
            proc.kill()
            proc.wait()

    # Zero-dependency fallback: multi-slide animated GIF
    delay_cs = max(4, round(100 / max(1, fps)))
    gif_data = encode_moving(images, accent, "summary", delays=[delay_cs] * len(images))
    path = card.save_data(gif_data, wrapped.filename(week, shape, "reel", "gif"), folder)
    return path, "Animated Story GIF"
