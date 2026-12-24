"""First-run Quick Tour overlay (TourOverlay) and Bit's interactive update speech bubble (UpdateBubble).

Both float cleanly over the desktop window in Look 2 matte carbon style without blocking Bit or the
underlying Canvas Space. UpdateBubble never executes arbitrary commands from the network: clicking
'Update now' runs only the strict allowlisted local package-manager argv from updates.upgrade_argv(), and says
"Updated" only when the new version is there and starts (updates.upgrade).
"""

from __future__ import annotations

import webbrowser
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, updates, updating
from . import look


@dataclass(frozen=True)
class TourStep:
    badge: str
    title: str
    body: str
    anchor: str  # "center", "top", "left", "bottom"


TOUR_STEPS: tuple[TourStep, ...] = (
    TourStep(
        "CANVAS SPACE",
        "All your coding agents in one living constellation",
        "Each glowing node is a session — circles are Claude Code, squares are Antigravity, "
        "hexagons are Codex.\n\n"
        "• Blue spinning arc — working now\n"
        "• Red ring & ! — needs your input\n"
        "• Cyan dashed ring & ▸ — running a background command\n"
        "• Dimmed ring — closed or paused at a limit\n\n"
        "Drag empty space to pan, scroll to zoom, or double-click to fit everything.",
        "center",
    ),
    TourStep(
        "QUICK ACTIONS & VIEWS",
        "Hover, click, pin — or switch to List anytime",
        "Hover over any node for instant actions (Open, Reply, Pin), click to inspect and send a "
        "quick reply, or right-click for the full menu.\n\n"
        "Use the top bar — or press v — to switch between Canvas Space and List. In List mode, "
        "pick Table, Kanban Board, or Live from Views (☰) or Ctrl+K. Toggle All nodes / Live only "
        "whenever you want less clutter.",
        "top",
    ),
    TourStep(
        "TEAMS & LINKS",
        "Drag sessions together to link or build a team",
        "Drag any lone session onto another session or team to either create a visual relation "
        "link (dashed line) or fuse them directly into a real collaborating team.\n\n"
        "Straight glowing spokes connect members to their lead; curved dashed arcs show peer "
        "messages, with live particle rivers flying as agents talk.",
        "center",
    ),
    TourStep(
        "POWER KEYS",
        "Projects, smart routing, and instant jumps",
        "Click any project in the left rail to spotlight and cluster its sessions ([ collapses the rail).\n\n"
        "• n — New session or team (Ctrl+R asks the cross-CLI router)\n"
        "• j — Jump straight to the next session that needs you\n"
        "• W — Open your animated Wrapped story & stats\n"
        "• Ctrl+K — Search and run any command by name",
        "left",
    ),
    TourStep(
        "MEET BIT",
        "Your desktop companion",
        "Bit walks your HUDs, follows your cursor, alerts you when a session needs you, and flies "
        "over to let you know when a new tabmancer release is ready.\n\n"
        "Try petting Bit's head, grabbing and flinging it across the window, or right-clicking Bit "
        "for jetpack hover, tricks, and cursor-follow mode!",
        "bottom",
    ),
)


def _btn_style(accent: str, *, primary: bool = False, quiet: bool = False) -> str:
    r = look.RADIUS_SMALL
    if primary:
        return (
            f"QPushButton {{ background: {accent}; color: #09090b; border: none;"
            f" border-radius: {r}px; padding: 6px 14px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: #e88968; }}"
            f"QPushButton:disabled {{ background: {look.RAISED}; color: {look.DIM}; }}"
        )
    if quiet:
        return (
            f"QPushButton {{ background: transparent; color: {look.MUTED}; border: none;"
            f" border-radius: {r}px; padding: 6px 10px; }}"
            f"QPushButton:hover {{ color: {look.TEXT}; background: {look.HOVER}; }}"
        )
    return (
        f"QPushButton {{ background: {look.RAISED}; color: {look.TEXT}; border: 1px solid {look.LINE};"
        f" border-radius: {r}px; padding: 6px 12px; }}"
        f"QPushButton:hover {{ background: {look.LIFTED}; }}"
        f"QPushButton:disabled {{ color: {look.DIM}; }}"
    )


