"""Option B: Infinite Space Canvas + Craft Frosted-Glass HUDs (Space-First flagship workspace).

The window becomes an edge-to-edge living Session Space (GraphSpace) with a camera-tracked dot grid,
surrounded by elevated frosted-glass HUD surfaces that also act as real perches for Bit:
- LeftHud: collapsible Projects + foldable Tokens glass card (y=64 runway for Bit; « or [ collapses to pill)
- TopHud: live pulse badges (needs you / open / limit) + Space | List segmented switcher + inline Search
- ActivityHud: collapsible top-right Up Next / Recent Activity glass card (y=64 runway; yields to RightHud)
- RightHud: contextual slide-over Preview & Actions drawer hosting real Drawer + inline Quick Reply bar
- BottomHud: floating Spotlight action dock (+ New Session, + Team, / Search, Physics, W Wrapped; Bit runway)
- ZoomHud: bottom-right Zoom (- / 100% / + / Fit) & CLI legend capsule (Bit perch)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import clis
from . import bitpet, faces, look, signs
from .panelparts import Act, Face, draw_face, write
from .panelslide import Slide
from .rail import COUNTING, Rail
from .spaceshapes import ShapeRow

GLASS_HOVER = look.LIFTED
PILL_BG = look.RAISED
PILL_BORDER = look.LINE
PANEL_BORDER = QColor("#2a2a31")
SCROLLBAR_CSS = (
    "QScrollBar:vertical { background: transparent; width: 4px; margin: 2px 1px 2px 1px; }"
    "QScrollBar::handle:vertical { background: #2e2e36; border-radius: 2px; min-height: 24px; }"
    "QScrollBar::handle:vertical:hover { background: #464652; }"
    "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }"
    "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
)
MARGIN = 12
SKY_TOP = 64  # clean runway above LeftHud / ActivityHud / RightHud for Bit
LEFT_WIDTH = 248
TOKENS_TALL, TOKENS_LOW = 136, 90  # the week's bars with their footer: with room, and in a low window
ANY = 100_000  # as tall as it likes
ACTIVITY_WIDTH = 296
RIGHT_WIDTH = 376
CLOSE = 24  # the inspector's ×
LEAST_INSPECTOR = 372  # lower than this, Up next over it folds to its button, and then goes


@dataclass(frozen=True)
class ActivityItem:
    key: str
    title: str
    subtitle: str
    colour: str
    when: str
    is_team: bool = False
    tooltip: str = ""
    can_start: bool = False
    face: Face | None = None  # its own, or who of the team stands for it

    def said(self) -> tuple[str, str]:
        """How it stands, and what else is said of it: a session's title, a team's project."""
        first, _, rest = self.subtitle.partition(" · ")
        return (rest, first) if self.is_team and rest else (first, rest)


def session_project_name(cwd: str, *, team_project: str = "", fallback_title: str = "") -> str:
    """Resolve a human project name for a session, preferring its team's project and stripping
    git worktree (.claude/worktrees/<name>) or team-bus directory segments."""
    if team_project:
        return team_project
    if not cwd:
        return fallback_title
    is_win = "\\" in cwd or (len(cwd) >= 2 and cwd[1] == ":" and cwd[0].isalpha())
    path_cls = PureWindowsPath if is_win else PurePosixPath
    parsed = path_cls(cwd)
    parts = parsed.parts
    for idx in range(len(parts) - 1):
        if parts[idx].casefold() == ".claude" and parts[idx + 1].casefold() == "worktrees":
            parent_name = path_cls(*parts[:idx]).name if idx > 0 else ""
            if parent_name:
                return parent_name
    if any(p.casefold().startswith("tabmancer-bus") for p in parts) and fallback_title:
        return fallback_title
    leaf = parsed.name
    if leaf:
        return leaf
    return fallback_title or parsed.drive or cwd


class GlassCard(QFrame):
    """Crisp Look 2 flat matte carbon surface (4px corners, 1px hairline border) with Bit perch registration."""

    def __init__(self, radius: float = float(look.RADIUS), border_colour: QColor | None = None,
                 bit_perch: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._radius = min(float(look.RADIUS), radius)
        self._border_colour = border_colour or PANEL_BORDER
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(f"QFrame {{ background: transparent; border: none; }} {SCROLLBAR_CSS}")
        if bit_perch:
            self.setProperty(bitpet.FLOOR_PROPERTY, 0)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rad = min(self._radius, r.height() / 2.0)
        p.setPen(QPen(self._border_colour, 1.0))
        p.setBrush(QColor(20, 20, 23, 244))  # look.CARD (#141417), flat matte carbon
        p.drawRoundedRect(r, rad, rad)
        p.end()


def _hud_button(text: str, accent: str = "", primary: bool = False, mono: bool = False,
                tip: str = "") -> QPushButton:
    btn = QPushButton(text)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    btn.setFont(look.font(8.6) if mono else look.ui_font(8.7, bold=primary))
    if tip:
        btn.setToolTip(tip)
    r = look.RADIUS_SMALL
    if primary and accent:
        btn.setStyleSheet(look.button_qss("primary", accent, pad="4px 12px"))
    elif accent:
        btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {look.TEXT};"
            f" border: 1px solid transparent; border-radius: {r}px; padding: 3px 8px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {look.RAISED}; border-color: {look.LINE}; }}"
        )
    else:
        btn.setStyleSheet(
            f"QPushButton {{ background: {look.RAISED}; color: {look.TEXT};"
            f" border: 1px solid {look.LINE}; border-radius: {r}px; padding: 4px 10px; }}"
            f"QPushButton:hover {{ background: {look.LIFTED}; border-color: {look.EDGE_STRONG}; }}"
        )
    return btn


class ProjectsPill(QPushButton):
    """Projects folded: how many there are, and how many of them have each mark (rail.ProjectList.counted)."""

    def __init__(self) -> None:
        super().__init__("»  Projects")  # its words for a screen reader; what is seen is painted
        self.number = ""
        self.marks: list[tuple[str, str, int]] = []
        self.setFont(look.ui_font(9.0, bold=True))

    def set(self, number: int, marks: list[tuple[str, str, int]]) -> None:
        if (str(number), marks) != (self.number, self.marks):
            self.number, self.marks = str(number), marks
            self.setText(f"»  Projects {number}")
            self.updateGeometry()
            self.update()

    def _run(self, p: QPainter | None) -> float:
        """Its parts one beside the other, painted on p; where they end."""
        bold, plain = QFontMetricsF(self.font()), QFontMetricsF(look.ui_font(8.8))
        middle, x = self.height() / 2, 12.0
        for words, colour, gap in (("»", look.MUTED, 8), ("Projects", look.TEXT, 5), (self.number, look.MUTED, 10)):
            if p is not None:
                p.setFont(self.font())
                p.setPen(QColor(colour))
                p.drawText(QPointF(x, middle - bold.height() / 2 + bold.ascent()), words)
            x += bold.horizontalAdvance(words) + gap
        for sign, colour, much in self.marks:
            if p is not None:
                signs.draw(p, sign, x + 5, middle, 11, colour)
                p.setFont(look.ui_font(8.8))
                p.setPen(QColor(look.TEXT))
                p.drawText(QPointF(x + 13, middle - plain.height() / 2 + plain.ascent()), str(much))
            x += 13 + plain.horizontalAdvance(str(much)) + 9
        return x

    def sizeHint(self) -> QSize:
        return QSize(int(self._run(None)) + 2, 34)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.HOVER))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), look.RADIUS_SMALL, look.RADIUS_SMALL)
        self._run(p)
        p.end()


class LeftHud(GlassCard):
    """Left floating frosted-glass capsule holding Projects + foldable Tokens; collapses to a pill."""

    layout_changed = Signal()
    stats_requested = Signal()

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(radius=float(look.RADIUS), bit_perch=True, parent=parent)
        self.accent = accent
        self.collapsed = False
        self.tokens_folded = False
        self.setObjectName("canvas-left-hud")

        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(0)

        # Collapsed button
        self.pill = ProjectsPill()
        self.pill.setObjectName("canvas-left-pill")
        self.pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pill.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pill.setToolTip("Expand Projects & Tokens ([)")
        self.pill.clicked.connect(self.toggle_collapsed)
        self.pill.hide()
        self.root.addWidget(self.pill)

        # Expanded panel body
        self.expanded = QWidget()
        self.expanded.setStyleSheet("background: transparent;")
        col = QVBoxLayout(self.expanded)
        col.setContentsMargins(0, 10, 0, 10)
        col.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(14, 0, 8, 0)
        self.title = QLabel("PROJECTS")
        self.title.setFont(look.font(8.2, bold=True))
        self.title.setStyleSheet(f"color: {look.MUTED}; letter-spacing: 0.7px; background: transparent;")
        self.proj_count = QLabel("")
        self.proj_count.setFont(look.font(8.0, bold=True))
        self.proj_count.setStyleSheet(
            f"color: {look.TEXT}; background: transparent;"
        )
        self.collapse_btn = QToolButton()
        self.collapse_btn.setObjectName("canvas-left-collapse")
        self.collapse_btn.setText("«")
        self.collapse_btn.setFont(look.font(9.5))
        self.collapse_btn.setFixedSize(24, 22)
        self.collapse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.collapse_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.collapse_btn.setToolTip("Collapse sidebar ([)")
        self.collapse_btn.setStyleSheet(
            f"QToolButton {{ background: transparent; color: {look.MUTED}; border: none;"
            f" border-radius: {look.RADIUS_SMALL}px; }}"
            f"QToolButton:hover {{ background: {look.HOVER}; color: {look.TEXT}; }}"
        )
        self.collapse_btn.clicked.connect(self.toggle_collapsed)
        head.addWidget(self.title)
        head.addSpacing(6)
        head.addWidget(self.proj_count)
        head.addStretch(1)
        head.addWidget(self.collapse_btn)
        col.addLayout(head)
        self.head = head

        self.rail_slot = QVBoxLayout()
        self.rail_slot.setContentsMargins(4, 0, 2, 0)
        self.rail_slot.setSpacing(0)
        col.addLayout(self.rail_slot, 1)

        # Tokens, under a hairline from edge to edge
        tok_card = QFrame()
        tok_card.setObjectName("canvas-tokens-card")
        tok_card.setStyleSheet(
            f"QFrame#canvas-tokens-card {{ background: transparent; border: none; border-top: 1px solid {look.LINE}; }}"
        )
        tok_col = QVBoxLayout(tok_card)
        tok_col.setContentsMargins(5, 9, 8, 0)
        tok_col.setSpacing(4)

        tok_head = QHBoxLayout()
        tok_head.setContentsMargins(0, 0, 0, 0)
        tok_head.setSpacing(4)
        self.tokens_btn = QToolButton()
        self.tokens_btn.setObjectName("canvas-tokens-fold")
        self.tokens_btn.setText("TOKENS  ▾")
        self.tokens_btn.setFont(look.font(8.2, bold=True))
        self.tokens_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tokens_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tokens_btn.setToolTip("Collapse or expand weekly tokens chart")
        self.tokens_btn.setStyleSheet(
            f"QToolButton {{ background: transparent; color: {look.MUTED}; border: none; padding: 2px 2px; }}"
            f"QToolButton:hover {{ color: {look.TEXT}; }}"
        )
        self.tokens_btn.clicked.connect(self.toggle_tokens)
        self.tokens_count = QLabel("")
        self.tokens_count.setFont(look.ui_font(9, bold=True))
        self.tokens_count.setStyleSheet(f"color: {look.TEXT}; background: transparent;")
        self.tokens_stats_btn = QToolButton()
        self.tokens_stats_btn.setObjectName("canvas-tokens-stats")
        self.tokens_stats_btn.setText("↗")
        self.tokens_stats_btn.setFont(look.font(8.4, bold=True))
        self.tokens_stats_btn.setFixedSize(18, 18)
        self.tokens_stats_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tokens_stats_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tokens_stats_btn.setToolTip("Open detailed token & usage stats (u)")
        self.tokens_stats_btn.setStyleSheet(
            f"QToolButton {{ background: transparent; color: {look.MUTED}; border: none;"
            f" border-radius: {look.RADIUS_SMALL}px; }}"
            f"QToolButton:hover {{ background: {look.HOVER}; color: {look.TEXT}; }}"
        )
        self.tokens_stats_btn.clicked.connect(self.stats_requested)
        tok_head.addWidget(self.tokens_btn)
        tok_head.addStretch(1)
        tok_head.addWidget(self.tokens_count)
        tok_head.addWidget(self.tokens_stats_btn)
        tok_col.addLayout(tok_head)
        self.tokens_head = tok_head

        self.tokens_box = QWidget()
        self.tokens_box.setStyleSheet("background: transparent;")
        self.tokens_slot = QVBoxLayout(self.tokens_box)
        self.tokens_slot.setContentsMargins(5, 0, 0, 0)
        self.tokens_slot.setSpacing(0)
        self.tokens_box.setFixedHeight(TOKENS_TALL)
        tok_col.addWidget(self.tokens_box)
        col.addWidget(tok_card)
        self.tokens_card = tok_card

        self.root.addWidget(self.expanded)
        self._rail_widget: QWidget | None = None
        self._tokens_widget: QWidget | None = None

    def attach(self, rail_widget: QWidget, tokens_widget: QWidget) -> None:
        self._rail_widget = rail_widget
        self._tokens_widget = tokens_widget
        self.rail_slot.addWidget(rail_widget)
        self.tokens_slot.addWidget(tokens_widget)
        if hasattr(tokens_widget, "stats_requested"):
            tokens_widget.stats_requested.connect(self.stats_requested)
        rail_widget.show()
        tokens_widget.setVisible(not self.tokens_folded)

    def set_summary(self, project_count: int, token_words: str, waiting: int = 0,
                    summary: object | None = None) -> None:
        self.proj_count.setText(str(project_count))
        words = token_words.split(" · ", 1)[0].strip()
        counting = words == COUNTING
        self.tokens_count.setText(words)
        self.tokens_count.setStyleSheet(f"color: {look.MUTED if counting else look.TEXT}; background: transparent;")
        where = getattr(summary, "where", "") if summary is not None else ""
        self.tokens_count.setToolTip(f"Today's tokens in {where}" if where else "Today's tokens across all projects")
        rail = self._rail_widget
        self.pill.set(project_count, rail.projects.counted() if isinstance(rail, Rail) else [])
        tip = [f"{waiting} waiting for you"] * bool(waiting) + [f"{token_words.replace(' · ', ' in ', 1)} tokens"] * (not counting)
        self.pill.setToolTip("\n".join(["Expand Projects & Tokens ([)", *tip]))

    def _shared(self, most: int, width: int) -> tuple[int, int]:
        """(its height, the tokens' box's) at that width, no taller than most: as tall as its projects need; where that
        is too much the bars give way first, then the last project in sight is a whole one."""
        rail = self._rail_widget
        if not isinstance(rail, Rail):
            return min(most, 554 if not self.tokens_folded else 412), TOKENS_TALL
        column, card, slot = self.expanded.layout().contentsMargins(), self.tokens_card.layout(), self.rail_slot.contentsMargins()
        sides = card.contentsMargins()
        rest = (column.top() + column.bottom() + self.head.sizeHint().height()
                + sides.top() + sides.bottom() + self.tokens_head.sizeHint().height() + 1)  # 1: the hairline
        inside = width - slot.left() - slot.right()
        box = 0
        if not self.tokens_folded:
            rest += card.spacing()
            box = max(TOKENS_LOW, min(TOKENS_TALL, most - rest - rail.height_in(ANY, inside)))
        return rest + box + rail.height_in(most - rest - box, inside), box

    def height_in(self, most: int, width: int) -> int:
        return self._shared(most, width)[0]

    def fit(self, most: int, width: int) -> int:
        """height_in, with the bars as tall as it has them."""
        height, box = self._shared(most, width)
        if box and self.tokens_box.height() != box:
            self.tokens_box.setFixedHeight(box)
        return height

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
        self.tokens_btn.setText("TOKENS  ▸" if folded else "TOKENS  ▾")
        self.tokens_box.setVisible(not folded)
        if self._tokens_widget is not None:
            self._tokens_widget.setVisible(not folded)
        self.layout_changed.emit()

    def toggle_tokens(self) -> None:
        self.set_tokens_folded(not self.tokens_folded)


class _ClickableHtmlLabel(QLabel):
    """Compact clickable rich-text HTML chip for floating TopHud status metadata."""

    clicked = Signal()

    def __init__(self, obj_name: str, tip: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName(obj_name)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setOpenExternalLinks(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(look.ui_font(8.3))
        if tip:
            self.setToolTip(tip)
        self.setStyleSheet(
            f"QLabel {{ background: transparent; color: {look.MUTED};"
            f" border-radius: {look.RADIUS_SMALL}px; padding: 2px 6px; }}"
            f"QLabel:hover {{ background: {look.RAISED}; }}"
        )
        self.hide()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            self.clicked.emit()
            return
        super().mousePressEvent(event)


class _TopLiveDot(QWidget):
    """Subtle emerald live-monitoring indicator dot on the right edge of TopHud."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("canvas-top-live-dot")
        self.setFixedSize(12, 18)
        self.setToolTip("Live session watcher active")

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QPointF(self.width() / 2.0, self.height() / 2.0)
        halo = QColor(look.GREEN)
        halo.setAlpha(48)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, 4.6, 4.6)
        p.setBrush(QColor(look.GREEN))
        p.drawEllipse(c, 2.7, 2.7)
        p.end()


