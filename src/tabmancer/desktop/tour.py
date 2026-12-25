"""First-run Quick Tour overlay (TourOverlay), over the window in Look 2 matte carbon style, without blocking Bit or
the Canvas Space under it."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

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
        "• W — Play your finished week: Wrapped, a new one every Friday\n"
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
