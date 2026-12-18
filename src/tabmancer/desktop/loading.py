"""Frameless full-stage acrobatic loading overlay over Space Canvas / Sessions while initial
discovery runs: far out in open obsidian space, animated Bit performs sweeping figure-8 flights,
3D depth swoops, barrel rolls, and 360° aerial spins leaving a luminous curved stardust comet
trail — above a whisper-clean, completely frameless floating progress ribbon at lower-center.

When loading completes and an update is waiting, exposes Bit's exact live screen coordinate and
distant depth scale so Bit breaks directly out of its acrobatic loop and rockets forward in 3D
perspective into the update spotlight. Respects motion == 'off' and bit == 'away'."""

from __future__ import annotations

import functools
import math
from collections import deque

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QPushButton, QWidget

from .. import bitart, bitmoves
from ..store import SESSIONS_STEP, TEAMS_STEP
from . import bitpet, look, teamgraph

TITLE = "Reading your sessions…"
FAILED = "Could not read your sessions"
FAILED_SUB = "The reading stopped; nothing was changed. tabmancer tries again by itself too."
TRY_AGAIN = "Try again"
STEPS = ((SESSIONS_STEP, "your sessions"), (TEAMS_STEP, "teams"))
SESSIONS_SHARE = 0.85  # of the line, the transcripts' part; the teams the rest
SIZE = (680, 360)  # fallback hint before parent resize
HUD_WIDTH = 440
BIT_SCALE = 1
GAP = 28
ANIM_MS = 33  # fluid ~30 FPS acrobatic aerial motion
TRAIL_LEN = 26


def transcripts_words(done: int, of: int) -> str:
    if not of:
        return "Scanning your agent workspaces…"
    return f"{done} of {of} transcripts"


@functools.lru_cache(maxsize=192)
def _bit_acrobatic_frame(
    step: str,
    turn_q: int,
    lean_q: int,
    trick: bool,
    jet_phase: int,
    blink: bool,
    animated: bool,
) -> QPixmap:
    """Cached 2x HiDPI SDF Bit sprite tuned for sweeping distant aerial acrobatics & 360° spins."""
    if not animated:
        pose = bitart.Pose(
            prop="gear",
            look=(0.35, 0.15),
            beacon=0.9,
            chest=0.85,
        )
        return bitpet.sprite(bitart.Frame(pose))

    turn_deg = float(turn_q * 10 % 360)
    lean_deg = float(lean_q * 5)
    is_teams = step == TEAMS_STEP

    if trick or is_teams:
        eyes = "star" if (trick or jet_phase in (0, 2)) else "happy"
        arm_pose_l = bitart.Arm("raise", -24.0) if is_teams else bitart.Arm("hang", 54.0)
        arm_pose_r = bitart.Arm("raise", 24.0) if is_teams else bitart.Arm("hang", 54.0)
        pose = bitmoves.steady(bitart.Pose(
            lift=10.5,
            squash=1.06,
            turn=turn_deg,
            lean=lean_deg,
            tilt=-lean_deg * 0.3,
            tucked=True,
            left_foot=2.5,
            right_foot=1.5,
            left=arm_pose_l,
            right=arm_pose_r,
            eyes=eyes,
            blush=is_teams,
            look=(0.0 if trick else (1.8 if lean_deg >= 0 else -1.8), -0.6),
            antenna=-lean_deg * 0.8,
            beacon=1.0,
            chest=1.0,
        ))
        effects = [
            bitart.Effect("star", 16.0, 22.0, size=0.95, alpha=0.92),
            bitart.Effect("star", 94.0, 20.0, size=0.85, alpha=0.86),
        ]
        if trick:
            effects.append(bitart.Effect("spark", 55.0 - lean_deg * 0.8, 72.0, size=0.95, alpha=0.9))
        return bitpet.sprite(bitart.Frame(pose, effects), jetpack=(1.0, jet_phase % 4, 1))

    # Sweeping acrobatic cruise: leans gracefully into every turn with bright jetpack thrusters
    pose = bitmoves.steady(bitart.Pose(
        lift=9.5,
        squash=1.04,
        turn=turn_deg,
        lean=lean_deg,
        tilt=-lean_deg * 0.28,
        tucked=True,
        left_foot=2.4,
        right_foot=1.8,
        left=bitart.Arm("hang", 36.0),
        right=bitart.Arm("hang", 36.0),
        eyes="blink" if blink else "happy",
        look=(2.2 if lean_deg >= 0 else -2.2, -0.4),
        antenna=-lean_deg * 0.9,
        beacon=0.95,
        chest=0.92,
    ))
    return bitpet.sprite(bitart.Frame(pose), jetpack=(0.92, jet_phase % 4, 1))