class TopHud(GlassCard):
    """Unified floating top glass chrome: Menu + filter pill | live status + Space|List + Search | Accounts/Usage."""

    needs_you_clicked = Signal()
    open_clicked = Signal()
    limit_clicked = Signal()
    menu_clicked = Signal()
    filter_clear_clicked = Signal()
    accounts_clicked = Signal()
    usage_clicked = Signal()
    mode_picked = Signal(str)  # "space" or "list"
    list_view_picked = Signal(str)  # "table", "board", or "live"
    scope_toggled = Signal(bool)  # True = show all recent sessions in Space, False = live open only
    search_changed = Signal(str)
    search_closed = Signal()
    layout_changed = Signal()

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent=parent, radius=float(look.RADIUS), bit_perch=False)
        self.accent = accent
        self.mode = "space"
        self.list_view = "table"
        self.show_all_space = True
        self._total_count = 0
        self._filter_text = ""
        self._account_html = ""
        self._usage_html = ""
        self.setObjectName("canvas-top-hud")

        row = QHBoxLayout(self)
        row.setContentsMargins(6, 4, 6, 4)
        row.setSpacing(5)
        r = look.RADIUS_SMALL

        # Left flank: Menu trigger + active filter pill
        self.menu_btn = QToolButton()
        self.menu_btn.setObjectName("canvas-top-menu")
        self.menu_btn.setText("☰")
        self.menu_btn.setFont(look.ui_font(9.5, bold=True))
        self.menu_btn.setFixedSize(24, 24)
        self.menu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.menu_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.menu_btn.setToolTip("Menu (Views, Session, Team, Settings, Help)")
        self.menu_btn.setStyleSheet(
            f"QToolButton {{ background: {look.RAISED}; color: {look.TEXT};"
            f" border: 1px solid {look.LINE}; border-radius: {r}px; }}"
            f"QToolButton:hover {{ background: {look.LIFTED}; border-color: #3a3a44; }}"
        )
        self.menu_btn.clicked.connect(self.menu_clicked)

        self.filter_pill = QPushButton("")
        self.filter_pill.setObjectName("canvas-top-filter")
        self.filter_pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.filter_pill.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.filter_pill.setFont(look.ui_font(8.2, bold=True))
        self.filter_pill.setToolTip("Click to clear active filter")
        self.filter_pill.setStyleSheet(
            f"QPushButton {{ background: {look.RAISED}; color: {accent};"
            f" border: 1px solid #383842; border-radius: {r}px; padding: 2px 7px; }}"
            f"QPushButton:hover {{ background: {look.LIFTED}; color: {look.TEXT}; }}"
        )
        self.filter_pill.clicked.connect(self.filter_clear_clicked)
        self.filter_pill.hide()

        self.left_sep = QFrame()
        self.left_sep.setFrameShape(QFrame.Shape.VLine)
        self.left_sep.setStyleSheet(f"background: {look.LIFTED}; max-width: 1px; border: none;")

        self.needs_btn = _hud_button("● 0 needs you", look.RED, primary=False, tip="Jump to session needing you (j)")
        self.needs_btn.setObjectName("canvas-top-needs")
        self.needs_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {look.RED};"
            f" border: 1px solid transparent; border-radius: {r}px; padding: 3px 8px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {look.RAISED}; border-color: {look.LINE}; }}"
        )
        self.needs_btn.clicked.connect(self.needs_you_clicked)
        self.needs_btn.hide()

        self.open_lbl = QPushButton("● 0 open")
        self.open_lbl.setObjectName("canvas-top-open")
        self.open_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_lbl.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.open_lbl.setFont(look.ui_font(8.5, bold=True))
        self.open_lbl.setToolTip("Show open sessions (1)")
        self.open_lbl.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {look.GREEN};"
            f" border: 1px solid transparent; border-radius: {r}px; padding: 3px 7px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {look.RAISED}; border-color: {look.LINE}; }}"
        )
        self.open_lbl.clicked.connect(self.open_clicked)

        self.reading_lbl = QLabel("")  # how far the first reading is, in the counts' place
        self.reading_lbl.setObjectName("canvas-top-reading")
        self.reading_lbl.setFont(look.ui_font(8.5, bold=True))
        self.reading_lbl.setStyleSheet(f"color: {look.MUTED}; background: transparent; padding: 0px 7px;")
        self.reading_lbl.hide()

        self.limit_btn = _hud_button("▲ 0 limit", look.AMBER, primary=False, tip="Continue limited sessions (c)")
        self.limit_btn.setObjectName("canvas-top-limit")
        self.limit_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {look.AMBER};"
            f" border: 1px solid transparent; border-radius: {r}px; padding: 3px 8px; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {look.RAISED}; border-color: {look.LINE}; }}"
        )
        self.limit_btn.clicked.connect(self.limit_clicked)
        self.limit_btn.hide()

        self.sep = QFrame()
        self.sep.setFrameShape(QFrame.Shape.VLine)
        self.sep.setStyleSheet(f"background: {look.LIFTED}; max-width: 1px; border: none;")

        # Flat segmented Space | List bar
        seg = QFrame()
        seg.setStyleSheet(
            f"QFrame {{ background: #101013; border: 1px solid {look.LINE}; border-radius: {r}px; }}"
        )
        srow = QHBoxLayout(seg)
        srow.setContentsMargins(2, 2, 2, 2)
        srow.setSpacing(2)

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
        srow.addWidget(self.space_btn)
        srow.addWidget(self.list_btn)

        # Inline expandable search input (opens on / or / Search)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("canvas-top-search")
        self.search_input.setFont(look.ui_font(8.8))
        self.search_input.setPlaceholderText("Filter projects, titles, messages…")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setFixedWidth(220)
        self.search_input.setStyleSheet(
            f"QLineEdit {{ background: {look.GROUND}; color: {look.TEXT};"
            f" border: 1px solid {accent}; border-radius: {r}px; padding: 3px 8px; }}"
        )
        self.search_input.textChanged.connect(self.search_changed)
        self.search_input.returnPressed.connect(self.search_closed)
        self.search_input.hide()

        self.scope_btn = QPushButton("All nodes")
        self.scope_btn.setObjectName("canvas-scope-btn")
        self.scope_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scope_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scope_btn.setFont(look.ui_font(8.4, bold=True))
        self.scope_btn.setToolTip("Toggle showing recent & actionable sessions in Space, or live open only")
        self.scope_btn.setStyleSheet(
            f"QPushButton {{ background: {look.RAISED}; color: {look.TEXT}; border: 1px solid {look.LINE};"
            f" border-radius: {r}px; padding: 3px 9px; }}"
            f"QPushButton:hover {{ background: {look.LIFTED}; border-color: #3a3a44; }}"
        )
        self.scope_btn.clicked.connect(self._toggle_scope)

        # Compact List sub-view segmented switcher (Table | Board | Live), visible only in List mode
        self.list_views_seg = QFrame()
        self.list_views_seg.setObjectName("canvas-list-views")
        self.list_views_seg.setStyleSheet(
            f"QFrame {{ background: #101013; border: 1px solid {look.LINE}; border-radius: {r}px; }}"
        )
        lv_row = QHBoxLayout(self.list_views_seg)
        lv_row.setContentsMargins(2, 2, 2, 2)
        lv_row.setSpacing(2)

        def sub_btn(key: str, label: str, tip: str) -> QPushButton:
            b = QPushButton(label)
            b.setObjectName(f"canvas-list-{key}")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, k=key: self._pick_list_view(k))
            lv_row.addWidget(b)
            return b

        self.table_btn = sub_btn("table", "Table", "Table view")
        self.board_btn = sub_btn("board", "Board", "Board cards view")
        self.live_btn = sub_btn("live", "Live", "Live sessions view (l)")

        self.right_sep = QFrame()
        self.right_sep.setFrameShape(QFrame.Shape.VLine)
        self.right_sep.setStyleSheet(f"background: {look.LIFTED}; max-width: 1px; border: none;")
        self.right_sep.hide()

        self.account_lbl = _ClickableHtmlLabel("canvas-top-account", "Accounts (A)")
        self.account_lbl.clicked.connect(self.accounts_clicked)

        self.usage_lbl = _ClickableHtmlLabel("canvas-top-usage", "Usage & Stats (u)")
        self.usage_lbl.clicked.connect(self.usage_clicked)

        self.live_dot = _TopLiveDot()

        row.addWidget(self.menu_btn)
        row.addWidget(self.filter_pill)
        row.addWidget(self.left_sep)
        row.addWidget(self.needs_btn)
        row.addWidget(self.open_lbl)
        row.addWidget(self.reading_lbl)
        row.addWidget(self.limit_btn)
        row.addSpacing(2)
        row.addWidget(self.sep)
        row.addSpacing(2)
        row.addWidget(seg)
        row.addWidget(self.scope_btn)
        row.addWidget(self.list_views_seg)
        row.addWidget(self.search_input)
        row.addWidget(self.right_sep)
        row.addWidget(self.account_lbl)
        row.addWidget(self.usage_lbl)
        row.addWidget(self.live_dot)
        self.set_list_view(self.list_view)
        self.set_mode("space")

    def _toggle_scope(self) -> None:
        self.set_scope(not self.show_all_space)
        self.scope_toggled.emit(self.show_all_space)

    def set_scope(self, show_all: bool) -> None:
        self.show_all_space = show_all
        self.scope_btn.setText("All nodes" if show_all else "Live only")
        self.adjustSize()
        self.layout_changed.emit()

    def open_search(self, initial: str = "") -> None:
        self.search_input.setVisible(True)
        if initial and self.search_input.text() != initial:
            self.search_input.setText(initial)
        self.search_input.setFocus()
        self.search_input.selectAll()
        self.adjustSize()
        self.layout_changed.emit()

    def close_search(self, clear: bool = False) -> None:
        if clear:
            self.search_input.clear()
        self.search_input.hide()
        self.adjustSize()
        self.layout_changed.emit()

    def _sync_right_flank(self) -> None:
        self.right_sep.setVisible(self.account_lbl.isVisibleTo(self) or self.usage_lbl.isVisibleTo(self))

    def set_filter_pill(self, text: str) -> None:
        clean = " ".join((text or "").split())
        self._filter_text = clean
        if clean:
            label = clean if clean.endswith("×") else f"{clean} ×"
            self.filter_pill.setText(label)
            self.filter_pill.show()
        else:
            self.filter_pill.setText("")
            self.filter_pill.hide()
        self.adjustSize()
        self.layout_changed.emit()

    def set_account_html(self, html: str, tip: str = "") -> None:
        clean = (html or "").strip()
        self._account_html = clean
        self.account_lbl.setText(clean)
        self.account_lbl.setToolTip(tip or "Accounts (A)")
        self.account_lbl.setVisible(bool(clean))
        self._sync_right_flank()
        self.adjustSize()
        self.layout_changed.emit()

    def set_usage_html(self, html: str, tip: str = "") -> None:
        clean = (html or "").strip()
        self._usage_html = clean
        self.usage_lbl.setText(clean)
        self.usage_lbl.setToolTip(tip or "Click to open Stats (u)")
        self.usage_lbl.setVisible(bool(clean))
        self._sync_right_flank()
        self.adjustSize()
        self.layout_changed.emit()

    def fit_budget(self, max_w: int) -> None:
        """Compact secondary flanks smoothly when available width tightens so primary chrome never clips."""
        self.search_input.setFixedWidth(200)
        self.list_btn.setText(f"☰ List ({self._total_count})" if self._total_count else "☰ List")
        if self._filter_text:
            clean = self._filter_text
            self.filter_pill.setText(clean if clean.endswith("×") else f"{clean} ×")
            self.filter_pill.show()
        else:
            self.filter_pill.hide()
        self.account_lbl.setVisible(bool(self._account_html))
        self.usage_lbl.setVisible(bool(self._usage_html))
        self.live_dot.show()
        self._sync_right_flank()
        self.adjustSize()
        if self.sizeHint().width() <= max_w:
            return
        if self.search_input.isVisibleTo(self):
            self.search_input.setFixedWidth(148)
            self.adjustSize()
        if self.sizeHint().width() > max_w:
            self.live_dot.hide()
            self.list_btn.setText("☰ List")
            self.adjustSize()
        if self.sizeHint().width() > max_w and self.account_lbl.isVisibleTo(self):
            self.account_lbl.hide()
            self._sync_right_flank()
            self.adjustSize()
        if self.sizeHint().width() > max_w and self.usage_lbl.isVisibleTo(self):
            self.usage_lbl.hide()
            self._sync_right_flank()
            self.adjustSize()
        if self.sizeHint().width() > max_w and self.search_input.isVisibleTo(self):
            self.search_input.setFixedWidth(116)
            self.adjustSize()
        if self.sizeHint().width() > max_w and self.filter_pill.isVisibleTo(self):
            self.filter_pill.hide()
            self.adjustSize()

    def set_reading(self, words: str) -> None:
        """How far the first reading is, in place of the counts it has not got yet; no words: the counts again. As
        wide at the first transcript as at the last, so the bar stands still under it."""
        if words == self.reading_lbl.text():
            return
        room = QFontMetrics(self.reading_lbl.font()).horizontalAdvance(re.sub(r"\d+", "000", words)) + 16
        same = bool(words) == bool(self.reading_lbl.text()) and room <= self.reading_lbl.minimumWidth()
        self.reading_lbl.setText(words)
        if same:
            return
        self.reading_lbl.setMinimumWidth(room if words else 0)
        self.reading_lbl.setVisible(bool(words))
        self.open_lbl.setVisible(not words)
        self.adjustSize()
        self.layout_changed.emit()

    def set_counts(self, waiting: int, open_now: int, limited: int, total: int) -> None:
        self._total_count = max(0, int(total))
        self.needs_btn.setVisible(waiting > 0)
        if waiting > 0:
            self.needs_btn.setText(f"● {waiting} needs you")
        self.open_lbl.setText(f"● {open_now} open")
        self.limit_btn.setVisible(limited > 0)
        if limited > 0:
            self.limit_btn.setText(f"▲ {limited} limit")
        self.list_btn.setText(f"☰ List ({self._total_count})" if self._total_count else "☰ List")
        self.adjustSize()
        self.layout_changed.emit()

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        active = (
            f"QPushButton {{ background: {look.LIFTED}; color: {look.TEXT}; border: none; border-radius: 2px;"
            f" padding: 3px 10px; font-weight: 600; }}"
        )
        idle = (
            f"QPushButton {{ background: transparent; color: {look.MUTED}; border: none; border-radius: 2px;"
            f" padding: 3px 10px; }}"
            f"QPushButton:hover {{ background: {look.RAISED}; color: {look.TEXT}; }}"
        )
        self.space_btn.setFont(look.ui_font(8.6, bold=(mode == "space")))
        self.list_btn.setFont(look.ui_font(8.6, bold=(mode == "list")))
        self.space_btn.setStyleSheet(active if mode == "space" else idle)
        self.list_btn.setStyleSheet(active if mode == "list" else idle)
        self.scope_btn.setVisible(mode == "space")
        self.list_views_seg.setVisible(mode == "list")
        self.adjustSize()

    def _pick_list_view(self, view: str) -> None:
        self.set_list_view(view)
        self.list_view_picked.emit(view)

    def set_list_view(self, view: str) -> None:
        if view not in ("table", "board", "live"):
            return
        self.list_view = view
        active = (
            f"QPushButton {{ background: {look.LIFTED}; color: {look.TEXT}; border: none; border-radius: 2px;"
            f" padding: 3px 8px; font-weight: 600; }}"
        )
        idle = (
            f"QPushButton {{ background: transparent; color: {look.MUTED}; border: none; border-radius: 2px;"
            f" padding: 3px 8px; }}"
            f"QPushButton:hover {{ background: {look.RAISED}; color: {look.TEXT}; }}"
        )
        for key, btn in (("table", self.table_btn), ("board", self.board_btn), ("live", self.live_btn)):
            btn.setFont(look.ui_font(8.3, bold=(key == view)))
            btn.setStyleSheet(active if key == view else idle)
        self.adjustSize()


