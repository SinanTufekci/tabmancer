"""The card over the empty Sessions panel while the window's first reading goes (Sinan's pick A, 2026-12-02): animated
Bit hovering in an obsidian stage bay beside an illuminated progress track and step chips ('your sessions', then
'teams'). A reading that fails turns it amber and says why, with Try again; tabmancer tries again by itself at the
next poll too. Respects motion == 'off' (crisp still pose, no timer) and bit == 'away' (no Bit, full-width card)."""

from __future__ import annotations

import functools
import math

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QPushButton, QWidget

from .. import bitart
from ..store import SESSIONS_STEP, TEAMS_STEP
from . import bitpet, look, teamgraph

TITLE = "Reading your sessions…"
FAILED = "Could not read your sessions"
FAILED_SUB = "The reading stopped; nothing was changed. tabmancer tries again by itself too."
TRY_AGAIN = "Try again"
STEPS = ((SESSIONS_STEP, "your sessions"), (TEAMS_STEP, "teams"))
SESSIONS_SHARE = 0.85  # of the line, the transcripts' part; the teams the rest
SIZE = (660, 212)
BIT_SCALE = 1
GAP = 22
ANIM_MS = 62

_STAGE_PARTICLES: tuple[tuple[float, float, float, float, float], ...] = (
    (0.18, 0.28, 0.0, 1.5, 0.8),
    (0.82, 0.22, 1.4, 1.8, 1.1),
    (0.24, 0.72, 2.5, 1.3, 0.9),
    (0.76, 0.66, 3.8, 1.6, 1.2),
    (0.50, 0.18, 5.1, 1.2, 0.7),
    (0.38, 0.80, 0.9, 1.4, 1.0),
)


def transcripts_words(done: int, of: int) -> str:
    if not of:
        return "No transcripts in these days yet"
    return f"{done} of {of} transcripts"


@functools.lru_cache(maxsize=48)
def _bit_frame(step: str, phase: int, blink: bool, animated: bool) -> QPixmap:
    """Cached 2x HiDPI Bit sprite for the loading stage bay (jetpack hover on sessions, cheerful bounce on teams)."""
    if not animated:
        pose = bitart.Pose(
            prop="gear",
            look=(0.35, 0.15),
            beacon=0.9,
            chest=0.85,
        )
        return bitpet.sprite(bitart.Frame(pose))

    p = phase % 8
    ang = (2.0 * math.pi * p) / 8.0
    sway = math.sin(ang)
    if step == TEAMS_STEP:
        wave = 16.0 * math.sin(ang * 2.0)
        eyes = "star" if p in (2, 6) else "happy"
        pose = bitart.Pose(
            lift=6.0 + 1.5 * sway,
            tilt=3.2 * sway,
            antenna=7.0 * sway,
            tucked=True,
            left=bitart.Arm("raise", -24.0 + wave),
            right=bitart.Arm("raise", 24.0 - wave),
            eyes=eyes,
            blush=True,
            look=(0.45, -0.1),
            beacon=1.0,
            chest=0.95,
        )
        stars = [
            bitart.Effect("star", 20.0 + 3.0 * sway, 24.0 - 2.0 * math.cos(ang), size=1.0, alpha=0.9),
            bitart.Effect("star", 90.0 - 3.0 * sway, 22.0 + 2.0 * math.cos(ang), size=0.85, alpha=0.85),
        ]
        return bitpet.sprite(bitart.Frame(pose, stars), jetpack=(0.95, p % 4, 1))

    pose = bitart.Pose(
        lift=6.0,
        tilt=3.5 * sway,
        antenna=5.5 * sway,
        tucked=True,
        eyes="blink" if blink else "open",
        look=(0.55, 0.12),
        beacon=0.70 + 0.30 * (0.5 + 0.5 * math.cos(ang)),
        chest=0.80,
    )
    return bitpet.sprite(bitart.Frame(pose), jetpack=(0.82, p % 4, 1))


