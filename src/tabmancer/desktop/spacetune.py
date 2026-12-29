"""The Teams space's settings, as Obsidian's graph view has them: a small button at the right of the panel's
head opens a popover of sliders. Forces: how near its lead a link holds a member, how far apart they all stand,
how near the middle: they stretch or draw in the places as you left them, and back at the default everyone stands
there again. Display: how thick the links are, how large the dots, and the zoom under which the dots'
words fade out.

Each slider acts while it is dragged (the space moves to it, then settles still: nothing runs after) and the
values are kept in config.json ("teams_space") a moment after a slider stops (and when it is let go, and when
the popover closes: closing the window with it open loses nothing), for every window and across restarts; Reset
puts the
defaults back. Reduce motion is the space's own: calm or no motion, the layout jumps to its new rest."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, replace

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QLabel,
    QPushButton,
    QSlider,
    QToolButton,
    QWidget,
)

from ..config import merge_json, read_json
from . import look
from .drawer import glyph_icon, icon_family

KEY = "teams_space"  # config.json's
BUTTON_WORDS = "Settings"  # the head's button where the icon font is missing
BUTTON_TIP = "The space's settings: how strong the links are, how far apart the dots, how large"
GEAR = ""  # Segoe Fluent Icons' Settings
STEPS = 100  # each slider's steps
SAVE_MS = 400  # the settings saved this long after a slider last moved


@dataclass(frozen=True)
class Tuning:
    """Each force and size as a share of the space's own (1: as built), and the zoom words fade out under."""

    link: float = 0.45  # the links' pull (softer than the space's own: it held the members too tight)
    distance: float = 1.0  # a link's length at rest
    repel: float = 1.0  # the push between any two dots
    centre: float = 1.0  # the pull to the middle
    thickness: float = 1.0  # the links' width (and, thinner than 1, how much they show)
    size: float = 1.0  # the dots'
    fade: float = 0.45  # the zoom under which the dots' words fade out (graphspace.NAMES_FROM's)


DEFAULT = Tuning()


@dataclass(frozen=True)
class Slider:
    name: str  # Tuning's field
    words: str
    low: float
    high: float
    tip: str


FORCES = (
    Slider("link", "Link force", 0.05, 2.0, "How near its lead a link holds a member: further right, nearer"),
    Slider("distance", "Link distance", 0.5, 2.5, "How far the members stand from their lead"),
    Slider("repel", "Repel force", 0.2, 3.0, "How much room is left between them all"),
    Slider("centre", "Centre force", 0.0, 3.0, "How near the middle the teams and the lone sessions stand"),
)
DISPLAY = (
    Slider("thickness", "Link thickness", 0.3, 2.5, "How thick the links are drawn"),
    Slider("size", "Node size", 0.6, 1.8, "How large the dots are"),
    Slider("fade", "Text fade", 0.15, 1.0, "The zoom under which the names fade out: further right, they go sooner"),
)
SLIDERS = FORCES + DISPLAY


def bounded(value: object, slider: Slider, default: float) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return default
    return min(slider.high, max(slider.low, float(value)))


def load() -> Tuning:
    """The saved settings, each kept inside its slider's range; the defaults for what is missing or broken."""
    saved = read_json("config.json", tries=1)
    kept = saved.get(KEY) if isinstance(saved, dict) else None
    if not isinstance(kept, dict):
        return DEFAULT
    return replace(DEFAULT, **{s.name: bounded(kept.get(s.name), s, getattr(DEFAULT, s.name)) for s in SLIDERS})


def save(tuning: Tuning) -> bool:
    return merge_json("config.json", **{KEY: asdict(tuning)})


def to_step(slider: Slider, value: float) -> int:
    return round((value - slider.low) / (slider.high - slider.low) * STEPS)


def from_step(slider: Slider, step: int) -> float:
    return round(slider.low + (slider.high - slider.low) * step / STEPS, 4)


def head_button(button: QToolButton) -> None:
    """The head's button (dockhead.add_button's) as a gear, where the icon font is there; its words else."""
    if icon_family():
        button.setText("")
        button.setIcon(glyph_icon(GEAR, look.QUIET, look.DIM))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)


def slider_style(who: str) -> str:
    """How a slider looks; who: which ones, as a style sheet names them."""
    return (f"{who}::groove:horizontal {{ height: 3px; background: {look.LIFTED}; border-radius: 1px; }}"
            f"{who}::sub-page:horizontal {{ background: {look.QUIET}; border-radius: 1px; }}"
            f"{who}::handle:horizontal {{ background: {look.TEXT}; width: 11px; height: 11px;"
            f" margin: -4px 0; border-radius: {look.RADIUS}px; }}")


