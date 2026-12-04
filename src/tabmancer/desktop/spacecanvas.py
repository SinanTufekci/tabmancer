"""Option B: Infinite Space Canvas + Floating Frosted Glass HUDs (Space-First flagship workspace).

The entire window becomes an edge-to-edge living Session Space (GraphSpace), surrounded by four minimal,
collapsible frosted-glass HUDs:
- LeftHud: collapsible Projects + foldable Tokens glass card (collapses to a compact floating pill via « or [)
- TopHud: live status pulse pills (needs you / open / limit) + Space | List segmented switcher (v)
- RightHud: contextual slide-over Preview & Actions drawer hosting the real Drawer + inline Quick Reply bar;
  opens when a node is picked and dismisses on blank-canvas click or Esc
- BottomHud: floating Spotlight-style action dock (+ New Session, + Team, / Search, Physics, W Wrapped)
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import look

GLASS_BG = "rgba(16, 18, 26, 232)"
GLASS_BORDER = "rgba(255, 255, 255, 40)"
GLASS_HOVER = "rgba(255, 255, 255, 20)"
PILL_BG = "rgba(255, 255, 255, 16)"
MARGIN = 14
LEFT_WIDTH = 242
RIGHT_WIDTH = 368


def _hud_button(text: str, accent: str = "", primary: bool = False, mono: bool = False,
                tip: str = "") -> QPushButton:
    btn = QPushButton(text)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    btn.setFont(look.font(8.8) if mono else look.ui_font(9.0, bold=primary))
    if tip:
        btn.setToolTip(tip)
    if primary and accent:
        btn.setStyleSheet(
            f"QPushButton {{ background: {accent}; color: #0a0b10; border: none; border-radius: 13px;"
            f" padding: 5px 13px; font-weight: 700; }}"
            f"QPushButton:hover {{ background: {accent}; opacity: 0.92; }}"
        )
    elif accent:
        btn.setStyleSheet(
            f"QPushButton {{ background: rgba(255,255,255,14); color: {accent};"
            f" border: 1px solid {accent}; border-radius: 13px; padding: 4px 11px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {GLASS_HOVER}; }}"
        )
    else:
        btn.setStyleSheet(
            f"QPushButton {{ background: {PILL_BG}; color: {look.TEXT};"
            f" border: 1px solid {GLASS_BORDER}; border-radius: 13px; padding: 4px 11px; }}"
            f"QPushButton:hover {{ background: {GLASS_HOVER}; }}"
        )
    return btn


class LeftHud(QFrame):
    """Top-left floating frosted glass capsule holding Projects + foldable Tokens; collapses to a pill."""

    layout_changed = Signal()

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.accent = accent
        self.collapsed = False
        self.tokens_folded = False
        self.setObjectName("canvas-left-hud")
        self.setStyleSheet(
            f"QFrame#canvas-left-hud {{ background: {GLASS_BG}; border: 1px solid {GLASS_BORDER};"
            f" border-radius: 15px; }}"
        )

        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(0)

        # Collapsed pill bar
        self.pill = QPushButton("»   Projects")
        self.pill.setObjectName("canvas-left-pill")
        self.pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pill.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pill.setFont(look.ui_font(9.2, bold=True))
        self.pill.setToolTip("Expand Projects & Tokens ([)")
        self.pill.setStyleSheet(
            f"QPushButton#canvas-left-pill {{ background: transparent; color: {look.TEXT};"
            f" border: none; padding: 8px 14px; text-align: left; }}"
            f"QPushButton#canvas-left-pill:hover {{ background: {GLASS_HOVER}; border-radius: 14px; }}"
        )
        self.pill.clicked.connect(self.toggle_collapsed)
        self.pill.hide()
        self.root.addWidget(self.pill)

        # Expanded panel body
        self.expanded = QWidget()
        self.expanded.setStyleSheet("background: transparent;")
        col = QVBoxLayout(self.expanded)
        col.setContentsMargins(10, 8, 10, 10)
        col.setSpacing(6)

        head = QHBoxLayout()
        head.setContentsMargins(4, 0, 0, 0)
        self.title = QLabel("Projects")
        self.title.setFont(look.ui_font(9.8, bold=True))
        self.title.setStyleSheet(f"color: {look.TEXT}; background: transparent;")
        self.proj_count = QLabel("")
        self.proj_count.setFont(look.font(8.5))
        self.proj_count.setStyleSheet(f"color: {look.MUTED}; background: transparent;")
        self.collapse_btn = QToolButton()
        self.collapse_btn.setObjectName("canvas-left-collapse")
        self.collapse_btn.setText("«")
        self.collapse_btn.setFont(look.font(10.0))
        self.collapse_btn.setFixedSize(26, 24)
        self.collapse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.collapse_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.collapse_btn.setToolTip("Collapse sidebar ([)")
        self.collapse_btn.setStyleSheet(
            f"QToolButton {{ background: {PILL_BG}; color: {look.TEXT}; border: 1px solid {GLASS_BORDER};"
            f" border-radius: 8px; }}"
            f"QToolButton:hover {{ background: {GLASS_HOVER}; }}"
        )
        self.collapse_btn.clicked.connect(self.toggle_collapsed)
        head.addWidget(self.title)
        head.addSpacing(6)
        head.addWidget(self.proj_count)
        head.addStretch(1)
        head.addWidget(self.collapse_btn)
        col.addLayout(head)

        # Slot for real Rail widget
        self.rail_slot = QVBoxLayout()
        self.rail_slot.setContentsMargins(0, 0, 0, 0)
        self.rail_slot.setSpacing(0)
        col.addLayout(self.rail_slot, 1)

        # Hairline divider + foldable Tokens section
        div = QFrame()
        div.setFrameShape(QFrame.Shape.HLine)
        div.setStyleSheet(f"background: {GLASS_BORDER}; max-height: 1px; border: none;")
        col.addWidget(div)

        tok_head = QHBoxLayout()
        tok_head.setContentsMargins(2, 2, 2, 0)
        self.tokens_btn = QToolButton()
        self.tokens_btn.setObjectName("canvas-tokens-fold")
        self.tokens_btn.setText("Tokens  ▾")
        self.tokens_btn.setFont(look.ui_font(9.2, bold=True))
        self.tokens_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tokens_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tokens_btn.setToolTip("Collapse or expand weekly tokens chart")
        self.tokens_btn.setStyleSheet(
            f"QToolButton {{ background: transparent; color: {look.TEXT}; border: none; padding: 2px 4px; }}"
            f"QToolButton:hover {{ color: {accent}; }}"
        )
        self.tokens_btn.clicked.connect(self.toggle_tokens)
        self.tokens_count = QLabel("")
        self.tokens_count.setFont(look.font(8.3))
        self.tokens_count.setStyleSheet(f"color: {accent}; background: transparent;")
        tok_head.addWidget(self.tokens_btn)
        tok_head.addStretch(1)
        tok_head.addWidget(self.tokens_count)
        col.addLayout(tok_head)

        self.tokens_box = QWidget()
        self.tokens_box.setStyleSheet("background: transparent;")
        self.tokens_slot = QVBoxLayout(self.tokens_box)
        self.tokens_slot.setContentsMargins(0, 0, 0, 0)
        self.tokens_slot.setSpacing(0)
        self.tokens_box.setFixedHeight(84)
        col.addWidget(self.tokens_box)

        self.root.addWidget(self.expanded)
        self._rail_widget: QWidget | None = None
        self._tokens_widget: QWidget | None = None

    def attach(self, rail_widget: QWidget, tokens_widget: QWidget) -> None:
        self._rail_widget = rail_widget
        self._tokens_widget = tokens_widget
        self.rail_slot.addWidget(rail_widget)
        self.tokens_slot.addWidget(tokens_widget)
        rail_widget.show()
        tokens_widget.setVisible(not self.tokens_folded)

    def set_summary(self, project_count: int, token_words: str, waiting: int = 0) -> None:
        self.proj_count.setText(str(project_count) if project_count else "")
        short_tok = token_words.replace("today ", "").strip()
        self.tokens_count.setText(short_tok)
        dot = "● " if waiting else ""
        parts = [f"»  {dot}Projects"]
        if project_count:
            parts.append(str(project_count))
        if short_tok and short_tok != "counting…":
            parts.append(short_tok)
        self.pill.setText(" · ".join(parts))

    def set_collapsed(self, collapsed: bool) -> None:
        if self.collapsed == collapsed:
            return
        self.collapsed = collapsed
        self.expanded.setVisible(not collapsed)
        self.pill.setVisible(collapsed)
        self.layout_changed.emit()

    def toggle_collapsed(self) -> None:
        self.set_collapsed(not self.collapsed)

    def set_tokens_folded(self, folded: bool) -> None:
        if self.tokens_folded == folded:
            return
        self.tokens_folded = folded
        self.tokens_btn.setText("Tokens  ▸" if folded else "Tokens  ▾")
        self.tokens_box.setVisible(not folded)
        if self._tokens_widget is not None:
            self._tokens_widget.setVisible(not folded)
        self.layout_changed.emit()

    def toggle_tokens(self) -> None:
        self.set_tokens_folded(not self.tokens_folded)


class TopHud(QFrame):
    """Top-center floating live status pill bar + Space | List segmented mode switcher."""

    needs_you_clicked = Signal()
    limit_clicked = Signal()
    mode_picked = Signal(str)  # "space" or "list"

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.accent = accent
        self.mode = "space"
        self.setObjectName("canvas-top-hud")
        self.setStyleSheet(
            f"QFrame#canvas-top-hud {{ background: {GLASS_BG}; border: 1px solid {GLASS_BORDER};"
            f" border-radius: 21px; }}"
        )
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 10, 6)
        row.setSpacing(6)

        self.needs_btn = _hud_button("● 0 needs you", look.RED, primary=True, tip="Jump to session needing you (j)")
        self.needs_btn.setObjectName("canvas-top-needs")
        self.needs_btn.clicked.connect(self.needs_you_clicked)
        self.needs_btn.hide()

        self.open_lbl = QLabel("● 0 open")
        self.open_lbl.setFont(look.ui_font(8.8, bold=True))
        self.open_lbl.setStyleSheet(
            f"color: {look.GREEN}; background: rgba(63, 185, 80, 26); border: 1px solid rgba(63, 185, 80, 95);"
            f" border-radius: 12px; padding: 3px 10px;"
        )

        self.limit_btn = _hud_button("▲ 0 limit", look.AMBER, primary=False, tip="Continue limited sessions (c)")
        self.limit_btn.setObjectName("canvas-top-limit")
        self.limit_btn.clicked.connect(self.limit_clicked)
        self.limit_btn.hide()

        self.sep = QFrame()
        self.sep.setFrameShape(QFrame.Shape.VLine)
        self.sep.setStyleSheet(f"background: {GLASS_BORDER}; max-width: 1px; border: none;")

        self.space_btn = QPushButton("◉ Space")
        self.space_btn.setObjectName("canvas-mode-space")
        self.space_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.space_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.space_btn.setToolTip("Session Space view (v)")
        self.space_btn.clicked.connect(lambda: self.mode_picked.emit("space"))

        self.list_btn = QPushButton("☰ List")
        self.list_btn.setObjectName("canvas-mode-list")
        self.list_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.list_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list_btn.setToolTip("Sessions List & Search view (v)")
        self.list_btn.clicked.connect(lambda: self.mode_picked.emit("list"))

        row.addWidget(self.needs_btn)
        row.addWidget(self.open_lbl)
        row.addWidget(self.limit_btn)
        row.addSpacing(4)
        row.addWidget(self.sep)
        row.addSpacing(4)
        row.addWidget(self.space_btn)
        row.addWidget(self.list_btn)
        self.set_mode("space")

    def set_counts(self, waiting: int, open_now: int, limited: int, total: int) -> None:
        self.needs_btn.setVisible(waiting > 0)
        if waiting > 0:
            self.needs_btn.setText(f"● {waiting} needs you")
        self.open_lbl.setText(f"● {open_now} open")
        self.limit_btn.setVisible(limited > 0)
        if limited > 0:
            self.limit_btn.setText(f"▲ {limited} limit")
        self.list_btn.setText(f"☰ List ({total})" if total else "☰ List")
        self.adjustSize()

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        active = (
            f"QPushButton {{ background: {self.accent}; color: #0a0b10; border: none; border-radius: 13px;"
            f" padding: 4px 12px; font-weight: 700; }}"
        )
        idle = (
            f"QPushButton {{ background: {PILL_BG}; color: {look.TEXT}; border: 1px solid {GLASS_BORDER};"
            f" border-radius: 13px; padding: 4px 12px; }}"
            f"QPushButton:hover {{ background: {GLASS_HOVER}; }}"
        )
        self.space_btn.setFont(look.ui_font(8.8, bold=(mode == "space")))
        self.list_btn.setFont(look.ui_font(8.8, bold=(mode == "list")))
        self.space_btn.setStyleSheet(active if mode == "space" else idle)
        self.list_btn.setStyleSheet(active if mode == "list" else idle)
        self.adjustSize()


class RightHud(QFrame):
    """Contextual slide-over glass Preview & Actions drawer with inline Quick Reply bar."""

    closed = Signal()
    reply_sent = Signal(str)

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.accent = accent
        self.setObjectName("canvas-right-hud")
        self.setStyleSheet(
            f"QFrame#canvas-right-hud {{ background: {GLASS_BG};"
            f" border: 1px solid rgba(217, 119, 87, 110); border-radius: 16px; }}"
        )
        col = QVBoxLayout(self)
        col.setContentsMargins(12, 10, 12, 10)
        col.setSpacing(8)

        head = QHBoxLayout()
        head.setContentsMargins(2, 0, 0, 0)
        self.title = QLabel("Preview")
        self.title.setFont(look.ui_font(10.0, bold=True))
        self.title.setStyleSheet(f"color: {look.TEXT}; background: transparent;")
        self.close_btn = QToolButton()
        self.close_btn.setObjectName("canvas-right-close")
        self.close_btn.setText("×")
        self.close_btn.setFont(look.ui_font(12.0, bold=True))
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_btn.setToolTip("Close preview (Esc or click blank space)")
        self.close_btn.setStyleSheet(
            f"QToolButton {{ background: {PILL_BG}; color: {look.TEXT}; border: 1px solid {GLASS_BORDER};"
            f" border-radius: 13px; }}"
            f"QToolButton:hover {{ background: {GLASS_HOVER}; }}"
        )
        self.close_btn.clicked.connect(self.closed)
        head.addWidget(self.title, 1)
        head.addWidget(self.close_btn)
        col.addLayout(head)

        self.drawer_slot = QVBoxLayout()
        self.drawer_slot.setContentsMargins(0, 0, 0, 0)
        self.drawer_slot.setSpacing(0)
        col.addLayout(self.drawer_slot, 1)

        # Inline Quick Reply bar
        reply_frame = QFrame()
        reply_frame.setObjectName("canvas-reply-box")
        reply_frame.setStyleSheet(
            "QFrame#canvas-reply-box { background: rgba(10, 11, 17, 235);"
            " border: 1px solid rgba(217, 119, 87, 130); border-radius: 11px; }"
        )
        rrow = QHBoxLayout(reply_frame)
        rrow.setContentsMargins(8, 4, 5, 4)
        rrow.setSpacing(6)
        self.reply_input = QLineEdit()
        self.reply_input.setObjectName("canvas-reply-input")
        self.reply_input.setFont(look.ui_font(9.2))
        self.reply_input.setPlaceholderText("Quick reply or prompt…")
        self.reply_input.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {look.TEXT}; border: none; padding: 3px; }}"
        )
        self.reply_input.returnPressed.connect(self._send)
        self.send_btn = _hud_button("Send", accent, primary=True, tip="Send prompt to this session")
        self.send_btn.setObjectName("canvas-reply-send")
        self.send_btn.clicked.connect(self._send)
        rrow.addWidget(self.reply_input, 1)
        rrow.addWidget(self.send_btn)
        self.reply_frame = reply_frame
        col.addWidget(reply_frame)

    def attach(self, drawer_widget: QWidget) -> None:
        self.drawer_slot.addWidget(drawer_widget)
        drawer_widget.show()

    def set_target(self, title: str, can_reply: bool = True, placeholder: str = "") -> None:
        self.title.setText(title or "Preview")
        self.reply_frame.setVisible(can_reply)
        if placeholder:
            self.reply_input.setPlaceholderText(placeholder)

    def _send(self) -> None:
        words = self.reply_input.text().strip()
        if not words:
            return
        self.reply_input.clear()
        self.reply_sent.emit(words)


class BottomHud(QFrame):
    """Bottom-center floating Spotlight-style action dock."""

    new_session = Signal()
    new_team = Signal()
    search = Signal()
    physics = Signal()
    wrapped = Signal()

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("canvas-bottom-hud")
        self.setStyleSheet(
            f"QFrame#canvas-bottom-hud {{ background: {GLASS_BG};"
            f" border: 1px solid rgba(217, 119, 87, 105); border-radius: 23px; }}"
        )
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 7, 10, 7)
        row.setSpacing(8)

        self.new_btn = _hud_button("+ New Session", accent, primary=True, tip="Start new session (n)")
        self.new_btn.setObjectName("canvas-act-new")
        self.team_btn = _hud_button("+ Team", tip="Start a new team (T)")
        self.team_btn.setObjectName("canvas-act-team")
        self.search_btn = _hud_button("/ Search", tip="Search sessions & conversations (/)")
        self.search_btn.setObjectName("canvas-act-search")
        self.physics_btn = _hud_button("⚙ Physics", tip="Tune Space physics & layout")
        self.physics_btn.setObjectName("canvas-act-physics")
        self.wrapped_btn = _hud_button("W Wrapped", "#d48fc0", tip="Open Claude Code Wrapped (W)")
        self.wrapped_btn.setObjectName("canvas-act-wrapped")

        self.new_btn.clicked.connect(self.new_session)
        self.team_btn.clicked.connect(self.new_team)
        self.search_btn.clicked.connect(self.search)
        self.physics_btn.clicked.connect(self.physics)
        self.wrapped_btn.clicked.connect(self.wrapped)

        for btn in (self.new_btn, self.team_btn, self.search_btn, self.physics_btn, self.wrapped_btn):
            row.addWidget(btn)
        self.adjustSize()


class SpaceCanvas(QWidget):
    """Full-bleed Option B workspace: infinite Session Space + List toggle + 4 floating frosted glass HUDs."""

    mode_changed = Signal(str)

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.accent = accent
        self.mode = "space"
        self.preview_open = False
        self.setObjectName("spacecanvas")
        self.setStyleSheet(f"QWidget#spacecanvas {{ background: {look.GROUND}; }}")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.stage = QStackedWidget(self)
        self.space_page = QWidget()
        self.space_layout = QVBoxLayout(self.space_page)
        self.space_layout.setContentsMargins(0, 0, 0, 0)
        self.space_layout.setSpacing(0)

        self.list_page = QWidget()
        self.list_layout = QVBoxLayout(self.list_page)
        self.list_layout.setContentsMargins(16, 68, 16, 74)
        self.list_layout.setSpacing(0)

        self.stage.addWidget(self.space_page)
        self.stage.addWidget(self.list_page)
        root.addWidget(self.stage)

        # Floating Glass HUD overlays
        self.left_hud = LeftHud(accent, self)
        self.top_hud = TopHud(accent, self)
        self.right_hud = RightHud(accent, self)
        self.bottom_hud = BottomHud(accent, self)
        self.right_hud.hide()

        self.left_hud.layout_changed.connect(self.layout_huds)
        self.top_hud.mode_picked.connect(self.set_mode)
        self.right_hud.closed.connect(self.close_preview)

    def attach(self, teams_space: QWidget, sessions_shown: QWidget, rail_widget: QWidget,
               tokens_widget: QWidget, drawer_widget: QWidget) -> None:
        """Mount the live desktop widgets into Canvas Mode without recreating state."""
        self.space_layout.addWidget(teams_space)
        self.list_layout.addWidget(sessions_shown)
        teams_space.show()
        sessions_shown.show()
        self.left_hud.attach(rail_widget, tokens_widget)
        self.right_hud.attach(drawer_widget)
        self.layout_huds()

    def set_mode(self, mode: str) -> None:
        if mode not in ("space", "list"):
            return
        self.mode = mode
        self.stage.setCurrentWidget(self.space_page if mode == "space" else self.list_page)
        self.top_hud.set_mode(mode)
        self.bottom_hud.physics_btn.setVisible(mode == "space")
        self.bottom_hud.adjustSize()
        self.layout_huds()
        self.mode_changed.emit(mode)

    def open_preview(self, title: str = "", can_reply: bool = True, placeholder: str = "") -> None:
        self.preview_open = True
        if title or placeholder:
            self.right_hud.set_target(title, can_reply=can_reply, placeholder=placeholder)
        self.right_hud.show()
        self.layout_huds()

    def close_preview(self) -> None:
        self.preview_open = False
        self.right_hud.hide()
        self.layout_huds()

    def sizeHint(self) -> QSize:
        return QSize(1200, 760)

    def layout_huds(self) -> None:
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        # Left HUD (top-left floating capsule)
        if self.left_hud.collapsed:
            self.left_hud.pill.adjustSize()
            lw = max(142, min(260, self.left_hud.pill.sizeHint().width() + 12))
            lh = 38
        else:
            lw = min(LEFT_WIDTH, max(190, int(w * 0.22)))
            max_h = max(200, h - MARGIN * 2 - 92)
            pref = 440 if not self.left_hud.tokens_folded else 340
            lh = min(max_h, pref)
        self.left_hud.setGeometry(MARGIN, MARGIN, lw, lh)

        # Top HUD (centered live pulse & Space|List switcher)
        self.top_hud.adjustSize()
        tw = min(w - MARGIN * 2, self.top_hud.sizeHint().width() + 8)
        th = 42
        tx = max(MARGIN, (w - tw) // 2)
        # Avoid colliding with expanded LeftHud on narrower windows
        if tx < MARGIN + lw + 10 and w > lw + tw + MARGIN * 3:
            tx = MARGIN + lw + 10
        self.top_hud.setGeometry(tx, MARGIN, tw, th)

        # Right contextual Preview drawer
        if self.preview_open and self.right_hud.isVisible():
            rw = min(RIGHT_WIDTH, max(280, int(w * 0.30)))
            rh = max(240, h - MARGIN * 2 - 64)
            self.right_hud.setGeometry(w - rw - MARGIN, MARGIN, rw, rh)

        # Bottom Spotlight action dock
        self.bottom_hud.adjustSize()
        bw = min(w - MARGIN * 2, self.bottom_hud.sizeHint().width() + 8)
        bh = 46
        self.bottom_hud.setGeometry(max(MARGIN, (w - bw) // 2), h - bh - MARGIN, bw, bh)

        # Adjust List page side margins so table doesn't sit under expanded HUDs
        if self.mode == "list":
            left_pad = (lw + MARGIN * 2) if not self.left_hud.collapsed else MARGIN
            right_pad = (self.right_hud.width() + MARGIN * 2) if self.preview_open else MARGIN
            self.list_layout.setContentsMargins(left_pad, th + MARGIN * 2, right_pad, bh + MARGIN * 2)

        for hud in (self.left_hud, self.top_hud, self.right_hud, self.bottom_hud):
            if hud.isVisible():
                hud.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.layout_huds()