class NextRows(QWidget):
    """Who is up next, a row each, drawn: its face, its name and how it stands, how long ago; a team that has closed
    members starts from its own button at the end. Low: one line each, over the inspector, the picked one marked."""

    picked = Signal(str, bool)  # key, is_team
    start_requested = Signal(str)  # a team's name
    TALL, LOW = 46, 25

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.items: list[ActivityItem] = []
        self.starts: dict[str, QPushButton] = {}
        self.accent, self.low, self.at, self.hovered = accent, False, "", -1
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    @property
    def row(self) -> int:
        return self.LOW if self.low else self.TALL

    def set(self, items: list[ActivityItem]) -> None:
        self.items = items
        for button in self.starts.values():
            button.hide()
            button.setParent(None)
            button.deleteLater()
        self.starts = {}
        for item in items:
            if item.is_team and item.can_start:
                resumes = item.colour == look.AMBER or "to continue" in item.subtitle
                button = QPushButton("▶ Resume" if resumes else "▶ Start", self)
                button.setObjectName("canvas-activity-start")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                button.setFont(look.ui_font(7.8, bold=True))
                button.setToolTip(f"Start or resume closed members of {item.key} (s)")
                button.setStyleSheet(look.button_qss("secondary", self.accent, pad="0px 7px"))
                button.clicked.connect(lambda _=False, key=item.key: self.start_requested.emit(key))
                button.show()
                self.starts[item.key] = button
        self.setVisible(bool(items))
        self.place()

    def set_low(self, low: bool) -> None:
        if low != self.low:
            self.low = low
            self.place()

    def set_picked(self, key: str) -> None:
        if key != self.at:
            self.at = key
            self.update()

    def place(self) -> None:
        self.setFixedHeight(self.row * len(self.items))
        for k, item in enumerate(self.items):
            button = self.starts.get(item.key) if item.is_team else None
            if button is not None:
                wide, tall = button.sizeHint().width(), 18 if self.low else 20
                button.setGeometry(self.width() - wide - 6, k * self.row + (4 if self.low else 6), wide, tall)
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.place()

    def row_at(self, y: float) -> int:
        k = int(y // self.row)
        return k if 0 <= k < len(self.items) else -1

    def mouseMoveEvent(self, event) -> None:
        self.hover(self.row_at(event.position().y()))

    def leaveEvent(self, event) -> None:
        self.hover(-1)

    def hover(self, k: int) -> None:
        if k != self.hovered:
            self.hovered = k
            self.setToolTip((self.items[k].tooltip or f"{self.items[k].title}\n{self.items[k].subtitle}") if k >= 0 else "")
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        k = self.row_at(event.position().y())
        if event.button() == Qt.MouseButton.LeftButton and k >= 0 and self.rect().contains(event.position().toPoint()):
            self.picked.emit(self.items[k].key, self.items[k].is_team)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        for k, item in enumerate(self.items):
            top, on = k * self.row, self.low and item.key == self.at
            if on or k == self.hovered:
                ground = QColor(self.accent if on else look.RAISED)
                ground.setAlpha(30 if on else 255)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(ground)
                p.drawRoundedRect(QRectF(0, top + 0.5, w, self.row - 1), look.RADIUS_SMALL, look.RADIUS_SMALL)
            if on:
                p.fillRect(QRectF(0, top + 4, 2, self.row - 8), QColor(self.accent))
            if k and not self.low:
                p.fillRect(QRectF(40, top, w - 46, 1), QColor(look.SUBLINE))
            if item.face is not None:
                at = QPointF(17 if self.low else 20, top + self.row / 2)
                draw_face(p, item.face, at, 7.5 if self.low else 11, ring=not self.low, badge=not self.low, lead=False)
            name = item.title.removeprefix("Team ")
            state, rest = item.said()
            end = w - 8
            button = self.starts.get(item.key) if item.is_team else None
            if button is not None:
                end = button.x() - 4
            elif not item.is_team:
                metrics = QFontMetricsF(look.font(7.8))
                end -= metrics.horizontalAdvance(item.when)
                write(p, item.when, look.font(7.8), look.DIM, end, top + (6 if self.low else 8), w - end)
                end -= 8
            if self.low:
                x = write(p, name, look.ui_font(9, True), look.TEXT, 32, top + 4, min(150.0, end - 32))
                write(p, state, look.ui_font(8.6), item.colour, x + 9, top + 4.5, end - x - 9)
            else:
                write(p, name, look.ui_font(9.2, True), look.TEXT, 40, top + 6, end - 40)
                x = write(p, state, look.ui_font(8.4), item.colour, 40, top + 24, w - 48)
                write(p, f"  ·  {rest}" if rest else "", look.ui_font(8.4), look.MUTED, x, top + 24, w - 8 - x)
        p.end()


class ActivityHud(GlassCard):
    """Top-right collapsible 'Up Next' panel showing top actionable/recent sessions (Bit perch!)."""

    item_clicked = Signal(str, bool)  # key, is_team
    team_start_requested = Signal(str)  # team_name
    more_requested = Signal()  # '+3 more': all of them, in the list
    layout_changed = Signal()

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(radius=float(look.RADIUS), bit_perch=True, parent=parent)
        self.accent = accent
        self.collapsed = False
        self.short = self.insists = False
        self._items: list[ActivityItem] = []
        self._more: list[str] = []
        self.setObjectName("canvas-activity-hud")

        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(0)

        self.pill = QPushButton("«  Up next")
        self.pill.setObjectName("canvas-activity-pill")
        self.pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pill.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pill.setFont(look.ui_font(8.8, bold=True))
        self.pill.setToolTip("Open Up next")
        self.pill.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {look.TEXT}; border: none; padding: 8px 12px; }}"
            f"QPushButton:hover {{ background: {look.HOVER}; border-radius: {look.RADIUS_SMALL}px; }}"
        )
        self.pill.clicked.connect(self.toggle_collapsed)
        self.pill.hide()
        self.root.addWidget(self.pill)

        self.expanded = QWidget()
        self.expanded.setStyleSheet("background: transparent;")
        col = QVBoxLayout(self.expanded)
        col.setContentsMargins(8, 8, 8, 7)
        col.setSpacing(3)

        head = QHBoxLayout()
        head.setContentsMargins(6, 0, 0, 0)
        lbl = QLabel("UP NEXT")
        lbl.setFont(look.font(8.2, bold=True))
        lbl.setStyleSheet(f"color: {look.MUTED}; letter-spacing: 0.7px; background: transparent;")
        self.badge = QLabel("0")
        self.badge.setFont(look.font(8.0, bold=True))
        self.badge.setStyleSheet(
            f"color: {look.TEXT}; background: transparent; padding: 1px 2px;"
        )
        self.fold_btn = QToolButton()
        self.fold_btn.setText("»")
        self.fold_btn.setFont(look.font(9.5))
        self.fold_btn.setFixedSize(24, 22)
        self.fold_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fold_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.fold_btn.setToolTip("Fold Up next")
        self.fold_btn.setStyleSheet(
            f"QToolButton {{ background: transparent; color: {look.MUTED}; border: none;"
            f" border-radius: {look.RADIUS_SMALL}px; }}"
            f"QToolButton:hover {{ background: {look.LIFTED}; color: {look.TEXT}; }}"
        )
        self.fold_btn.clicked.connect(self.toggle_collapsed)
        head.addWidget(lbl)
        head.addSpacing(6)
        head.addWidget(self.badge)
        head.addStretch(1)
        head.addWidget(self.fold_btn)
        col.addLayout(head)

        self.rows = NextRows(accent)
        self.rows.picked.connect(self.item_clicked)
        self.rows.start_requested.connect(self.team_start_requested)
        col.addWidget(self.rows)
        self.more_btn = Act("", slim=True, quiet=True)
        self.more_btn.setObjectName("canvas-activity-more")
        self.more_btn.clicked.connect(self.more_requested)
        self.more_btn.hide()
        head.insertWidget(3, self.more_btn)

        self.empty_lbl = QLabel("All quiet — click + New Session")
        self.empty_lbl.setFont(look.ui_font(8.8))
        self.empty_lbl.setStyleSheet(f"color: {look.MUTED}; padding: 8px 4px; background: transparent;")
        col.addWidget(self.empty_lbl)

        self.root.addWidget(self.expanded)

    def set_items(self, items: list[ActivityItem], more: list[str] | None = None) -> None:
        """more: the names of those after them that want something too."""
        more = list(more or [])
        if items == self._items and more == self._more:
            return
        self._items, self._more = list(items), more
        self.empty_lbl.setVisible(not items)
        self.badge.setText(str(len(items) + len(more)))
        self.more_btn.words = f"+{len(more)} more"
        self.more_btn.setText(self.more_btn.words)
        self.more_btn.setToolTip("Also: " + ", ".join(more[:12]) + ("…" if len(more) > 12 else "") + "\nClick for the list")
        self.more_btn.setVisible(bool(more))
        self.pill.setText(f"«  Up next · {len(items) + len(more)}" if items else "«  Up next")
        self.rows.set(self._items)
        self.layout_changed.emit()

    def set_picked(self, key: str) -> None:
        """The one in the inspector under it: a session's id, or its team's name."""
        self.rows.set_picked(key)

    @property
    def folded(self) -> bool:
        """Its button alone: folded by hand, or for want of room over the inspector."""
        return self.collapsed or (self.short and not self.insists)

    def set_short(self, short: bool) -> None:
        """No room for its rows over the inspector: its button, until that is clicked."""
        if not short:
            self.insists = False
        self.short = short
        self.expanded.setVisible(not self.folded)
        self.pill.setVisible(self.folded)

    def set_low(self, low: bool) -> None:
        """One line each, while the inspector stands under it."""
        self.rows.set_low(low)

    def folded_width(self) -> int:
        return max(126, min(210, self.pill.sizeHint().width() + 12))

    def set_collapsed(self, collapsed: bool) -> None:
        if self.collapsed == collapsed:
            return
        self.collapsed = collapsed
        self.expanded.setVisible(not self.folded)
        self.pill.setVisible(self.folded)
        self.layout_changed.emit()

    def toggle_collapsed(self) -> None:
        if self.short and not self.collapsed:
            self.insists = not self.insists
            self.set_short(True)
            self.layout_changed.emit()
            return
        self.set_collapsed(not self.collapsed)


