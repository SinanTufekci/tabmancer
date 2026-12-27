"""The Quick Tour (TourOverlay): five small cards over the window, each with a picture of what it speaks of, drawn as the
window draws it. Shown at the first start, and from Help."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import ClassVar

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QKeyEvent, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import bitmoves, facemarks
from . import bitfine, bitpet, faces, look, poses, teamgraph
from .paint import ease_out


@dataclass(frozen=True)
class TourStep:
    badge: str
    title: str
    body: str
    anchor: str  # "center", "top", "left", "bottom"
    picture: str = ""  # Picture's: faces, menu, team, keys or bit


TOUR_STEPS: tuple[TourStep, ...] = (
    TourStep(
        "SPACE",
        "Every session is a face",
        "Round is Claude Code, square is Antigravity, six-sided is Codex, and the eyes and the ring say what it is doing. "
        "Red wants something of you: a click on a face shows what.\n\n"
        "Drag the ground to move, scroll to come closer, double-click for everyone. Drag a face where you like: it stays there.",
        "center", "faces",
    ),
    TourStep(
        "ONE SESSION",
        "Point at a face for what you can do",
        "Focus goes to its tab, Reply writes to it. A click opens its panel at the right, a right click has everything.\n\n"
        "v goes from Space to the Table and back. The Board and Live, what the last hour brought, stand beside them in the top bar.",
        "top", "menu",
    ),
    TourStep(
        "TEAMS",
        "Several of them, on one goal",
        "+ Team asks for the goal and suggests who it takes. Or drag a lone face onto another: link the two, or make them a team.\n\n"
        "The one in the captain's hat leads, and the others wear what they do: goggles test, a helmet builds. When they write to each other you see the letter fly, between teams too. Arrange, on a team's "
        "face, stands it in a ring, a row or a tree.",
        "center", "team",
    ),
    TourStep(
        "KEYS",
        "Five worth knowing",
        "A click on a project at the left shows its sessions alone; [ folds that panel away. Every other key is under ?.",
        "left", "keys",
    ),
    TourStep(
        "BIT",
        "And this is Bit",
        "Bit lives in this window: walks along its panels, flies about, comes to you when a session needs you, and brings new versions.\n\n"
        "Pet Bit's head, pick Bit up and throw, or right-click for tricks and for how lively Bit should be.",
        "bottom", "bit",
    ),
)

KEYS = (("n", "a new session or a team"), ("j", "to the next one that needs you"), ("/", "find by what was said in it"),
        ("Ctrl+K", "any command by its name"), ("W", "your week as a film, a new one every week"))
STATES = (("working", "at work"), ("needs", "needs your OK"), ("asks", "asks you"), ("waiting", "your turn"), ("aside", "command runs"))
TINTS = ("#4db6ac", "#b39ddb", "#4fc3f7", "#e8c468", "#9ccc65")


class Picture(QWidget):
    """What a card speaks of, drawn with Space's own faces and Bit. It lives a little; with motion off it stands."""

    TALL: ClassVar[dict[str, int]] = {"faces": 78, "menu": 66, "team": 104, "keys": 126, "bit": 84}

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.shown = ""
        self.began = time.monotonic()
        self.clock = QTimer(self)
        self.clock.setInterval(50)
        self.clock.timeout.connect(self.update)

    def show_picture(self, name: str) -> None:
        self.shown, self.began = name, time.monotonic()
        self.setVisible(bool(name))
        self.setFixedHeight(self.TALL.get(name, 0))
        self.go_on()
        self.update()

    def go_on(self) -> None:
        """Move only where there is something to move, someone to see it, and motion is on."""
        if self.isVisible() and self.shown not in ("", "keys") and teamgraph.motion() != "off":
            self.clock.start()
        else:
            self.clock.stop()
        if (pet := bitpet.host_of(self)) is not None:  # one Bit: while a card shows it, it is there
            (pet.lend if self.isVisible() and self.shown == "bit" else pet.give_back)(self)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.go_on()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.go_on()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = time.monotonic() - self.began if self.clock.isActive() else None
        if self.shown:
            getattr(self, f"draw_{self.shown}")(p, now)
        p.end()

    def face(self, p: QPainter, at: QPointF, r: float, tint: str, state: str, now: float | None, *, cli: str = "claude",
             lead: bool = False, glad: float = 0.0, wears: str = "", before: str = "", since: float = 99.0) -> None:
        pose = poses.still(state, r) if now is None else poses.pose(state, tint, now, seen=r, since=since)
        own = facemarks.Own(top=wears)
        if glad:
            pose = poses.turned_to(pose, None, glad)
        faces.ring(p, at, faces.ring_at(r, cli), state, now=now, cli=cli)
        faces.head(p, at, r, cli, tint, state, lead=lead, seen=r, q=pose, own=own, before=before, part=min(1.0, since / 0.4))
        faces.eyes(p, at, r, state, key=tint, now=now, seen=r, q=pose, own=own, before=before, since=since)
        faces.badge(p, at, r, state, cli=cli)

    def say(self, p: QPainter, x: float, y: float, words: str, colour: str = look.MUTED, *, middle: bool = False, mono: bool = False) -> float:
        font = look.font(9.0, bold=True) if mono else look.ui_font(9.0)
        wide = QFontMetricsF(font).horizontalAdvance(words)
        p.setFont(font)
        p.setPen(QColor(colour))
        p.drawText(QPointF(x - wide / 2 if middle else x, y), words)
        return wide

    def draw_faces(self, p: QPainter, now: float | None) -> None:
        step = self.width() / len(STATES)
        for k, ((state, words), cli) in enumerate(zip(STATES, ("claude", "agy", "claude", "codex", "claude"), strict=True)):
            x = step * (k + 0.5)
            self.face(p, QPointF(x, 30), 17, TINTS[k], state, now, cli=cli)
            self.say(p, x, 72, words, middle=True)

    def draw_menu(self, p: QPainter, now: float | None) -> None:
        self.face(p, QPointF(34, 33), 19, TINTS[2], "waiting", now)
        x = 78.0
        for words, key in (("Focus", "Enter"), ("Reply", "p"), ("Space  Table", "v")):
            wide = QFontMetricsF(look.ui_font(9.0)).horizontalAdvance(words) + 22
            p.setPen(QPen(QColor(look.EDGE_STRONG), 1))
            p.setBrush(QColor(look.RAISED))
            p.drawRoundedRect(QRectF(x + 0.5, 12.5, wide, 25), look.RADIUS_SMALL, look.RADIUS_SMALL)
            self.say(p, x + 11, 29, words, look.TEXT)
            self.say(p, x + wide / 2, 56, key, middle=True, mono=True)
            x += wide + (26 if key == "p" else 8)

    def draw_team(self, p: QPainter, now: float | None) -> None:
        """A lead and three members on their lines; a letter goes from the lead to one of them after another."""
        lead, others = QPointF(self.width() / 2, 40), (QPointF(self.width() / 2 - 128, 62), QPointF(self.width() / 2 + 6, 84), QPointF(self.width() / 2 + 128, 58))
        turn, share = (0, 0.55) if now is None else (int(now / 1.6) % 3, min(1.0, now % 1.6 / 1.0))
        p.setPen(QPen(QColor(TINTS[0]).darker(190), 1.4))
        for at in others:
            p.drawLine(lead, at)
        for k, (at, cli) in enumerate(zip(others, ("claude", "codex", "agy"), strict=True)):
            glad = max(0.0, 1.0 - (now % 1.6 - 1.0) * 1.4) if now is not None and k == turn and share >= 1 else 0.0
            before, since = ("", 99.0) if now is None or k == (turn + 1) % 3 else ("working" if k == turn else "waiting", now % 1.6)
            self.face(p, at, 14, TINTS[0], "working" if k != turn else "waiting", now, cli=cli, glad=glad, wears=("helmet", "goggles", "pencil")[k],
                      before=before, since=since)
        self.face(p, lead, 17, TINTS[0], "working", now, lead=True)
        if share < 1:
            to = others[turn]
            here = lead + (to - lead) * ease_out(share)
            sheet = QRectF(here.x() - 7, here.y() - 5, 14, 10)
            p.setPen(QPen(QColor(look.GROUND), 1))
            p.setBrush(QColor("#f1efe8"))
            p.drawRoundedRect(sheet, 1.5, 1.5)
            flap = QPainterPath(sheet.topLeft())
            flap.lineTo(sheet.center() + QPointF(0, 1.5))
            flap.lineTo(sheet.topRight())
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(flap)

    def draw_keys(self, p: QPainter, _now: float | None) -> None:
        for k, (key, words) in enumerate(KEYS):
            y = 25.0 * k
            wide = max(24.0, QFontMetricsF(look.font(9.0, bold=True)).horizontalAdvance(key) + 14)
            p.setPen(QPen(QColor(look.EDGE_STRONG), 1))
            p.setBrush(QColor(look.RAISED))
            p.drawRoundedRect(QRectF(0.5, y + 0.5, wide, 20), look.RADIUS_SMALL, look.RADIUS_SMALL)
            self.say(p, wide / 2, y + 15, key, look.TEXT, middle=True, mono=True)
            self.say(p, 72, y + 15, words, look.TEXT)

    def draw_bit(self, p: QPainter, now: float | None) -> None:
        p.translate(self.width() / 2, self.height() - 4)
        beat = 0 if now is None else int(now * 30)
        bitfine.paint(p, bitmoves.frame("wave" if beat < 90 else "idle", bitmoves.Context(beat if beat < 90 else beat - 90)), 1.4)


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
    """The card of the step it is at, over the window near what it speaks of."""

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

        self.picture = Picture()
        root.addWidget(self.picture)

        self.body_lbl = QLabel("")
        self.body_lbl.setFont(look.ui_font(9.8))
        self.body_lbl.setWordWrap(True)
        self.body_lbl.setStyleSheet("color: #c9ccd6; background: transparent;")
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
        self.picture.show_picture(info.picture)
        dots = "  ".join(
            f'<span style="color:{self.accent};">●</span>' if i == self.step
            else f'<span style="color:{look.LINE};">●</span>'
            for i in range(total)
        )
        self.dots_lbl.setText(dots)
        self.back_btn.setVisible(self.step > 0)
        self.next_btn.setText("Got it!" if self.step == total - 1 else "Next →")
        self.reposition()

    def reposition(self) -> None:
        host = self.parentWidget()
        if host is None:
            return
        w, h = host.width(), host.height()
        cw = min(452, max(280, w - 28))
        if self.width() != cw:
            self.setFixedWidth(cw)
        self.layout().activate()
        ch = max(self.layout().totalHeightForWidth(cw), self.layout().totalMinimumSize().height())  # sizeHint counts wrapped words at another width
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
