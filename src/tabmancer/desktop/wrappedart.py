"""Wrapped v3: Editorial Obsidian Poster renderer with HiDPI SDF Bit spotlight appearances
and unified Story Reel (.mp4 / animated GIF) + All-in-One Story Poster (.png) export.

Eight genuinely distinct editorial compositions (in both 1200x675 wide and 1080x1920 vertical story):
  01. you        - Cover Portrait: Bit free in warm studio spotlight + monumental persona typography
  02. tokens     - Typographic Monument: giant token readout, anatomy ribbon & full-width bar field
  03. time       - Precision Horology: 24-hour Swiss chronotype dial + editorial ledger & weekday rhythm
  04. sessions   - Orbital Space Graph: Space-Canvas node constellation + depth spec & pulse
  05. tools      - Architectural Spec Sheet: RPG class lockup, thin precision bars & model mix
  06. projects   - Proportional Treemap: bento share blocks (privacy-safe with `n`) & multi-CLI mix
  07. highlights - Trophy Folio: numbered champagne-gold milestone plaques & weekday intensity
  08. summary    - Finale Poster: Bit returns in spotlight + hairline Swiss KPI grid & 24h wave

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
FOOTER_TAG = "#tabmancerWrapped"

# --- Cohesive Editorial Obsidian Palette ----------------------------------------------------------

BG_TOP = QColor("#0a0a0d")
BG_MID = QColor("#0f0f14")
BG_FOOT = QColor("#14141a")
SURFACE = QColor("#15151b")
SURFACE_ALT = QColor("#1b1b23")
SURFACE_GLASS = QColor(21, 21, 27, 236)
HAIRLINE = QColor("#272730")
SUBLINE = QColor("#1f1f27")
INK_DARK = QColor("#0b0b0e")

TEXT_BRIGHT = QColor("#f5f4f0")
TEXT_BODY = QColor("#d4d3ce")
TEXT_MUTED = QColor("#8e8e98")
TEXT_DIM = QColor("#5d5d68")

# Restrained curated editorial accent tones (no gaudy neon)
GOLD = QColor("#e5b96b")
ICE = QColor("#6ba6e5")
SAGE = QColor("#5ec293")
ROSE = QColor("#d97c8e")
LAVENDER = QColor("#9d8be0")
SLATE = QColor("#7c8596")

# Kept for backwards compatibility with any external import
GREEN = SAGE
RED = QColor("#e06c75")
CYAN = ICE
VIOLET = LAVENDER
AMBER = GOLD
PINK = ROSE
SKY = ICE
TILE_HUES = (GOLD, ICE, SAGE, ROSE, LAVENDER, SLATE)
STORY_SUMMARY_TILES = (0, 1, 2, 3, 6, 9)

SLIDE_CHAPTERS = {
    "you": ("01", "PERSONA"),
    "tokens": ("02", "VOLUME"),
    "time": ("03", "RHYTHM"),
    "sessions": ("04", "ORBIT"),
    "tools": ("05", "CRAFT"),
    "projects": ("06", "WORKSPACES"),
    "highlights": ("07", "MILESTONES"),
    "summary": ("08", "EDITION"),
}


def _qcol(c: Colour, alpha: int = 255) -> QColor:
    return QColor(c[0], c[1], c[2], alpha)


def _alpha(c: QColor, a: int) -> QColor:
    return QColor(c.red(), c.green(), c.blue(), max(0, min(255, a)))


def _mix_qcol(a: QColor, b: QColor, frac: float) -> QColor:
    f = _clamp01(frac)
    return QColor(
        round(a.red() + (b.red() - a.red()) * f),
        round(a.green() + (b.green() - a.green()) * f),
        round(a.blue() + (b.blue() - a.blue()) * f),
        round(a.alpha() + (b.alpha() - a.alpha()) * f),
    )


def _clamp01(v: float) -> float:
    return max(0.0, min(v, 1.0))


def _ease_out_back(v: float) -> float:
    t = _clamp01(v)
    c1, c3 = 1.70158, 2.70158
    return 1.0 + c3 * ((t - 1.0) ** 3) + c1 * ((t - 1.0) ** 2)


def _slide_palette(slide: str, accent: Colour) -> tuple[QColor, QColor, QColor]:
    """Curated, restrained 3-tone editorial palette (primary, secondary, quiet pop) per slide."""
    acc = _qcol(accent)
    if slide == "you":
        return acc, GOLD, ICE
    if slide == "tokens":
        return acc, GOLD, SAGE
    if slide == "time":
        return ICE, acc, GOLD
    if slide == "sessions":
        return LAVENDER, acc, ICE
    if slide == "tools":
        return SAGE, ICE, GOLD
    if slide == "projects":
        return acc, ICE, SAGE
    if slide == "highlights":
        return GOLD, acc, SAGE
    return acc, GOLD, ICE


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


# --- Copy & metadata helpers ----------------------------------------------------------------------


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
    """Playful craft class title derived from top tool."""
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
    """Real-world scale comparison for tokens / output."""
    if week.output >= wrapped.TOKENS_A_NOVEL:
        novels = max(1, round(week.output / wrapped.TOKENS_A_NOVEL))
        return f"≈ {novels} {'NOVEL' if novels == 1 else 'NOVELS'} WRITTEN"
    if week.tokens >= wrapped.TOKENS_A_NOVEL:
        novels = max(1, round(week.tokens / wrapped.TOKENS_A_NOVEL))
        return f"≈ {novels} {'NOVEL' if novels == 1 else 'NOVELS'} OF CONTEXT"
    if week.tokens > 0:
        pages = max(1, round(week.tokens / wrapped.TOKENS_A_PAGE))
        return f"≈ {pages} PAGES OF CODE & CONVERSATION"
    return "FRESH TANK · READY TO BUILD"


def _delta_pill(now_val: float, prev_val: float | None) -> tuple[str, QColor] | None:
    if prev_val is None or prev_val <= 0 or now_val <= 0:
        return None
    pct = round(((now_val - prev_val) / prev_val) * 100)
    if pct > 0:
        return f"▲ +{pct}% vs prior", SAGE
    if pct < 0:
        return f"▼ {pct}% vs prior", GOLD
    return "• Steady pace", TEXT_MUTED


def _cli_label(cli_id: str) -> str:
    return {"claude": "Claude Code", "codex": "Codex", "agy": "Antigravity"}.get(cli_id, cli_id.capitalize())


# --- Crisp 2x HiDPI SDF Bit spotlight renderer (featured ONLY on Cover & Finale) -----------------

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
    if slide == "summary":
        return (("wave", 36), ("idle", 28), ("dance", 48), ("idle", 34), ("spin", 30))
    return _PERSONA_ROUTINES.get(persona_name, _DEFAULT_YOU_ROUTINE)


def _bitmoves_ctx(action: str, beat: int, tick: int) -> bitmoves.Context:
    eyes = "blink" if (tick % 78) in (62, 63, 64) else "normal"
    if action == "look":
        eyes = "left" if (beat // 15) % 2 == 0 else "right"
    height = 0.0
    if action == "cheer":
        sub = beat % 16
        if 4 <= sub <= 12:
            height = 0.7 * math.sin(math.pi * (sub - 4) / 8.0)
    return bitmoves.Context(beat=beat, frame=tick, height=height, eyes=eyes, beacon=0.85, chest=0.85)


def _slide_bit_frame(slide: str, persona_name: str, accent: Colour, tick: int,
                     *, night: bool = False) -> tuple[bitart.Frame, tuple[float, int, int] | None, bool]:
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

    if tick >= BIT_BLEND_FRAMES and beat < BIT_BLEND_FRAMES and len(routine) > 1:
        prev_action, prev_dur = routine[(idx - 1) % len(routine)]
        prev = bitmoves.frame(prev_action, _bitmoves_ctx(prev_action, max(0, prev_dur - 1), tick - beat - 1))
        k = bitmoves.ease((beat + 1) / (BIT_BLEND_FRAMES + 1))
        pose = bitmoves.steady(bitart.between(prev.pose, pose, k))

    return bitart.Frame(bitart.themed(pose, accent), effects), None, False


_BIT_CACHE: dict[tuple, QImage] = {}
_BIT_CACHE_MAX = 512


def _hidpi_bit_image(slide: str, persona_name: str, accent: Colour, tick: int, night: bool = False) -> QImage:
    frame, jetpack, airborne = _slide_bit_frame(slide, persona_name, accent, tick, night=night)
    key = (frame.pose, bitpet.effects_key(frame), jetpack, airborne)
    cached = _BIT_CACHE.get(key)
    if cached is not None:
        return cached
    base_img, _ = bitpet._base_sprite(frame, airborne)
    img = base_img
    if len(_BIT_CACHE) >= _BIT_CACHE_MAX:
        _BIT_CACHE.pop(next(iter(_BIT_CACHE)))
    _BIT_CACHE[key] = img
    return img


def _draw_spotlight_bit(
    p: QPainter,
    cx: float,
    cy: float,
    scale_h: float,
    slide: str,
    persona_name: str,
    accent: Colour,
    glow_col: QColor,
    *,
    t: float = 0.0,
    progress: float = 1.0,
    night: bool = False,
) -> None:
    """Draw Bit standing freely in a warm atmospheric studio spotlight — NO circle cage."""
    tick = int(max(0.0, t) * BIT_FPS)
    img = _hidpi_bit_image(slide, persona_name, accent, tick, night=night)
    pop = 0.88 + 0.12 * _ease_out_back(_clamp01(progress / 0.45)) if progress < 0.45 else 1.0

    p.save()
    p.setPen(Qt.PenStyle.NoPen)

    # Soft diffused studio key-light behind Bit (breathes very subtly with t)
    breath = 1.0 + 0.04 * math.sin(t * 1.4)
    halo_r = scale_h * 0.92 * breath
    glow = QRadialGradient(QPointF(cx, cy - scale_h * 0.06), halo_r)
    glow.setColorAt(0.0, _alpha(glow_col, 68))
    glow.setColorAt(0.45, _alpha(glow_col, 24))
    glow.setColorAt(1.0, _alpha(glow_col, 0))
    p.setBrush(glow)
    p.drawEllipse(QPointF(cx, cy - scale_h * 0.06), halo_r, halo_r)

    # Subtle grounded contact shadow + warm plinth ellipse beneath feet
    foot_y = cy + scale_h * 0.46
    plinth = QRadialGradient(QPointF(cx, foot_y), scale_h * 0.46)
    plinth.setColorAt(0.0, QColor(0, 0, 0, 150))
    plinth.setColorAt(0.55, _alpha(glow_col, 26))
    plinth.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setBrush(plinth)
    p.drawEllipse(QPointF(cx, foot_y), scale_h * 0.46, scale_h * 0.11)

    # Hairline stage horizon arc beneath feet
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(_alpha(glow_col, 56), 1.0))
    p.drawEllipse(QPointF(cx, foot_y + 2.0), scale_h * 0.40, scale_h * 0.07)

    # Draw crisp 2x HiDPI Bit centered above the plinth
    aspect = img.width() / max(1.0, float(img.height()))
    target_h = scale_h * pop
    target_w = target_h * aspect
    dst = QRectF(cx - target_w / 2.0, cy - target_h / 2.0, target_w, target_h)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.drawImage(dst, img)
    p.restore()


# --- Shared Editorial Surface & Chrome ------------------------------------------------------------


def _draw_bg(p: QPainter, w: float, h: float, slide: str, accent: Colour, t: float = 0.0) -> None:
    """Restrained Obsidian editorial canvas with quiet ambient light and slide-specific micro-geometry."""
    c1, c2, _c3 = _slide_palette(slide, accent)
    bg = QLinearGradient(0, 0, 0, h)
    bg.setColorAt(0.0, BG_TOP)
    bg.setColorAt(0.55, BG_MID)
    bg.setColorAt(1.0, BG_FOOT)
    p.fillRect(QRectF(0, 0, w, h), bg)

    # Subtle directional studio vignette (calm, never loud rainbow blobs)
    drift_x = math.sin(t * 0.45) * 18.0
    drift_y = math.cos(t * 0.35) * 14.0
    p.setPen(Qt.PenStyle.NoPen)
    anchors = {
        "you": ((0.24, 0.48, 0.56, c1, 46), (0.88, 0.16, 0.42, c2, 22)),
        "tokens": ((0.18, 0.18, 0.54, c1, 38), (0.85, 0.85, 0.46, c2, 22)),
        "time": ((0.28, 0.52, 0.54, c1, 38), (0.84, 0.22, 0.42, c2, 20)),
        "sessions": ((0.76, 0.48, 0.56, c1, 42), (0.16, 0.20, 0.40, c2, 20)),
        "tools": ((0.20, 0.22, 0.50, c1, 34), (0.86, 0.82, 0.44, c2, 20)),
        "projects": ((0.78, 0.24, 0.52, c1, 36), (0.18, 0.84, 0.44, c2, 20)),
        "highlights": ((0.22, 0.16, 0.52, c1, 38), (0.82, 0.78, 0.44, c2, 22)),
        "summary": ((0.20, 0.44, 0.56, c1, 44), (0.85, 0.84, 0.48, c2, 24)),
    }
    for fx, fy, fr, col, alpha in anchors.get(slide, anchors["summary"]):
        cx = w * fx + drift_x
        cy = h * fy + drift_y
        rad = max(w, h) * fr
        g = QRadialGradient(QPointF(cx, cy), rad)
        g.setColorAt(0.0, _alpha(col, alpha))
        g.setColorAt(0.5, _alpha(col, alpha // 4))
        g.setColorAt(1.0, _alpha(col, 0))
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), rad, rad)

    # Ultra-subtle architectural texture per slide
    p.save()
    if slide == "sessions":
        # Fine Space-Canvas dot matrix
        p.setBrush(QColor(255, 255, 255, 16))
        step = 36.0
        y = step
        while y < h:
            x = step
            while x < w:
                p.drawEllipse(QPointF(x, y), 1.0, 1.0)
                x += step
            y += step
    elif slide == "tools":
        # Subtle drafting hairline grid
        p.setPen(QPen(QColor(255, 255, 255, 9), 1.0))
        step = 72.0
        x = step
        while x < w:
            p.drawLine(QPointF(x, 0), QPointF(x, h))
            x += step
        y = step
        while y < h:
            p.drawLine(QPointF(0, y), QPointF(w, y))
            y += step
    elif slide == "time":
        # Quiet large background compass hairlines
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 9), 1.0))
        cx, cy = (w * 0.28, h * 0.52) if w > h else (w * 0.5, h * 0.62)
        for mult in (0.42, 0.64, 0.86):
            rr = min(w, h) * mult
            p.drawEllipse(QPointF(cx, cy), rr, rr)
    p.restore()


def _draw_panel(
    p: QPainter,
    rect: QRectF,
    *,
    radius: float = 16.0,
    fill: QColor | None = None,
    border: QColor | None = None,
    top_accent: QColor | None = None,
) -> None:
    """Obsidian Hairline panel: crisp 1px edge, optional delicate 2px top accent rim."""
    p.save()
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    p.fillPath(path, fill or SURFACE_GLASS)
    if top_accent is not None:
        p.setClipPath(path)
        p.fillRect(QRectF(rect.left(), rect.top(), rect.width(), 2.0), top_accent)
        p.setClipping(False)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(border or HAIRLINE, 1.0))
    p.drawPath(path)
    p.restore()


def _draw_rule(p: QPainter, x0: float, y0: float, x1: float, y1: float, col: QColor | None = None) -> None:
    p.save()
    p.setPen(QPen(col or HAIRLINE, 1.0))
    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
    p.restore()


def _draw_tag(
    p: QPainter,
    x: float,
    y: float,
    text: str,
    fg: QColor,
    *,
    bg: QColor | None = None,
    bd: QColor | None = None,
    pt: float = 10.5,
    height: float = 28.0,
    max_w: float = 420.0,
    dot: QColor | None = None,
) -> float:
    """Restrained editorial tag pill (subtle hairline border, never garish neon)."""
    f = _font_mono(pt, QFont.Weight.Bold)
    fm = QFontMetricsF(f)
    pad_x = max(10.0, height * 0.36)
    dot_room = (height * 0.45) if dot is not None else 0.0
    shown = _elide(text, f, max(30.0, max_w - pad_x * 2.0 - dot_room))
    pw = min(max_w, fm.horizontalAdvance(shown) + pad_x * 2.0 + dot_room)
    rect = QRectF(x, y, pw, height)
    p.save()
    p.setBrush(bg or SURFACE_ALT)
    p.setPen(QPen(bd or HAIRLINE, 1.0))
    p.drawRoundedRect(rect, 6.0, 6.0)
    if dot is not None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(dot)
        p.drawEllipse(QPointF(x + pad_x + 3.5, rect.center().y()), 3.5, 3.5)
    p.setFont(f)
    p.setPen(fg)
    tr = rect.adjusted(dot_room, 0, 0, 0) if dot is not None else rect
    p.drawText(tr, int(Qt.AlignmentFlag.AlignCenter), shown)
    p.restore()
    return pw


def _period_label(week: wrapped.Week) -> str:
    if week.whole:
        return f"ALL TIME · {week.first.strftime('%b %Y').upper()} – {week.last.strftime('%b %Y').upper()}"
    if week.days >= 28:
        return f"LAST {week.days} DAYS · {week.first.strftime('%d %b').upper()} – {week.last.strftime('%d %b').upper()}"
    return f"{week.first.strftime('%d %b').upper()} – {week.last.strftime('%d %b %Y').upper()}"


def _draw_chrome(p: QPainter, w: float, h: float, week: wrapped.Week, accent_col: QColor,
                 slide: str, wide: bool) -> None:
    """Editorial magazine masthead, chapter index, hairline divider, and clean footer."""
    pad = 48.0 if wide else 56.0
    top_y = 24.0 if wide else 56.0
    slide_col = _slide_qcol(slide, (accent_col.red(), accent_col.green(), accent_col.blue()))
    num, chapter = SLIDE_CHAPTERS.get(slide, ("08", "EDITION"))

    # Top Instagram-Story progress bars on vertical story format
    if not wide:
        seg_y = 24.0
        seg_gap = 10.0
        n = len(wrapped.SLIDES)
        seg_w = (w - pad * 2.0 - seg_gap * (n - 1)) / n
        cur_idx = wrapped.SLIDES.index(slide) if slide in wrapped.SLIDES else 0
        p.setPen(Qt.PenStyle.NoPen)
        for idx in range(n):
            sx = pad + idx * (seg_w + seg_gap)
            col = slide_col if idx == cur_idx else (_alpha(TEXT_BRIGHT, 120) if idx < cur_idx else _alpha(TEXT_BRIGHT, 32))
            p.setBrush(col)
            p.drawRoundedRect(QRectF(sx, seg_y, seg_w, 4.0), 2.0, 2.0)

    # Left: accent dot + TABMANCER WRAPPED + subtle chapter number
    dot_r = 4.5 if wide else 6.5
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(accent_col)
    p.drawEllipse(QPointF(pad + dot_r, top_y + (11.0 if wide else 15.0)), dot_r, dot_r)

    f_brand = _font_mono(11.5 if wide else 16.5, QFont.Weight.Bold)
    p.setFont(f_brand)
    p.setPen(TEXT_BRIGHT)
    brand_x = pad + (18.0 if wide else 24.0)
    p.drawText(QPointF(brand_x, top_y + (15.5 if wide else 21.0)), "TABMANCER WRAPPED")

    brand_w = QFontMetricsF(f_brand).horizontalAdvance("TABMANCER WRAPPED")
    p.setPen(TEXT_DIM)
    p.drawText(QPointF(brand_x + brand_w + (14.0 if wide else 18.0), top_y + (15.5 if wide else 21.0)),
               f"/  {num} {chapter}")

    # Right: period range
    p.setFont(_font_mono(10.5 if wide else 15.0, QFont.Weight.Medium))
    p.setPen(TEXT_MUTED)
    p.drawText(QRectF(pad, top_y, w - pad * 2.0, 22 if wide else 32),
               int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), _period_label(week))

    # Crisp masthead hairline
    rule_y = top_y + (28.0 if wide else 42.0)
    _draw_rule(p, pad, rule_y, w - pad, rule_y, HAIRLINE)

    # Footer hairline & clean metadata
    foot_rule_y = h - (42.0 if wide else 84.0)
    _draw_rule(p, pad, foot_rule_y, w - pad, foot_rule_y, SUBLINE)

    foot_y = h - (18.0 if wide else 44.0)
    p.setFont(_font_mono(10.0 if wide else 14.5))
    p.setPen(TEXT_DIM)
    p.drawText(QPointF(pad, foot_y), FOOTER_TAG)

    if wide:
        n = len(wrapped.SLIDES)
        cur_idx = wrapped.SLIDES.index(slide) if slide in wrapped.SLIDES else 0
        total_w = sum(18.0 if i == cur_idx else 6.0 for i in range(n)) + 6.0 * (n - 1)
        dx = w / 2.0 - total_w / 2.0
        dy = foot_y - 6.0
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(n):
            dw = 18.0 if i == cur_idx else 6.0
            p.setBrush(slide_col if i == cur_idx else _alpha(TEXT_BRIGHT, 38))
            p.drawRoundedRect(QRectF(dx, dy, dw, 4.0), 2.0, 2.0)
            dx += dw + 6.0

    p.setPen(TEXT_DIM)
    p.drawText(QRectF(pad, foot_y - (16 if wide else 24), w - pad * 2.0, 22 if wide else 30),
               int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), wrapped.REPO)


# --- Slide 01: YOU — Editorial Cover Portrait (Bit free in studio spotlight!) ---------------------


def _draw_you_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                    accent: Colour, wide: bool, progress: float, t: float) -> None:
    name, why = wrapped.persona(full)
    c1, c2, c3 = _slide_palette("you", accent)
    edition = "ALL-TIME EDITION" if full.whole else ("MONTHLY EDITION" if full.days >= 28 else "WEEKLY EDITION")
    chrono_badge, _, is_night = _chronotype(full.hours)
    rpg_title, _ = _rpg_class(full.tool[0] if full.tool else "Claude")
    earned = wrapped.milestones(full)

    vitals = [
        ("TOKENS", human(shown.tokens), c1),
        ("AT WORK", duration(shown.seconds), TEXT_BRIGHT),
        ("SESSIONS", f"{shown.sessions:,}", TEXT_BRIGHT),
        ("BEST STREAK" if full.best_streak >= 2 else "PROJECTS",
         f"{full.best_streak}d" if full.best_streak >= 2 else str(full.projects), c2),
    ]

    if wide:
        pad = 48.0
        # Left open studio stage — NO box, NO circle cage!
        stage_cx = 236.0
        stage_cy = 326.0
        _draw_spotlight_bit(p, stage_cx, stage_cy, 252.0, "you", name, accent, c1,
                            t=t, progress=progress, night=is_night)

        # Quiet gallery caption beneath Bit's plinth
        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(TEXT_DIM)
        p.drawText(QRectF(pad, 494.0, 376.0, 24.0), int(Qt.AlignmentFlag.AlignCenter),
                   f"{edition}  ·  {full.days_worked} ACTIVE DAYS")

        # Vertical hairline dividing studio portrait from editorial typography
        div_x = 446.0
        _draw_rule(p, div_x, 86.0, div_x, h - 68.0, HAIRLINE)

        # Right editorial column
        tx = div_x + 42.0
        tw = w - pad - tx
        ty = 96.0

        # Subtle metadata tag row
        pw = _draw_tag(p, tx, ty, chrono_badge, TEXT_BODY, bg=SURFACE, bd=HAIRLINE, dot=c3)
        _draw_tag(p, tx + pw + 10.0, ty, rpg_title, TEXT_BODY, bg=SURFACE, bd=HAIRLINE, dot=c1)

        # Oversized editorial persona headline
        f_title = _fit_font(name.upper(), tw, 68.0, 38.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(tx, ty + 50.0, tw, 136.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap),
                   name.upper())

        # Crisp subtitle
        p.setFont(_font_sans(19.0, QFont.Weight.Normal))
        p.setPen(TEXT_MUTED)
        p.drawText(QRectF(tx, ty + 194.0, tw, 58.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap),
                   why.capitalize())

        # Unlocked milestones quiet inline strip
        if earned:
            mx = tx
            my = ty + 266.0
            for m_title, _ in earned[:3]:
                if mx + 120 > w - pad:
                    break
                mw = _draw_tag(p, mx, my, m_title, c2, bg=_alpha(c2, 18), bd=_alpha(c2, 72),
                               pt=9.8, height=26.0, max_w=w - pad - mx)
                mx += mw + 8.0

        # Hairline ledger divider + 4 clean architectural stat columns (NO boxy neon cards!)
        ledger_y = 432.0
        _draw_rule(p, tx, ledger_y, w - pad, ledger_y, HAIRLINE)
        col_w = tw / 4.0
        for idx, (lbl, val, col) in enumerate(vitals):
            cx_l = tx + idx * col_w
            if idx > 0:
                _draw_rule(p, cx_l - 12.0, ledger_y + 18.0, cx_l - 12.0, ledger_y + 132.0, SUBLINE)
            p.setFont(_font_mono(10.0, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(cx_l, ledger_y + 38.0), lbl)
            f_v = _fit_font(val, col_w - 22.0, 34.0, 18.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(col)
            p.drawText(QRectF(cx_l, ledger_y + 52.0, col_w - 22.0, 74.0),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       _elide(val, f_v, col_w - 22.0))
    else:
        pad = 56.0
        # Open studio cover portrait for 1080x1920 vertical story
        _draw_spotlight_bit(p, w / 2.0, 410.0, 360.0, "you", name, accent, c1,
                            t=t, progress=progress, night=is_night)

        # Edition eyebrow
        p.setFont(_font_mono(16.0, QFont.Weight.Bold))
        p.setPen(c2)
        p.drawText(QRectF(pad, 650.0, w - pad * 2, 32.0), int(Qt.AlignmentFlag.AlignCenter),
                   f"{edition}  ·  {full.days_worked} ACTIVE DAYS")

        # Giant centered headline
        f_title = _fit_font(name.upper(), w - pad * 2, 86.0, 46.0, QFont.Weight.Black)
        p.setFont(f_title)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(pad, 694.0, w - pad * 2, 186.0),
                   int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), name.upper())

        p.setFont(_font_sans(26.0, QFont.Weight.Normal))
        p.setPen(TEXT_MUTED)
        p.drawText(QRectF(pad + 20, 892.0, w - pad * 2 - 40, 108.0),
                   int(Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap), why.capitalize())

        # Centered identity tags
        fm_t = QFontMetricsF(_font_mono(15.5, QFont.Weight.Bold))
        w1 = min(380.0, fm_t.horizontalAdvance(chrono_badge) + 60.0)
        w2 = min(380.0, fm_t.horizontalAdvance(rpg_title) + 60.0)
        sx = w / 2.0 - (w1 + w2 + 16.0) / 2.0
        _draw_tag(p, sx, 1020.0, chrono_badge, TEXT_BODY, pt=15.5, height=44.0, max_w=380.0, dot=c3)
        _draw_tag(p, sx + w1 + 16.0, 1020.0, rpg_title, TEXT_BODY, pt=15.5, height=44.0, max_w=380.0, dot=c1)

        # Clean 2x2 Swiss hairline stat ledger
        grid_r = QRectF(pad, 1126.0, w - pad * 2, 470.0)
        _draw_panel(p, grid_r, radius=22.0, top_accent=c1)
        mid_x = grid_r.center().x()
        mid_y = grid_r.center().y()
        _draw_rule(p, mid_x, grid_r.top() + 26, mid_x, grid_r.bottom() - 26, SUBLINE)
        _draw_rule(p, grid_r.left() + 26, mid_y, grid_r.right() - 26, mid_y, SUBLINE)
        cw, ch = grid_r.width() / 2.0, grid_r.height() / 2.0
        for idx, (lbl, val, col) in enumerate(vitals):
            rr, cc = divmod(idx, 2)
            cell = QRectF(grid_r.left() + cc * cw + 32, grid_r.top() + rr * ch + 28, cw - 64, ch - 56)
            p.setFont(_font_mono(15.5, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(cell.left(), cell.top() + 22), lbl)
            f_v = _fit_font(val, cell.width(), 58.0, 30.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(col)
            p.drawText(QRectF(cell.left(), cell.top() + 44, cell.width(), cell.height() - 44),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       _elide(val, f_v, cell.width()))

        if earned:
            p.setFont(_font_mono(15.5, QFont.Weight.Bold))
            p.setPen(c2)
            txt = "  ·  ".join(title for title, _ in earned[:3])
            p.drawText(QRectF(pad, 1656.0, w - pad * 2, 48.0), int(Qt.AlignmentFlag.AlignCenter),
                       _elide(txt, _font_mono(15.5, QFont.Weight.Bold), w - pad * 2))


# --- Slide 02: TOKENS — Monumental Data Poster (Pure Typography + Bar Field, NO Bit) --------------


def _draw_editorial_bars(
    p: QPainter,
    rect: QRectF,
    values: list[float],
    labels: list[str],
    c_base: QColor,
    c_peak: QColor,
    *,
    progress: float,
    label_pt: float = 10.5,
    show_peak_label: bool = True,
) -> None:
    """Architectural bar field with crisp baseline, subtle top gridline, and single peak callout."""
    n = len(values)
    if n == 0:
        return
    peak_i = max(range(n), key=lambda i: values[i]) if any(values) else None
    top = max(values) if any(values) else 1.0
    gap = max(4.0, min(14.0, rect.width() / max(1, n * 4.5)))
    bw = max(5.0, (rect.width() - gap * (n - 1)) / n)
    foot_h = label_pt * 1.9 + 8.0
    head_h = (label_pt * 1.7 + 8.0) if show_peak_label else 6.0
    base_y = rect.bottom() - foot_h
    max_bh = max(18.0, base_y - (rect.top() + head_h))

    # Quiet horizontal architectural guide rules
    _draw_rule(p, rect.left(), base_y, rect.right(), base_y, HAIRLINE)
    _draw_rule(p, rect.left(), rect.top() + head_h + max_bh * 0.5, rect.right(),
               rect.top() + head_h + max_bh * 0.5, SUBLINE)

    for i, val in enumerate(values):
        x = rect.left() + i * (bw + gap)
        wave = _clamp01((progress * 1.4 - (i / max(1, n)) * 0.35) / 0.65) if progress < 1.0 else 1.0
        frac = (val / top) * wrapped.ease(wave) if top > 0 else 0.0
        is_peak = i == peak_i and val > 0
        bar_r = min(4.0, bw / 2.0)

        p.setPen(Qt.PenStyle.NoPen)
        if val <= 0:
            p.setBrush(HAIRLINE)
            p.drawRect(QRectF(x, base_y - 2.0, bw, 2.0))
        else:
            bh = max(4.0, max_bh * frac)
            y = base_y - bh
            col = c_peak if is_peak else c_base
            grad = QLinearGradient(x, y, x, base_y)
            grad.setColorAt(0.0, col)
            grad.setColorAt(1.0, _alpha(col, 150))
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(x, y, bw, bh), bar_r, bar_r)

            if is_peak and show_peak_label:
                p.setFont(_font_mono(label_pt, QFont.Weight.Bold))
                p.setPen(c_peak)
                p.drawText(QRectF(x - 36, y - head_h, bw + 72, head_h),
                           int(Qt.AlignmentFlag.AlignCenter), human(int(val)))

        if labels[i]:
            p.setFont(_font_mono(label_pt, QFont.Weight.Bold if is_peak else QFont.Weight.Normal))
            p.setPen(TEXT_BRIGHT if is_peak else TEXT_DIM)
            p.drawText(QRectF(x - 10, base_y + 4, bw + 20, foot_h - 2),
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
                        accent: QColor, progress: float, legend_pt: float) -> None:
    parts = [
        ("Cache read", full.cache_read, accent),
        ("Cache write", full.cache_write, GOLD),
        ("Fresh input", full.input_tokens, ICE),
        ("Output", full.output, SAGE),
    ]
    split_sum = sum(v for _, v, _ in parts)
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(SUBLINE)
    r = rect.height() / 2.0
    p.drawRoundedRect(rect, r, r)

    if split_sum <= 0:
        p.setFont(_font_mono(legend_pt))
        p.setPen(TEXT_DIM)
        p.drawText(QPointF(rect.left(), rect.bottom() + legend_pt * 1.8), "All-time unsplit history tokens")
        p.restore()
        return

    active = [(lbl, val, col) for lbl, val, col in parts if val > 0]
    gap = 3.0
    usable = max(1.0, rect.width() * wrapped.ease(progress) - gap * max(0, len(active) - 1))
    min_seg = min(8.0, usable / max(1, len(active)))
    raw_ws = [usable * (val / split_sum) for _, val, _ in active]
    small = {i for i, sw in enumerate(raw_ws) if sw < min_seg}
    large_sum = sum(sw for i, sw in enumerate(raw_ws) if i not in small)
    scale = max(0.0, usable - len(small) * min_seg) / large_sum if large_sum > 0 else 1.0
    widths = [min_seg if i in small else sw * scale for i, sw in enumerate(raw_ws)]

    x = rect.left()
    for idx, ((_lbl, _val, col), sw) in enumerate(zip(active, widths, strict=True)):
        p.setBrush(col)
        seg_r = r if idx in (0, len(active) - 1) else 2.5
        p.drawRoundedRect(QRectF(x, rect.top(), max(2.0, sw), rect.height()), seg_r, seg_r)
        x += sw + gap

    lx = rect.left()
    ly = rect.bottom() + legend_pt * 1.7 + 4.0
    f = _font_mono(legend_pt, QFont.Weight.Bold)
    fm = QFontMetricsF(f)
    p.setFont(f)
    for lbl, val, col in active:
        pct = round(val / split_sum * 100)
        pct_s = "<1%" if pct == 0 else f"{pct}%"
        txt = f"{lbl}  {human(val)} ({pct_s})"
        tw = fm.horizontalAdvance(txt)
        if lx > rect.left() and lx + tw + 18 > rect.right():
            lx = rect.left()
            ly += legend_pt * 1.7 + 4.0
        p.setBrush(col)
        p.drawEllipse(QPointF(lx + 4.0, ly - legend_pt * 0.35), 3.8, 3.8)
        p.setPen(TEXT_BODY)
        p.drawText(QPointF(lx + 13.0, ly), txt)
        lx += tw + 26.0
    p.restore()


def _draw_tokens_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                       accent: Colour, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("tokens", accent)
    comp = _token_comparison(full)
    delta = _delta_pill(full.tokens, full.before)
    big_num = human(shown.tokens)
    rate = wrapped.cache_hit_rate(full)
    avg_day = full.tokens / max(1, full.days_worked or full.days)
    chart_title, series_vals, series_labels = _token_series(full)
    show_peak = len(series_vals) <= 16

    if wide:
        pad = 48.0
        # Top editorial hero — open canvas, monumental scale, NO circle Bit
        p.setFont(_font_mono(11.0, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(pad, 92.0), "TOTAL TOKEN VOLUME")
        p.setPen(c2)
        p.drawText(QRectF(pad, 74.0, w - pad * 2, 24.0),
                   int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), comp)

        # Monumental number on left + crisp 3-stat architectural column on right
        f_big = _fit_font(big_num, 520.0, 108.0, 58.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(pad, 102.0, 560.0, 128.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), big_num)

        # Right side mini-ledger (3 clean stacked figures)
        rx = 656.0
        rw = w - pad - rx
        right_stats = [
            ("DAILY AVERAGE", f"{human(avg_day)} / day", TEXT_BRIGHT),
            ("GENERATED OUTPUT", human(shown.output) if full.output else "—", c3),
            ("CACHE EFFICIENCY", f"{round(rate * 100)}% read from cache" if rate is not None else "—", c2),
        ]
        for idx, (lbl, val, col) in enumerate(right_stats):
            sy = 104.0 + idx * 42.0
            if idx > 0:
                _draw_rule(p, rx, sy - 6.0, w - pad, sy - 6.0, SUBLINE)
            p.setFont(_font_mono(10.0, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QRectF(rx, sy, rw * 0.48, 28.0),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), lbl)
            p.setFont(_font_mono(13.5, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QRectF(rx, sy, rw, 28.0),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), val)

        # Delta tag under monumental number
        if delta is not None:
            _draw_tag(p, pad, 234.0, delta[0], delta[1], bg=_alpha(delta[1], 22), bd=_alpha(delta[1], 88),
                      pt=10.5, height=26.0)

        # Full-width Token Anatomy ribbon
        _draw_token_anatomy(p, QRectF(pad, 276.0, w - pad * 2, 12.0), full,
                            accent=c1, progress=progress, legend_pt=10.5)

        # Lower half: Architectural bar field panel
        chart_r = QRectF(pad, 336.0, w - pad * 2, h - 392.0)
        _draw_panel(p, chart_r, radius=18.0)
        p.setFont(_font_mono(10.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(chart_r.left() + 26.0, chart_r.top() + 30.0), chart_title)
        if full.peak is not None:
            p.setPen(c2)
            p.drawText(QRectF(chart_r.left() + 26.0, chart_r.top() + 14.0, chart_r.width() - 52.0, 24.0),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"PEAK  {full.peak[0].strftime('%d %b').upper()}  ·  {human(full.peak[1])}")
        _draw_editorial_bars(p, chart_r.adjusted(26.0, 48.0, -26.0, -14.0), series_vals, series_labels,
                             _mix_qcol(c1, SURFACE_ALT, 0.25), c2, progress=progress,
                             label_pt=10.5, show_peak_label=show_peak)
    else:
        pad = 56.0
        # Vertical Story: Monumental Typography Top -> Anatomy -> Tall Architectural Chart
        p.setFont(_font_mono(16.0, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(pad, 168.0), "TOTAL TOKEN VOLUME")

        f_big = _fit_font(big_num, w - pad * 2, 164.0, 82.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(pad, 190.0, w - pad * 2, 196.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), big_num)

        p.setFont(_font_mono(18.0, QFont.Weight.Bold))
        p.setPen(c2)
        p.drawText(QPointF(pad, 412.0), comp)

        if delta is not None:
            _draw_tag(p, pad, 444.0, delta[0], delta[1], bg=_alpha(delta[1], 24), bd=_alpha(delta[1], 92),
                      pt=15.0, height=40.0)

        # 3-column hairline metric strip
        strip_y = 528.0
        _draw_rule(p, pad, strip_y, w - pad, strip_y, HAIRLINE)
        _draw_rule(p, pad, strip_y + 132.0, w - pad, strip_y + 132.0, HAIRLINE)
        m_items = [
            ("DAILY AVG", human(avg_day), TEXT_BRIGHT),
            ("OUTPUT", human(shown.output) if full.output else "—", c3),
            ("CACHE HIT", f"{round(rate * 100)}%" if rate is not None else "—", c2),
        ]
        cw = (w - pad * 2) / 3.0
        for idx, (lbl, val, col) in enumerate(m_items):
            cx_l = pad + idx * cw
            if idx > 0:
                _draw_rule(p, cx_l - 12.0, strip_y + 20, cx_l - 12.0, strip_y + 112, SUBLINE)
            p.setFont(_font_mono(14.0, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(cx_l, strip_y + 42.0), lbl)
            f_v = _fit_font(val, cw - 20, 42.0, 24.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(col)
            p.drawText(QPointF(cx_l, strip_y + 104.0), val)

        # Token Anatomy
        p.setFont(_font_mono(15.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(pad, 718.0), "TOKEN ANATOMY")
        _draw_token_anatomy(p, QRectF(pad, 738.0, w - pad * 2, 20.0), full,
                            accent=c1, progress=progress, legend_pt=15.0)

        # Bar field panel
        chart_r = QRectF(pad, 864.0, w - pad * 2, h - 980.0)
        _draw_panel(p, chart_r, radius=24.0)
        p.setFont(_font_mono(17.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(chart_r.left() + 36, chart_r.top() + 48), chart_title)
        if full.peak is not None:
            p.setPen(c2)
            p.drawText(QRectF(chart_r.left() + 36, chart_r.top() + 22, chart_r.width() - 72, 38),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"PEAK {full.peak[0].strftime('%d %b').upper()} · {human(full.peak[1])}")
        _draw_editorial_bars(p, chart_r.adjusted(36, 86, -36, -24), series_vals, series_labels,
                             _mix_qcol(c1, SURFACE_ALT, 0.25), c2, progress=progress,
                             label_pt=15.5, show_peak_label=show_peak)


# --- Slide 03: TIME — Precision Horology 24h Dial + Editorial Ledger (NO Bit) ---------------------


def _draw_horology_dial(
    p: QPainter,
    cx: float,
    cy: float,
    outer_r: float,
    hours: list[float],
    c1: QColor,
    c2: QColor,
    c3: QColor,
    *,
    progress: float,
    t: float,
    label_pt: float = 11.0,
) -> None:
    """Swiss-watch-inspired 24-hour precision chronotype dial."""
    inner_r = outer_r * 0.34
    top_v = max(hours) if any(hours) else 1.0
    peak_h = max(range(24), key=lambda h: hours[h]) if any(hours) else None

    p.save()
    # Concentric hairline dial rings
    p.setBrush(Qt.BrushStyle.NoBrush)
    for frac, col in ((0.34, HAIRLINE), (0.64, SUBLINE), (0.94, HAIRLINE)):
        p.setPen(QPen(col, 1.0))
        rr = outer_r * frac
        p.drawEllipse(QPointF(cx, cy), rr, rr)

    # Fine watch bezel tick marks around outer circumference
    for hr in range(24):
        ang = math.radians(-90.0 + hr * 15.0)
        is_card = hr % 6 == 0
        r0 = outer_r * (0.94 if is_card else 0.96)
        r1 = outer_r * 1.00
        p.setPen(QPen(TEXT_MUTED if is_card else HAIRLINE, 1.6 if is_card else 1.0))
        p.drawLine(QPointF(cx + math.cos(ang) * r0, cy + math.sin(ang) * r0),
                   QPointF(cx + math.cos(ang) * r1, cy + math.sin(ang) * r1))

    # 24 radial activity beams
    for hr in range(24):
        ang = math.radians(-90.0 + hr * 15.0)
        wave = _clamp01((progress * 1.4 - (hr / 24.0) * 0.35) / 0.65) if progress < 1.0 else 1.0
        val = hours[hr] if hr < len(hours) else 0.0
        frac = (val / top_v) * wrapped.ease(wave) if top_v > 0 else 0.0
        bar_len = (outer_r * 0.90 - inner_r) * max(0.06, frac) if val > 0 else 5.0
        is_peak = hr == peak_h and val > 0
        is_night = hr in wrapped.NIGHT
        col = c2 if is_peak else (_mix_qcol(c1, LAVENDER, 0.45) if is_night else c1)
        x0, y0 = cx + math.cos(ang) * (inner_r + 3.0), cy + math.sin(ang) * (inner_r + 3.0)
        x1, y1 = cx + math.cos(ang) * (inner_r + bar_len), cy + math.sin(ang) * (inner_r + bar_len)

        pen_w = max(4.5, outer_r * (0.068 if is_peak else 0.048))
        if is_peak:
            p.setPen(QPen(_alpha(col, 64), pen_w + 8.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        p.setPen(QPen(_alpha(col, 240 if val > 0 else 36), pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))

    # Subtle sweeping second-hand needle
    sweep_a = math.radians(-90.0 + ((t * 18.0) % 360.0))
    p.setPen(QPen(_alpha(TEXT_BRIGHT, 34), 1.2))
    p.drawLine(QPointF(cx, cy), QPointF(cx + math.cos(sweep_a) * outer_r * 0.92, cy + math.sin(sweep_a) * outer_r * 0.92))

    # Center precision hub
    p.setPen(QPen(HAIRLINE, 1.2))
    p.setBrush(SURFACE)
    p.drawEllipse(QPointF(cx, cy), inner_r * 0.90, inner_r * 0.90)
    p.setFont(_font_mono(label_pt * 1.55, QFont.Weight.Black))
    p.setPen(TEXT_BRIGHT)
    mid_txt = f"{peak_h:02d}:00" if peak_h is not None else "--:--"
    p.drawText(QRectF(cx - inner_r, cy - inner_r * 0.56, inner_r * 2, inner_r * 0.72),
               int(Qt.AlignmentFlag.AlignCenter), mid_txt)
    p.setFont(_font_mono(label_pt * 0.78, QFont.Weight.Bold))
    p.setPen(c2)
    p.drawText(QRectF(cx - inner_r, cy + inner_r * 0.10, inner_r * 2, inner_r * 0.42),
               int(Qt.AlignmentFlag.AlignCenter), "PEAK HOUR")

    # Cardinal labels
    p.setFont(_font_mono(label_pt, QFont.Weight.Bold))
    p.setPen(TEXT_MUTED)
    lbl_r = outer_r * 1.11
    for hr, txt in ((0, "00"), (6, "06"), (12, "12"), (18, "18")):
        a = math.radians(-90.0 + hr * 15.0)
        lx, ly = cx + math.cos(a) * lbl_r, cy + math.sin(a) * lbl_r
        p.drawText(QRectF(lx - 26, ly - 14, 52, 28), int(Qt.AlignmentFlag.AlignCenter), txt)
    p.restore()


def _draw_time_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                     accent: Colour, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("time", accent)
    chrono_badge, chrono_line, _is_night = _chronotype(full.hours)
    delta = _delta_pill(full.seconds, full.before_seconds)
    avg_s = full.seconds / max(1, full.days_worked)
    consistency = round(full.days_worked / max(1, full.days) * 100)
    busiest = (f"{wrapped.WEEKDAYS[full.busiest[0]].capitalize()} · {duration(full.busiest[1])}"
               if full.busiest else f"{full.days_worked} active days")
    wd_labels = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
    wd_vals = [v / 3600.0 for v in full.weekdays]

    ledger = [
        ("ACTIVE DAYS", f"{full.days_worked} / {full.days}  ({consistency}%)", c1),
        ("DAILY PACE", f"{duration(avg_s)} / day", TEXT_BRIGHT),
        ("BUSIEST DAY", busiest, c3),
        ("STREAK · LONGEST",
         f"{full.best_streak}d streak · {duration(full.longest)}" if full.best_streak >= 2 else
         f"{duration(full.longest)} longest" if full.longest > 0 else "—", TEXT_BODY),
    ]

    if wide:
        pad = 48.0
        # Left: Giant precision horology dial on open canvas
        dial_cx = 310.0
        dial_cy = 344.0
        p.setFont(_font_mono(10.5, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(pad, 92.0), "24-HOUR CHRONOTYPE DIAL")
        _draw_horology_dial(p, dial_cx, dial_cy, 206.0, full.hours, c1, c2, c3,
                            progress=progress, t=t, label_pt=11.0)

        # Vertical architectural divider
        div_x = 588.0
        _draw_rule(p, div_x, 86.0, div_x, h - 68.0, HAIRLINE)

        # Right: Typographic time headline + hairline ledger + weekday rhythm strip
        rx = div_x + 40.0
        rw = w - pad - rx
        bw = _draw_tag(p, rx, 82.0, chrono_badge, TEXT_BRIGHT, bg=SURFACE, bd=_alpha(c1, 110), dot=c1)
        if delta is not None:
            _draw_tag(p, rx + bw + 10.0, 82.0, delta[0], delta[1], bg=_alpha(delta[1], 20),
                      bd=_alpha(delta[1], 88), max_w=rw - bw - 10.0)

        f_big = _fit_font(duration(shown.seconds), rw, 84.0, 48.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(rx, 118.0, rw, 98.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), duration(shown.seconds))

        p.setFont(_font_sans(15.5, QFont.Weight.Normal))
        p.setPen(TEXT_MUTED)
        p.drawText(QRectF(rx, 218.0, rw, 44.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap), chrono_line)

        # Clean hairline ledger rows
        ly = 276.0
        for idx, (lbl, val, col) in enumerate(ledger):
            _draw_rule(p, rx, ly, w - pad, ly, SUBLINE)
            p.setFont(_font_mono(10.0, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QRectF(rx, ly + 4, rw * 0.44, 34.0),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), lbl)
            p.setFont(_font_mono(13.0, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QRectF(rx, ly + 4, rw, 34.0),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       _elide(val, _font_mono(13.0, QFont.Weight.Bold), rw * 0.58))
            ly += 42.0
        _draw_rule(p, rx, ly, w - pad, ly, SUBLINE)

        # Weekday rhythm spark-bar strip at bottom right
        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(TEXT_DIM)
        p.drawText(QPointF(rx, ly + 22.0), "WEEKDAY RHYTHM")
        _draw_editorial_bars(p, QRectF(rx, ly + 30.0, rw, h - 66.0 - (ly + 30.0)),
                             wd_vals, wd_labels, _mix_qcol(c1, SURFACE_ALT, 0.30), c2,
                             progress=progress, label_pt=9.8, show_peak_label=False)
    else:
        pad = 56.0
        # Story: Monumental time header -> Large Horology Dial -> Weekday + Ledger
        bw = _draw_tag(p, pad, 140.0, chrono_badge, TEXT_BRIGHT, bg=SURFACE, bd=_alpha(c1, 110),
                       pt=15.0, height=42.0, dot=c1)
        if delta is not None:
            _draw_tag(p, pad + bw + 14.0, 140.0, delta[0], delta[1], bg=_alpha(delta[1], 20),
                      bd=_alpha(delta[1], 88), pt=14.5, height=42.0, max_w=w - pad * 2 - bw - 14)

        f_big = _fit_font(duration(shown.seconds), w - pad * 2, 134.0, 68.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(pad, 200.0, w - pad * 2, 160.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), duration(shown.seconds))

        p.setFont(_font_sans(24.0, QFont.Weight.Normal))
        p.setPen(TEXT_MUTED)
        p.drawText(QRectF(pad, 366.0, w - pad * 2, 64.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap), chrono_line)

        dial_panel = QRectF(pad, 466.0, w - pad * 2, 740.0)
        _draw_panel(p, dial_panel, radius=24.0, top_accent=c1)
        p.setFont(_font_mono(16.0, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(dial_panel.left() + 34, dial_panel.top() + 44), "24-HOUR CHRONOTYPE DIAL")
        _draw_horology_dial(p, dial_panel.center().x(), dial_panel.top() + 402.0, 278.0,
                            full.hours, c1, c2, c3, progress=progress, t=t, label_pt=16.5)

        bot_panel = QRectF(pad, 1236.0, w - pad * 2, h - 1352.0)
        _draw_panel(p, bot_panel, radius=24.0)
        ly = bot_panel.top() + 26.0
        for lbl, val, col in ledger:
            p.setFont(_font_mono(14.5, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QRectF(bot_panel.left() + 34, ly, bot_panel.width() * 0.45, 44),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), lbl)
            p.setFont(_font_mono(17.5, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QRectF(bot_panel.left() + 34, ly, bot_panel.width() - 68, 44),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), val)
            ly += 52.0
            _draw_rule(p, bot_panel.left() + 34, ly - 4, bot_panel.right() - 34, ly - 4, SUBLINE)
        _draw_editorial_bars(p, QRectF(bot_panel.left() + 34, ly + 14, bot_panel.width() - 68,
                                       bot_panel.bottom() - ly - 32),
                             wd_vals, wd_labels, _mix_qcol(c1, SURFACE_ALT, 0.30), c2,
                             progress=progress, label_pt=14.5, show_peak_label=False)


# --- Slide 04: SESSIONS — Space-Canvas Orbital Constellation (NO Bit) -----------------------------


def _draw_space_constellation(
    p: QPainter,
    cx: float,
    cy: float,
    max_r: float,
    at_once: int,
    c1: QColor,
    c2: QColor,
    c3: QColor,
    *,
    progress: float,
    t: float,
) -> None:
    """Refined Space-Canvas-inspired node constellation showing peak parallel orchestration."""
    n_nodes = max(1, min(6, at_once))
    p.save()
    # Quiet central glow
    g = QRadialGradient(QPointF(cx, cy), max_r * 0.72)
    g.setColorAt(0.0, _alpha(c1, 46))
    g.setColorAt(1.0, _alpha(c1, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(QPointF(cx, cy), max_r * 0.72, max_r * 0.72)

    node_cols = (c2, c1, c3, GOLD, SAGE, ROSE)
    for idx in range(n_nodes):
        ring_r = max_r * (0.36 + 0.60 * (idx / max(1, n_nodes - 1))) if n_nodes > 1 else max_r * 0.54
        col = node_cols[idx % len(node_cols)]
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(HAIRLINE, 1.0, Qt.PenStyle.DashLine))
        p.drawEllipse(QPointF(cx, cy), ring_r, ring_r)

        speed = (0.42 - idx * 0.05) * (1 if idx % 2 == 0 else -1)
        ang = idx * 1.25 + t * speed
        nx = cx + math.cos(ang) * ring_r * wrapped.ease(progress)
        ny = cy + math.sin(ang) * ring_r * wrapped.ease(progress)

        # Clean curved/straight telemetry edge to hub
        p.setPen(QPen(_alpha(col, 95), 1.4))
        p.drawLine(QPointF(cx, cy), QPointF(nx, ny))

        # Crisp Space-Canvas style node (halo + dark ring + colored core)
        nr = max(8.0, max_r * 0.068)
        ng = QRadialGradient(QPointF(nx, ny), nr * 2.4)
        ng.setColorAt(0.0, _alpha(col, 110))
        ng.setColorAt(1.0, _alpha(col, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ng)
        p.drawEllipse(QPointF(nx, ny), nr * 2.4, nr * 2.4)

        p.setBrush(SURFACE)
        p.setPen(QPen(col, 2.0))
        p.drawEllipse(QPointF(nx, ny), nr, nr)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawEllipse(QPointF(nx, ny), nr * 0.46, nr * 0.46)

    # Central Lead / Orchestrator hub
    cr = max(14.0, max_r * 0.11)
    p.setBrush(SURFACE_ALT)
    p.setPen(QPen(TEXT_BRIGHT, 2.0))
    p.drawEllipse(QPointF(cx, cy), cr, cr)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(c2)
    p.drawEllipse(QPointF(cx, cy), cr * 0.38, cr * 0.38)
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
    delta = _delta_pill(full.sessions, full.before_sessions)
    longest = duration(full.longest) if full.longest > 0 else "—"
    avg_dur = duration(full.avg_session) if full.avg_session > 0 else "—"
    reopened = (f"{full.brought_back} resumed ({full.carried_on} auto)" if full.carried_on
                else f"{full.brought_back} resumed" if full.brought_back > 0
                else "Fresh runs")
    multi_pct = round(full.parallel_seconds / full.seconds * 100) if full.seconds > 0 and full.parallel_seconds > 0 else 0
    pulse_vals, pulse_labels = _session_pulse_series(full)
    orbit_count = full.at_once if full.at_once >= 2 else max(1, min(4, full.projects))

    team_lbl = f"{full.teams_used} {'team' if full.teams_used == 1 else 'teams'}"
    rows = [
        ("PEAK PARALLEL", f"{full.at_once} at once" + (f" · {multi_pct}% overlap" if multi_pct else ""), c2),
        ("LONGEST RUN", f"{longest}" + (f" · {full.deep_sessions} deep" if full.deep_sessions else ""), GOLD),
        ("AVERAGE DEPTH", f"{avg_dur}" + (f" · {full.turns:,} turns" if full.turns else ""), TEXT_BRIGHT),
        ("WORKSPACES", f"{full.projects} proj" + (f" · {team_lbl}" if full.teams_used else ""), c3),
        ("CONTINUITY", reopened, SAGE),
    ]

    if wide:
        pad = 48.0
        # Left editorial spec column
        lx = pad
        lw = 532.0
        pw = _draw_tag(p, lx, 82.0, f"UP TO {full.at_once} IN PARALLEL", TEXT_BRIGHT,
                       bg=SURFACE, bd=_alpha(c1, 110), dot=c1)
        if delta is not None:
            _draw_tag(p, lx + pw + 10.0, 82.0, delta[0], delta[1], bg=_alpha(delta[1], 20),
                      bd=_alpha(delta[1], 88), max_w=lw - pw - 10.0)

        f_big = _fit_font(f"{shown.sessions} SESSIONS", lw, 76.0, 44.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(lx, 120.0, lw, 94.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), f"{shown.sessions} SESSIONS")

        # Clean hairline spec rows
        ly = 232.0
        for lbl, val, col in rows:
            _draw_rule(p, lx, ly, lx + lw, ly, SUBLINE)
            p.setFont(_font_mono(10.0, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QRectF(lx, ly + 4, lw * 0.42, 34.0),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), lbl)
            p.setFont(_font_mono(13.0, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QRectF(lx, ly + 4, lw, 34.0),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       _elide(val, _font_mono(13.0, QFont.Weight.Bold), lw * 0.60))
            ly += 44.0
        _draw_rule(p, lx, ly, lx + lw, ly, SUBLINE)

        # Daily session pulse strip at bottom left
        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(TEXT_DIM)
        p.drawText(QPointF(lx, ly + 22.0), "DAILY SESSION PULSE")
        _draw_editorial_bars(p, QRectF(lx, ly + 30.0, lw, h - 66.0 - (ly + 30.0)),
                             pulse_vals, pulse_labels, _mix_qcol(c1, SURFACE_ALT, 0.25), c2,
                             progress=progress, label_pt=9.8, show_peak_label=False)

        # Right: Space-Canvas Constellation panel
        orbit_r = QRectF(620.0, 82.0, w - pad - 620.0, h - 144.0)
        _draw_panel(p, orbit_r, radius=20.0, top_accent=c1)
        p.setFont(_font_mono(10.5, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(orbit_r.left() + 26.0, orbit_r.top() + 32.0), "PARALLEL ORBIT CONSTELLATION")
        p.setPen(TEXT_DIM)
        p.drawText(QRectF(orbit_r.left() + 26.0, orbit_r.top() + 14.0, orbit_r.width() - 52.0, 26.0),
                   int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), f"{orbit_count} NODES")
        _draw_space_constellation(p, orbit_r.center().x(), orbit_r.center().y() + 12.0,
                                  min(orbit_r.width(), orbit_r.height()) * 0.40,
                                  orbit_count, c1, c2, c3, progress=progress, t=t)
    else:
        pad = 56.0
        pw = _draw_tag(p, pad, 140.0, f"UP TO {full.at_once} AT ONCE", TEXT_BRIGHT,
                       bg=SURFACE, bd=_alpha(c1, 110), pt=15.0, height=42.0, dot=c1)
        if delta is not None:
            _draw_tag(p, pad + pw + 14.0, 140.0, delta[0], delta[1], bg=_alpha(delta[1], 20),
                      bd=_alpha(delta[1], 88), pt=14.5, height=42.0, max_w=w - pad * 2 - pw - 14)

        f_big = _fit_font(f"{shown.sessions} SESSIONS", w - pad * 2, 120.0, 62.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(pad, 200.0, w - pad * 2, 150.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), f"{shown.sessions} SESSIONS")

        orbit_r = QRectF(pad, 376.0, w - pad * 2, 680.0)
        _draw_panel(p, orbit_r, radius=24.0, top_accent=c1)
        p.setFont(_font_mono(16.0, QFont.Weight.Bold))
        p.setPen(c1)
        p.drawText(QPointF(orbit_r.left() + 34, orbit_r.top() + 44), "PARALLEL ORBIT CONSTELLATION")
        _draw_space_constellation(p, orbit_r.center().x(), orbit_r.center().y() + 20, 266.0,
                                  orbit_count, c1, c2, c3, progress=progress, t=t)

        spec_r = QRectF(pad, 1086.0, w - pad * 2, h - 1202.0)
        _draw_panel(p, spec_r, radius=24.0)
        ly = spec_r.top() + 26.0
        for lbl, val, col in rows:
            p.setFont(_font_mono(14.5, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QRectF(spec_r.left() + 34, ly, spec_r.width() * 0.44, 46),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), lbl)
            p.setFont(_font_mono(17.5, QFont.Weight.Bold))
            p.setPen(col)
            p.drawText(QRectF(spec_r.left() + 34, ly, spec_r.width() - 68, 46),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), val)
            ly += 54.0
            _draw_rule(p, spec_r.left() + 34, ly - 4, spec_r.right() - 34, ly - 4, SUBLINE)
        p.setFont(_font_mono(14.0, QFont.Weight.Bold))
        p.setPen(TEXT_DIM)
        p.drawText(QPointF(spec_r.left() + 34, ly + 22), "DAILY SESSION PULSE")
        _draw_editorial_bars(p, QRectF(spec_r.left() + 34, ly + 36, spec_r.width() - 68,
                                       spec_r.bottom() - ly - 54),
                             pulse_vals, pulse_labels, _mix_qcol(c1, SURFACE_ALT, 0.25), c2,
                             progress=progress, label_pt=14.5, show_peak_label=False)


# --- Slide 05: TOOLS — Architectural Builder Spec Sheet (NO Bit) ----------------------------------


def _draw_model_bar(p: QPainter, rect: QRectF, models: list[tuple[str, float]], *,
                    accent: QColor, progress: float, legend_pt: float) -> None:
    cols = (accent, ICE, GOLD, LAVENDER, SAGE)
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(SUBLINE)
    r = rect.height() / 2.0
    p.drawRoundedRect(rect, r, r)

    if not models:
        p.setFont(_font_mono(legend_pt))
        p.setPen(TEXT_DIM)
        p.drawText(QPointF(rect.left(), rect.bottom() + legend_pt * 1.8), "No model breakdown yet")
        p.restore()
        return

    shown_models = [(fam, sh) for fam, sh in models[:5] if sh > 0]
    gap = 3.0
    usable = max(1.0, rect.width() * wrapped.ease(progress) - gap * max(0, len(shown_models) - 1))
    x = rect.left()
    for idx, (_fam, share) in enumerate(shown_models):
        sw = max(6.0, usable * share)
        p.setBrush(cols[idx % len(cols)])
        sr = r if idx in (0, len(shown_models) - 1) else 2.5
        p.drawRoundedRect(QRectF(x, rect.top(), min(sw, rect.right() - x), rect.height()), sr, sr)
        x += sw + gap

    lx = rect.left()
    ly = rect.bottom() + legend_pt * 1.7 + 4.0
    f = _font_mono(legend_pt, QFont.Weight.Bold)
    fm = QFontMetricsF(f)
    p.setFont(f)
    for idx, (fam, share) in enumerate(shown_models[:4]):
        col = cols[idx % len(cols)]
        txt = f"{fam.capitalize()} {round(share * 100)}%"
        tw = fm.horizontalAdvance(txt)
        if lx + tw + 22 > rect.right():
            break
        p.setBrush(col)
        p.drawEllipse(QPointF(lx + 4.0, ly - legend_pt * 0.35), 3.8, 3.8)
        p.setPen(TEXT_BODY)
        p.drawText(QPointF(lx + 13.0, ly), txt)
        lx += tw + 26.0
    p.restore()


def _draw_tools_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                      accent: Colour, names: bool, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("tools", accent)
    acc = _qcol(accent)
    top_tool_name = full.tool[0] if full.tool else "Claude"
    rpg_title, rpg_sub = _rpg_class(top_tool_name)
    tools_list = list(full.top_tools[:6]) or ([full.tool] if full.tool else [])
    max_calls = max((cnt for _, cnt in tools_list), default=1)
    total_tool_calls = sum(cnt for _, cnt in tools_list) or full.calls or 1
    bar_cols = (acc, c2, c1, c3, LAVENDER, SLATE)

    if wide:
        pad = 48.0
        # Left: Editorial craft identity lockup (NO Bit!)
        lw = 436.0
        _draw_tag(p, pad, 84.0, "CRAFT ARCHETYPE", c1, bg=_alpha(c1, 20), bd=_alpha(c1, 90), dot=c1)

        f_cls = _fit_font(rpg_title, lw, 56.0, 32.0, QFont.Weight.Black)
        p.setFont(f_cls)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(pad, 128.0, lw, 134.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap),
                   rpg_title)

        p.setFont(_font_sans(16.5, QFont.Weight.Normal))
        p.setPen(TEXT_MUTED)
        p.drawText(QRectF(pad, 268.0, lw, 58.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap), rpg_sub)

        # Monumental 2-column counter (Tool Calls | Files Edited)
        _draw_rule(p, pad, 344.0, pad + lw, 344.0, HAIRLINE)
        _draw_rule(p, pad + lw / 2.0, 360.0, pad + lw / 2.0, 456.0, SUBLINE)
        for idx, (lbl, val, col) in enumerate((
            ("TOOL CALLS", f"{full.calls:,}", acc),
            ("FILES EDITED", f"{full.files:,}", TEXT_BRIGHT),
        )):
            cx_l = pad + idx * (lw / 2.0 + 16.0)
            p.setFont(_font_mono(10.0, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(cx_l, 376.0), lbl)
            f_v = _fit_font(val, lw / 2.0 - 24, 42.0, 22.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(col)
            p.drawText(QPointF(cx_l, 434.0), val)
        _draw_rule(p, pad, 472.0, pad + lw, 472.0, HAIRLINE)

        # File extensions / top project footer
        if full.top_extensions:
            p.setFont(_font_mono(10.0, QFont.Weight.Bold))
            p.setPen(TEXT_DIM)
            p.drawText(QPointF(pad, 502.0), "MOST EDITED FILE TYPES")
            ex = pad
            for ext, cnt in full.top_extensions[:4]:
                if ex + 84 > pad + lw:
                    break
                ew = _draw_tag(p, ex, 516.0, f"{ext}  {cnt}", TEXT_BODY, pt=10.5, height=28.0, max_w=120.0)
                ex += ew + 8.0
        if names and full.top_project is not None:
            p.setFont(_font_mono(10.5, QFont.Weight.Bold))
            p.setPen(c3)
            p.drawText(QPointF(pad, 580.0), f"TOP PROJECT · {full.top_project[0]} ({round(full.top_project[1] * 100)}%)")

        # Right panel: Thin precision tool bars + Model Mix
        right_r = QRectF(524.0, 82.0, w - pad - 524.0, h - 144.0)
        _draw_panel(p, right_r, radius=20.0, top_accent=c1)
        rx = right_r.left() + 30.0
        rw = right_r.width() - 60.0
        p.setFont(_font_mono(10.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(rx, right_r.top() + 34.0), "MOST INVOKED TOOLS")

        sy = right_r.top() + 54.0
        for idx, (tname, cnt) in enumerate(tools_list[:6]):
            col = bar_cols[idx % len(bar_cols)]
            wave = _clamp01((progress * 1.4 - idx * 0.08) / 0.6) if progress < 1.0 else 1.0
            frac = (cnt / max(1, max_calls)) * wrapped.ease(wave)
            share_pct = round(cnt / total_tool_calls * 100)
            p.setFont(_font_mono(12.0, QFont.Weight.Bold))
            p.setPen(TEXT_BRIGHT)
            p.drawText(QPointF(rx, sy + 15.0), _elide(tname, _font_mono(12.0, QFont.Weight.Bold), rw - 130))
            p.setPen(TEXT_MUTED)
            p.drawText(QRectF(rx, sy, rw, 20.0), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"{cnt:,}  ·  {share_pct}%")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(SUBLINE)
            p.drawRoundedRect(QRectF(rx, sy + 24.0, rw, 8.0), 4.0, 4.0)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(rx, sy + 24.0, max(8.0, rw * frac), 8.0), 4.0, 4.0)
            sy += 48.0

        my = right_r.bottom() - 102.0
        _draw_rule(p, rx, my - 18.0, right_r.right() - 30.0, my - 18.0, SUBLINE)
        p.setFont(_font_mono(10.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(rx, my), "MODEL MIX")
        _draw_model_bar(p, QRectF(rx, my + 14.0, rw, 14.0), full.models,
                        accent=acc, progress=progress, legend_pt=10.5)
    else:
        pad = 56.0
        _draw_tag(p, pad, 140.0, "CRAFT ARCHETYPE", c1, bg=_alpha(c1, 20), bd=_alpha(c1, 90),
                  pt=15.0, height=42.0, dot=c1)
        f_cls = _fit_font(rpg_title, w - pad * 2, 92.0, 48.0, QFont.Weight.Black)
        p.setFont(f_cls)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(pad, 198.0, w - pad * 2, 126.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), rpg_title)

        p.setFont(_font_sans(24.0, QFont.Weight.Normal))
        p.setPen(TEXT_MUTED)
        p.drawText(QRectF(pad, 332.0, w - pad * 2, 68.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap), rpg_sub)

        # Counters strip
        _draw_rule(p, pad, 434.0, w - pad, 434.0, HAIRLINE)
        _draw_rule(p, pad, 566.0, w - pad, 566.0, HAIRLINE)
        _draw_rule(p, w / 2.0, 456.0, w / 2.0, 544.0, SUBLINE)
        for idx, (lbl, val, col) in enumerate((("TOOL CALLS", f"{full.calls:,}", acc), ("FILES EDITED", f"{full.files:,}", TEXT_BRIGHT))):
            cx_l = pad + idx * ((w - pad * 2) / 2.0 + 24.0)
            p.setFont(_font_mono(14.5, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(cx_l, 474.0), lbl)
            p.setFont(_font_sans(48.0, QFont.Weight.Black))
            p.setPen(col)
            p.drawText(QPointF(cx_l, 540.0), val)

        skill_r = QRectF(pad, 608.0, w - pad * 2, h - 724.0)
        _draw_panel(p, skill_r, radius=24.0, top_accent=c1)
        rx = skill_r.left() + 40.0
        rw = skill_r.width() - 80.0
        p.setFont(_font_mono(16.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(rx, skill_r.top() + 52.0), "MOST INVOKED TOOLS")

        sy = skill_r.top() + 92.0
        for idx, (tname, cnt) in enumerate(tools_list[:6]):
            col = bar_cols[idx % len(bar_cols)]
            wave = _clamp01((progress * 1.4 - idx * 0.08) / 0.6) if progress < 1.0 else 1.0
            frac = (cnt / max(1, max_calls)) * wrapped.ease(wave)
            share_pct = round(cnt / total_tool_calls * 100)
            p.setFont(_font_mono(18.5, QFont.Weight.Bold))
            p.setPen(TEXT_BRIGHT)
            p.drawText(QPointF(rx, sy + 24.0), _elide(tname, _font_mono(18.5, QFont.Weight.Bold), rw - 200))
            p.setPen(TEXT_MUTED)
            p.drawText(QRectF(rx, sy, rw, 30.0), int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                       f"{cnt:,} · {share_pct}%")
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(SUBLINE)
            p.drawRoundedRect(QRectF(rx, sy + 40.0, rw, 14.0), 7.0, 7.0)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(rx, sy + 40.0, max(16.0, rw * frac), 14.0), 7.0, 7.0)
            sy += 102.0

        my = skill_r.bottom() - 190.0
        _draw_rule(p, rx, my - 28.0, skill_r.right() - 40.0, my - 28.0, SUBLINE)
        p.setFont(_font_mono(16.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(rx, my), "MODEL MIX")
        _draw_model_bar(p, QRectF(rx, my + 24.0, rw, 22.0), full.models,
                        accent=acc, progress=progress, legend_pt=16.0)


# --- Slide 06: PROJECTS — Proportional Bento Treemap + Multi-CLI Stack (NO Bit) -------------------


def _treemap_rects(rect: QRectF, weights: list[float], gap: float = 10.0) -> list[QRectF]:
    """Clean recursive binary-split proportional treemap layout (1..5 items)."""
    if not weights:
        return []
    if len(weights) == 1:
        return [rect]
    total = sum(max(0.01, w) for w in weights)
    first_w = max(0.01, weights[0])
    frac = _clamp01(max(0.32, min(0.68, first_w / total)))
    if rect.width() >= rect.height():
        split_w = (rect.width() - gap) * frac
        r1 = QRectF(rect.left(), rect.top(), split_w, rect.height())
        r2 = QRectF(rect.left() + split_w + gap, rect.top(), rect.width() - split_w - gap, rect.height())
    else:
        split_h = (rect.height() - gap) * frac
        r1 = QRectF(rect.left(), rect.top(), rect.width(), split_h)
        r2 = QRectF(rect.left(), rect.top() + split_h + gap, rect.width(), rect.height() - split_h - gap)
    return [r1, *_treemap_rects(r2, weights[1:], gap=gap)]


def _draw_projects_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                         accent: Colour, names: bool, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("projects", accent)
    projects = list(full.top_projects[:5])
    cli_rows = list(full.clis[:3])
    cli_total = sum(tok for _, tok, _, _ in cli_rows) or 1
    tile_cols = (c1, c2, c3, GOLD, LAVENDER)
    privacy_txt = "NAMES ON · n" if names else "PRIVACY MODE · press n"

    if wide:
        pad = 48.0
        # Left editorial column: Monumental project count + CLI mix + extensions
        lw = 382.0
        _draw_tag(p, pad, 84.0, "WORKSPACES & STACK", c1, bg=_alpha(c1, 20), bd=_alpha(c1, 88), dot=c1)

        f_big = _fit_font(f"{shown.projects} PROJECTS", lw, 60.0, 34.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(pad, 126.0, lw, 84.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), f"{shown.projects} PROJECTS")

        team_txt = f" · {full.teams_used} {'team' if full.teams_used == 1 else 'teams'}" if full.teams_used else ""
        p.setFont(_font_sans(15.5, QFont.Weight.Normal))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(pad, 232.0), f"{full.files:,} files edited{team_txt}")

        # CLI MIX section
        _draw_rule(p, pad, 260.0, pad + lw, 260.0, HAIRLINE)
        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(pad, 286.0), "CLI MIX")
        cy = 304.0
        if not cli_rows:
            p.setFont(_font_mono(11.0))
            p.setPen(TEXT_DIM)
            p.drawText(QPointF(pad, cy + 16.0), "No active CLI sessions yet")
        else:
            for idx, (cid, tok, sess, _sec) in enumerate(cli_rows):
                col = tile_cols[idx % len(tile_cols)]
                pct = round(tok / cli_total * 100) if cli_total else round(100 / len(cli_rows))
                p.setFont(_font_mono(11.5, QFont.Weight.Bold))
                p.setPen(TEXT_BRIGHT)
                p.drawText(QPointF(pad, cy + 16.0), f"{_cli_label(cid)} ({sess})")
                p.setPen(col)
                p.drawText(QRectF(pad, cy, lw, 20.0),
                           int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), f"{pct}%")
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(SUBLINE)
                p.drawRoundedRect(QRectF(pad, cy + 24.0, lw, 7.0), 3.5, 3.5)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(pad, cy + 24.0, max(6.0, lw * (pct / 100.0) * wrapped.ease(progress)), 7.0),
                                  3.5, 3.5)
                cy += 46.0

        # File types at bottom left
        _draw_rule(p, pad, 466.0, pad + lw, 466.0, HAIRLINE)
        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(pad, 494.0), "LANGUAGES & FILE TYPES")
        ex = pad
        ey = 510.0
        for idx, (ext, cnt) in enumerate(full.top_extensions[:4]):
            col = tile_cols[idx % len(tile_cols)]
            if ex + 96 > pad + lw:
                break
            ew = _draw_tag(p, ex, ey, f"{ext} · {cnt}", TEXT_BODY, pt=10.5, height=28.0, max_w=132.0, dot=col)
            ex += ew + 8.0
        if not full.top_extensions:
            p.setFont(_font_mono(11.0))
            p.setPen(TEXT_DIM)
            p.drawText(QPointF(pad, ey + 18.0), "No file edits recorded")

        # Right: Proportional Bento Treemap (distinct visual composition!)
        map_outer = QRectF(464.0, 82.0, w - pad - 464.0, h - 144.0)
        _draw_panel(p, map_outer, radius=20.0)
        p.setFont(_font_mono(10.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(map_outer.left() + 26.0, map_outer.top() + 34.0), "TOKEN SHARE BY PROJECT")
        fm_p = QFontMetricsF(_font_mono(9.8, QFont.Weight.Bold))
        pw_priv = min(220.0, fm_p.horizontalAdvance(privacy_txt) + 28.0)
        _draw_tag(p, map_outer.right() - 26.0 - pw_priv, map_outer.top() + 16.0, privacy_txt,
                  c1 if names else TEXT_MUTED, bg=SURFACE_ALT, bd=_alpha(c1, 100) if names else HAIRLINE,
                  pt=9.8, height=26.0, max_w=220.0)

        area = map_outer.adjusted(24.0, 56.0, -24.0, -24.0)
        if not projects:
            p.setFont(_font_sans(16.0))
            p.setPen(TEXT_DIM)
            p.drawText(area, int(Qt.AlignmentFlag.AlignCenter), "No project activity in this window")
        else:
            rects = _treemap_rects(area, [float(tok) for _, _, tok in projects], gap=10.0)
            for idx, ((pname, share, tok), tr) in enumerate(zip(projects, rects, strict=True)):
                col = tile_cols[idx % len(tile_cols)]
                lbl = pname if names else f"Project #{idx + 1}"
                fill = _mix_qcol(SURFACE_ALT, col, 0.22 if idx == 0 else 0.11)
                _draw_panel(p, tr, radius=14.0, fill=fill, border=_alpha(col, 95 if idx == 0 else 65),
                            top_accent=col if idx == 0 else None)
                pct_txt = f"{round(share * 100)}%"
                pad_in = 14.0
                inner_w = max(24.0, tr.width() - pad_in * 2)
                p.setFont(_font_mono(11.0 if tr.height() > 90 else 9.8, QFont.Weight.Bold))
                p.setPen(TEXT_BRIGHT)
                p.drawText(QPointF(tr.left() + pad_in, tr.top() + 24.0),
                           _elide(lbl, _font_mono(11.0, QFont.Weight.Bold), inner_w))

                if tr.height() >= 110.0:
                    f_pct = _fit_font(pct_txt, inner_w, 42.0 if idx == 0 else 28.0, 18.0, QFont.Weight.Black)
                    p.setFont(f_pct)
                    p.setPen(col if idx == 0 else TEXT_BRIGHT)
                    p.drawText(QPointF(tr.left() + pad_in, tr.bottom() - 36.0), pct_txt)
                    p.setFont(_font_mono(10.5, QFont.Weight.Bold))
                    p.setPen(TEXT_MUTED)
                    p.drawText(QPointF(tr.left() + pad_in, tr.bottom() - 14.0), human(tok))
                else:
                    p.setFont(_font_mono(11.5, QFont.Weight.Bold))
                    p.setPen(col)
                    p.drawText(QPointF(tr.left() + pad_in, tr.bottom() - 14.0), f"{pct_txt} · {human(tok)}")
    else:
        pad = 56.0
        _draw_tag(p, pad, 140.0, "WORKSPACES & STACK", c1, bg=_alpha(c1, 20), bd=_alpha(c1, 88),
                  pt=15.0, height=42.0, dot=c1)
        f_big = _fit_font(f"{shown.projects} PROJECTS", w - pad * 2, 112.0, 56.0, QFont.Weight.Black)
        p.setFont(f_big)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(pad, 198.0, w - pad * 2, 136.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), f"{shown.projects} PROJECTS")

        team_txt = f" · {full.teams_used} {'team' if full.teams_used == 1 else 'teams'}" if full.teams_used else ""
        p.setFont(_font_sans(24.0, QFont.Weight.Normal))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(pad, 366.0), f"{full.files:,} files edited{team_txt}")

        # Treemap panel
        map_outer = QRectF(pad, 424.0, w - pad * 2, 920.0)
        _draw_panel(p, map_outer, radius=24.0, top_accent=c1)
        p.setFont(_font_mono(16.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(map_outer.left() + 36, map_outer.top() + 50), "TOKEN SHARE BY PROJECT")
        p.setFont(_font_mono(14.0, QFont.Weight.Bold))
        p.setPen(c1 if names else TEXT_DIM)
        p.drawText(QRectF(map_outer.left() + 36, map_outer.top() + 26, map_outer.width() - 72, 34),
                   int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), privacy_txt)

        area = map_outer.adjusted(32, 82, -32, -32)
        if projects:
            rects = _treemap_rects(area, [float(tok) for _, _, tok in projects], gap=14.0)
            for idx, ((pname, share, tok), tr) in enumerate(zip(projects, rects, strict=True)):
                col = tile_cols[idx % len(tile_cols)]
                lbl = pname if names else f"Project #{idx + 1}"
                fill = _mix_qcol(SURFACE_ALT, col, 0.22 if idx == 0 else 0.11)
                _draw_panel(p, tr, radius=18.0, fill=fill, border=_alpha(col, 95 if idx == 0 else 65))
                p.setFont(_font_mono(17.0, QFont.Weight.Bold))
                p.setPen(TEXT_BRIGHT)
                p.drawText(QPointF(tr.left() + 22, tr.top() + 38),
                           _elide(lbl, _font_mono(17.0, QFont.Weight.Bold), max(40.0, tr.width() - 44)))
                f_pct = _fit_font(f"{round(share * 100)}%", max(40.0, tr.width() - 44), 56.0 if idx == 0 else 38.0, 22.0, QFont.Weight.Black)
                p.setFont(f_pct)
                p.setPen(col if idx == 0 else TEXT_BRIGHT)
                p.drawText(QPointF(tr.left() + 22, tr.bottom() - 56), f"{round(share * 100)}%")
                p.setFont(_font_mono(15.5, QFont.Weight.Bold))
                p.setPen(TEXT_MUTED)
                p.drawText(QPointF(tr.left() + 22, tr.bottom() - 22), human(tok))

        # Bottom stack panel (CLI + file types)
        bot = QRectF(pad, 1374.0, w - pad * 2, h - 1490.0)
        _draw_panel(p, bot, radius=24.0)
        bx = bot.left() + 36.0
        p.setFont(_font_mono(15.5, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(bx, bot.top() + 48), "CLI MIX & LANGUAGES")
        cx = bx
        for idx, (cid, tok, sess, _sec) in enumerate(cli_rows):
            col = tile_cols[idx % len(tile_cols)]
            pct = round(tok / cli_total * 100) if cli_total else round(100 / len(cli_rows))
            pw = _draw_tag(p, cx, bot.top() + 72, f"{_cli_label(cid)} {pct}% ({sess})", TEXT_BRIGHT,
                           pt=15.0, height=44.0, max_w=340.0, dot=col)
            cx += pw + 12.0
        ex = bx
        for idx, (ext, cnt) in enumerate(full.top_extensions[:4]):
            col = tile_cols[idx % len(tile_cols)]
            ew = _draw_tag(p, ex, bot.top() + 144, f"{ext} · {cnt}", TEXT_BODY,
                           pt=15.0, height=42.0, max_w=220.0, dot=col)
            ex += ew + 12.0


# --- Slide 07: HIGHLIGHTS — Champagne-Gold Trophy Folio + Weekday Rhythm (NO Bit) -----------------


def _draw_highlights_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                           accent: Colour, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("highlights", accent)
    earned = wrapped.milestones(full)
    rate = wrapped.cache_hit_rate(full)
    wd_labels = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
    wd_vals = [v / 3600.0 for v in full.weekdays]

    if wide:
        pad = 48.0
        # Left: Numbered editorial milestone plaques (01..06, champagne gold + hairline)
        lw = 668.0
        _draw_tag(p, pad, 82.0, f"{len(earned)} MILESTONES UNLOCKED", c1,
                  bg=_alpha(c1, 22), bd=_alpha(c1, 95), dot=c1)

        if not earned:
            empty_r = QRectF(pad, 130.0, lw, h - 192.0)
            _draw_panel(p, empty_r, radius=18.0)
            p.setFont(_font_sans(17.0))
            p.setPen(TEXT_MUTED)
            p.drawText(empty_r.adjusted(40, 0, -40, 0),
                       int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap),
                       "Run your first sessions in this period to unlock achievements and rhythm milestones.")
        else:
            gw = (lw - 14.0) / 2.0
            gh = 144.0
            for idx, (m_title, m_val) in enumerate(earned[:6]):
                mr = QRectF(pad + (idx % 2) * (gw + 14.0), 130.0 + (idx // 2) * (gh + 14.0), gw, gh)
                is_first = idx == 0
                _draw_panel(p, mr, radius=16.0,
                            fill=_mix_qcol(SURFACE, c1, 0.08) if is_first else SURFACE_GLASS,
                            border=_alpha(c1, 110) if is_first else HAIRLINE,
                            top_accent=c1 if is_first else None)
                p.setFont(_font_mono(10.0, QFont.Weight.Bold))
                p.setPen(c1)
                p.drawText(QPointF(mr.left() + 18.0, mr.top() + 28.0), f"{idx + 1:02d}")
                p.setPen(TEXT_MUTED)
                p.drawText(QPointF(mr.left() + 44.0, mr.top() + 28.0),
                           _elide(m_title, _font_mono(10.0, QFont.Weight.Bold), gw - 62.0))
                _draw_rule(p, mr.left() + 18.0, mr.top() + 40.0, mr.right() - 18.0, mr.top() + 40.0, SUBLINE)
                f_v = _fit_font(m_val, gw - 36.0, 26.0, 15.0, QFont.Weight.Black)
                p.setFont(f_v)
                p.setPen(TEXT_BRIGHT)
                p.drawText(QRectF(mr.left() + 18.0, mr.top() + 52.0, gw - 36.0, 74.0),
                           int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                           _elide(m_val, f_v, gw - 36.0))

        # Right: Architectural Efficiency & Weekday Intensity column
        rx = pad + lw + 28.0
        rw = w - pad - rx
        right_r = QRectF(rx, 82.0, rw, h - 144.0)
        _draw_panel(p, right_r, radius=20.0)

        ix = right_r.left() + 26.0
        iw = right_r.width() - 52.0
        # Top 2 stacked editorial callouts
        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(ix, right_r.top() + 34.0), "CACHE EFFICIENCY")
        p.setFont(_font_sans(44.0, QFont.Weight.Black))
        p.setPen(c3)
        p.drawText(QPointF(ix, right_r.top() + 92.0), f"{round(rate * 100)}%" if rate is not None else "—")

        _draw_rule(p, ix, right_r.top() + 114.0, right_r.right() - 26.0, right_r.top() + 114.0, SUBLINE)

        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(ix, right_r.top() + 144.0), "LONGEST STREAK")
        p.setFont(_font_sans(44.0, QFont.Weight.Black))
        p.setPen(c1)
        p.drawText(QPointF(ix, right_r.top() + 202.0), f"{full.best_streak} days")

        _draw_rule(p, ix, right_r.top() + 226.0, right_r.right() - 26.0, right_r.top() + 226.0, SUBLINE)

        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(ix, right_r.top() + 256.0), "WEEKDAY INTENSITY (HOURS)")
        _draw_editorial_bars(p, QRectF(ix, right_r.top() + 272.0, iw, right_r.bottom() - (right_r.top() + 288.0)),
                             wd_vals, wd_labels, _mix_qcol(c2, SURFACE_ALT, 0.25), c1,
                             progress=progress, label_pt=10.0, show_peak_label=False)
    else:
        pad = 56.0
        _draw_tag(p, pad, 140.0, f"{len(earned)} MILESTONES UNLOCKED", c1,
                  bg=_alpha(c1, 22), bd=_alpha(c1, 95), pt=15.0, height=42.0, dot=c1)

        # Top efficiency counters
        _draw_rule(p, pad, 220.0, w - pad, 220.0, HAIRLINE)
        _draw_rule(p, pad, 368.0, w - pad, 368.0, HAIRLINE)
        _draw_rule(p, w / 2.0, 240.0, w / 2.0, 348.0, SUBLINE)
        for idx, (lbl, val, col) in enumerate((
            ("CACHE HIT RATE", f"{round(rate * 100)}%" if rate is not None else "—", c3),
            ("BEST STREAK", f"{full.best_streak} days", c1),
        )):
            cx_l = pad + idx * ((w - pad * 2) / 2.0 + 24.0)
            p.setFont(_font_mono(14.5, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(cx_l, 260.0), lbl)
            p.setFont(_font_sans(56.0, QFont.Weight.Black))
            p.setPen(col)
            p.drawText(QPointF(cx_l, 336.0), val)

        # 2x3 Milestone plaques
        gw = (w - pad * 2 - 20.0) / 2.0
        gh = 240.0
        for idx, (m_title, m_val) in enumerate(earned[:6]):
            mr = QRectF(pad + (idx % 2) * (gw + 20.0), 410.0 + (idx // 2) * (gh + 20.0), gw, gh)
            _draw_panel(p, mr, radius=20.0,
                        fill=_mix_qcol(SURFACE, c1, 0.08) if idx == 0 else SURFACE_GLASS,
                        border=_alpha(c1, 110) if idx == 0 else HAIRLINE,
                        top_accent=c1 if idx == 0 else None)
            p.setFont(_font_mono(15.0, QFont.Weight.Bold))
            p.setPen(c1)
            p.drawText(QPointF(mr.left() + 26, mr.top() + 44), f"{idx + 1:02d}")
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(mr.left() + 66, mr.top() + 44),
                       _elide(m_title, _font_mono(15.0, QFont.Weight.Bold), gw - 92))
            _draw_rule(p, mr.left() + 26, mr.top() + 64, mr.right() - 26, mr.top() + 64, SUBLINE)
            f_v = _fit_font(m_val, gw - 52, 36.0, 20.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(TEXT_BRIGHT)
            p.drawText(QRectF(mr.left() + 26, mr.top() + 84, gw - 52, 130),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       _elide(m_val, f_v, gw - 52))

        bot_r = QRectF(pad, 1216.0, w - pad * 2, h - 1332.0)
        _draw_panel(p, bot_r, radius=24.0)
        p.setFont(_font_mono(16.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(bot_r.left() + 36, bot_r.top() + 48), "WEEKDAY INTENSITY (HOURS)")
        _draw_editorial_bars(p, bot_r.adjusted(36, 78, -36, -24), wd_vals, wd_labels,
                             _mix_qcol(c2, SURFACE_ALT, 0.25), c1, progress=progress,
                             label_pt=15.5, show_peak_label=False)


# --- Slide 08: SUMMARY — Finale Shareable Poster (Bit returns in studio spotlight!) ---------------


def _draw_summary_slide(p: QPainter, w: float, h: float, shown: wrapped.Week, full: wrapped.Week,
                        accent: Colour, wide: bool, progress: float, t: float) -> None:
    c1, c2, c3 = _slide_palette("summary", accent)
    name, why = wrapped.persona(full)
    chrono_badge, _, is_night = _chronotype(full.hours)
    top_model = f"{full.models[0][0].capitalize()} {round(full.models[0][1] * 100)}%" if full.models else "—"
    top_tool = full.tool[0] if full.tool else "—"

    kpis = [
        ("TOKENS", human(shown.tokens), c1),
        ("AT WORK", duration(shown.seconds), TEXT_BRIGHT),
        ("SESSIONS", str(shown.sessions), TEXT_BRIGHT),
        ("PEAK PARALLEL", f"{full.at_once} at once", c3),
        ("TOP MODEL", top_model, c2),
        ("TOP TOOL", top_tool, SAGE),
    ]

    cache_rate = wrapped.cache_hit_rate(full)
    cli_names = " + ".join(_cli_label(c) for c, _, _, _ in full.clis[:3])
    summary_badges: list[tuple[str, QColor]] = []
    if cache_rate is not None and cache_rate >= 0.50:
        summary_badges.append((f"CACHE SHIELD · {round(cache_rate * 100)}%", SAGE))
    if len(full.clis) > 1:
        summary_badges.append((f"{len(full.clis)} CLIs · {cli_names}", c3))

    if wide:
        pad = 48.0
        # Left editorial hero: Bit free in warm spotlight + persona title + badges
        lw = 356.0
        _draw_spotlight_bit(p, pad + lw / 2.0, 224.0, 206.0, "summary", name, accent, c1,
                            t=t, progress=progress, night=is_night)

        f_n = _fit_font(name.upper(), lw, 38.0, 22.0, QFont.Weight.Black)
        p.setFont(f_n)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(pad, 344.0, lw, 78.0),
                   int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), name.upper())

        p.setFont(_font_sans(14.5, QFont.Weight.Normal))
        p.setPen(TEXT_MUTED)
        p.drawText(QRectF(pad + 10.0, 424.0, lw - 20.0, 48.0),
                   int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), why.capitalize())

        # Centered chronotype + summary badges
        fm_c = QFontMetricsF(_font_mono(10.5, QFont.Weight.Bold))
        cw_c = min(lw, fm_c.horizontalAdvance(chrono_badge) + 40.0)
        _draw_tag(p, pad + lw / 2.0 - cw_c / 2.0, 492.0, chrono_badge, TEXT_BODY,
                  pt=10.5, height=28.0, max_w=lw, dot=c3)
        if summary_badges:
            fm_b = QFontMetricsF(_font_mono(9.5, QFont.Weight.Bold))
            widths = [min(176.0, fm_b.horizontalAdvance(lbl) + 34.0) for lbl, _ in summary_badges]
            row_w = sum(widths) + 8.0 * (len(widths) - 1)
            if row_w > lw:
                summary_badges = summary_badges[:1]
                widths = widths[:1]
                row_w = widths[0]
            bx = pad + lw / 2.0 - row_w / 2.0
            for idx, (lbl, col) in enumerate(summary_badges):
                pw = _draw_tag(p, bx, 530.0, lbl, col, bg=_alpha(col, 20), bd=_alpha(col, 88),
                               pt=9.5, height=26.0, max_w=widths[idx])
                bx += pw + 8.0

        # Vertical architectural hairline separating hero from Swiss KPI grid
        div_x = pad + lw + 26.0
        _draw_rule(p, div_x, 82.0, div_x, h - 66.0, HAIRLINE)

        # Right: Unified Swiss 3x2 Hairline Bento Panel + bottom 24h Rhythm Panel
        rx = div_x + 28.0
        rw = w - pad - rx
        grid_r = QRectF(rx, 82.0, rw, 314.0)
        _draw_panel(p, grid_r, radius=18.0, top_accent=c1)
        cw = grid_r.width() / 3.0
        ch = grid_r.height() / 2.0
        _draw_rule(p, grid_r.left() + cw, grid_r.top() + 18, grid_r.left() + cw, grid_r.bottom() - 18, SUBLINE)
        _draw_rule(p, grid_r.left() + 2 * cw, grid_r.top() + 18, grid_r.left() + 2 * cw, grid_r.bottom() - 18, SUBLINE)
        _draw_rule(p, grid_r.left() + 18, grid_r.top() + ch, grid_r.right() - 18, grid_r.top() + ch, SUBLINE)

        for idx, (lbl, val, col) in enumerate(kpis):
            rr, cc = divmod(idx, 3)
            cell = QRectF(grid_r.left() + cc * cw + 22, grid_r.top() + rr * ch + 18, cw - 44, ch - 36)
            p.setFont(_font_mono(10.0, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(cell.left(), cell.top() + 18), lbl)
            f_v = _fit_font(val, cell.width(), 36.0, 18.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(col)
            p.drawText(QRectF(cell.left(), cell.top() + 34, cell.width(), cell.height() - 34),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       _elide(val, f_v, cell.width()))

        eq_r = QRectF(rx, 412.0, rw, h - 474.0)
        _draw_panel(p, eq_r, radius=18.0)
        p.setFont(_font_mono(10.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(eq_r.left() + 22.0, eq_r.top() + 28.0), "24-HOUR RHYTHM")
        p.setPen(c2)
        p.drawText(QRectF(eq_r.left() + 22.0, eq_r.top() + 12.0, eq_r.width() - 44.0, 24.0),
                   int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                   _elide(_token_comparison(full), _font_mono(10.0, QFont.Weight.Bold), eq_r.width() * 0.54))
        _draw_editorial_bars(p, eq_r.adjusted(22.0, 42.0, -22.0, -10.0), list(full.hours),
                             [f"{hr:02d}" if hr % 6 == 0 else "" for hr in range(24)],
                             _mix_qcol(c3, SURFACE_ALT, 0.28), c1, progress=progress,
                             label_pt=9.8, show_peak_label=False)
    else:
        pad = 56.0
        # Vertical 1080x1920 All-in-One Shareable Editorial Story Poster
        _draw_spotlight_bit(p, pad + 168.0, 344.0, 286.0, "summary", name, accent, c1,
                            t=t, progress=progress, night=is_night)

        tx = pad + 356.0
        tw = w - pad - tx
        cw_c = _draw_tag(p, tx, 168.0, chrono_badge, TEXT_BODY, pt=14.0, height=38.0, dot=c3)
        bx = tx + cw_c + 10.0
        for lbl, col in summary_badges:
            avail = w - pad - bx
            if avail < 150:
                break
            pw = _draw_tag(p, bx, 168.0, lbl, col, bg=_alpha(col, 20), bd=_alpha(col, 88),
                           pt=12.5, height=38.0, max_w=avail)
            bx += pw + 10.0

        f_n = _fit_font(name.upper(), tw, 64.0, 34.0, QFont.Weight.Black)
        p.setFont(f_n)
        p.setPen(TEXT_BRIGHT)
        p.drawText(QRectF(tx, 224.0, tw, 174.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap),
                   name.upper())

        p.setFont(_font_sans(22.0, QFont.Weight.Normal))
        p.setPen(TEXT_MUTED)
        p.drawText(QRectF(tx, 404.0, tw, 118.0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap), why.capitalize())

        # 2x3 Unified Swiss Hairline KPI Grid
        grid_r = QRectF(pad, 566.0, w - pad * 2, 760.0)
        _draw_panel(p, grid_r, radius=24.0, top_accent=c1)
        cw = grid_r.width() / 2.0
        ch = grid_r.height() / 3.0
        _draw_rule(p, grid_r.center().x(), grid_r.top() + 28, grid_r.center().x(), grid_r.bottom() - 28, SUBLINE)
        _draw_rule(p, grid_r.left() + 28, grid_r.top() + ch, grid_r.right() - 28, grid_r.top() + ch, SUBLINE)
        _draw_rule(p, grid_r.left() + 28, grid_r.top() + 2 * ch, grid_r.right() - 28, grid_r.top() + 2 * ch, SUBLINE)

        for idx, (lbl, val, col) in enumerate(kpis):
            rr, cc = divmod(idx, 2)
            cell = QRectF(grid_r.left() + cc * cw + 34, grid_r.top() + rr * ch + 28, cw - 68, ch - 56)
            p.setFont(_font_mono(16.0, QFont.Weight.Bold))
            p.setPen(TEXT_MUTED)
            p.drawText(QPointF(cell.left(), cell.top() + 24), lbl)
            f_v = _fit_font(val, cell.width(), 60.0, 30.0, QFont.Weight.Black)
            p.setFont(f_v)
            p.setPen(col)
            p.drawText(QRectF(cell.left(), cell.top() + 48, cell.width(), cell.height() - 48),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                       _elide(val, f_v, cell.width()))

        # Bottom 24h Rhythm Panel
        eq_r = QRectF(pad, 1358.0, w - pad * 2, h - 1474.0)
        _draw_panel(p, eq_r, radius=24.0)
        p.setFont(_font_mono(16.0, QFont.Weight.Bold))
        p.setPen(TEXT_MUTED)
        p.drawText(QPointF(eq_r.left() + 34, eq_r.top() + 44), "24-HOUR RHYTHM")
        p.setPen(c2)
        p.drawText(QRectF(eq_r.left() + 34, eq_r.top() + 18, eq_r.width() - 68, 36),
                   int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                   _elide(_token_comparison(full), _font_mono(14.5, QFont.Weight.Bold), eq_r.width() * 0.56))
        _draw_editorial_bars(p, eq_r.adjusted(34, 68, -34, -18), list(full.hours),
                             [f"{hr:02d}" if hr % 6 == 0 else "" for hr in range(24)],
                             _mix_qcol(c3, SURFACE_ALT, 0.28), c1, progress=progress,
                             label_pt=15.5, show_peak_label=False)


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
    fixed = list(pinned or []) + [(10, 10, 13), (245, 244, 240)]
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
    """Render one animated slide: smooth count-up entrance followed by subtle living motion."""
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
    pinned = [
        accent,
        (slide_col.red(), slide_col.green(), slide_col.blue()),
        (229, 185, 107), (107, 166, 229), (94, 194, 147), (157, 139, 224),
    ]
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
    """Save the full Wrapped Story Reel as an Instagram-ready H.264 .mp4 when ffmpeg is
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

    delay_cs = max(4, round(100 / max(1, fps)))
    gif_data = encode_moving(images, accent, "summary", delays=[delay_cs] * len(images))
    path = card.save_data(gif_data, wrapped.filename(week, shape, "reel", "gif"), folder)
    return path, "Animated Story GIF"