class LoadingCard(QWidget):
    """Frameless full-stage transparent loading overlay: distant acrobatic Bit soaring & spinning
    across the open canvas above a minimal floating progress ribbon."""

    retry = Signal()  # Try again, after a reading failed

    def __init__(self, over: QWidget, accent: str, with_bit: bool = True) -> None:
        super().__init__(over)
        self.setObjectName("loadingcard")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.accent = accent
        self.with_bit = with_bit
        self.step, self.done_files, self.of = SESSIONS_STEP, 0, 0
        self.error = ""
        self._tick = 0
        # Continuous C1-smooth acrobatic flight state (zero phase/angle jumps across step transitions)
        self._phase = 0.0
        self._cur_speed = 0.050
        self._scale_boost = 0.0
        self._cur_roll = 0.0
        self._cur_turn = 0.0
        self._cur_bank = 0.0
        self._trick_kind = 0  # 0=cruise, 1=360° flip-loop, 2=360° 3D barrel spin
        self._trick_step = 0
        self._trick_len = 26
        self._trick_dir = 1.0
        self._trick_next = 1
        self._trick_cooldown = 16
        self._cur_pos = QPointF(SIZE[0] / 2.0, SIZE[1] * 0.30)
        self._cur_scale = 0.78
        self._hide_bit_for_snapshot = False
        self._trail: deque[tuple[float, float, float, bool]] = deque(maxlen=TRAIL_LEN)
        self.bit = _bit_acrobatic_frame(
            SESSIONS_STEP, 0, 0, False, 0, False, animated=(with_bit and teamgraph.motion() != "off")
        )
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(ANIM_MS)
        self._anim_timer.timeout.connect(self._advance)

        self.again = QPushButton(TRY_AGAIN, self)
        self.again.setObjectName("tryagain")
        self.again.setFont(look.ui_font(9.2, bold=True))
        self.again.setCursor(Qt.CursorShape.PointingHandCursor)
        self.again.setStyleSheet(
            f"QPushButton#tryagain {{ color:#0b0b0e; background:{accent};"
            f" border:none; border-radius:{look.RADIUS_SMALL}px;"
            f" padding:6px 18px; font-weight:600; }}"
            f"QPushButton#tryagain:hover {{ background:#e88968; }}"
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
        self._tick = (self._tick + 1) % 36000
        self._step_flight()
        self._trail.append((self._cur_pos.x(), self._cur_pos.y(), self._cur_scale, self._trick_kind != 0))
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
        """A step of the reading (DashboardStore.progress): transcripts read so far, or teams."""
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
        self._trail.clear()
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
        if not self.of:
            return transcripts_words(0, 0)
        return transcripts_words(self.done_files, self.of) + " · later starts read only what changed"

    # --- layout & distant acrobatic trajectory --------------------------------------------------

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.parent() and event.type() == QEvent.Type.Resize:
            self.place()
        return False

    def place(self) -> None:
        """Fill the host canvas/panel transparently so Bit has the entire sky for distant acrobatics."""
        over = self.parentWidget()
        if over is None:
            return
        prev_size = self.size()
        self.setGeometry(over.rect())
        if prev_size != self.size():
            self._trail.clear()
        self._sync_pose_now()
        self.place_button()

    def _hud_rect(self) -> QRectF:
        """Minimal lower-center floating HUD region (frameless)."""
        w = min(float(HUD_WIDTH), max(260.0, self.width() - 64.0))
        x = (self.width() - w) / 2.0
        # Sit cleanly in the lower-middle third so upper sky is wide open for Bit's acrobatics
        if self.with_bit and not self.error and self.height() >= 340:
            y = max(160.0, min(self.height() - 210.0, self.height() * 0.56))
        else:
            y = max(24.0, (self.height() - 160.0) / 2.0)
        return QRectF(x, y, w, 152.0)

    def text_left(self) -> int:
        return round(self._hud_rect().left())

    def text_right(self) -> int:
        return round(self._hud_rect().right())

    def progress_y(self) -> int:
        """Exact center Y pixel of the floating progress ribbon."""
        return round(self._hud_rect().top() + 79.0)

    def place_button(self) -> None:
        self.again.adjustSize()
        hud = self._hud_rect()
        self.again.move(round(hud.left()), round(hud.top() + 114.0))

    def _sky_bounds(self) -> tuple[float, float, float, float]:
        hud = self._hud_rect()
        sky_top = max(56.0, self.height() * 0.13)
        sky_bot = max(sky_top + 70.0, hud.top() - 42.0)
        cx = self.width() / 2.0
        cy = (sky_top + sky_bot) / 2.0
        rx = max(72.0, min(self.width() * 0.28, 300.0))
        ry = max(30.0, min((sky_bot - sky_top) * 0.42, 118.0))
        return cx, cy, rx, ry

    def _base_kinematics(self, phase: float, speed: float, scale_boost: float) -> tuple[float, float, float, float, float]:
        cx, cy, rx, ry = self._sky_bounds()
        x = cx + math.sin(phase) * rx
        y = cy + math.sin(phase * 2.0) * ry * 0.62 - math.cos(phase) * ry * 0.28
        vx = math.cos(phase) * rx * speed
        vy = (2.0 * math.cos(phase * 2.0) * ry * 0.62 + math.sin(phase) * ry * 0.28) * speed
        depth_u = 0.5 + 0.5 * math.cos(phase * 0.85 - 0.6)
        # Logical scale in exact Pet SPRITE_W units (0.62..0.94 distant sky; ~0.72..1.02 during teams)
        scale = 0.62 + 0.32 * depth_u + scale_boost
        return x, y, vx, vy, scale

    def _sync_pose_now(self) -> None:
        """Compute current position & angles without advancing phase (used on init and resize)."""
        cx, cy, _rx, ry = self._sky_bounds()
        if not self._animated():
            self._cur_pos = QPointF(cx, cy)
            self._cur_scale = 0.86
            self._cur_roll = 0.0
            self._cur_turn = 0.0
            self._cur_bank = 0.0
            return
        x, y, vx, vy, scale = self._base_kinematics(self._phase, self._cur_speed, self._scale_boost)
        bank = max(-20.0, min(20.0, vx * 1.45))
        base_roll = max(-16.0, min(16.0, math.degrees(math.atan2(vy, abs(vx) + 4.5)) * 0.42))
        base_turn = max(-26.0, min(26.0, bank * 1.25))
        roll_deg = base_roll
        turn_deg = base_turn
        if self._trick_kind != 0:
            u = min(1.0, self._trick_step / float(max(1, self._trick_len)))
            eased = bitmoves.ease(u)
            if self._trick_kind == 1:
                # 360° aerial flip-loop: C1-smooth additive rotation & loop lift (zero snap on entry/exit)
                roll_deg = base_roll + self._trick_dir * 360.0 * eased
                y -= math.sin(math.pi * u) * min(34.0, ry * 0.45)
                x += self._trick_dir * math.sin(2.0 * math.pi * u) * 16.0
            else:
                # 360° 3D corkscrew barrel spin: C1-smooth additive yaw turn & gentle wing rock
                turn_deg = (base_turn + self._trick_dir * 360.0 * eased) % 360.0
                roll_deg = base_roll + self._trick_dir * 18.0 * math.sin(math.pi * u)
        self._cur_pos = QPointF(x, y)
        self._cur_scale = scale
        self._cur_bank = bank
        self._cur_roll = roll_deg
        self._cur_turn = turn_deg

    def _step_flight(self) -> None:
        """Advance continuous acrobatic phase, smoothly ease speed/scale across loading phases,
        and advance stateful aerial tricks without ever jumping phase or flipping spin direction."""
        is_teams = self.step == TEAMS_STEP
        target_speed = 0.068 if is_teams else (0.058 if self.of > 0 else 0.050)
        target_boost = 0.09 if is_teams else 0.0
        self._cur_speed += (target_speed - self._cur_speed) * 0.08
        self._scale_boost += (target_boost - self._scale_boost) * 0.08
        self._phase += self._cur_speed

        if self._trick_kind != 0:
            self._trick_step += 1
            if self._trick_step >= self._trick_len:
                self._trick_kind = 0
                self._trick_step = 0
                self._trick_cooldown = 40 if is_teams else 50
        else:
            self._trick_cooldown -= 1
            if self._trick_cooldown <= 0:
                _x, _y, vx, _vy, _sc = self._base_kinematics(self._phase, self._cur_speed, self._scale_boost)
                self._trick_dir = 1.0 if vx >= 0 else -1.0
                self._trick_kind = self._trick_next
                self._trick_next = 2 if self._trick_next == 1 else 1
                self._trick_step = 0
                self._trick_len = 26

        self._sync_pose_now()

    def bit_center_local(self) -> QPointF:
        """Current live acrobatic position of Bit inside LoadingCard coordinates."""
        return QPointF(self._cur_pos)

    def bit_scale(self) -> float:
        """Current live distant depth scale of Bit in exact Pet SPRITE_W logical units."""
        return self._cur_scale

    def bit_center_global(self) -> QPoint:
        """Global screen coordinates of Bit's current acrobatic spot for seamless handoff."""
        return self.mapToGlobal(QPoint(round(self._cur_pos.x()), round(self._cur_pos.y())))

    def bit_trail_global(self, limit: int = 10) -> list[tuple[QPoint, bool]]:
        """Recent curved comet-trail points in global coordinates so Pet's Stage.glow can carry the
        wake forward seamlessly across the loading -> flight handoff frame."""
        pts = list(self._trail)[-limit:]
        return [(self.mapToGlobal(QPoint(round(x), round(y))), bool(tr)) for x, y, _s, tr in pts]

    # --- drawn (frameless open-space acrobatics + minimal floating HUD) -------------------------

    def _draw_distant_acrobatics(self, p: QPainter) -> None:
        """Distant Bit performing sweeping figure-8 swoops, barrel rolls & 360° spins with a glowing
        curved stardust comet trail across open dark space."""
        p.save()
        anim = self._animated()
        pos = self._cur_pos
        scale = self._cur_scale
        roll_deg = self._cur_roll
        turn_deg = self._cur_turn
        bank = self._cur_bank
        trick = self._trick_kind != 0
        is_teams = self.step == TEAMS_STEP
        accent_c = QColor(look.AMBER if is_teams else self.accent)
        gold_c = QColor(look.AMBER)
        ice_c = QColor(look.BLUE)

        # Build a short back-projected wake on the very first frames before _trail fills up
        points = list(self._trail)
        if anim and len(points) < 8:
            seed = []
            for back in range(14, 0, -1):
                ph_prev = self._phase - back * self._cur_speed
                px, py, _vx, _vy, ps = self._base_kinematics(ph_prev, self._cur_speed, self._scale_boost)
                seed.append((px, py, ps, False))
            points = seed[-(14 - len(points)):] + points

        # 1) Curved luminous stardust comet ribbon trailing behind Bit
        if len(points) >= 2:
            n_pts = len(points)
            for idx in range(1, n_pts):
                x0, y0, _s0, _ = points[idx - 1]
                x1, y1, s1, is_tr = points[idx]
                age = idx / float(n_pts - 1)  # 0 oldest -> 1 newest
                col = QColor(gold_c if (is_tr or is_teams) else (ice_c if idx % 5 == 0 else accent_c))
                # Soft wide outer glow ribbon
                col.setAlpha(int(58 * (age ** 1.6)))
                p.setPen(QPen(col, max(2.0, 7.5 * s1 * age), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
                # Crisp bright core thread
                col.setAlpha(int(175 * (age ** 1.8)))
                p.setPen(QPen(col, max(1.0, 2.4 * s1 * age), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(x0, y0), QPointF(x1, y1))

            # Scattered twinkling stardust motes floating off the comet wake
            p.setPen(Qt.PenStyle.NoPen)
            for idx in range(2, n_pts - 1, 2):
                tx, ty, ts, is_tr = points[idx]
                age = idx / float(n_pts - 1)
                jitter_x = math.sin(idx * 2.7 + self._tick * 0.2) * (9.0 * (1.0 - age) + 2.5)
                jitter_y = math.cos(idx * 3.1 + self._tick * 0.17) * (7.0 * (1.0 - age) + 2.5)
                mcol = QColor(gold_c if (is_tr or idx % 3 == 0) else accent_c)
                mcol.setAlpha(int(210 * age * (0.65 + 0.35 * math.sin(self._tick * 0.3 + idx))))
                mr = max(1.0, (2.2 if is_tr else 1.5) * ts * (0.5 + 0.5 * age))
                p.setBrush(mcol)
                p.drawEllipse(QPointF(tx + jitter_x, ty + jitter_y), mr, mr)

        # 2) Soft distant atmospheric halo around Bit (scales naturally with depth!)
        halo_r = 52.0 * scale
        halo = QRadialGradient(pos, halo_r)
        h0 = QColor(gold_c if (trick or is_teams) else accent_c)
        h0.setAlpha(84 if (trick or is_teams) else 56)
        h1 = QColor(h0)
        h1.setAlpha(18)
        halo.setColorAt(0.0, h0)
        halo.setColorAt(0.52, h1)
        halo.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(pos, halo_r, halo_r)

        # Expanding subtle pulse ring during aerial tricks!
        if anim and trick:
            slot_u = min(1.0, self._trick_step / float(max(1, self._trick_len)))
            ring_r = (18.0 + slot_u * 34.0) * scale
            rc = QColor(gold_c if is_teams else accent_c)
            rc.setAlpha(int(135 * (1.0 - slot_u)))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(rc, 1.3))
            p.drawEllipse(pos, ring_r, ring_r)

        # 3) Draw Bit at exact logical Pet SPRITE_W/SPRITE_H * scale (1:1 pixel match on handoff!)
        turn_q = round(turn_deg / 10.0) % 36
        lean_q = max(-4, min(4, round(bank / 5.0)))
        jet_phase = (self._tick // 2) % 4
        blink = anim and not trick and not is_teams and (self._tick % 72 in (68, 69))
        sprite = _bit_acrobatic_frame(self.step, turn_q, lean_q, trick, jet_phase, blink, anim)

        draw_w = bitpet.SPRITE_W * scale
        draw_h = bitpet.SPRITE_H * scale
        p.save()
        p.translate(pos)
        if abs(roll_deg) > 0.2:
            p.rotate(roll_deg)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.drawPixmap(QRectF(-draw_w / 2.0, -draw_h / 2.0, draw_w, draw_h), sprite, QRectF(sprite.rect()))
        p.restore()
        p.restore()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        hud = self._hud_rect()
        left = round(hud.left())
        right = round(hud.right())
        top = round(hud.top())

        # Soft radial backdrop wash ONLY behind the minimal floating text so Space Canvas's
        # empty placeholder text never bleeds through (zero box, zero border!)
        wash_c = hud.center()
        wash = QRadialGradient(wash_c, hud.width() * 0.68)
        b0 = QColor(look.GROUND)
        b0.setAlpha(246)
        b1 = QColor(look.GROUND)
        b1.setAlpha(210)
        wash.setColorAt(0.0, b0)
        wash.setColorAt(0.60, b1)
        wash.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(wash)
        p.drawEllipse(wash_c, hud.width() * 0.68, hud.height() * 0.85)

        if self.with_bit and not self.error and not self._hide_bit_for_snapshot:
            self._draw_distant_acrobatics(p)

        # Eyebrow: live pulsing dot + TABMANCER · SYNCING
        eyebrow_col = QColor(look.AMBER if self.error else self.accent)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(eyebrow_col)
        p.drawEllipse(QPointF(left + 3.5, top + 15.5), 3.0, 3.0)
        p.setFont(look.font(8.0, bold=True))
        p.setPen(eyebrow_col)
        p.drawText(left + 12, top + 19, "TABMANCER  ·  ATTENTION" if self.error else "TABMANCER  ·  SYNCING")

        # Main title
        p.setFont(look.ui_font(14.5, bold=True))
        p.setPen(QColor(look.AMBER if self.error else look.TEXT))
        p.drawText(QRect(left, top + 24, max(40, right - left), 26),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(FAILED if self.error else TITLE,
                                              Qt.TextElideMode.ElideRight, max(40, right - left)))

        # Subtitle + live percentage
        pct_w = 0
        if not self.error:
            pct_text = f"{round(self.share() * 100)}%" if self.of > 0 else "···"
            p.setFont(look.font(8.8, bold=True))
            pct_w = int(p.fontMetrics().horizontalAdvance(pct_text)) + 10
            p.setPen(QColor(self.accent if self.of > 0 else look.MUTED))
            p.drawText(QRect(right - pct_w, top + 52, pct_w, 20),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, pct_text)

        p.setFont(look.ui_font(9.0))
        p.setPen(QColor(look.MUTED))
        sub_avail = max(40, right - left - pct_w)
        p.drawText(QRect(left, top + 52, sub_avail, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(self.sub_words(), Qt.TextElideMode.ElideRight, sub_avail))

        if self.error:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.AMBER))
            p.drawRoundedRect(QRectF(left, top + 80, 3.0, 22.0), 1.5, 1.5)
            p.setFont(look.font(8.6))
            p.setPen(QColor(look.TEXT))
            p.drawText(QRect(left + 11, top + 79, max(40, right - left - 11), 24),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(self.error, Qt.TextElideMode.ElideRight, max(40, right - left - 11)))
            p.end()
            return

        # Luminous floating progress ribbon (center Y == self.progress_y())
        line_top = self.progress_y() - 3.0
        line = QRectF(left, line_top, right - left, 6.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(look.LINE))
        p.drawRoundedRect(line, 3.0, 3.0)

        share = self.share()
        anim = self._animated()
        if share > 0:
            fill = QRectF(line.x(), line.y(), line.width() * share, line.height())
            p.setBrush(QColor(self.accent))
            p.drawRoundedRect(fill, 3.0, 3.0)
            if anim:
                if fill.width() >= 20.0:
                    sweep_u = (self._tick % 28) / 28.0
                    sx = fill.left() + sweep_u * max(1.0, fill.width() - 24.0)
                    sg = QLinearGradient(QPointF(sx, fill.top()), QPointF(sx + 24.0, fill.top()))
                    sg.setColorAt(0.0, QColor(255, 255, 255, 0))
                    sg.setColorAt(0.5, QColor(255, 255, 255, 110))
                    sg.setColorAt(1.0, QColor(255, 255, 255, 0))
                    p.setBrush(sg)
                    p.drawRoundedRect(QRectF(sx, fill.top(), min(24.0, fill.right() - sx), 1.8), 1.0, 1.0)
                head_pt = QPointF(fill.right(), line.center().y())
                hg = QRadialGradient(head_pt, 10.0)
                h0 = QColor(look.AMBER if self.step == TEAMS_STEP else self.accent)
                h0.setAlpha(165)
                hg.setColorAt(0.0, h0)
                hg.setColorAt(1.0, QColor(0, 0, 0, 0))
                p.setBrush(hg)
                p.drawEllipse(head_pt, 10.0, 10.0)
        elif anim:
            span = min(116.0, line.width() * 0.32)
            sweep_u = 0.5 - 0.5 * math.cos(self._tick * 0.11)
            sx = line.left() + sweep_u * max(0.0, line.width() - span)
            cg = QLinearGradient(QPointF(sx, line.top()), QPointF(sx + span, line.top()))
            c_edge = QColor(self.accent)
            c_edge.setAlpha(0)
            c_mid = QColor(self.accent)
            c_mid.setAlpha(235)
            cg.setColorAt(0.0, c_edge)
            cg.setColorAt(0.5, c_mid)
            cg.setColorAt(1.0, c_edge)
            p.setBrush(cg)
            p.drawRoundedRect(QRectF(sx, line.top(), span, line.height()), 3.0, 3.0)

        # Frameless inline step track connected by hairline bridge
        step_y = top + 98
        x, now_idx = left, [name for name, _ in STEPS].index(self.step)
        p.setFont(look.ui_font(8.6, bold=True))
        fm = p.fontMetrics()
        for index, (_, words) in enumerate(STEPS):
            if index > 0:
                bridge_col = QColor(look.GREEN if index <= now_idx else look.LINE)
                bridge_col.setAlpha(150 if index <= now_idx else 110)
                p.setPen(QPen(bridge_col, 1.0))
                p.drawLine(QPointF(x, step_y + 12.0), QPointF(x + 18.0, step_y + 12.0))
                x += 24
            said = ("✓ " if index < now_idx else "● " if index == now_idx else "○ ") + words
            cw = int(fm.horizontalAdvance(said)) + 16
            if x + cw > right:
                break
            chip = QRectF(x, step_y, cw, 24.0)
            if index < now_idx:
                bg, bd, fg = QColor(look.GREEN), QColor(look.GREEN), QColor(look.GREEN)
                bg.setAlpha(24)
                bd.setAlpha(95)
            elif index == now_idx:
                bg, bd, fg = QColor(self.accent), QColor(self.accent), QColor(look.TEXT)
                bg.setAlpha(26)
                bd.setAlpha(130)
            else:
                bg, bd, fg = QColor(0, 0, 0, 0), QColor(0, 0, 0, 0), QColor(look.DIM)
            p.setPen(QPen(bd, 1.0) if bd.alpha() > 0 else Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(chip, look.RADIUS, look.RADIUS)
            p.setPen(fg)
            p.drawText(chip, Qt.AlignmentFlag.AlignCenter, said)
            x += cw + 6

        # Quiet phase footer
        footer = ("Mapping agent teams & message buses…" if self.step == TEAMS_STEP
                  else "Discovering live & recent agent sessions…")
        p.setFont(look.ui_font(8.2))
        p.setPen(QColor(look.DIM))
        p.drawText(QRect(left, top + 130, max(40, right - left), 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(footer, Qt.TextElideMode.ElideRight, max(40, right - left)))
        p.end()

    def spawn_hud_fade(self) -> QWidget | None:
        """Leave a lightweight ~180ms click-through dissolve of the lower HUD ribbon as Bit flies off
        on Pet, so the loading text fades out smoothly while LoadingCard itself deletes immediately."""
        host = self.parentWidget()
        if host is None or self.error or teamgraph.motion() == "off" or not self.isVisible():
            return None
        hud = self._hud_rect().adjusted(-24.0, -18.0, 24.0, 22.0).toAlignedRect().intersected(self.rect())
        if hud.width() < 20 or hud.height() < 20:
            return None
        dpr = max(1.0, float(self.devicePixelRatioF()))
        snap = QPixmap(round(hud.width() * dpr), round(hud.height() * dpr))
        snap.setDevicePixelRatio(dpr)
        snap.fill(Qt.GlobalColor.transparent)
        self._hide_bit_for_snapshot = True
        try:
            self.render(snap, QPoint(0, 0), hud)
        finally:
            self._hide_bit_for_snapshot = False
        return _HudDissolve(host, hud, snap)


class _HudDissolve(QWidget):
    """Short click-through opacity fade for the retired loading HUD ribbon (~180ms)."""

    def __init__(self, parent: QWidget, geom: QRect, snap: QPixmap) -> None:
        super().__init__(parent)
        self.setObjectName("loading-hud-dissolve")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._snap = snap
        self._alpha = 0.94
        self.setGeometry(geom)
        self.show()
        self.raise_()
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._step)
        self._timer.start()

    def _step(self) -> None:
        self._alpha = max(0.0, self._alpha - 0.17)
        if self._alpha <= 0.01:
            self._timer.stop()
            self.hide()
            self.deleteLater()
            return
        self.update()

    def paintEvent(self, _event) -> None:
        if self._alpha <= 0.01 or self._snap.isNull():
            return
        p = QPainter(self)
        p.setOpacity(self._alpha)
        p.drawPixmap(0, 0, self._snap)
        p.end()