class LoadingCard(QWidget):
    """Obsidian glass stage card centred over Sessions while initial discovery runs."""

    retry = Signal()  # Try again, after a reading failed

    def __init__(self, over: QWidget, accent: str, with_bit: bool = True) -> None:
        super().__init__(over)
        self.setObjectName("loadingcard")
        self.accent = accent
        self.with_bit = with_bit
        self.step, self.done_files, self.of = SESSIONS_STEP, 0, 0
        self.error = ""
        self._tick = 0
        self.bit = _bit_frame(SESSIONS_STEP, 0, False, animated=(with_bit and teamgraph.motion() != "off"))
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(ANIM_MS)
        self._anim_timer.timeout.connect(self._advance)

        self.again = QPushButton(TRY_AGAIN, self)
        self.again.setObjectName("tryagain")
        self.again.setFont(look.ui_font(9, bold=True))
        self.again.setCursor(Qt.CursorShape.PointingHandCursor)
        self.again.setStyleSheet(
            f"QPushButton#tryagain {{ color:{accent}; background:{look.CARD};"
            f" border:1px solid {accent}; border-radius:{look.RADIUS_SMALL}px;"
            f" padding:5px 15px; }} QPushButton#tryagain:hover {{ background:{look.HOVER}; }}"
        )
        self.again.clicked.connect(self.retry)
        self.again.hide()

        self.resize(*SIZE)
        over.installEventFilter(self)
        self.place()
        self.raise_()
        self.show()
        self._sync_anim()

    # --- animation & lifecycle ------------------------------------------------------------------

    def _animated(self) -> bool:
        return bool(self.with_bit and not self.error and teamgraph.motion() != "off")

    def _sync_anim(self) -> None:
        if self._animated() and self.isVisible():
            if not self._anim_timer.isActive():
                self._anim_timer.start()
        elif self._anim_timer.isActive():
            self._anim_timer.stop()

    def _advance(self) -> None:
        if not self._animated():
            self._anim_timer.stop()
            return
        self._tick = (self._tick + 1) % 640
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_anim()

    def hideEvent(self, event) -> None:
        self._anim_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:
        self._anim_timer.stop()
        super().closeEvent(event)

    # --- what it says ---------------------------------------------------------------------------

    def told(self, step: str, done: int, of: int) -> None:
        """A step of the reading (DashboardStore.progress, by the relay): the transcripts read so far, or the teams."""
        if step == SESSIONS_STEP:
            self.done_files, self.of = done, of
        self.step, self.error = step, ""
        self.again.hide()
        self._sync_anim()
        self.update()

    def failed(self, error: str) -> None:
        """The reading failed: why, and Try again (the window shows Bit on its floors meanwhile)."""
        self.error = error
        self.with_bit = False  # Bit is on its floors from now on (the window's): never two of it
        self._anim_timer.stop()
        self.again.show()
        self.place_button()
        self.update()

    def share(self) -> float:
        """How much of the line is full: the transcripts read, then the teams."""
        if self.step == TEAMS_STEP:
            return SESSIONS_SHARE + (1 - SESSIONS_SHARE) / 2
        return SESSIONS_SHARE * (self.done_files / self.of if self.of else 0.0)

    def sub_words(self) -> str:
        if self.error:
            return FAILED_SUB
        if self.step == TEAMS_STEP:
            return f"{transcripts_words(self.of, self.of)} read · now your teams"
        return transcripts_words(self.done_files, self.of) + " · later starts read only what changed"

    # --- where it is ----------------------------------------------------------------------------

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.parent() and event.type() == QEvent.Type.Resize:
            self.place()
        return False

    def place(self) -> None:
        """Centred in the panel, a little above its middle; narrower in a narrow panel."""
        over = self.parentWidget()
        wide = min(SIZE[0], max(320, over.width() - 32))
        self.resize(wide, SIZE[1])
        self.move((over.width() - wide) // 2, max(8, (over.height() - SIZE[1]) // 2 - 60))
        self.place_button()

    def text_left(self) -> int:
        return GAP + (self.bit.width() * BIT_SCALE + GAP if self.with_bit and not self.error else 0)

    def place_button(self) -> None:
        self.again.adjustSize()
        self.again.move(self.text_left(), 124)

    # --- drawn ----------------------------------------------------------------------------------

    def _draw_stage_bay(self, p: QPainter, bay: QRectF) -> None:
        """Recessed obsidian bay on the left with ambient glow, horizon floor, stardust, and live Bit."""
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(bay, float(look.RADIUS), float(look.RADIUS))
        p.setClipPath(clip)

        p.fillRect(bay, QColor(look.GROUND))
        anim = self._animated()
        phase_rad = (self._tick * 0.19) if anim else 0.0
        bob_y = math.sin(phase_rad) * 4.5 if anim else 0.0
        cx, cy = bay.center().x(), bay.center().y() - 4.0 + bob_y

        glow_col = QColor(look.AMBER if self.step == TEAMS_STEP and anim else self.accent)
        glow_alpha = 54 if self.step == TEAMS_STEP else 40
        halo = QRadialGradient(QPointF(cx, cy), bay.width() * 0.62)
        c0 = QColor(glow_col)
        c0.setAlpha(glow_alpha)
        c1 = QColor(glow_col)
        c1.setAlpha(14)
        c2 = QColor(0, 0, 0, 0)
        halo.setColorAt(0.0, c0)
        halo.setColorAt(0.52, c1)
        halo.setColorAt(1.0, c2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), bay.width() * 0.62, bay.width() * 0.62)

        # Subtle horizon floor line and hover altitude shadow
        floor_y = bay.bottom() - 22.0
        p.setPen(QPen(QColor(look.LINE), 1.0))
        p.drawLine(QPointF(bay.left() + 14.0, floor_y), QPointF(bay.right() - 14.0, floor_y))
        shadow_w = 24.0 - (bob_y * 0.8)
        sh = QColor(self.accent)
        sh.setAlpha(38 if anim else 24)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sh)
        p.drawEllipse(QPointF(bay.center().x(), floor_y), shadow_w, 3.2)

        # Drifting stardust motes & celebratory sparks on teams step
        accent_c = QColor(self.accent)
        gold_c = QColor(look.AMBER)
        for idx, (fx, fy, ph, rad, spd) in enumerate(_STAGE_PARTICLES):
            drift_t = self._tick * 0.05 * spd + ph if anim else ph
            px = bay.left() + 12.0 + (bay.width() - 24.0) * fx + math.cos(drift_t * 0.9) * 5.0
            py = bay.top() + 14.0 + (floor_y - bay.top() - 20.0) * fy + math.sin(drift_t * 1.2) * 5.0
            twinkle = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(drift_t * 1.7))
            col = QColor(gold_c if (self.step == TEAMS_STEP and idx % 2 == 0) else accent_c)
            col.setAlpha(int((145 if self.step == TEAMS_STEP else 95) * twinkle))
            p.setBrush(col)
            p.drawEllipse(QPointF(px, py), rad * (1.2 if self.step == TEAMS_STEP else 1.0), rad)

        # Tiny thruster sparks underneath Bit while hovering
        if anim:
            for k in range(3):
                t_age = ((self._tick * 0.35 + k * 2.1) % 6.0) / 6.0
                sx = cx + math.sin(k * 2.4 + self._tick * 0.2) * 7.0
                sy = cy + 28.0 + t_age * 16.0
                sp_col = QColor(gold_c if k % 2 == 0 else accent_c)
                sp_col.setAlpha(int(180 * (1.0 - t_age)))
                p.setBrush(sp_col)
                p.drawEllipse(QPointF(sx, sy), 1.6 * (1.0 - t_age * 0.5), 1.6 * (1.0 - t_age * 0.5))

        frame_phase = (self._tick // 2) % 8
        blink = anim and self.step == SESSIONS_STEP and (self._tick % 48 in (44, 45))
        sprite = _bit_frame(self.step, frame_phase, blink, anim)
        draw_w = self.bit.width() * BIT_SCALE
        draw_h = self.bit.height() * BIT_SCALE
        dest = QRectF(cx - draw_w / 2.0, cy - draw_h / 2.0, draw_w, draw_h).toRect()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(dest, sprite)
        p.restore()

        p.setPen(QPen(QColor(look.LINE), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(bay, float(look.RADIUS), float(look.RADIUS))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        card_r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(look.LINE), 1.0))
        p.setBrush(QColor(look.PANEL))
        p.drawRoundedRect(card_r, look.RADIUS, look.RADIUS)

        # Crisp top rim copper/amber highlight bar
        rim_col = QColor(look.AMBER if self.error else self.accent)
        rim_col.setAlpha(215)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(rim_col)
        p.drawRoundedRect(QRectF(1.0, 1.0, max(0.0, self.width() - 2.0), 2.5), 1.5, 1.5)

        left = self.text_left()
        right = self.width() - 26

        if self.with_bit and not self.error:
            bay = QRectF(14.0, 16.0, max(60.0, float(left - 24)), float(self.height() - 32))
            self._draw_stage_bay(p, bay)

        # Micro-eyebrow brand label
        p.setFont(look.ui_font(7.5, bold=True))
        p.setPen(QColor(look.AMBER if self.error else self.accent))
        p.drawText(left, 30, "TABMANCER")

        # Main title
        p.setFont(look.ui_font(13, bold=True))
        p.setPen(QColor(look.AMBER if self.error else look.TEXT))
        p.drawText(QRect(left, 34, max(40, right - left), 24),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(FAILED if self.error else TITLE,
                                              Qt.TextElideMode.ElideRight, max(40, right - left)))

        # Subtitle + live percentage on the right when counting transcripts
        pct_w = 0
        if not self.error:
            pct_text = f"{round(self.share() * 100)}%" if self.of > 0 else "…"
            p.setFont(look.font(8.5, bold=True))
            pct_w = int(p.fontMetrics().horizontalAdvance(pct_text)) + 10
            p.setPen(QColor(self.accent if self.of > 0 else look.MUTED))
            p.drawText(QRect(right - pct_w, 60, pct_w, 22),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, pct_text)

        p.setFont(look.ui_font(9.2))
        p.setPen(QColor(look.MUTED))
        sub_avail = max(40, right - left - pct_w)
        p.drawText(QRect(left, 60, sub_avail, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(self.sub_words(), Qt.TextElideMode.ElideRight, sub_avail))

        if self.error:
            p.setFont(look.ui_font(9.2))
            p.setPen(QColor(look.TEXT))
            p.drawText(QRect(left, 86, max(40, right - left), 24),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(self.error, Qt.TextElideMode.ElideRight, max(40, right - left)))
            p.end()
            return

        # Illuminated progress track (exact center row y=95 kept solid self.accent / look.LINE)
        line = QRectF(left, 92, right - left, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(look.LINE))
        p.drawRoundedRect(line, 3, 3)

        share = self.share()
        anim = self._animated()
        if share > 0:
            fill = QRectF(line.x(), line.y(), line.width() * share, line.height())
            p.setBrush(QColor(self.accent))
            p.drawRoundedRect(fill, 3, 3)
            # Subtle sliding sheen confined strictly to upper edge (y=92..93.5) so y=95 stays exact accent
            if anim and fill.width() >= 18.0:
                sweep_u = (self._tick % 28) / 28.0
                sx = fill.left() + sweep_u * max(1.0, fill.width() - 18.0)
                sg = QLinearGradient(QPointF(sx, fill.top()), QPointF(sx + 18.0, fill.top()))
                hi = QColor("#ffffff")
                hi.setAlpha(0)
                hi_mid = QColor("#ffffff")
                hi_mid.setAlpha(95)
                sg.setColorAt(0.0, hi)
                sg.setColorAt(0.5, hi_mid)
                sg.setColorAt(1.0, hi)
                p.setBrush(sg)
                p.drawRoundedRect(QRectF(sx, fill.top(), min(18.0, fill.right() - sx), 1.6), 1, 1)
        elif anim:
            # Gentle indeterminate scanner shimmer before total transcript count arrives (of == 0)
            span = min(72.0, line.width() * 0.28)
            sweep_u = 0.5 - 0.5 * math.cos(self._tick * 0.14)
            sx = line.left() + sweep_u * max(0.0, line.width() - span)
            pulse = QColor(self.accent)
            pulse.setAlpha(155)
            p.setBrush(pulse)
            p.drawRoundedRect(QRectF(sx, line.top(), span, 1.8), 1, 1)

        # Hairline step chips (y=116..140)
        x, now_idx = left, [name for name, _ in STEPS].index(self.step)
        p.setFont(look.ui_font(8.8, bold=True))
        fm = p.fontMetrics()
        for index, (_, words) in enumerate(STEPS):
            said = ("✓ " if index < now_idx else "● " if index == now_idx else "○ ") + words
            cw = int(fm.horizontalAdvance(said)) + 18
            if x + cw > right:
                break
            chip = QRectF(x, 116, cw, 24)
            if index < now_idx:
                border_c, bg_c, fg_c = look.GREEN, look.CARD, look.GREEN
            elif index == now_idx:
                border_c, bg_c, fg_c = self.accent, look.CARD, look.TEXT
            else:
                border_c, bg_c, fg_c = look.LINE, look.PANEL, look.DIM
            bc = QColor(border_c)
            if index < now_idx:
                bc.setAlpha(140)
            p.setPen(QPen(bc, 1.0))
            p.setBrush(QColor(bg_c))
            p.drawRoundedRect(chip, float(look.RADIUS_SMALL), float(look.RADIUS_SMALL))
            p.setPen(QColor(fg_c))
            p.drawText(chip, Qt.AlignmentFlag.AlignCenter, said)
            x += cw + 10

        # Quiet phase footer
        footer = ("Mapping agent teams & message buses…" if self.step == TEAMS_STEP
                  else "Discovering live & recent agent sessions…")
        p.setFont(look.ui_font(8.2))
        p.setPen(QColor(look.DIM))
        p.drawText(QRect(left, 152, max(40, right - left), 20),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(footer, Qt.TextElideMode.ElideRight, max(40, right - left)))
        p.end()