class TourOverlay(QWidget):
    """5-step floating Quick Tour card anchored gracefully over the main window."""

    finished = Signal()

    def __init__(self, parent: QWidget, accent: str) -> None:
        super().__init__(parent)
        self.accent = accent
        self.step = 0
        self.setObjectName("quick-tour-card")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedWidth(452)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        self.badge_lbl = QLabel("")
        self.badge_lbl.setFont(look.font(8.2, bold=True))
        ac = QColor(accent)
        self.badge_lbl.setStyleSheet(
            f"color: {accent}; background: rgba({ac.red()}, {ac.green()}, {ac.blue()}, 26);"
            f" border: 1px solid rgba({ac.red()}, {ac.green()}, {ac.blue()}, 72); border-radius: {look.RADIUS_SMALL}px;"
            " padding: 2px 8px; letter-spacing: 0.6px;"
        )
        self.counter_lbl = QLabel("")
        self.counter_lbl.setFont(look.font(8.4))
        self.counter_lbl.setStyleSheet(f"color: {look.MUTED}; background: transparent;")
        head.addWidget(self.badge_lbl)
        head.addStretch(1)
        head.addWidget(self.counter_lbl)
        root.addLayout(head)

        self.title_lbl = QLabel("")
        self.title_lbl.setFont(look.ui_font(12.0, bold=True))
        self.title_lbl.setWordWrap(True)
        self.title_lbl.setStyleSheet(f"color: {look.TEXT}; background: transparent;")
        root.addWidget(self.title_lbl)

        self.body_lbl = QLabel("")
        self.body_lbl.setFont(look.ui_font(9.4))
        self.body_lbl.setWordWrap(True)
        self.body_lbl.setStyleSheet("color: #c9ccd6; background: transparent; line-height: 1.4;")
        root.addWidget(self.body_lbl)

        self.dots_lbl = QLabel("")
        self.dots_lbl.setFont(look.font(9.5))
        self.dots_lbl.setStyleSheet("background: transparent;")
        root.addWidget(self.dots_lbl)

        foot = QHBoxLayout()
        foot.setContentsMargins(0, 4, 0, 0)
        foot.setSpacing(8)
        self.skip_btn = QPushButton("Skip tour")
        self.skip_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.skip_btn.setFont(look.ui_font(9.0))
        self.skip_btn.setStyleSheet(_btn_style(accent, quiet=True))
        self.skip_btn.clicked.connect(self.dismiss)

        self.back_btn = QPushButton("← Back")
        self.back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.back_btn.setFont(look.ui_font(9.0))
        self.back_btn.setStyleSheet(_btn_style(accent))
        self.back_btn.clicked.connect(self.prev_step)

        self.next_btn = QPushButton("Next →")
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.setFont(look.ui_font(9.0, bold=True))
        self.next_btn.setStyleSheet(_btn_style(accent, primary=True))
        self.next_btn.clicked.connect(self.next_step)

        foot.addWidget(self.skip_btn)
        foot.addStretch(1)
        foot.addWidget(self.back_btn)
        foot.addWidget(self.next_btn)
        root.addLayout(foot)

        self._render_step()

    def _render_step(self) -> None:
        info = TOUR_STEPS[self.step]
        total = len(TOUR_STEPS)
        self.badge_lbl.setText(info.badge)
        self.counter_lbl.setText(f"{self.step + 1} / {total}")
        self.title_lbl.setText(info.title)
        self.body_lbl.setText(info.body)
        dots = "  ".join(
            f'<span style="color:{self.accent};">●</span>' if i == self.step
            else f'<span style="color:{look.LINE};">●</span>'
            for i in range(total)
        )
        self.dots_lbl.setText(dots)
        self.back_btn.setVisible(self.step > 0)
        self.next_btn.setText("Got it!" if self.step == total - 1 else "Next →")
        self.adjustSize()
        self.reposition()

    def reposition(self) -> None:
        host = self.parentWidget()
        if host is None:
            return
        w, h = host.width(), host.height()
        cw = min(452, max(280, w - 28))
        if self.width() != cw:
            self.setFixedWidth(cw)
        ch = self.sizeHint().height()
        self.resize(cw, ch)
        anchor = TOUR_STEPS[self.step].anchor
        if anchor == "top":
            x, y = (w - cw) // 2, 108
        elif anchor == "left":
            left_hud = host.findChild(QWidget, "canvas-left-hud")
            if left_hud is not None and left_hud.isVisible():
                x = min(w - cw - 20, left_hud.geometry().right() + 18)
                y = max(112, left_hud.geometry().top() + 24)
            else:
                x, y = min(w - cw - 20, 290), max(112, (h - ch) // 2 - 20)
        elif anchor == "bottom":
            x, y = (w - cw) // 2, max(100, h - ch - 128)
        else:
            x, y = (w - cw) // 2, max(96, (h - ch) // 2)
        self.move(max(14, min(w - cw - 14, x)), max(64, min(h - ch - 16, y)))

    def next_step(self) -> None:
        if self.step + 1 >= len(TOUR_STEPS):
            self.dismiss()
        else:
            self.step += 1
            self._render_step()

    def prev_step(self) -> None:
        if self.step > 0:
            self.step -= 1
            self._render_step()

    def dismiss(self) -> None:
        self.hide()
        self.finished.emit()
        self.deleteLater()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.dismiss()
            return
        if key in (Qt.Key.Key_Right, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.next_step()
            return
        if key == Qt.Key.Key_Left:
            self.prev_step()
            return
        super().keyPressEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        path = QPainterPath()
        path.addRoundedRect(r, float(look.RADIUS), float(look.RADIUS))
        p.fillPath(path, QColor(18, 19, 24, 246))
        p.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
        p.drawPath(path)
        # Subtle accent top bar
        bar = QPainterPath()
        bar.addRoundedRect(QRectF(r.left() + 1, r.top() + 1, r.width() - 2, 3.0), 1.5, 1.5)
        p.fillPath(bar, QColor(self.accent))
        p.end()


class UpdateSpotlight(QWidget):
    """Click-through atmospheric radial vignette behind giant Bit & UpdateBubble so Space Canvas
    nodes gently recede into cinematic depth during an update announcement."""

    def __init__(self, parent: QWidget, accent: str) -> None:
        super().__init__(parent)
        self.accent = accent
        self.setObjectName("bit-update-spotlight")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._alpha = 0.0
        self._target = 1.0
        self._focus = QPointF(parent.width() / 2.0, parent.height() * 0.56)
        self._timer = QTimer(self)
        self._timer.setInterval(24)
        self._timer.timeout.connect(self._step)
        self.setGeometry(parent.rect())

    def set_focus(self, center: QPointF) -> None:
        self._focus = QPointF(center)
        self.update()

    def fade_in(self) -> None:
        self._target = 1.0
        self.setGeometry(self.parentWidget().rect())
        self.show()
        if not self._timer.isActive():
            self._timer.start()

    def fade_out(self) -> None:
        self._target = 0.0
        if not self._timer.isActive():
            self._timer.start()

    def _step(self) -> None:
        step = 0.14
        if self._alpha < self._target:
            self._alpha = min(self._target, self._alpha + step)
        elif self._alpha > self._target:
            self._alpha = max(self._target, self._alpha - step)
        self.update()
        if abs(self._alpha - self._target) < 0.005:
            self._timer.stop()
            if self._target <= 0.0:
                self.hide()
                self.deleteLater()

    def paintEvent(self, _event) -> None:
        if self._alpha <= 0.01:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        # Soft radial vignette: gentle center dim + deeper perimeter focus
        vig = QRadialGradient(self._focus, max(w, h) * 0.72)
        vig.setColorAt(0.0, QColor(9, 9, 13, int(92 * self._alpha)))
        vig.setColorAt(0.45, QColor(9, 9, 13, int(132 * self._alpha)))
        vig.setColorAt(1.0, QColor(7, 7, 10, int(168 * self._alpha)))
        p.fillRect(self.rect(), vig)
        # Warm studio key-light halo behind giant Bit
        ac = QColor(self.accent)
        glow_r = 210.0
        glow = QRadialGradient(self._focus, glow_r)
        glow.setColorAt(0.0, QColor(ac.red(), ac.green(), ac.blue(), int(54 * self._alpha)))
        glow.setColorAt(0.55, QColor(ac.red(), ac.green(), ac.blue(), int(16 * self._alpha)))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(self._focus, glow_r, glow_r)
        p.end()


class UpdateBubble(QWidget):
    """Bit's Obsidian Hairline speech-bubble update prompt: springs cleanly upward out of Bit's
    antenna with zero background artefacts, shows a styled version badge and recessed command chip,
    and runs only the allowlisted local package-manager argv from updates.upgrade_argv()."""

    closed = Signal()
    celebrated = Signal()
    restart = Signal()  # 'Restart now', and the new version is in place: the window closes and opens again
    moved = Signal(object)  # updating.Progress, from its thread

    TAIL_H = 12
    SHADOW_PAD = 10

    def __init__(self, parent: QWidget, accent: str, version: str, command: str,
                 updater: updating.Updater | None = None) -> None:
        """updater: the window's own, which outlives this bubble and tells the window (show_progress is given on)."""
        super().__init__(parent)
        self.accent = accent
        self.version = version
        self.command = command
        self.argv = updates.upgrade_argv()
        self.updater = updater or updating.Updater(version, self.moved.emit)
        self.moved.connect(self.show_progress)
        self._pop = 1.0
        self._pop_steps = 12
        self._pop_idx = 12
        self._pop_snap: QPixmap | None = None
        self._last_bit_rect: QRect | None = None
        self._steady_size: QSize | None = None
        self._pop_timer = QTimer(self)
        self._pop_timer.setInterval(22)
        self._pop_timer.timeout.connect(self.step_pop)
        self.setObjectName("bit-update-bubble")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(428)

        pad = self.SHADOW_PAD
        root = QVBoxLayout(self)
        root.setContentsMargins(pad + 18, pad + 16, pad + 18, pad + 14 + self.TAIL_H)
        root.setSpacing(9)

        ac = QColor(accent)
        tag_row = QHBoxLayout()
        tag_row.setContentsMargins(0, 0, 0, 0)
        tag_row.setSpacing(8)
        tag = QLabel("✦ NEW RELEASE")
        tag.setFont(look.font(7.8, bold=True))
        tag.setStyleSheet(
            f"color: {accent}; background: rgba({ac.red()}, {ac.green()}, {ac.blue()}, 24);"
            f" border: 1px solid rgba({ac.red()}, {ac.green()}, {ac.blue()}, 82);"
            f" border-radius: {look.RADIUS_SMALL}px; padding: 2px 7px; letter-spacing: 0.5px;"
        )
        ver_lbl = QLabel(
            f'<span style="color:{look.MUTED};">v{__version__}</span>'
            f'<span style="color:{look.DIM};"> → </span>'
            f'<span style="color:{look.TEXT}; font-weight:600;">v{version}</span>'
        )
        ver_lbl.setFont(look.font(8.2))
        ver_lbl.setStyleSheet(
            f"background: {look.RAISED}; border: 1px solid {look.LINE};"
            f" border-radius: {look.RADIUS_SMALL}px; padding: 2px 8px;"
        )
        tag_row.addWidget(tag)
        tag_row.addStretch(1)
        tag_row.addWidget(ver_lbl)
        root.addLayout(tag_row)

        self.title_lbl = QLabel(f"Hey! tabmancer {version} is out — want to update?")
        self.title_lbl.setFont(look.ui_font(10.8, bold=True))
        self.title_lbl.setWordWrap(True)
        self.title_lbl.setStyleSheet(f"color: {look.TEXT}; background: transparent;")
        root.addWidget(self.title_lbl)

        self.cmd_box = QFrame(self)
        self.cmd_box.setObjectName("update-cmd-box")
        self.cmd_box.setStyleSheet(
            f"QFrame#update-cmd-box {{ background: #0e0e13; border: 1px solid {look.LINE};"
            f" border-radius: {look.RADIUS_SMALL}px; }}"
        )
        cmd_row = QHBoxLayout(self.cmd_box)
        cmd_row.setContentsMargins(10, 6, 10, 6)
        cmd_row.setSpacing(6)
        prompt_lbl = QLabel("$")
        prompt_lbl.setFont(look.font(8.6, bold=True))
        prompt_lbl.setStyleSheet(f"color: {accent}; background: transparent; border: none;")
        self.cmd_lbl = QLabel(command)
        self.cmd_lbl.setFont(look.font(8.5))
        self.cmd_lbl.setStyleSheet(f"color: {look.TEXT}; background: transparent; border: none;")
        self.cmd_lbl.setWordWrap(True)
        cmd_row.addWidget(prompt_lbl, 0, Qt.AlignmentFlag.AlignTop)
        cmd_row.addWidget(self.cmd_lbl, 1)
        root.addWidget(self.cmd_box)

        self.detail_lbl = QLabel("Runs locally only when you confirm.")
        self.detail_lbl.setFont(look.ui_font(8.4))
        self.detail_lbl.setWordWrap(True)
        self.detail_lbl.setStyleSheet(f"color: {look.MUTED}; background: transparent;")
        root.addWidget(self.detail_lbl)

        btns = QHBoxLayout()
        btns.setContentsMargins(0, 4, 0, 0)
        btns.setSpacing(6)

        self.update_btn = QPushButton("Update now" if self.argv else "Copy command")
        self.update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update_btn.setFont(look.ui_font(9.0, bold=True))
        self.update_btn.setStyleSheet(_btn_style(accent, primary=True))
        self.update_btn.clicked.connect(self._trigger_update)

        self.notes_btn = QPushButton("What's new")
        self.notes_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.notes_btn.setFont(look.ui_font(8.8))
        self.notes_btn.setStyleSheet(_btn_style(accent))
        self.notes_btn.clicked.connect(lambda: webbrowser.open(updates.release_url(self.version)))

        self.later_btn = QPushButton("Later")
        self.later_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.later_btn.setFont(look.ui_font(8.8))
        self.later_btn.setStyleSheet(_btn_style(accent, quiet=True))
        self.later_btn.clicked.connect(self.dismiss)

        btns.addWidget(self.update_btn)
        btns.addWidget(self.notes_btn)
        btns.addStretch(1)
        btns.addWidget(self.later_btn)
        root.addLayout(btns)

        self.adjustSize()
        self._steady_size = self.size()

    def anchor_over(self, bit_rect: QRect | None = None) -> None:
        """Position speech bubble cleanly above Bit (bottom-anchored so it never drops onto Bit)."""
        host = self.parentWidget()
        if host is None:
            return
        if bit_rect is not None and not bit_rect.isNull():
            self._last_bit_rect = QRect(bit_rect)
        ref_rect = self._last_bit_rect
        w, h = host.width(), host.height()
        cw = min(428, max(280, w - 28))
        if self.width() != cw:
            self.setFixedWidth(cw)
        if self._pop >= 1.0 or self._steady_size is None:
            ch = self.sizeHint().height()
            self._steady_size = QSize(cw, ch)
        else:
            ch = self._steady_size.height()
        self.resize(cw, ch)
        if ref_rect is not None and not ref_rect.isNull():
            cx = ref_rect.center().x()
            x = max(12, min(w - cw - 12, cx - cw // 2))
            # Tail tip sits cleanly ~10px above Bit's antenna top
            y = max(52, ref_rect.top() - ch + self.SHADOW_PAD - 8)
        else:
            x = (w - cw) // 2
            y = max(68, h - ch - 112)
        self.move(x, y)

    def _set_children_visible(self, visible: bool) -> None:
        for child in self.findChildren(QWidget):
            child.setVisible(visible)

    def _capture_transparent_snap(self) -> QPixmap:
        """Render the full bubble + children onto a 100% transparent ARGB pixmap (zero grey box!)."""
        dpr = max(1.0, float(self.devicePixelRatioF()))
        snap = QPixmap(round(self.width() * dpr), round(self.height() * dpr))
        snap.setDevicePixelRatio(dpr)
        snap.fill(Qt.GlobalColor.transparent)
        self.render(snap, QPoint(0, 0))
        return snap

    def pop_in(self, steps: int = 12) -> None:
        """Grow the speech bubble smoothly upward out of Bit's antenna with a clean spring bounce."""
        self._pop_timer.stop()
        self._pop_steps = max(2, steps)
        self._pop_idx = 0
        self._pop = 1.0
        self._pop_snap = None
        self._set_children_visible(True)
        self.adjustSize()
        self._steady_size = self.size()
        self.anchor_over(self._last_bit_rect)
        self.show()
        self.raise_()
        self._pop_snap = self._capture_transparent_snap()
        self._set_children_visible(False)
        self._pop = 0.08
        self.update()
        self._pop_timer.start()

    def step_pop(self) -> None:
        """Advance the grow-from-tail pop animation by one frame."""
        if self._pop >= 1.0:
            self._pop_timer.stop()
            return
        self._pop_idx += 1
        if self._pop_idx >= self._pop_steps:
            self._pop = 1.0
            self._pop_snap = None
            self._pop_timer.stop()
            self._set_children_visible(True)
            self.anchor_over(self._last_bit_rect)
        else:
            self._pop = self._pop_idx / self._pop_steps
        self.raise_()
        self.update()

    def _trigger_update(self) -> None:
        stage = self.updater.progress.stage
        if stage in ("ready", "restart_waits"):
            self.updater.restart(self.restart.emit)
            return
        if stage in ("preparing", "trying"):
            self.updater.cancel()
            return
        if stage in ("swapping", "restarting"):
            return
        if not self.argv:
            QApplication.clipboard().setText(self.command)
            self.detail_lbl.setText("Copied to clipboard — paste in your terminal to upgrade.")
            self.update_btn.setText("Copied ✓")
            self.celebrated.emit()
            return
        self.updater.start()

    def show_progress(self, now: updating.Progress) -> None:
        """Where the update is, in words, and what the button does there."""
        title = {"preparing": f"Getting tabmancer {now.version} ready…", "trying": "Trying the new version…",
                 "ready": f"tabmancer {now.version} is ready", "swapping": "Putting the new version in place…",
                 "restarting": "Restarting…", "restart_waits": f"Updated to tabmancer {now.version}!",
                 "failed": "The update did not work",
                 "cancelled": f"Hey! tabmancer {self.version} is out — want to update?"}.get(now.stage)
        if title is None:
            return
        self.title_lbl.setText(title)
        said = {"preparing": "\n".join(f"{p.name}{f' {p.mb:g} MB' if p.mb else ''}{' ✓' if p.done else ''}"
                                       for p in now.parts) or "You can go on working.",
                "trying": "It is started once on the side.",
                "ready": "\n".join(f"· {line}" for line in now.news) or "It is put in place when you restart.",
                "swapping": "This cannot be stopped.", "restart_waits": "Restart to run it.",
                "failed": f"{now.why}\nTo do it by hand, close tabmancer and run the command above.",
                "cancelled": "Called off: nothing was changed."}
        self.detail_lbl.setText(said.get(now.stage, ""))
        self.update_btn.setText({"preparing": "Cancel", "trying": "Cancel", "ready": "Restart now", "failed": "Copy command",
                                 "restart_waits": "Restart now", "cancelled": "Update now"}.get(now.stage, "Updating…"))
        self.update_btn.setEnabled(now.stage not in ("swapping", "restarting"))
        self.later_btn.setEnabled(now.stage not in ("swapping", "restarting"))
        if now.stage == "failed":
            self.command = now.command or self.command
            self.cmd_lbl.setText(self.command)
            self.argv = None
        elif now.stage == "ready":
            self.celebrated.emit()
        self.adjustSize()
        self._steady_size = self.size()
        self.anchor_over(self._last_bit_rect)

    def dismiss(self) -> None:
        self._pop_timer.stop()
        self._pop_snap = None
        self.hide()
        self.closed.emit()
        self.deleteLater()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._pop < 1.0 and self._pop_snap is not None:
            u = max(0.0, min(1.0, self._pop))
            c1, c3 = 1.70158, 2.70158
            eased = 1.0 + c3 * ((u - 1.0) ** 3) + c1 * ((u - 1.0) ** 2)
            s = max(0.16, 0.18 + 0.82 * eased)
            p.setOpacity(min(1.0, u * 3.6))
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            pivot_y = float(self.height() - self.SHADOW_PAD)
            p.translate(self.width() / 2.0, pivot_y)
            p.scale(s, s)
            p.translate(-self.width() / 2.0, -pivot_y)
            p.drawPixmap(0, 0, self._pop_snap)
            p.end()
            return

        pad = float(self.SHADOW_PAD)
        body = QRectF(pad, pad, self.width() - pad * 2.0, self.height() - pad * 2.0 - self.TAIL_H)
        cx = self.width() / 2.0
        tail = QPolygonF([
            QPointF(cx - 10.0, body.bottom() - 1.0),
            QPointF(cx, body.bottom() + self.TAIL_H - 1.0),
            QPointF(cx + 10.0, body.bottom() - 1.0),
        ])
        body_path = QPainterPath()
        body_path.addRoundedRect(body, float(look.RADIUS), float(look.RADIUS))
        tail_path = QPainterPath()
        tail_path.addPolygon(tail)
        merged = body_path.united(tail_path)

        # Soft multi-layer ambient drop shadow for clean separation over Space Canvas
        p.setPen(Qt.PenStyle.NoPen)
        for spread, alpha in ((6.0, 26), (3.5, 48), (1.5, 72)):
            sh = QPainterPath()
            sh.addRoundedRect(body.adjusted(-spread, -spread + 3.0, spread, spread + 4.0),
                              float(look.RADIUS) + spread * 0.5, float(look.RADIUS) + spread * 0.5)
            p.fillPath(sh, QColor(0, 0, 0, alpha))

        # Obsidian Hairline surface + subtle copper top rim
        p.fillPath(merged, QColor(21, 21, 28, 250))
        p.save()
        p.setClipPath(body_path)
        p.fillRect(QRectF(body.left(), body.top(), body.width(), 2.2), QColor(self.accent))
        p.restore()

        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(look.EDGE_STRONG), 1.0))
        p.drawPath(merged)
        p.end()