class RightHud(GlassCard):
    """Contextual slide-over glass Preview & Actions drawer with inline Quick Reply bar (Bit perch!)."""

    closed = Signal()
    reply_sent = Signal(str)

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(radius=float(look.RADIUS), bit_perch=True, parent=parent)
        self.accent = accent
        self.setObjectName("canvas-right-hud")

        self.target = ""  # whose it is, as its reply says it
        self.key = ""  # the card its reply goes to: a session's id, or a team's card
        self.drafts: dict[str, str] = {}  # a card -> the words written to it and not sent yet
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(8)

        self.close_btn = QToolButton(self)  # over its first line: whose it is comes first, no heading over that
        self.close_btn.setObjectName("canvas-right-close")
        self.close_btn.setText("×")
        self.close_btn.setFont(look.ui_font(13.0))
        self.close_btn.setFixedSize(CLOSE, CLOSE)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_btn.setToolTip("Close preview (Esc or click blank space)")
        self.close_btn.setStyleSheet(
            f"QToolButton {{ background: {look.CARD}; color: {look.MUTED}; border: none;"
            f" border-radius: {look.RADIUS_SMALL}px; }}"
            f"QToolButton:hover {{ background: {look.LIFTED}; color: {look.TEXT}; }}"
        )
        self.close_btn.clicked.connect(self.closed)

        self.drawer_slot = QVBoxLayout()
        self.drawer_slot.setContentsMargins(0, 0, 0, 0)
        self.drawer_slot.setSpacing(0)
        col.addLayout(self.drawer_slot, 1)

        reply_frame = QFrame()
        reply_frame.setObjectName("canvas-reply-box")
        reply_frame.setStyleSheet(
            f"QFrame#canvas-reply-box {{ background: {look.GROUND};"
            f" border: 1px solid {look.LIFTED}; border-radius: {look.RADIUS_SMALL}px; }}"
        )
        rrow = QHBoxLayout(reply_frame)
        rrow.setContentsMargins(8, 4, 4, 4)
        rrow.setSpacing(6)
        self.reply_input = QLineEdit()
        self.reply_input.setObjectName("canvas-reply-input")
        self.reply_input.setFont(look.ui_font(9.0))
        self.reply_input.setPlaceholderText("Quick reply or prompt…")
        self.reply_input.setStyleSheet(
            f"QLineEdit {{ background: transparent; color: {look.TEXT}; border: none; padding: 3px; }}"
        )
        self.reply_input.returnPressed.connect(self._send)
        self.reply_input.installEventFilter(self)
        self.send_btn = _hud_button("Send", tip="Send prompt to this session")
        self.send_btn.setObjectName("canvas-reply-send")
        self.reply_input.textChanged.connect(self._light_send)
        self.lit: bool | None = None
        self._light_send()
        self.send_btn.clicked.connect(self._send)
        rrow.addWidget(self.reply_input, 1)
        rrow.addWidget(self.send_btn)
        self.reply_frame = reply_frame
        col.addWidget(reply_frame)

    def attach(self, drawer_widget: QWidget) -> None:
        self.drawer_slot.addWidget(drawer_widget)
        if hasattr(drawer_widget, "set_corner"):
            drawer_widget.set_corner(CLOSE)
        drawer_widget.show()
        self.close_btn.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.close_btn.move(self.width() - CLOSE - 9, 9)

    def _light_send(self) -> None:
        """Lit once there are words to send."""
        lit = bool(self.reply_input.text().strip())
        if lit != self.lit:
            self.lit = lit
            quiet = f"QPushButton {{ color: {look.MUTED}; }}"
            self.send_btn.setStyleSheet(look.button_qss("primary" if lit else "secondary", self.accent, pad="4px 12px")
                                        + ("" if lit else quiet))

    def set_target(self, title: str, can_reply: bool = True, placeholder: str = "", key: str = "") -> None:
        """Whose panel it is: words not sent yet stay with the card they were written to, and are there again with it."""
        self.target = title
        if key != self.key:
            words, had = self.reply_input.text(), self.key
            self.key = key
            self.reply_input.setText(self.drafts.pop(key, ""))
            self.put_back(had, words)
        self.reply_frame.setVisible(can_reply)
        if placeholder:
            self.reply_input.setPlaceholderText(placeholder)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.reply_input and keeps_key(event, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return True
        return super().eventFilter(watched, event)

    def put_back(self, key: str, words: str) -> None:
        """Words not sent, or refused: in the box while their card is here, else kept for it."""
        if not key or not words.strip():
            return
        if key == self.key:
            self.reply_input.setText(words)
        else:
            self.drafts[key] = words

    def _send(self) -> None:
        words = self.reply_input.text().strip()
        if not words:
            return
        self.reply_input.clear()
        self.reply_sent.emit(words)  # to the card of key


class BottomHud(GlassCard):
    """Bottom-center floating Spotlight-style action dock (also Bit's wide central runway!)."""

    new_session = Signal()
    new_team = Signal()
    search = Signal()
    physics = Signal()
    stats = Signal()
    wrapped = Signal()

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(radius=float(look.RADIUS), bit_perch=True, parent=parent)
        self.setObjectName("canvas-bottom-hud")

        row = QHBoxLayout(self)
        row.setContentsMargins(6, 5, 6, 5)
        row.setSpacing(6)

        self.new_btn = _hud_button("+ New Session", accent, primary=True, tip="Start new session (n)")
        self.new_btn.setObjectName("canvas-act-new")
        self.team_btn = _hud_button("+ Team", tip="Start a new team (T)")
        self.team_btn.setObjectName("canvas-act-team")
        self.search_btn = _hud_button("/ Search", tip="Search sessions & conversations (/)")
        self.search_btn.setObjectName("canvas-act-search")
        self.physics_btn = _hud_button("⚙ Physics", tip="Tune Space physics & layout")
        self.physics_btn.setObjectName("canvas-act-physics")
        self.stats_btn = _hud_button("◔ Stats", tip="Open token & usage stats (u)")
        self.stats_btn.setObjectName("canvas-act-stats")
        self.wrapped_btn = _hud_button("✦ Wrapped", tip="Open tabmancer Wrapped (W)")
        self.wrapped_btn.setObjectName("canvas-act-wrapped")

        for b in (self.new_btn, self.team_btn, self.search_btn, self.physics_btn, self.stats_btn, self.wrapped_btn):
            b.setFixedHeight(28)

        self.new_btn.clicked.connect(self.new_session)
        self.team_btn.clicked.connect(self.new_team)
        self.search_btn.clicked.connect(self.search)
        self.physics_btn.clicked.connect(self.physics)
        self.stats_btn.clicked.connect(self.stats)
        self.wrapped_btn.clicked.connect(self.wrapped)

        for btn in (self.new_btn, self.team_btn, self.search_btn, self.physics_btn, self.stats_btn, self.wrapped_btn):
            row.addWidget(btn)
        self.adjustSize()


class CliLegend(QWidget):
    """The key to the heads: an open session's and a closed one's, then each CLI's shape (faces: as in the Space).
    Supports compact mode (Live/Closed only) on narrower windows so the legend stays visible at 1280px."""

    HEAD = 5.5  # a head's radius: small, its eyes there

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._font = look.ui_font(8.0)
        self._show_clis = True
        self._full_w = self._measure_width(show_clis=True)
        self._compact_w = self._measure_width(show_clis=False)
        self.setFixedSize(self._full_w, 26)

    def set_show_clis(self, show: bool) -> None:
        if self._show_clis != show:
            self._show_clis = show
            self.setFixedSize(self._full_w if show else self._compact_w, 26)
            self.update()

    def _measure_width(self, *, show_clis: bool) -> int:
        fm = QFontMetrics(self._font)
        w = 4
        for lbl in ("Live", "Closed"):
            w += round(self.HEAD * 2) + 5 + fm.horizontalAdvance(lbl) + 7
        if show_clis:
            w += 6  # divider
            for lbl in (clis.short("claude"), clis.short("agy"), clis.short("codex")):
                w += round(self.HEAD * 2) + 5 + fm.horizontalAdvance(lbl) + 7
            return max(240, w)
        return max(92, w)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(self._font)
        fm = QFontMetrics(self._font)
        cy = self.height() / 2.0
        x, r = 4.0, self.HEAD

        def entry(label: str, ink: str, cli: str, shut: bool = False) -> None:
            nonlocal x
            at = QPointF(x + r, cy)
            if shut:
                faces.closed(p, at, r, cli, "#8c93a6", 255.0, seen=r)
            else:
                faces.head(p, at, r, cli, "#b8c0d4", "working", seen=r)
                faces.eyes(p, at, r, "working", seen=r)
            x += r * 2 + 5.0
            p.setPen(QColor(ink))
            wide = fm.horizontalAdvance(label)
            p.drawText(QRectF(x, 0, wide + 2, self.height()), int(Qt.AlignmentFlag.AlignVCenter), label)
            x += wide + 7

        entry("Live", "#e8ecf5", "claude")
        entry("Closed", "#8c93a6", "claude", shut=True)
        if self._show_clis:
            p.setPen(QPen(QColor(255, 255, 255, 34), 1.0))
            p.drawLine(QPointF(x - 2, 6.0), QPointF(x - 2, self.height() - 6.0))
            x += 6
            for cli in ("claude", "agy", "codex"):
                entry(clis.short(cli), "#a6adc0", cli)
        p.end()


class ZoomHud(GlassCard):
    """Bottom-right floating canvas zoom/fit controls + vector Live/Closed & CLI legend (Bit perch!)."""

    zoom_in = Signal()
    zoom_out = Signal()
    fit_view = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(radius=float(look.RADIUS), bit_perch=True, parent=parent)
        self.setObjectName("canvas-zoom-hud")
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 4, 8, 4)
        row.setSpacing(5)

        trough = QFrame()
        trough.setStyleSheet(
            f"QFrame {{ background: #101013; border: 1px solid {look.LINE};"
            f" border-radius: {look.RADIUS_SMALL}px; }}"
        )
        trow = QHBoxLayout(trough)
        trow.setContentsMargins(2, 1, 2, 1)
        trow.setSpacing(1)

        def mini(txt: str, tip: str, slot, w: int = 22) -> QToolButton:
            b = QToolButton()
            b.setText(txt)
            b.setFont(look.font(8.6, bold=True))
            b.setFixedSize(w, 22)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setToolTip(tip)
            b.setStyleSheet(
                f"QToolButton {{ background: transparent; color: {look.TEXT}; border: none; border-radius: 2px; }}"
                f"QToolButton:hover {{ background: {look.LIFTED}; }}"
            )
            b.clicked.connect(slot)
            return b

        self.out_btn = mini("−", "Zoom out", self.zoom_out)
        self.pct_lbl = QLabel("100%")
        self.pct_lbl.setFont(look.font(8.0, bold=True))
        self.pct_lbl.setStyleSheet(f"color: {look.TEXT}; background: transparent; min-width: 34px;")
        self.pct_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.in_btn = mini("+", "Zoom in", self.zoom_in)
        self.fit_btn = mini("Fit", "Fit all clusters (double-click canvas)", self.fit_view, w=28)

        trow.addWidget(self.out_btn)
        trow.addWidget(self.pct_lbl)
        trow.addWidget(self.in_btn)
        trow.addWidget(self.fit_btn)

        self.sep = QFrame()
        self.sep.setFrameShape(QFrame.Shape.VLine)
        self.sep.setStyleSheet(f"background: {PILL_BORDER}; max-width: 1px; border: none;")

        self.legend = CliLegend()

        row.addWidget(trough)
        row.addWidget(self.sep)
        row.addWidget(self.legend)
        self.adjustSize()

    def fit_budget(self, room: int) -> bool:
        """Adapt legend detail to available horizontal room beside BottomHud (full -> Live/Closed -> zoom only)."""
        self.sep.show()
        self.legend.show()
        self.legend.set_show_clis(True)
        self.adjustSize()
        if self.sizeHint().width() + 6 <= room:
            return True
        self.legend.set_show_clis(False)
        self.adjustSize()
        if self.sizeHint().width() + 6 <= room:
            return True
        self.sep.hide()
        self.legend.hide()
        self.adjustSize()
        return self.sizeHint().width() + 6 <= room

    def set_percent(self, pct: int) -> None:
        self.pct_lbl.setText(f"{pct}%")