class TunePopover(QFrame):
    """The sliders, under the head's button: changed is sent with each move (the space follows it); the
    settings saved, if they changed, SAVE_MS after the last move, when a slider is let go and when it closes."""

    changed = Signal(object)  # a Tuning
    cluster_changed = Signal(bool)  # Cluster by project toggle

    def __init__(self, owner: QWidget, tuning: Tuning, *, cluster_projects: bool = True) -> None:
        super().__init__(owner, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("spacetune")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(
            f"#spacetune {{ background: {look.RAISED}; border: 1px solid {look.LIFTED}; border-radius: {look.RADIUS}px; }}"
            f"#spacetune QLabel {{ color: {look.MUTED}; }}"
            f"#spacetune QLabel#group {{ color: {look.TEXT}; }}"
            f"{slider_style('#spacetune QSlider')}"
            f"#spacetune QPushButton {{ color: {look.TEXT}; background: {look.LIFTED}; border: none;"
            f" border-radius: {look.RADIUS_SMALL}px; padding: 3px 10px; }}"
            f"#spacetune QPushButton:hover {{ background: {look.LINE}; }}")
        self.tuning = self.saved = tuning
        self.sliders: dict[str, QSlider] = {}
        self.saving = QTimer(self)
        self.saving.setSingleShot(True)
        self.saving.setInterval(SAVE_MS)
        self.saving.timeout.connect(self.keep)
        grid = QGridLayout(self)
        grid.setContentsMargins(12, 10, 12, 10)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        row = 0
        for group, sliders in (("Forces", FORCES), ("Display", DISPLAY)):
            heading = QLabel(group)
            heading.setObjectName("group")
            heading.setFont(look.ui_font(9.5, True))
            grid.addWidget(heading, row, 0, 1, 2)
            row += 1
            for slider in sliders:
                words = QLabel(slider.words)
                words.setFont(look.ui_font(9))
                words.setToolTip(slider.tip)
                made = QSlider(Qt.Orientation.Horizontal)
                made.setRange(0, STEPS)
                made.setFixedWidth(150)
                made.setToolTip(slider.tip)
                made.setValue(to_step(slider, getattr(tuning, slider.name)))
                made.valueChanged.connect(lambda step, s=slider: self.move_to(s, step))
                made.sliderReleased.connect(self.keep)
                self.sliders[slider.name] = made
                grid.addWidget(words, row, 0)
                grid.addWidget(made, row, 1)
                row += 1
        self.cluster_box = QCheckBox("Cluster by project")
        self.cluster_box.setFont(look.ui_font(9))
        self.cluster_box.setStyleSheet(f"QCheckBox {{ color: {look.TEXT}; spacing: 6px; padding-top: 4px; }}")
        self.cluster_box.setChecked(cluster_projects)
        self.cluster_box.toggled.connect(self.cluster_changed)
        grid.addWidget(self.cluster_box, row, 0, 1, 2)
        row += 1
        self.reset = QPushButton("Reset")
        self.reset.setFont(look.ui_font(9))
        self.reset.setToolTip("The settings as they came")
        self.reset.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.reset.clicked.connect(self.to_defaults)
        grid.addWidget(self.reset, row, 1, Qt.AlignmentFlag.AlignRight)

    def move_to(self, slider: Slider, step: int) -> None:
        self.tuning = replace(self.tuning, **{slider.name: from_step(slider, step)})
        self.changed.emit(self.tuning)
        self.saving.start()

    def to_defaults(self) -> None:
        for slider in SLIDERS:  # each set without its own signal: one change for all of them
            made = self.sliders[slider.name]
            made.blockSignals(True)
            made.setValue(to_step(slider, getattr(DEFAULT, slider.name)))
            made.blockSignals(False)
        if self.tuning != DEFAULT:
            self.tuning = DEFAULT
            self.changed.emit(self.tuning)
            self.saving.start()

    def open_under(self, button: QWidget, *, prefer_above: bool = False) -> None:
        """Shown anchored to the button: above it when prefer_above or when there is not enough room below
        inside the screen or window, clamped cleanly within the available screen bounds."""
        self.adjustSize()
        w, h = self.width(), self.height()
        screen = button.screen().availableGeometry()
        top_left = button.mapToGlobal(QPoint(0, 0))
        below_y = top_left.y() + button.height() + 4
        above_y = top_left.y() - h - 6
        if prefer_above:
            x = top_left.x() + (button.width() - w) // 2
            y = above_y if above_y >= screen.top() else below_y
        else:
            x = top_left.x() + button.width() - w
            win = button.window()
            win_bottom = (win.mapToGlobal(QPoint(0, win.height())).y()
                          if win is not None and win.isVisible() else screen.bottom())
            limit_y = min(screen.bottom(), win_bottom)
            y = above_y if (below_y + h > limit_y and above_y >= screen.top()) else below_y
        x = max(screen.left(), min(x, screen.right() - w))
        y = max(screen.top(), min(y, screen.bottom() - h))
        self.move(QPoint(x, y))
        self.show()

    def keep(self) -> None:
        """The settings into config.json, if they changed since last kept."""
        self.saving.stop()
        if self.tuning != self.saved:
            self.saved = self.tuning
            save(self.tuning)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.keep()