def keeps_key(event: QEvent, *keys: Qt.Key) -> bool:
    """A box typed in keeps these keys for itself: the window's shortcuts have Enter (open the session picked) and
    Esc (close) before it otherwise."""
    if event.type() != QEvent.Type.ShortcutOverride or event.key() not in keys:
        return False
    event.accept()
    return True


class ManyHud(GlassCard):
    """The sessions picked together in Space (Shift+click), and one message to them all."""

    sent = Signal(str)
    cleared = Signal()

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(radius=float(look.RADIUS), border_colour=PANEL_BORDER, bit_perch=False, parent=parent)
        self.setObjectName("canvas-many-hud")
        self.count = 0
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 8, 6)
        row.setSpacing(8)
        r = look.RADIUS_SMALL
        self.words = QLabel("")
        self.words.setFont(look.ui_font(8.5, bold=True))
        self.words.setStyleSheet(f"QLabel {{ color: {accent}; background: transparent; border: none; }}")
        self.box = QLineEdit()
        self.box.setPlaceholderText("One message to all of them…")
        self.box.setFont(look.ui_font(8.8))
        self.box.setFixedHeight(26)
        self.box.setStyleSheet(
            f"QLineEdit {{ background: #101014; color: {look.TEXT}; border: 1px solid {look.LINE};"
            f" border-radius: {r}px; padding: 0px 8px; }} QLineEdit:focus {{ border-color: {accent}; }}")
        self.box.returnPressed.connect(self.send)
        self.box.installEventFilter(self)
        row.addWidget(self.words)
        row.addWidget(self.box, 1)
        for label, tip, slot in (("Send", "Send it to every one picked (Enter)", self.send),
                                 ("×", "Let them go (Esc)", self.cleared)):
            b = QPushButton(label)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setFont(look.ui_font(8.5))
            b.setToolTip(tip)
            b.setFixedHeight(26)
            b.setStyleSheet(
                f"QPushButton {{ background: {look.RAISED}; color: {look.TEXT}; border: 1px solid {look.LINE};"
                f" border-radius: {r}px; padding: 0px 10px; }}"
                f"QPushButton:hover {{ background: {look.LIFTED}; border-color: {accent}; }}")
            b.clicked.connect(slot)
            row.addWidget(b)
        self.hide()

    def set_picked(self, names: list[str]) -> None:
        self.count = len(names)
        self.words.setText(f"{self.count} picked")
        self.words.setToolTip("\n".join(names))
        if not names:
            self.box.clear()

    def send(self) -> None:
        words = self.box.text().strip()
        if words and self.count:
            self.sent.emit(words)

    def eventFilter(self, watched, event) -> bool:
        if watched is self.box and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.cleared.emit()
            return True
        if watched is self.box and keeps_key(event, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
            return True
        return super().eventFilter(watched, event)


class NodeActionPill(GlassCard):
    """Floating hover quick-action pill over a Space node (zero-menu 1-click Focus/Resume/Reply/Handover/Close)."""

    action_triggered = Signal(str, str, str)  # action_id, team, session_id
    hover_changed = Signal(bool)

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(radius=float(look.RADIUS), border_colour=PANEL_BORDER, bit_perch=False, parent=parent)
        self.accent = accent
        self.team = ""
        self.session_id = ""
        self.live = True
        self.setObjectName("canvas-node-action-pill")

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

        whole = QHBoxLayout(self)
        whole.setContentsMargins(4, 3, 4, 3)
        whole.setSpacing(0)
        self.actions = QWidget()
        row = QHBoxLayout(self.actions)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self._row = row
        self.shapes = ShapeRow(accent)  # in the actions' place once Arrange is clicked
        self.shapes.hide()
        whole.addWidget(self.actions)
        whole.addWidget(self.shapes)
        self.shapes.picked.connect(self._on_shape)
        r = look.RADIUS_SMALL

        def pill_btn(label: str, tip: str, slot, *, primary: bool = False, danger: bool = False) -> QPushButton:
            b = QPushButton(label)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setFont(look.ui_font(8.2, bold=primary))
            b.setToolTip(tip)
            b.setFixedHeight(22)
            if primary:
                b.setStyleSheet(
                    f"QPushButton {{ background: {look.LIFTED}; color: {look.TEXT}; border: 1px solid #383842;"
                    f" border-radius: {r}px; padding: 0px 9px; font-weight: 600; }}"
                    f"QPushButton:hover {{ background: #34343e; border-color: {accent}; }}"
                )
            elif danger:
                b.setStyleSheet(
                    f"QPushButton {{ background: {look.RAISED}; color: {look.MUTED};"
                    f" border: 1px solid {look.LINE}; border-radius: {r}px; padding: 0px 8px; }}"
                    f"QPushButton:hover {{ background: {look.LIFTED}; color: {look.RED};"
                    f" border-color: #3a3a44; }}"
                )
            else:
                b.setStyleSheet(
                    f"QPushButton {{ background: {look.RAISED}; color: {look.TEXT};"
                    f" border: 1px solid {look.LINE}; border-radius: {r}px; padding: 0px 8px; }}"
                    f"QPushButton:hover {{ background: {look.LIFTED}; border-color: #3a3a44; }}"
                )
            b.clicked.connect(slot)
            return b

        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("canvas-pill-status")
        self.status_lbl.setFont(look.ui_font(8.0))
        self.status_lbl.setFixedHeight(20)
        self.status_lbl.setStyleSheet(
            f"QLabel {{ background: #101014; color: {look.MUTED}; border: 1px solid {look.LINE};"
            f" border-radius: {r}px; padding: 0px 6px; }}"
        )
        self.status_lbl.hide()

        self.focus_btn = pill_btn("Focus", "Jump to this session's terminal tab (Enter)", self._on_focus, primary=True)
        self.resume_btn = pill_btn("Resume", "Resume this closed session where it left off (Enter)", self._on_resume, primary=True)
        self.start_team_btn = pill_btn("Resume team", "Start or resume closed members of this team (s)", self._on_start_team)
        self.reply_btn = pill_btn("Reply", "Open Preview and focus Quick Reply", self._on_reply)
        self.handover_btn = pill_btn("Handover", "Hand this session over to a fresh context (h)", self._on_handover)
        self.summary_btn = pill_btn("Summary", "Write or view AI summary (s)", self._on_summary)
        self.introduce_btn = pill_btn("Introduce", "Introduce open team members over the team bus so they can talk live", self._on_introduce)
        self.arrange_btn = pill_btn("Arrange", "Put this team into a shape: a ring, a fan, a tree, rows… Everyone can be dragged "
                                    "on from there", self._on_arrange)
        self.pin_btn = pill_btn("Pin", "Pin or unpin this node's position in Canvas Space", self._on_pin)
        self.unlink_btn = pill_btn("Unlink", "Detach from team or remove visual relation link", self._on_unlink)
        self.close_btn = pill_btn("Close", "Close or hide this session (x)", self._on_close, danger=True)

        row.addWidget(self.status_lbl)
        for b in (self.focus_btn, self.resume_btn, self.start_team_btn, self.reply_btn, self.handover_btn,
                  self.summary_btn, self.introduce_btn, self.arrange_btn, self.pin_btn, self.unlink_btn,
                  self.close_btn):
            row.addWidget(b)
        self.hide()

    def _emit(self, action: str) -> None:
        self._hide_timer.stop()
        self.hide()
        if self.session_id or (action == "start_team" and self.team):
            self.action_triggered.emit(action, self.team, self.session_id)

    def _on_focus(self) -> None:
        self._emit("focus")

    def _on_resume(self) -> None:
        self._emit("resume")

    def _on_start_team(self) -> None:
        self._emit("start_team")

    def _on_reply(self) -> None:
        self._emit("reply")

    def _on_handover(self) -> None:
        self._emit("handover")

    def _on_summary(self) -> None:
        self._emit("summary")

    def _on_introduce(self) -> None:
        self._emit("introduce")

    def _on_arrange(self) -> None:
        """The shapes instead of the actions, under the pointer, till it goes: small, so that the team is seen."""
        middle, room = self.arrange_btn.mapTo(self, self.arrange_btn.rect().center()).x() + self.x(), self.geometry()
        self._show_shapes(True)
        wide = min(room.width(), self.sizeHint().width())
        self.setGeometry(max(room.left(), min(room.right() + 1 - wide, middle - wide // 2)), room.y(), wide, room.height())

    def _show_shapes(self, on: bool) -> None:
        self.actions.setVisible(not on)
        self.shapes.setVisible(on)
        self.layout().activate()

    def _measure(self) -> None:
        """Its size for the buttons shown now: the inner row's told to the outer one at once, not with the next event."""
        self._row.invalidate()
        self._row.activate()
        self.layout().invalidate()
        self.layout().activate()
        self.adjustSize()

    def _on_shape(self, shape: str) -> None:
        """It stays open: another shape, or the way back, is one click on."""
        if self.team:
            self.action_triggered.emit(f"arrange:{shape}", self.team, self.session_id)

    def _on_pin(self) -> None:
        self._emit("pin")

    def _on_unlink(self) -> None:
        self._emit("unlink")

    def _on_close(self) -> None:
        self._emit("close")

    def show_for(self, team: str, session_id: str, anchor: QPoint, *, live: bool, context: float,
                 can_unlink: bool = False, can_introduce: bool = False, pinned: bool = False,
                 team_has_closed: bool = False, bounds: QRect, sky: tuple[int, int] | None = None,
                 status_text: str = "", can_arrange: bool = False,
                 can_go_back: bool = False) -> None:
        self._hide_timer.stop()
        self.shapes.set_back(can_go_back)
        if can_arrange and self.shapes.isVisible() and (team, session_id) == (self.team, self.session_id):
            return  # shapes being tried: it stays where it is, however the head goes
        self._show_shapes(False)
        self.arrange_btn.setVisible(can_arrange)
        self.team = team
        self.session_id = session_id
        self.live = live
        has_sess = bool(session_id)
        clean_status = " ".join((status_text or "").split())
        if clean_status:
            full_st = clean_status if len(clean_status) <= 28 else f"{clean_status[:27]}…"
            self.status_lbl.setText(full_st)
            self.status_lbl.setToolTip(clean_status)
            self.status_lbl.show()
        else:
            self.status_lbl.setText("")
            self.status_lbl.hide()
        self.focus_btn.setVisible(has_sess and live)
        self.resume_btn.setVisible(has_sess and not live)
        self.start_team_btn.setVisible(bool(team) and team_has_closed)
        self.reply_btn.setVisible(has_sess)
        self.handover_btn.setVisible(has_sess and live)
        self.summary_btn.setVisible(has_sess)
        self.introduce_btn.setVisible(has_sess and can_introduce)
        self.pin_btn.setVisible(has_sess)
        self.pin_btn.setText("Unpin" if pinned else "Pin")
        r = look.RADIUS_SMALL
        if pinned:
            self.pin_btn.setStyleSheet(
                f"QPushButton {{ background: {look.RAISED}; color: {look.AMBER};"
                f" border: 1px solid {look.LINE}; border-radius: {r}px; padding: 0px 8px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: {look.LIFTED}; border-color: #3a3a44; }}"
            )
        else:
            self.pin_btn.setStyleSheet(
                f"QPushButton {{ background: {look.RAISED}; color: {look.TEXT};"
                f" border: 1px solid {look.LINE}; border-radius: {r}px; padding: 0px 8px; }}"
                f"QPushButton:hover {{ background: {look.LIFTED}; border-color: #3a3a44; }}"
            )
        self.unlink_btn.setVisible(has_sess and can_unlink)
        self.close_btn.setVisible(has_sess)
        self.close_btn.setText("Close" if live else "Hide")
        self.close_btn.setToolTip("Close or hide this session (x)" if live else "Hide this closed session from list (x)")

        self._row.setSpacing(4)
        self.start_team_btn.setText("Resume team")
        self.summary_btn.setText("Summary")
        self.introduce_btn.setText("Introduce")
        self.unlink_btn.setText("Unlink")

        if has_sess and live and context >= 0.75:
            col = look.RED if context >= 0.85 else look.AMBER
            self.handover_btn.setText(f"Handover · {round(context * 100)}%")
            self.handover_btn.setStyleSheet(
                f"QPushButton {{ background: {look.RAISED}; color: {col};"
                f" border: 1px solid {look.LINE}; border-radius: {r}px; padding: 0px 8px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: {look.LIFTED}; border-color: #3a3a44; }}"
            )
        else:
            self.handover_btn.setText("Handover")
            self.handover_btn.setStyleSheet(
                f"QPushButton {{ background: {look.RAISED}; color: {look.TEXT};"
                f" border: 1px solid {look.LINE}; border-radius: {r}px; padding: 0px 8px; }}"
                f"QPushButton:hover {{ background: {look.LIFTED}; border-color: #3a3a44; }}"
            )

        self._measure()
        max_w = max(80, bounds.width() - 16)
        if self.sizeHint().width() > max_w:
            self._row.setSpacing(2)
            if clean_status and len(clean_status) > 16:
                self.status_lbl.setText(f"{clean_status[:15]}…")
            self.start_team_btn.setText("Team")
            self.summary_btn.setText("Sum")
            self.introduce_btn.setText("Intro")
            self.unlink_btn.setText("Cut")
            if has_sess and live and context >= 0.75:
                self.handover_btn.setText(f"HO · {round(context * 100)}%")
            else:
                self.handover_btn.setText("HO")
            self._measure()
            if self.sizeHint().width() > max_w:
                for sec in (self.status_lbl, self.introduce_btn, self.unlink_btn, self.summary_btn,
                            self.arrange_btn, self.pin_btn, self.reply_btn):
                    if sec.isVisibleTo(self):
                        sec.hide()
                        self._measure()
                        if self.sizeHint().width() <= max_w:
                            break
        pw = min(max_w, self.sizeHint().width())
        ph = 28
        x = max(bounds.left() + 8, min(bounds.right() - pw - 8, anchor.x() - pw // 2))
        if sky is not None and pw <= sky[1] - sky[0]:  # it has room between the side panels: over neither of them
            between = max(sky[0], min(sky[1] - pw, x))
            if between <= anchor.x() <= between + pw:
                x = between
        y = anchor.y() - ph - 12
        if y < SKY_TOP + (22 if team else 6):
            y = min(bounds.bottom() - ph - 66, anchor.y() + 34)
        y = max(bounds.top() + 8, min(bounds.bottom() - ph - 8, y))
        self.setGeometry(x, y, pw, ph)
        self.show()
        self.raise_()

    def schedule_hide(self, ms: int = 420) -> None:
        if self.isVisible():
            self._hide_timer.start(ms)

    def enterEvent(self, event) -> None:
        self._hide_timer.stop()
        self.hover_changed.emit(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.hover_changed.emit(False)
        self.schedule_hide(160)
        super().leaveEvent(event)

    def hideEvent(self, event) -> None:
        self.hover_changed.emit(False)
        self._show_shapes(False)
        super().hideEvent(event)


class MinimapHud(GlassCard):
    """Smart auto spatial radar: isotropic 1:1 coordinate mapping with locked drag bounds so clicking
    or dragging inside the minimap tracks the camera smoothly without jumping or disappearing."""

    navigate_world = Signal(float, float)

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(radius=float(look.RADIUS), border_colour=PANEL_BORDER, bit_perch=False, parent=parent)
        self.accent = accent
        self.setObjectName("canvas-minimap-hud")
        self.setFixedSize(160, 96)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self._points: list[tuple[float, float, str, bool]] = []
        self._world_bounds = QRectF(-100, -100, 200, 200)
        self._drag_bounds: QRectF | None = None
        self._view = QRectF(-100, -100, 200, 200)
        self._dragging = False
        self._has_data = False
        self._hud_insets: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self._canvas_size: tuple[int, int] = (0, 0)
        self.hide()

    def _active_bounds(self) -> QRectF:
        return self._drag_bounds if (self._dragging and self._drag_bounds is not None) else self._world_bounds

    def _transform(self) -> tuple[float, float, float, QRectF]:
        """Isotropic world -> minimap transform: (scale, offset_x, offset_y, bounds)."""
        pad = 8.0
        b = self._active_bounds()
        inner_w = max(1.0, self.width() - 2 * pad)
        inner_h = max(1.0, self.height() - 2 * pad)
        bw, bh = max(1.0, b.width()), max(1.0, b.height())
        scale = min(inner_w / bw, inner_h / bh)
        ox = pad + (inner_w - bw * scale) / 2.0
        oy = pad + (inner_h - bh * scale) / 2.0
        return scale, ox, oy, b

    def set_occlusion(self, left_px: float, top_px: float, right_px: float, bottom_px: float,
                      canvas_w: int, canvas_h: int) -> bool:
        """Update pixel HUD occlusion bands so crop detection catches nodes hidden under side/bottom HUDs."""
        self._hud_insets = (max(0.0, left_px), max(0.0, top_px), max(0.0, right_px), max(0.0, bottom_px))
        self._canvas_size = (max(0, int(canvas_w)), max(0, int(canvas_h)))
        return self._should_show()

    def _should_show(self) -> bool:
        if not self._has_data or not self._points:
            return False
        if self._dragging:
            return True
        view = self._view
        cw, ch = self._canvas_size
        left_px, top_px, right_px, bottom_px = self._hud_insets
        if cw > 0 and ch > 0 and view.width() > 0.0 and view.height() > 0.0:
            ux = view.width() / float(cw)
            uy = view.height() / float(ch)
            in_left = max(view.width() * 0.06, left_px * ux)
            in_right = max(view.width() * 0.06, right_px * ux)
            in_top = max(view.height() * 0.08, top_px * uy)
            in_bottom = max(view.height() * 0.08, bottom_px * uy)
        else:
            in_left = in_right = view.width() * 0.14
            in_top = in_bottom = view.height() * 0.08
        if in_left + in_right >= view.width() * 0.85:
            scale = (view.width() * 0.85) / max(1e-6, in_left + in_right)
            in_left *= scale
            in_right *= scale
        if in_top + in_bottom >= view.height() * 0.85:
            scale = (view.height() * 0.85) / max(1e-6, in_top + in_bottom)
            in_top *= scale
            in_bottom *= scale
        safe = view.adjusted(in_left, in_top, -in_right, -in_bottom)
        cropped = any(not safe.contains(QPointF(x, y)) for x, y, _, _ in self._points)
        return len(self._points) >= 16 or cropped

    def update_state(self, data: tuple[list[tuple[float, float, str, bool]], QRectF, QRectF] | None) -> bool:
        """Update minimap geometry and return True when helpful (dragging, 16+ nodes, or any node cropped)."""
        if data is None:
            self._has_data = False
            self._points = []
            return False
        pts, bounds, view = data
        self._has_data = True
        self._points = pts
        self._view = view
        # Keep world bounds anchored to the constellation (never shift mid-drag!)
        if not self._dragging:
            self._world_bounds = bounds.adjusted(-28, -28, 28, 28)
        self.update()
        return self._should_show()

    def _world_from_pos(self, pos: QPointF) -> tuple[float, float]:
        scale, ox, oy, b = self._transform()
        wx = b.left() + (pos.x() - ox) / max(1e-6, scale)
        wy = b.top() + (pos.y() - oy) / max(1e-6, scale)
        return (max(b.left(), min(b.right(), wx)), max(b.top(), min(b.bottom(), wy)))

    def _to_mini(self, wx: float, wy: float) -> QPointF:
        scale, ox, oy, b = self._transform()
        return QPointF(ox + (wx - b.left()) * scale, oy + (wy - b.top()) * scale)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._drag_bounds = QRectF(self._world_bounds)
            wx, wy = self._world_from_pos(event.position())
            self.navigate_world.emit(wx, wy)
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            wx, wy = self._world_from_pos(event.position())
            self.navigate_world.emit(wx, wy)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging:
            self._dragging = False
            self._drag_bounds = None
            self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setClipRect(self.rect().adjusted(2, 2, -2, -2))
        # Viewport rectangle (clamped visually inside minimap frame)
        tl = self._to_mini(self._view.left(), self._view.top())
        br = self._to_mini(self._view.right(), self._view.bottom())
        vrect = QRectF(tl, br).normalized()
        accent_c = QColor(self.accent)
        accent_c.setAlpha(28)
        p.setBrush(accent_c)
        border_c = QColor(self.accent)
        border_c.setAlpha(185)
        p.setPen(QPen(border_c, 1.0))
        p.drawRoundedRect(vrect, 1.5, 1.5)
        # Nodes (live=solid bright dot, closed=tiny hollow ring)
        for wx, wy, col, live in self._points:
            pt = self._to_mini(wx, wy)
            if live:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(col))
                p.drawEllipse(pt, 2.4, 2.4)
            else:
                p.setBrush(QColor("#0b0d14"))
                c = QColor(col)
                c.setAlpha(155)
                p.setPen(QPen(c, 1.0))
                p.drawEllipse(pt, 2.0, 2.0)
        p.end()


class SpaceCanvas(QWidget):
    """Full-bleed Option B workspace: infinite Session Space + List toggle + 6 floating frosted-glass HUDs."""

    mode_changed = Signal(str)
    list_view_requested = Signal(str)
    open_clicked = Signal()
    stats_requested = Signal()
    team_start_requested = Signal(str)
    menu_requested = Signal()
    clear_filters_requested = Signal()
    accounts_requested = Signal()

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.accent = accent
        self.mode = "space"
        self.preview_open = False
        self._teams_space: QWidget | None = None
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
        self.list_layout.setContentsMargins(16, 70, 16, 76)
        self.list_layout.setSpacing(0)

        self.stage.addWidget(self.space_page)
        self.stage.addWidget(self.list_page)
        root.addWidget(self.stage)

        # Floating frosted-glass HUD overlays (with Bit roofs!)
        self.left_hud = LeftHud(accent, self)
        self.top_hud = TopHud(accent, self)
        self.activity_hud = ActivityHud(accent, self)
        self.right_hud = RightHud(accent, self)
        self.bottom_hud = BottomHud(accent, self)
        self.zoom_hud = ZoomHud(self)
        self.minimap_hud = MinimapHud(accent, self)
        self.action_pill = NodeActionPill(accent, self)
        self.many_hud = ManyHud(accent, self)
        self._minimap_wanted = False
        self.right_hud.hide()
        self.slides = {self.left_hud: Slide(self.left_hud, -1), self.activity_hud: Slide(self.activity_hud, 1),
                       self.right_hud: Slide(self.right_hud, 1)}
        self._folds: dict[QWidget, bool] = {}  # a panel folded to its button, or not, when it was placed last

        self.left_hud.layout_changed.connect(self.layout_huds)
        self.left_hud.stats_requested.connect(self.stats_requested)
        self.activity_hud.layout_changed.connect(self.layout_huds)
        self.activity_hud.team_start_requested.connect(self.team_start_requested)
        self.activity_hud.more_requested.connect(lambda: self.set_mode("list"))
        self.top_hud.mode_picked.connect(self.set_mode)
        self.top_hud.list_view_picked.connect(self.list_view_requested)
        self.top_hud.open_clicked.connect(self.open_clicked)
        self.top_hud.menu_clicked.connect(self.menu_requested)
        self.top_hud.filter_clear_clicked.connect(self.clear_filters_requested)
        self.top_hud.accounts_clicked.connect(self.accounts_requested)
        self.top_hud.usage_clicked.connect(self.stats_requested)
        self.top_hud.layout_changed.connect(self.layout_huds)
        self.bottom_hud.stats.connect(self.stats_requested)
        self.right_hud.closed.connect(self.close_preview)
        self.action_pill.hover_changed.connect(self._on_pill_hover_changed)

    def _on_pill_hover_changed(self, hovered: bool) -> None:
        graph = getattr(self._teams_space, "space", None)
        if graph is not None and hasattr(graph, "set_pill_hovered"):
            graph.set_pill_hovered(hovered)

    def set_motion(self, motion: str) -> None:
        """teamgraph.motion()'s word: in full motion the side panels glide in and out, else they are there or gone."""
        for slide in self.slides.values():
            slide.motion = motion
            if motion != "full":
                slide.settle()

    def settle_panels(self) -> None:
        """Every side panel where it was going, now."""
        for slide in self.slides.values():
            slide.settle()

    def bit_perches(self) -> tuple[QWidget, ...]:
        """Floating glass HUD widgets Bit can land, walk, and nap on."""
        return (self.left_hud, self.activity_hud, self.right_hud, self.bottom_hud, self.zoom_hud)

    def panels(self) -> list[QRect]:
        """What lies over the space now, on the screen: the panels, the actions at a head, the open question."""
        return [QRect(card.mapToGlobal(QPoint(0, 0)), card.size())
                for card in self.findChildren(GlassCard, options=Qt.FindChildOption.FindDirectChildrenOnly) if card.isVisible()]

    def attach(self, teams_space: QWidget, sessions_shown: QWidget, rail_widget: QWidget,
               tokens_widget: QWidget, drawer_widget: QWidget) -> None:
        """Mount live desktop widgets into Canvas Mode without recreating state."""
        self._teams_space = teams_space
        self.space_layout.addWidget(teams_space)
        self.list_layout.addWidget(sessions_shown)
        teams_space.show()
        sessions_shown.show()
        self.left_hud.attach(rail_widget, tokens_widget)
        self.right_hud.attach(drawer_widget)
        self.layout_huds()

    def set_list_view(self, view: str) -> None:
        self.top_hud.set_list_view(view)
        self.layout_huds()

    def set_mode(self, mode: str) -> None:
        if mode not in ("space", "list"):
            return
        self.mode = mode
        self.stage.setCurrentWidget(self.space_page if mode == "space" else self.list_page)
        self.top_hud.set_mode(mode)
        self.bottom_hud.physics_btn.setVisible(mode == "space")
        self.zoom_hud.setVisible(mode == "space")
        self.bottom_hud.adjustSize()
        if mode != "space":
            self.action_pill.hide()
            self.minimap_hud.hide()
        self.layout_huds()
        self.mode_changed.emit(mode)

    def update_minimap(self, data: tuple[list[tuple[float, float, str, bool]], QRectF, QRectF] | None) -> None:
        wanted = self.minimap_hud.update_state(data)
        if wanted != self._minimap_wanted:
            self._minimap_wanted = wanted
            self.layout_huds()

    def set_filter_pill(self, text: str) -> None:
        self.top_hud.set_filter_pill(text)

    def set_account_html(self, html: str, tip: str = "") -> None:
        self.top_hud.set_account_html(html, tip=tip)

    def set_usage_html(self, html: str, tip: str = "") -> None:
        self.top_hud.set_usage_html(html, tip=tip)

    def show_node_actions(self, team: str, session_id: str, anchor: QPoint, *, live: bool, context: float,
                          can_unlink: bool = False, can_introduce: bool = False, pinned: bool = False,
                          team_has_closed: bool = False, status_text: str = "", can_arrange: bool = False,
                          can_go_back: bool = False) -> None:
        if self.mode != "space" or (not session_id and not (team and team_has_closed)):
            self.action_pill.hide()
            return
        self.action_pill.show_for(team, session_id, anchor, live=live, context=context,
                                  can_unlink=can_unlink, can_introduce=can_introduce, pinned=pinned,
                                  team_has_closed=team_has_closed, bounds=self.rect(), sky=self.between_panels(),
                                  status_text=status_text, can_arrange=can_arrange, can_go_back=can_go_back)

    def between_panels(self) -> tuple[int, int]:
        """Where the open sky begins and ends, from the left panel to the ones on the right as they will stand."""
        left, right = MARGIN, self.width() - MARGIN
        if not self.left_hud.collapsed:
            left = self.left_hud.geometry().right() + 1 + 8
        for hud, open_ in ((self.right_hud, self.preview_open), (self.activity_hud, not self.activity_hud.folded)):
            if open_ and not (hud.isHidden() or self.slides[hud].leaving):
                right = min(right, self.slides[hud].at.x() - 8)
        return left, right

    def schedule_hide_node_actions(self) -> None:
        self.action_pill.schedule_hide()

    def open_preview(self, title: str = "", can_reply: bool = True, placeholder: str = "") -> None:
        self.preview_open = True
        if title or placeholder:
            self.right_hud.set_target(title, can_reply=can_reply, placeholder=placeholder)
        self._glide_up_next()
        self.slides[self.right_hud].come()

    def close_preview(self) -> None:
        self.preview_open = False
        self._glide_up_next()
        self.slides[self.right_hud].leave()

    def _glide_up_next(self) -> None:
        """The panels laid out anew; Up next, wider or narrower now, glides from where its left edge was."""
        slide = self.slides[self.activity_hud]
        was, shown = slide.at.x(), self.activity_hud.isVisibleTo(self) and not slide.leaving
        self.layout_huds()
        if shown and self.activity_hud.isVisibleTo(self) and slide.at.x() != was:
            slide.come(was - slide.at.x())

    def sizeHint(self) -> QSize:
        return QSize(1200, 760)

    def layout_huds(self) -> None:
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        changed = False

        def place(widget: QWidget, rect: QRect) -> None:
            nonlocal changed
            slide = self.slides.get(widget)
            if slide is None:
                if widget.geometry() != rect:
                    widget.setGeometry(rect)
                    changed = True
                return
            changed = slide.put(rect) or changed
            folded = bool(getattr(widget, "folded", getattr(widget, "collapsed", False)))
            if folded != self._folds.get(widget, folded) and widget.isVisibleTo(self) and not slide.leaving:
                slide.come(slide.whole())  # folded to its button, or opened again: in from its edge
            self._folds[widget] = folded

        def show_if(widget: QWidget, visible: bool) -> None:
            nonlocal changed
            slide = self.slides.get(widget)
            if slide is not None:
                if (widget.isVisibleTo(self) and not slide.leaving) != visible:
                    (slide.come if visible else slide.leave)()
                    changed = True
                return
            if widget.isVisibleTo(self) != visible:
                widget.setVisible(visible)
                changed = True

        # Top HUD (unified chrome: Menu + filter pill | live status + Space|List + Search | Accounts/Usage)
        self.top_hud.fit_budget(max(240, w - MARGIN * 2))
        tw = min(w - MARGIN * 2, self.top_hud.sizeHint().width() + 6)
        th = 36
        top_rect = QRect(max(MARGIN, (w - tw) // 2), 10, tw, th)
        place(self.top_hud, top_rect)
        top_band = top_rect.adjusted(-4, 0, 4, 0)

        # Left HUD (starts at SKY_TOP so Bit has a real sky runway above it!)
        if self.left_hud.collapsed:
            lw = max(144, min(260, self.left_hud.pill.sizeHint().width() + 12))
            lh = 34
        else:
            lw = min(LEFT_WIDTH, max(206, int(w * 0.22)))
            lh = self.left_hud.fit(max(240, h - SKY_TOP - 76), lw)
        left_rect = QRect(MARGIN, SKY_TOP, lw, lh)
        place(self.left_hud, left_rect)
        left_room = max(0, min(lw, top_band.left() - left_rect.left()))
        self.left_hud.setProperty(bitpet.ROOM_LEFT, 0)
        self.left_hud.setProperty(bitpet.ROOM_RIGHT, left_room)

        # Top-Right Up Next Activity HUD (y=SKY_TOP Bit runway!); while the inspector is open one line each, over it
        aw, act_rect = 0, QRect()
        rw = min(RIGHT_WIDTH, max(296, int(w * 0.30))) if self.preview_open else 0
        right_top = SKY_TOP
        room = h - SKY_TOP - 76  # the right column's height
        if self.mode == "space" and (not self.preview_open or room - 42 >= LEAST_INSPECTOR - 72):
            up = self.activity_hud
            up.set_low(self.preview_open)
            tall = up.expanded.sizeHint().height()
            up.set_short(self.preview_open and room - tall - 8 < LEAST_INSPECTOR)
            if up.folded:
                aw, ah = up.folded_width(), 34
            else:
                aw = rw or min(ACTIVITY_WIDTH, max(244, int(w * 0.24)))
                ah = min(max(126, h - SKY_TOP - 110), up.expanded.sizeHint().height())
            act_rect = QRect(w - aw - MARGIN, SKY_TOP, aw, ah)
            place(self.activity_hud, act_rect)
            show_if(self.activity_hud, True)
            if self.preview_open:
                right_top = act_rect.bottom() + 1 + 8
            act_left = max(0, min(aw, top_band.right() + 1 - act_rect.left()))
            self.activity_hud.setProperty(bitpet.ROOM_LEFT, act_left)
            self.activity_hud.setProperty(bitpet.ROOM_RIGHT, aw)
        else:
            show_if(self.activity_hud, False)

        # Right contextual Preview drawer (starts at SKY_TOP for Bit roof!)
        if self.preview_open:
            rh = max(260, h - right_top - 76)
            right_rect = QRect(w - rw - MARGIN, right_top, rw, rh)
            place(self.right_hud, right_rect)
            right_left = max(0, min(rw, top_band.right() + 1 - right_rect.left()))
            self.right_hud.setProperty(bitpet.ROOM_LEFT, right_left)
            # Up next stands on it: Bit has the room beside that alone
            self.right_hud.setProperty(bitpet.ROOM_RIGHT, rw if right_top == SKY_TOP else max(right_left, rw - aw - 8))

        # Bottom action bar (wide central Bit runway!)
        bw = min(w - MARGIN * 2, self.bottom_hud.sizeHint().width() + 6)
        bh = 38
        bx = max(MARGIN, (w - bw) // 2)
        place(self.bottom_hud, QRect(bx, h - bh - MARGIN, bw, bh))

        # Those picked together, over it: one message to them all
        show_if(self.many_hud, self.mode == "space" and self.many_hud.count > 0)
        if self.many_hud.count:
            mw = min(w - MARGIN * 2, 460)
            place(self.many_hud, QRect((w - mw) // 2, h - bh - MARGIN - 48, mw, 40))

        # Bottom-right Zoom & Legend bar (adapts legend detail to room beside BottomHud)
        if self.mode == "space":
            beside = w - (bx + bw + 10) - MARGIN
            if beside > 0 and self.zoom_hud.fit_budget(beside):
                zw = self.zoom_hud.sizeHint().width() + 6
                zh = 36
                zx = w - zw - MARGIN
                show_if(self.zoom_hud, True)
                place(self.zoom_hud, QRect(zx, h - zh - MARGIN - 1, zw, zh))
            else:
                show_if(self.zoom_hud, False)
        else:
            show_if(self.zoom_hud, False)

        # Update asymmetric HUD occlusion on MinimapHud before deciding visibility & placement
        occ_left = float(lw + MARGIN * 2) if not self.left_hud.collapsed else 0.0
        if self.preview_open and rw > 0:
            occ_right = float(rw + MARGIN * 2)
        elif self.activity_hud.isVisibleTo(self) and not self.activity_hud.collapsed:
            occ_right = float(aw + MARGIN * 2)
        else:
            occ_right = 0.0
        occ_wanted = self.minimap_hud.set_occlusion(occ_left, float(SKY_TOP), occ_right, float(bh + MARGIN * 2), w, h)
        if self.minimap_hud._has_data:
            self._minimap_wanted = occ_wanted

        # The minimap stands at a side: under Projects or beside it, under Up next or beside the Preview, down by the
        # window's edge, and never over a panel; where no such place is free it is hidden, till there is one again.
        spot = None
        if self.mode == "space" and self._minimap_wanted:
            mw, mh = self.minimap_hud.width(), self.minimap_hud.height()
            my = h - mh - MARGIN - 1
            taken = [left_rect, top_rect, QRect(bx, h - bh - MARGIN, bw, bh)]
            if self.activity_hud.isVisibleTo(self):
                taken.append(act_rect)
            if rw:
                taken.append(right_rect)
            over = 0  # on the right it stands over the zoom
            if self.zoom_hud.isVisibleTo(self):
                taken.append(self.zoom_hud.geometry())
                over = self.zoom_hud.height() + 8
            if self.many_hud.count:
                taken.append(self.many_hud.geometry())
            spots = [(MARGIN, my), (MARGIN + left_rect.width() + 10, my), (w - mw - MARGIN, my - over)]
            if rw:
                spots.append((w - rw - 2 * MARGIN - mw, my))
            spot = next((at for x, y in spots if y > SKY_TOP and not any(
                (at := QRect(x, y, mw, mh)).adjusted(-6, -6, 6, 6).intersects(other) for other in taken)), None)
            if spot is not None:
                place(self.minimap_hud, spot)
        show_if(self.minimap_hud, spot is not None)

        # Push asymmetric HUD margins into GraphSpace so aim_fit() centers in the open sky
        if self.mode == "space" and self._teams_space is not None:
            graph = getattr(self._teams_space, "space", None)
            if graph is not None and hasattr(graph, "set_hud_margins"):
                hud_left = (lw + MARGIN * 2) if not self.left_hud.collapsed else 0.0
                if self.preview_open:
                    hud_right = float(rw + MARGIN * 2)
                elif self.activity_hud.isVisibleTo(self) and not self.activity_hud.collapsed:
                    hud_right = float(aw + MARGIN * 2)
                else:
                    hud_right = 0.0
                graph.set_hud_margins(hud_left, hud_right)

        # List page padding so table frames cleanly between HUDs (clearing collapsed LeftHud pill too)
        if self.mode == "list":
            left_pad = (lw + MARGIN * 2) if not self.left_hud.collapsed else MARGIN
            top_pad = (SKY_TOP + lh + 8) if self.left_hud.collapsed else SKY_TOP
            right_pad = (rw + MARGIN * 2) if self.preview_open else MARGIN
            cur_m = self.list_layout.contentsMargins()
            if (cur_m.left(), cur_m.top(), cur_m.right(), cur_m.bottom()) != (left_pad, top_pad, right_pad, bh + MARGIN * 2):
                self.list_layout.setContentsMargins(left_pad, top_pad, right_pad, bh + MARGIN * 2)
                changed = True

        if changed:
            for hud in (self.left_hud, self.top_hud, self.activity_hud, self.right_hud, self.bottom_hud,
                        self.zoom_hud, self.minimap_hud, self.many_hud, self.action_pill):
                if hud.isVisible():
                    hud.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.layout_huds()
