"""u in the window: the stats (StatsDialog), over a period or all of the time kept (history.py), for every project or
one. Its first page is the period as lanes, a lane a team (statstimeline.py), the second the teams as Space shows
them, with the period played (statsspace.py); after them the tokens, the hours, the tools
and files, how the plan limits fill and the written report. What it counts and says is teamstats.py's, statsmodel.py's
and statstext.py's, the last two one copy with the terminal's; here it is laid out: no boxes, plain words, the accent
only for what is picked. The charts are painted (QPainter: bars, the hours of the week, rings); the report's words are
rich's, shown as HTML in the window's monospace. Counting, writing the report and the export run off the window's
thread (Worker), and a tab is made when it is looked at."""

from __future__ import annotations

import io
import math
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from html import escape
from typing import Any

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)
from rich.console import Console, Group, RenderableType
from rich.style import Style
from rich.theme import Theme

from .. import agy, clis, palette, stats, statsmodel, summarize, teamstats, usage
from .. import report as reports
from ..actions import Note
from ..sessions import Session, folder_key
from ..statstext import (
    CHART,
    WEEKDAYS,
    BarChart,
    Card,
    WeekChart,
    history_slices,
    level_colour,
    limit_words,
    read_words,
    render_limits,
    reset_words,
)
from ..tokens import Report, duration, human
from . import look, teamgraph
from .formparts import keys_html
from .handover import label
from .statshues import KINDS, STRONG, Colours, Parts, Stack, colours_of, project_tints, step_of
from .statslook import DIM, INK, LIGHT, QUIET, SOFT, font, team_tints
from .statsplay import Story, stories_of
from .statsreport import Acts, report_page
from .statsspace import StatsSpace
from .statstimeline import StatsTimeline

NOTE_COLOURS = {"information": look.TEXT, "warning": look.AMBER, "error": look.RED}
COLUMNS = 104  # the words' width in characters, as the terminal's large frame has it
HALF = 50  # a half card's
ROW = 20  # a bar chart's row, in pixels
CHARTS = (BarChart, WeekChart)
PAGES = (("timeline", "Timeline"), ("teams", "Teams"), ("tokens", "Tokens"), ("work", "Hours"), ("tools", "Tools"), ("limits", "Limits"),
         ("report", "Report"))
BY = (("teams", "by team"), ("projects", "by project"))
KEY_PAIRS = (("1-5", "period"), ("p", "project"), ("Tab", "pages"))  # everywhere; then the page's own:
PAGE_KEYS = {"timeline": (("b", "by team, by project"), ("← →", "days"), ("↑ ↓", "lanes"), ("Enter", "open"), ("Esc", "back")),
             "teams": (("b", "by team, by project"), ("Space", "play"), ("← →", "days"), ("Home End", "start, end"), ("Esc", "back"))}
OTHER_KEYS = (("↑ ↓", "scroll"), ("Esc", "close"))
SIZE = QSize(1160, 820)
EDGE = 40  # the margin at both sides, as the painted pages have it
# How the head's words are fitted beside the pages' names, the first that fits: closer to each other or not, "counting…"
# or its dots alone, the most pixels for the project's name.
HEAD_FITS = ((False, True, 165), (True, True, 165), (True, False, 165), (True, False, 110), (True, False, 60))
HEAD_GAP = 4  # the least between the last page's name and them
# Colour means something here: a project has its own on every page (statshues), a team its Space one (statslook), the
# accent is for what is picked. Everything else is neutral; what is neither (the tools), quiet tints.
NEUTRAL = "#b4b9c2"
PLAIN = Theme({**{f"markdown.h{level}": f"bold {INK}" for level in range(1, 8)}, "markdown.h1.border": QUIET,
               "markdown.table.header": DIM, "markdown.table.border": QUIET})  # rich's own are magenta and cyan
SAND, SLATE, SAGE, PLUM = "#b3a27c", "#7f95b5", "#86a68c", "#9d92bd"


def css(style: Style | None) -> str:
    """A rich style as the CSS a QLabel reads: the colour, the ground, bold, italic; dim toward black, reverse
    the colour behind black words (as look.Ink draws them)."""
    if style is None:
        return ""
    colour = style.color.get_truecolor().hex if style.color is not None and not style.color.is_default else None
    ground = (style.bgcolor.get_truecolor().hex if style.bgcolor is not None and not style.bgcolor.is_default
              else None)
    if style.dim:
        colour = palette.mix(colour, look.BLACK, 0.4) if colour else look.DIM
    if style.reverse:
        colour, ground = look.BLACK, colour or look.TEXT
    return ((f"color:{colour};" if colour else "") + (f"background:{ground};" if ground else "")
            + ("font-weight:600;" if style.bold else "") + ("font-style:italic;" if style.italic else ""))


def html_of(thing: RenderableType, columns: int = COLUMNS) -> str:
    """Anything rich draws (words, grids, a report's Markdown) as HTML in its colours, laid out as the terminal
    lays it out in so many columns: every space kept (in the window's monospace the columns line up), a line
    a line."""
    console = Console(width=columns, color_system="truecolor", force_terminal=True, file=io.StringIO(), highlight=False,
                      legacy_windows=False, theme=PLAIN)
    out = []
    for line in console.render_lines(thing, console.options.update(width=columns), pad=False):
        cells = []
        for segment in line:
            if segment.control or not segment.text:
                continue
            text = escape(segment.text).replace(" ", "&nbsp;")
            style = css(segment.style)
            cells.append(f'<span style="{style}">{text}</span>' if style else text)
        out.append("".join(cells))
    while out and not out[-1].replace("&nbsp;", ""):
        out.pop()  # the blank lines rich ends on
    return "<br>".join(out)


def words(thing: RenderableType, columns: int = COLUMNS) -> QLabel:
    made = label(html_of(thing, columns), mono=True)  # rich's tables: their columns line up in mono
    made.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return made


# --- the charts, painted ---------------------------------------------------------------------------

class Bar(QWidget):
    """One row's bar: a sleek 8px rounded gradient bar on a subtle recessed track."""

    def __init__(self, value: float, peak: float, colour: str) -> None:
        super().__init__()
        self.value, self.peak, self.colour = value, peak, colour
        self.setMinimumWidth(120)
        self.setFixedHeight(ROW)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(220, ROW)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        thick = 8.0
        top = (ROW - thick) / 2.0
        radius = thick / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(look.qcolor(look.SUBLINE))
        painter.drawRoundedRect(QRectF(0, top, float(self.width()), thick), radius, radius)
        if self.value > 0 and self.peak > 0:
            long = max(thick, self.value / self.peak * self.width())
            grad = QLinearGradient(0, top, long, top)
            grad.setColorAt(0.0, look.qcolor(palette.mix(self.colour, look.GROUND, 0.18)))
            grad.setColorAt(1.0, look.qcolor(self.colour))
            painter.setBrush(grad)
            painter.drawRoundedRect(QRectF(0, top, long, thick), radius, radius)
        painter.end()


class BarsChart(QWidget):
    """A bar chart (BY DAY, BY PROJECT, TOOLS): the labels, the bars, the figures beside them, a row each."""

    def __init__(
        self,
        chart: BarChart,
        accent: str,
        *,
        colours: list[str] | None = None,
        trim_zero_tail: bool = False,
        parts: list[Parts] | None = None,
    ) -> None:
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(2)
        top = 0
        if chart.heading:
            grid.addWidget(label(look.span(chart.heading, f"bold {look.MUTED}")), 0, 0, 1, 2 + len(chart.justify))
            top = 1
        rows = list(zip(chart.labels, chart.values, chart.figures, strict=False))
        trimmed = 0
        if trim_zero_tail and any(v > 0 for _, v, _ in rows):
            while rows and rows[-1][1] <= 0:
                rows.pop()
                trimmed += 1
        peak = max((v for _, v, _ in rows), default=0)
        sides = {"right": Qt.AlignmentFlag.AlignRight, "left": Qt.AlignmentFlag.AlignLeft,
                 "center": Qt.AlignmentFlag.AlignHCenter}
        for at, (name, value, figures) in enumerate(rows):
            row = top + at
            cell = words(name, 40)
            cell.setAlignment(sides.get(chart.justify[0], Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(cell, row, 0)
            col = colours[at % len(colours)] if colours else accent
            grid.addWidget(Stack(parts[at], value, peak, high=ROW, thick=10) if parts else Bar(value, peak, col), row, 1)
            for column, figure in enumerate(figures):
                justify = chart.justify[column + 1] if column + 1 < len(chart.justify) else "right"
                shown = words(figure, 40)
                shown.setAlignment(sides.get(justify, Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
                grid.addWidget(shown, row, 2 + column)
        if trimmed:
            each = "day" if chart.heading == "BY DAY" else "week" if str(chart.labels[0]).startswith("wk ") else "month" if len(str(chart.labels[0]).split()) == 2 else "day"
            quiet = label(look.span(f"+ {trimmed} earlier quiet {each}{'s' * (trimmed != 1)}", look.DIM))
            quiet.setFont(look.ui_font(8.2))
            grid.addWidget(quiet, top + len(rows), 0, 1, 2 + len(chart.justify))
        grid.setColumnStretch(1, 1)
        self.chart = chart


class WeekGrid(QWidget):
    """HOURS OF THE WEEK: a responsive full-width 7x24 heatmap with rounded tiles, peak ring, hover tooltip,
    and stepped intensity legend."""

    LEFT, RIGHT, TOP, BOTTOM = 42.0, 6.0, 22.0, 22.0

    def __init__(self, week: WeekChart, accent: str, colours: Colours | None = None) -> None:
        super().__init__()
        self.week, self.accent, self.colours = week, accent, colours
        self._hover: tuple[int, int] | None = None
        self.setMouseTracking(True)
        self.setMinimumSize(360, 150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(860, 214)

    def _geometry(self) -> tuple[float, float, float, float]:
        avail_w = max(96.0, self.width() - self.LEFT - self.RIGHT)
        avail_h = max(70.0, self.height() - self.TOP - self.BOTTOM)
        pitch_x = avail_w / 24.0
        pitch_y = avail_h / 7.0
        gap_x = min(5.0, max(2.0, pitch_x * 0.16))
        gap_y = min(5.0, max(2.0, pitch_y * 0.18))
        return pitch_x, pitch_y, max(4.0, pitch_x - gap_x), max(6.0, pitch_y - gap_y)

    def shade(self, slot: tuple[int, int], step: int) -> str:
        """An hour's colour: its main project's, stronger the more time (one hue for all without `colours`)."""
        hue = self.colours.hue(self.colours.week.get(slot, "")) if self.colours else self.accent
        return palette.mix(look.GROUND, hue, STRONG[step])

    def hover_tip(self, day: int, hour: int) -> str:
        if not (0 <= day < 7 and 0 <= hour < 24):
            return ""
        val = self.week.slots[day][hour] if hour < len(self.week.slots[day]) else 0.0
        body = duration(val) if val > 0 else "No activity"
        main = self.colours.week.get((day, hour), "") if self.colours and val > 0 else ""
        if main:
            body += f", most tokens: {self.colours.name(main)}"
        return f"{WEEKDAYS[day]} {hour:02d}:00–{(hour + 1) % 24:02d}:00\n{body}"

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        pitch_x, pitch_y, _, _ = self._geometry()
        pos = event.position()
        gx = pos.x() - self.LEFT
        gy = pos.y() - self.TOP
        if 0 <= gx < 24 * pitch_x and 0 <= gy < 7 * pitch_y:
            hour = min(23, max(0, int(gx / pitch_x)))
            day = min(6, max(0, int(gy / pitch_y)))
            if self._hover != (day, hour):
                self._hover = (day, hour)
                self.update()
            QToolTip.showText(event.globalPosition().toPoint(), self.hover_tip(day, hour), self)
        elif self._hover is not None:
            self._hover = None
            QToolTip.hideText()
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        if self._hover is not None:
            self._hover = None
            self.update()
        QToolTip.hideText()
        super().leaveEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pitch_x, pitch_y, tile_w, tile_h = self._geometry()
        pad_x = (pitch_x - tile_w) / 2.0
        pad_y = (pitch_y - tile_h) / 2.0
        radius = min(5.0, tile_h * 0.28)

        painter.setFont(look.ui_font(8))
        painter.setPen(look.qcolor(look.MUTED))
        for hour in range(0, 24, 3):
            painter.drawText(
                QRectF(self.LEFT + hour * pitch_x, 0, 3 * pitch_x, self.TOP - 4),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                f"{hour:02d}",
            )

        peak = 0.0
        peak_cell: tuple[int, int] | None = None
        for day in range(7):
            for hour, val in enumerate(self.week.slots[day][:24]):
                if val > peak:
                    peak = val
                    peak_cell = (day, hour)

        empty_fill = look.qcolor("#0f0f12")
        empty_edge = look.qcolor("#17171b")
        for day in range(7):
            top = self.TOP + day * pitch_y
            painter.setFont(look.ui_font(8.2))
            painter.setPen(look.qcolor(look.MUTED))
            painter.drawText(
                QRectF(0, top, self.LEFT - 8, pitch_y),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                WEEKDAYS[day],
            )
            for hour, value in enumerate(self.week.slots[day][:24]):
                rect = QRectF(self.LEFT + hour * pitch_x + pad_x, top + pad_y, tile_w, tile_h)
                if value <= 0 or peak <= 0:
                    painter.setPen(QPen(empty_edge, 1))
                    painter.setBrush(empty_fill)
                    painter.drawRoundedRect(rect, radius, radius)
                else:
                    ratio = value / peak
                    col = self.shade((day, hour), step_of(ratio))
                    if peak_cell == (day, hour):
                        painter.setPen(QPen(look.qcolor(INK), 1.5))
                    else:
                        painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(look.qcolor(col))
                    painter.drawRoundedRect(rect, radius, radius)
                if self._hover == (day, hour):
                    painter.setPen(QPen(look.qcolor(look.TEXT), 1.5))
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5), radius, radius)

        # Bottom-right stepped legend: Less [][][][][] More
        legend_y = self.TOP + 7 * pitch_y + 5.0
        if legend_y + 12 <= self.height():
            painter.setFont(look.ui_font(7.8))
            sq = 10.0
            gap = 3.0
            right = self.LEFT + 24 * pitch_x - pad_x
            painter.setPen(look.qcolor(look.DIM))
            more_w = 30.0
            painter.drawText(
                QRectF(right - more_w, legend_y - 1, more_w, 13),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                "More",
            )
            swatches = [None, *range(len(STRONG))]
            x = right - more_w - 6.0 - len(swatches) * (sq + gap)
            less_w = 30.0
            painter.drawText(
                QRectF(x - less_w - 4.0, legend_y - 1, less_w, 13),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                "Less",
            )
            for level in swatches:
                r = QRectF(x, legend_y + 1, sq, sq)
                if level is None:
                    painter.setPen(QPen(empty_edge, 1))
                    painter.setBrush(empty_fill)
                else:
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(look.qcolor(self.shade(peak_cell or (0, 0), level)))  # as the busiest hour's project
                painter.drawRoundedRect(r, 2.5, 2.5)
                x += sq + gap
        painter.end()


# --- the dashboard's charts, painted -------------------------------------------------------------------

def shades(accent: str) -> list[str]:
    """The colours of a donut's slices, the accent first and then what sits beside it."""
    return [accent, palette.mix(accent, "#ffffff", 0.35), palette.mix(accent, look.GROUND, 0.45), "#6b6b75",
            palette.mix(accent, "#ffffff", 0.6), "#3a3a42"]


def ring_font(text: str, room: float, size: float = 17, floor: float = 9) -> QFont:
    """The bold UI font for the figure in a ring: `size` points, smaller (down to `floor`) until `text` fits `room`
    pixels, so a three-digit percent stays inside the ring in a wide font too."""
    font = look.ui_font(size, True)
    while size > floor and QFontMetricsF(font).horizontalAdvance(text) > room:
        size -= 0.5
        font = look.ui_font(size, True)
    return font


class Ring(QWidget):
    """A limit's gauge: a ring filled as far as the limit is, the percent in it, green, amber or red as it
    fills."""

    SIZE, THICK = 104, 11

    def __init__(self, percent: float) -> None:
        super().__init__()
        self.percent = max(0.0, min(100.0, float(percent)))
        self.setFixedSize(self.SIZE, self.SIZE)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        inset = self.THICK / 2 + 1
        box = QRectF(inset, inset, self.SIZE - 2 * inset, self.SIZE - 2 * inset)
        colour = level_colour(self.percent)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(look.qcolor(look.LIFTED), self.THICK, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(box, 0, 360 * 16)
        if self.percent > 0:
            painter.setPen(QPen(look.qcolor(colour), self.THICK, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawArc(box, 90 * 16, -round(360 * 16 * self.percent / 100))
        figure = f"{self.percent:.0f}%"
        painter.setFont(ring_font(figure, (box.width() - self.THICK) * 0.86))  # inside the stroke, a chord not the diameter
        painter.setPen(look.qcolor(colour))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, figure)
        painter.end()


class Meter(QWidget):
    """A thin bar as long as its value against the largest, on a track."""

    def __init__(self, value: float, peak: float, colour: str, thick: int = 6) -> None:
        super().__init__()
        self.value, self.peak, self.colour, self.thick = value, peak, colour, thick
        self.setFixedHeight(thick + 4)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        top = (self.height() - self.thick) / 2
        painter.setBrush(look.qcolor(look.LIFTED))
        painter.drawRoundedRect(QRectF(0, top, self.width(), self.thick), self.thick / 2, self.thick / 2)
        if self.value > 0 and self.peak > 0:
            painter.setBrush(look.qcolor(self.colour))
            long = max(float(self.thick), self.value / self.peak * self.width())
            painter.drawRoundedRect(QRectF(0, top, long, self.thick), self.thick / 2, self.thick / 2)
        painter.end()


class LimitHistory(QWidget):
    """How a limit filled over a day or a week: a bar for each slice of time, the highest reading in it,
    coloured by how full; the 85 % line dotted; the first moment and "now" under it."""

    def __init__(self, readings: list[usage.Reading], label: str, now: datetime) -> None:
        super().__init__()
        self.label = label
        self.span = timedelta(hours=24) if usage.short_window(label) else timedelta(days=7)
        self.start = now - self.span
        self.slices = history_slices(readings, self.start, now, CHART)
        self._hover: int | None = None
        self.setMouseTracking(True)
        self.setMinimumHeight(110)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def hover_tip(self, index: int) -> str:
        """Bucket timestamp and reading percentage for hovered LimitHistory slice."""
        if not (0 <= index < len(self.slices)):
            return ""
        moment = self.start + self.span * ((index + 0.5) / len(self.slices))
        value = self.slices[index]
        pct = "no reading" if value is None else f"{value}%"
        return f"{moment:%a %H:%M}\n{self.label}: {pct}"

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        tall, wide = self.height() - 20, self.width()
        pos = event.position()
        if wide > 0 and self.slices and 0 <= pos.x() <= wide and 0 <= pos.y() <= tall:
            idx = min(len(self.slices) - 1, max(0, int(pos.x() / wide * len(self.slices))))
            if idx != self._hover:
                self._hover = idx
                self.update()
            QToolTip.showText(event.globalPosition().toPoint(), self.hover_tip(idx), self)
        elif self._hover is not None:
            self._hover = None
            QToolTip.hideText()
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        if self._hover is not None:
            self._hover = None
            self.update()
        QToolTip.hideText()
        super().leaveEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tall, wide = self.height() - 20, self.width()
        pen = QPen(look.qcolor(look.GRID_LINE), 1)
        pen.setStyle(Qt.PenStyle.DotLine)
        painter.setPen(pen)
        painter.drawLine(QPointF(0, tall * 0.15), QPointF(wide, tall * 0.15))
        painter.setPen(look.qcolor(look.LINE))
        painter.drawLine(QPointF(0, tall), QPointF(wide, tall))
        each = wide / len(self.slices)
        if self._hover is not None and 0 <= self._hover < len(self.slices):
            cx = (self._hover + 0.5) * each
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 14))
            painter.drawRect(QRectF(self._hover * each, 0, each, tall))
            painter.setPen(QPen(look.qcolor(look.MUTED), 1, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(cx, 0), QPointF(cx, tall))
        painter.setPen(Qt.PenStyle.NoPen)
        for at, value in enumerate(self.slices):
            if value is None:
                continue
            high = max(1.0, value / 100 * tall)
            colour = level_colour(value)
            if at == self._hover:
                colour = palette.mix(colour, "#ffffff", 0.25)
            painter.setBrush(look.qcolor(colour))
            painter.drawRect(QRectF(at * each, tall - high, max(1.0, each - 0.6), high))
        painter.setFont(look.ui_font(8))
        painter.setPen(look.qcolor(look.MUTED))
        under = QRectF(0, tall + 3, wide, 15)
        painter.drawText(under, Qt.AlignmentFlag.AlignLeft, f"{self.start:%a %H:%M}")
        painter.drawText(under, Qt.AlignmentFlag.AlignRight, "now")
        painter.end()


class Elided(QLabel):
    """One line of plain words, cut with … where the card is too narrow, the whole of it in the tooltip."""

    def __init__(self, words_: str, colour: str, size: float = 8.5, bold: bool = False, mono: bool = False) -> None:
        super().__init__(words_)
        self.colour = colour
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setFont((look.font if mono else look.ui_font)(size, bold))
        self.setToolTip(look.tip(words_))
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def minimumSizeHint(self) -> QSize:
        return QSize(20, self.fontMetrics().height() + 2)

    def sizeHint(self) -> QSize:
        return QSize(120, self.fontMetrics().height() + 2)

    def shown(self) -> str:
        """The words as far as they fit: cut with … where the card is too narrow."""
        return self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setFont(self.font())
        painter.setPen(look.qcolor(self.colour))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.shown())
        painter.end()


# --- the cards ---------------------------------------------------------------------------------------

def plain(title: str) -> str:
    """BY PROJECT -> By project, as the pages write."""
    return title.capitalize().replace(" cli", " CLI") if title.isupper() else title


def framed(title: str, name: str = "part") -> tuple[QFrame, QVBoxLayout]:
    """A part of a page: its name in quiet words over it, and air round it. No box."""
    frame = QFrame()
    frame.setObjectName(name)
    box = QVBoxLayout(frame)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(6)
    if title:
        head = note_label(plain(title), DIM, 9.5)
        box.addWidget(head)
        box.addSpacing(2)
    return frame, box


def flowed(items: list, accent: str, columns: int = COLUMNS) -> list[QWidget]:
    """A card's (or a tab's) items as widgets: the charts painted, the words between them together."""
    out: list[QWidget] = []
    text: list = []

    def settle() -> None:
        if text:
            out.append(words(Group(*text), columns))
            text.clear()

    for item in items:
        if isinstance(item, CHARTS):
            settle()
            out.append(BarsChart(item, accent) if isinstance(item, BarChart) else WeekGrid(item, accent))
        else:
            text.append(item)
    settle()
    return out


def card(part: Card, accent: str, columns: int = COLUMNS) -> QFrame:
    frame, box = framed(part.title)
    for widget in flowed(part.body, accent, columns):
        box.addWidget(widget)
    box.addStretch(1)  # beside a taller half card: its rows at the top, not spread down it
    return frame


def widgets_for(parts: list, accent: str) -> list[QWidget]:
    """A tab's parts as widgets, as the terminal's screen lays them out: each card a frame, half cards two
    side by side, the big numbers a row of cards, the words between them."""
    out: list[QWidget] = []
    loose: list = []
    halves: list[Card] = []

    def settle() -> None:
        if loose:
            out.extend(flowed(loose, accent))
            loose.clear()
        while halves:
            pair, halves[:] = halves[:2], halves[2:]
            if len(pair) == 1:
                out.append(card(pair[0], accent))
                continue
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(10)
            for half in pair:
                line.addWidget(card(half, accent, HALF), 1)
            out.append(row)

    for part in parts:
        if isinstance(part, Card) and part.half:
            if loose:
                settle()
            halves.append(part)
            continue
        settle()
        if isinstance(part, Card):
            out.append(card(part, accent))
        elif isinstance(part, WeekChart):
            frame, box = framed(part.heading)
            box.addWidget(WeekGrid(part, accent))
            out.append(frame)
        else:
            loose.append(part)
    settle()
    return out

# --- the dashboard: the overview and the plan limits ---------------------------------------------------

def note_label(text: str, colour: str = look.MUTED, size: float = 9) -> QLabel:
    """A line of explanation that wraps inside its card instead of widening it."""
    made = QLabel(text)
    made.setTextFormat(Qt.TextFormat.PlainText)
    made.setFont(look.ui_font(size))
    made.setWordWrap(True)
    made.setStyleSheet(f"color:{colour}; background:transparent;")
    return made


def says(figures: tuple) -> str:
    """A row's figures as the card shows them: how much, then its share, then the change against before."""
    values = [str(figure) for figure in figures]
    amount = values[1] if len(values) > 1 else ""
    return "  ".join(part for part in (amount, values[0] if values else "", *values[2:]) if part)


def names_line(colours: Colours) -> QWidget:
    """Which colour is which project."""
    made = label("&nbsp;&nbsp;&nbsp; ".join(
        look.span("●\u00a0", hue) + look.span(name.replace(" ", "\u00a0").replace("-", "\u2011"), SOFT) for hue, name in colours.names()))
    made.setWordWrap(True)
    return made


def ranked(chart: BarChart, accent: str, parts: list[Parts] | None = None, dots: bool = False) -> QWidget:
    """BY PROJECT, BY CLI: a row each, the name and its figures above a thin bar. parts: what each bar is made
    of; dots: with its colour before the name."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(8)
    grid.setVerticalSpacing(1)
    peak = max(chart.values, default=0)
    for at, (name, value, figures) in enumerate(zip(chart.labels, chart.values, chart.figures, strict=False)):
        if parts and dots:
            grid.addWidget(label(look.span("●", parts[at][0][0])), at * 2, 0)
        marked = bool(parts and dots)
        grid.addWidget(Elided(str(name), look.TEXT, size=9.5 if parts else 9, mono=not parts), at * 2, 1 if marked else 0, 1, 1 if marked else 2)
        grid.addWidget(label(look.span(says(figures), look.MUTED, mono=True)), at * 2, 2, Qt.AlignmentFlag.AlignRight)
        grid.addWidget(Stack(parts[at], value, peak, high=12, thick=6) if parts else Meter(value, peak, accent), at * 2 + 1, 0, 1, 3)
    grid.setColumnStretch(1, 1)
    return box


def sections(part: Card, accent: str, parts: Callable[[BarChart], list[Parts]] | None = None, dots: bool = False) -> list[QWidget]:
    """A card of ranked rows: the bars, then its notes."""
    return [ranked(item, accent, parts and parts(item), dots) if isinstance(item, BarChart) else note_label(str(item))
            for item in part.body]


def project_card(first: Card, then: Card | None, accent: str, colours: Colours | None = None) -> QFrame:
    """TOP PROJECTS, and under it BY CLI when several CLIs are in the stats (a rule between them)."""
    frame, box = framed(first.title)
    of = {"BY PROJECT": colours.project_bars, "BY CLI": colours.cli_bars} if colours else {}
    for widget in sections(first, accent, of.get(first.title), first.title == "BY PROJECT"):
        box.addWidget(widget)
    if colours and colours.unplaced and first.title == "BY PROJECT":
        box.addWidget(note_label(f"{human(colours.unplaced)} more on days that kept no project", look.MUTED, 8.4))
    if then is not None:
        box.addSpacing(14)
        box.addWidget(note_label(plain(then.title), DIM, 9.5))
        for widget in sections(then, accent, of.get(then.title)):
            box.addWidget(widget)
    box.addStretch(1)
    return frame


def _parse_human(raw: str) -> float:
    """Convert a formatted figure like '64.2M', '1.5k', '522', or '+1,240' into a float weight."""
    text = raw.strip().replace(",", "").lstrip("+−-")
    if not text:
        return 0.0
    mult = 1.0
    tail = text[-1].lower()
    if tail in ("k", "m", "b", "g", "t"):
        mult = {"k": 1e3, "m": 1e6, "b": 1e9, "g": 1e9, "t": 1e12}[tail]
        text = text[:-1]
    try:
        return float(text) * mult
    except ValueError:
        return 0.0


def _table_rows(grid: Any) -> list[list[str]]:
    """Extract plain-text rows from a Rich Table.grid."""
    if not hasattr(grid, "columns") or not grid.columns:
        return []
    cols = [[str(cell).strip() for cell in col.cells] for col in grid.columns]
    return [list(row) for row in zip(*cols, strict=False)]


def _badge(text: str, colour: str = DIM) -> QLabel:
    """A few words beside others: whose it is, how much of the whole."""
    badge = QLabel(text)
    badge.setTextFormat(Qt.TextFormat.PlainText)
    badge.setFont(look.ui_font(8.8))
    badge.setStyleSheet(f"color:{colour}; background:transparent; border:none;")
    badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return badge


def _figure(value: str, what: str, caption: str = "", change: str = "", tip: str = "") -> QWidget:
    """A number, large and light, what it counts under it, and how it moved beside it."""
    made = QWidget()
    box = QVBoxLayout(made)
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(1)
    line = QHBoxLayout()
    line.setSpacing(8)
    number = QLabel(value)
    number.setTextFormat(Qt.TextFormat.PlainText)
    number.setFont(font(28, LIGHT))
    number.setStyleSheet(f"color:{INK}; background:transparent; border:none;")
    line.addWidget(number)
    if change:
        line.addWidget(_badge(change, SOFT), 0, Qt.AlignmentFlag.AlignBottom)
    line.addStretch(1)
    box.addLayout(line)
    box.addWidget(Elided(f"{what}, {caption}" if caption else what, DIM, 9.2))
    if tip:
        made.setToolTip(tip)
    return made


def _kpi_strip(tiles: list[QWidget]) -> QWidget:
    row = QWidget()
    line = QHBoxLayout(row)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(24)
    for tile in tiles:
        line.addWidget(tile, 1)
    return row


def _bento_row(items: list[tuple[QWidget, int]]) -> QWidget:
    row = QWidget()
    line = QHBoxLayout(row)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(48)
    for widget, stretch in items:
        line.addWidget(widget, stretch)
    return row


class TokenAnatomyBar(QWidget):
    """Segmented horizontal bar showing the token anatomy (cache reads, writes, fresh input, output)."""

    def __init__(self, segments: list[tuple[str, str, float, str]]) -> None:
        super().__init__()
        self.segments = segments  # [(label, raw_value, numeric_weight, hex_colour)]
        self.setFixedHeight(14)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = float(self.width())
        h = 10.0
        top = (self.height() - h) / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(look.qcolor(look.SUBLINE))
        painter.drawRoundedRect(QRectF(0, top, w, h), look.RADIUS, look.RADIUS)
        active = [(lbl, val, weight, col) for lbl, val, weight, col in self.segments if weight > 0]
        total = sum(weight for _, _, weight, _ in active)
        if not active or total <= 0:
            painter.end()
            return
        gap = 2.0
        usable = max(1.0, w - gap * max(0, len(active) - 1))
        min_seg = min(6.0, usable / len(active))
        raw_widths = [usable * (weight / total) for _, _, weight, _ in active]
        small_idx = {i for i, sw in enumerate(raw_widths) if sw < min_seg}
        reserved = len(small_idx) * min_seg
        large_sum = sum(sw for i, sw in enumerate(raw_widths) if i not in small_idx)
        scale = max(0.0, usable - reserved) / large_sum if large_sum > 0 else 1.0
        widths = [min_seg if i in small_idx else sw * scale for i, sw in enumerate(raw_widths)]
        x = 0.0
        for idx, ((_, _, _, col), seg_w) in enumerate(zip(active, widths, strict=True)):
            painter.setBrush(look.qcolor(col))
            r = 5.0 if idx in (0, len(active) - 1) else 2.5
            painter.drawRoundedRect(QRectF(x, top, max(2.0, seg_w), h), r, r)
            x += seg_w + gap
        painter.end()


class _DiffMeter(QWidget):
    """Compact proportional green (+added) / red (-removed) bar for LINES CHANGED rows."""

    def __init__(self, added: float, removed: float, peak: float) -> None:
        super().__init__()
        self.added, self.removed, self.peak = added, removed, max(1.0, peak)
        self.setFixedHeight(8)
        self.setMinimumWidth(72)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = float(self.width())
        h = 6.0
        top = (self.height() - h) / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(look.qcolor(look.SUBLINE))
        painter.drawRoundedRect(QRectF(0, top, w, h), 3.0, 3.0)
        total = self.added + self.removed
        if total <= 0:
            painter.end()
            return
        span = max(6.0, min(w, (total / self.peak) * w))
        add_w = span * (self.added / total)
        rem_w = span - add_w
        if add_w >= 1.5:
            painter.setBrush(look.qcolor(look.GREEN))
            painter.drawRoundedRect(QRectF(0, top, add_w, h), 3.0, 3.0)
        if rem_w >= 1.5:
            x = add_w + (1.5 if add_w >= 1.5 else 0.0)
            painter.setBrush(look.qcolor(look.RED))
            painter.drawRoundedRect(QRectF(x, top, max(2.0, rem_w - (1.5 if add_w >= 1.5 else 0.0)), h), 3.0, 3.0)
        painter.end()


def _styled_table_card(title: str, grid: Any, *, note: str = "", accent: str, kind: str = "generic",
                       hues: list[str] | None = None, parts: list[Parts] | None = None) -> QFrame:
    """Turn a Rich Table.grid into a crisp Obsidian hairline card with subtle row dividers and pills. hues: each
    row's project's; parts: what each row's bar is made of."""
    frame, box = framed(title)
    rows = _table_rows(grid)
    if not rows:
        if note:
            box.addWidget(note_label(note, look.MUTED, 8.4))
        box.addStretch(1)
        return frame

    max_edits = max((_parse_human(r[-1]) for r in rows), default=1.0) if kind == "files" else 1.0
    max_models = max((_parse_human(r[2]) for r in rows if len(r) >= 3), default=1.0) if kind == "models" else 1.0
    model_colours = shades(accent) if kind == "models" else []
    max_lines = (
        max((_parse_human(r[1]) + _parse_human(r[2]) for r in rows if len(r) >= 3), default=1.0)
        if kind == "lines"
        else 1.0
    )

    for idx, row in enumerate(rows):
        row_w = QWidget()
        line = QHBoxLayout(row_w)
        line.setContentsMargins(0, 3, 0, 3)
        line.setSpacing(8)

        if kind == "sessions":
            # Columns: [cli?, project, title, primary_metric, secondary_metric?]
            has_out = len(row) >= 4 and (row[-1].endswith("out") or row[-1] == "")
            if has_out and len(row) == 5:
                cli_name, proj, sess_title, main_val, sub_val = row
            elif has_out and len(row) == 4:
                cli_name, proj, sess_title, main_val, sub_val = "", row[0], row[1], row[2], row[3]
            elif len(row) == 4:
                cli_name, proj, sess_title, main_val, sub_val = row[0], row[1], row[2], row[3], ""
            else:
                padded = (row + ["", "", ""])[:3]
                cli_name, proj, sess_title, main_val, sub_val = "", padded[0], padded[1], padded[2], ""
            if hues and idx < len(hues):
                line.addWidget(label(look.span("●", hues[idx])))
            if cli_name:
                line.addWidget(_badge(cli_name))
            if proj:
                line.addWidget(_badge(proj, SOFT))
            title_col = look.DIM if sess_title == "(not in the session list)" else look.TEXT
            line.addWidget(Elided(sess_title or "—", title_col, size=8.8), 1)
            val_lbl = QLabel(main_val)
            val_lbl.setFont(look.font(8.8, bold=True))
            val_lbl.setStyleSheet(f"color:{look.TEXT}; background:transparent; border:none;")
            line.addWidget(val_lbl)
            if sub_val:
                sub_lbl = QLabel(sub_val)
                sub_lbl.setFont(look.font(8.2))
                sub_lbl.setStyleSheet(f"color:{look.MUTED}; background:transparent; border:none;")
                line.addWidget(sub_lbl)

        elif kind == "models":
            # Columns: [model, share, total, out]
            model_name, share, total_val, out_val = (row + ["", "", "", ""])[:4]
            col = model_colours[idx % len(model_colours)]
            line.setContentsMargins(0, 2, 0, 1)
            if not parts:
                line.addWidget(label(look.span("●", col)))
            line.addWidget(Elided(model_name, look.TEXT, size=8.8, bold=True, mono=True), 1)
            if share:
                line.addWidget(_badge(share))
            tot_lbl = QLabel(total_val)
            tot_lbl.setFont(look.font(8.8, bold=True))
            tot_lbl.setStyleSheet(f"color:{look.TEXT}; background:transparent; border:none;")
            line.addWidget(tot_lbl)
            if out_val:
                out_lbl = QLabel(out_val)
                out_lbl.setFont(look.font(8.2))
                out_lbl.setStyleSheet(f"color:{look.MUTED}; background:transparent; border:none;")
                line.addWidget(out_lbl)

        elif kind == "files":
            # Columns: [project, path, edits]
            proj, fpath, edits = (row + ["", "", ""])[:3]
            if proj:
                line.addWidget(_badge(proj, SOFT))
            line.addWidget(Elided(fpath, look.MUTED, size=8.6, mono=True), 2)
            meter = Meter(_parse_human(edits), max_edits, accent, thick=5)
            meter.setFixedWidth(56)
            line.addWidget(meter)
            ed_lbl = QLabel(edits)
            ed_lbl.setFont(look.font(8.8, bold=True))
            ed_lbl.setStyleSheet(f"color:{look.TEXT}; background:transparent; border:none;")
            ed_lbl.setMinimumWidth(26)
            ed_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            line.addWidget(ed_lbl)

        elif kind == "lines":
            # Columns: [project, +added, -removed]
            proj, added, removed = (row + ["", "", ""])[:3]
            line.addWidget(Elided(proj, look.TEXT, size=8.8, bold=True, mono=True), 1)
            line.addWidget(_DiffMeter(_parse_human(added), _parse_human(removed), max_lines), 1)
            add_lbl = QLabel(added)
            add_lbl.setFont(look.font(8.5, bold=True))
            add_lbl.setStyleSheet(f"color:{look.GREEN}; background:transparent; border:none;")
            add_lbl.setMinimumWidth(52)
            add_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            line.addWidget(add_lbl)
            rem_lbl = QLabel(removed)
            rem_lbl.setFont(look.font(8.5, bold=True))
            rem_lbl.setStyleSheet(f"color:{look.RED}; background:transparent; border:none;")
            rem_lbl.setMinimumWidth(52)
            rem_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            line.addWidget(rem_lbl)

        else:
            line.addWidget(Elided("  ".join(row), look.TEXT, size=8.8, mono=True), 1)

        box.addWidget(row_w)
        if kind == "models" and len(row) >= 3:
            box.addWidget(Stack(parts[idx], _parse_human(row[2]), max_models, high=10, thick=6) if parts else
                          Meter(_parse_human(row[2]), max_models, model_colours[idx % len(model_colours)], thick=5))
        if idx < len(rows) - 1:
            sep = QFrame()
            sep.setFixedHeight(1)
            sep.setStyleSheet(f"background:{look.SUBLINE}; border:none;")
            box.addWidget(sep)

    if note:
        box.addSpacing(4)
        box.addWidget(note_label(note, look.DIM, 8.2))
    box.addStretch(1)
    return frame


def _tool_colour(name: str, accent: str) -> str:
    low = name.lower()
    if "(mcp)" in low:
        return PLUM
    base = low.split(" · ")[0].strip()
    if base in ("bash", "shell", "run_command", "terminal"):
        return accent
    if base in ("read", "grep", "glob", "find", "ls", "view_file", "grep_search", "find_by_name", "list_dir"):
        return SLATE
    if base in ("edit", "write", "multiedit", "notebookedit", "edit_file", "write_file", "patch"):
        return SAGE
    if "web" in base or "search" in base or "fetch" in base:
        return SAND
    return QUIET


def tokens_widgets(parts: list, accent: str, colours: Colours | None = None) -> list[QWidget] | None:
    """Modern Obsidian dashboard for the Tokens tab (built from statstext.tokens_parts)."""
    if not parts or not str(parts[0]).startswith("TOKENS"):
        return None

    # Parse top-line totals: "today 12.9M    7 days 62.4M    14 days 67.9M"
    totals_line = str(parts[1]) if len(parts) > 1 else ""
    pairs = re.findall(r"(today|\d+\s+days?)\s+([^\s]+)", totals_line)
    if not pairs:
        return None

    # Parse breakdown line: "64.2M cache reads · 2.5M cache writes · 1.5k fresh input · 1.2M output..."
    breakdown_line = str(parts[2]) if len(parts) > 2 else ""
    seg_specs = [
        ("Cache reads", r"([^\s·]+)\s+cache reads", KINDS["Cache reads"]),
        ("Cache writes", r"([^\s·]+)\s+cache writes", KINDS["Cache writes"]),
        ("Fresh input", r"([^\s·]+)\s+fresh input", KINDS["Fresh input"]),
        ("Output", r"([^\s·]+)\s+output", KINDS["Output"]),
        ("Not split", r"([^\s·]+)\s+not split", KINDS["Not split"]),
    ]
    segments: list[tuple[str, str, float, str]] = []
    by_kind: dict[str, str] = {}
    for lbl, pat, col in seg_specs:
        m = re.search(pat, breakdown_line)
        if m:
            raw_v = m.group(1)
            by_kind[lbl] = raw_v
            segments.append((lbl, raw_v, _parse_human(raw_v), col))

    explain = str(parts[3]) if len(parts) > 3 and not isinstance(parts[3], Card) else ""

    # Parse optional "This week against the last" table
    wow_cells: dict[str, tuple[str, str]] = {}
    wow_raw_order: list[tuple[str, str, str]] = []
    cards_by_title: dict[str, Card] = {}
    grouped_card: Card | None = None
    extra_notes: list[str] = []
    seen_card = False
    for part in parts[4:]:
        if isinstance(part, Card):
            seen_card = True
            if part.title in ("BY DAY", "BY WEEK", "BY MONTH"):
                grouped_card = part
            else:
                cards_by_title[part.title] = part
        elif hasattr(part, "columns"):
            rows = _table_rows(part)
            if rows:
                for cell in rows[0]:
                    m = re.match(r"^(tokens|output|at work|sessions)\s+(.+?)(?:\s+\(([^)]+)\))?$", cell.strip())
                    if m:
                        wow_cells[m.group(1)] = (m.group(2), m.group(3) or "")
                        wow_raw_order.append((m.group(1), m.group(2), m.group(3) or ""))
        elif seen_card:
            text = str(part).strip()
            if text:
                extra_notes.append(text)

    out: list[QWidget] = []

    # Build 4 balanced KPI tiles
    tiles: list[QWidget] = []
    today_val = pairs[0][1]
    tiles.append(_figure(today_val, "today"))
    if len(pairs) >= 3:
        lbl7, val7 = pairs[1]
        lbln, valn = pairs[2]
        tok_delta = wow_cells.get("tokens", ("", ""))[1]
        tiles.append(_figure(val7, f"in {lbl7}", change=tok_delta))
        tiles.append(_figure(valn, f"in {lbln}"))
    elif len(pairs) == 2:
        lbln, valn = pairs[1]
        tok_delta = wow_cells.get("tokens", ("", ""))[1]
        tiles.append(_figure(valn, f"in {lbln}", change=tok_delta))
        cache_val = by_kind.get("Cache reads", "0")
        tiles.append(_figure(cache_val, "read again from the cache"))
    out_val = by_kind.get("Output", "0")
    out_delta = wow_cells.get("output", ("", ""))[1]
    tiles.append(_figure(out_val, "written by the models", change=out_delta))
    out.append(_kpi_strip(tiles))

    # Compact week-over-week comparison pill bar when present
    if wow_raw_order:
        strip = QWidget()
        srow = QHBoxLayout(strip)
        srow.setContentsMargins(0, 0, 0, 0)
        srow.setSpacing(20)
        srow.addWidget(label(look.span("This week against the last", DIM)))
        for metric, val, delta in wow_raw_order:
            srow.addWidget(label(look.span(f"{metric} ", SOFT) + look.span(f"{val} ", INK) + look.span(delta, DIM)))
        srow.addStretch(1)
        out.append(strip)

    # Full-width Token Anatomy card
    if segments:
        anat_frame, anat_box = framed("Where the tokens go")
        anat_box.addWidget(TokenAnatomyBar(segments))
        few = [segment for segment in segments if segment[0] not in ("Cache reads", "Not split")]
        if len(few) > 1 and sum(one[2] for one in few) < 0.25 * sum(one[2] for one in segments):
            anat_box.addWidget(note_label("Without the cache reads" + " and what was not split" * any(one[0] == "Not split" for one in segments) + ", larger", DIM, 8.3))
            anat_box.addWidget(TokenAnatomyBar(few))
        total_w = sum(w for _, _, w, _ in segments) or 1.0
        leg = QHBoxLayout()
        leg.setContentsMargins(0, 2, 0, 0)
        leg.setSpacing(16)
        for lbl, raw_v, weight, col in segments:
            pct = round(weight / total_w * 100)
            pct_str = "<1%" if weight > 0 and pct == 0 else f"{pct}%"
            item_html = (
                look.span("● ", col)
                + look.span(f"{lbl} ", SOFT)
                + look.span(f"{raw_v} ", INK)
                + look.span(pct_str, DIM)
            )
            leg.addWidget(label(item_html))
        leg.addStretch(1)
        anat_box.addLayout(leg)
        if explain:
            anat_box.addWidget(note_label(explain, look.DIM, 8.3))
        out.append(anat_frame)

    # Row 1: BY DAY (left) + BY PROJECT / BY CLI (right)
    mid_items: list[tuple[QWidget, int]] = []
    if grouped_card is not None:
        g_frame, g_box = framed(grouped_card.title)
        if colours is not None:
            g_box.addWidget(names_line(colours))
        for item in grouped_card.body:
            if isinstance(item, BarChart):
                g_box.addWidget(BarsChart(item, accent, trim_zero_tail=True, parts=colours and colours.token_bars(item.values)))
            else:
                g_box.addWidget(note_label(str(item), look.MUTED, 8.4))
        g_box.addStretch(1)
        mid_items.append((g_frame, 1))

    proj_card_data = cards_by_title.get("BY PROJECT")
    cli_card_data = cards_by_title.get("BY CLI")
    if proj_card_data is not None:
        mid_items.append((project_card(proj_card_data, cli_card_data, accent, colours), 1))
    elif cli_card_data is not None:
        mid_items.append((project_card(cli_card_data, None, accent, colours), 1))
    if mid_items:
        out.append(_bento_row(mid_items))

    # Row 2: TOP SESSIONS (left) + BY MODEL (right)
    low_items: list[tuple[QWidget, int]] = []
    top_sess = cards_by_title.get("TOP SESSIONS")
    if top_sess is not None:
        grid = next((x for x in top_sess.body if hasattr(x, "columns")), None)
        if grid is not None:
            low_items.append((_styled_table_card("TOP SESSIONS", grid, accent=accent, kind="sessions",
                                                 hues=colours and [colours.hue(key) for key in colours.top]), 3))
    by_model = cards_by_title.get("BY MODEL")
    if by_model is not None:
        grid = next((x for x in by_model.body if hasattr(x, "columns")), None)
        if grid is not None:
            low_items.append((_styled_table_card("BY MODEL", grid, accent=accent, kind="models", parts=colours and [
                colours.split(colours.models, row[0]) for row in _table_rows(grid)]), 2))
    if low_items:
        out.append(_bento_row(low_items))

    for note in extra_notes:
        out.append(note_label(note, look.DIM, 8.4))
    return out


def work_widgets(parts: list, accent: str, colours: Colours | None = None) -> list[QWidget] | None:
    """Modern Obsidian dashboard for the When You Work tab (built from statstext.work_parts)."""
    if not parts or not str(parts[0]).startswith("WHEN YOU WORK"):
        return None
    summary_line = str(parts[1]) if len(parts) > 1 else ""
    explain = str(parts[2]) if len(parts) > 2 and not isinstance(parts[2], Card) else ""

    m_work = re.match(r"^(.+?)\s+at work over\s+(\d+\s+days?)", summary_line)
    at_work = m_work.group(1) if m_work else "0m"
    over_days = f"over {m_work.group(2)}" if m_work else "no active days"
    m_pace = re.search(r"\(([^)]+?)\s+a day\)", summary_line)
    daily_pace = m_pace.group(1) if m_pace else "—"
    m_sess = re.search(r"·\s*(\d+)\s+sessions?", summary_line)
    sess_count = m_sess.group(1) if m_sess else "0"
    m_avg = re.search(r"a session runs\s+(.+?)\s+on average", summary_line)
    avg_sess = m_avg.group(1) if m_avg else "—"
    m_those = re.search(r"\(of the (\d+) whose files are there\)", summary_line)

    out: list[QWidget] = [_kpi_strip([
        _figure(at_work, "at work", over_days, tip=explain),
        _figure(daily_pace, "a day you worked"),
        _figure(sess_count, "session" if sess_count == "1" else "sessions"),
        _figure(avg_sess, "a session, on average", tip=f"Of the {m_those.group(1)} sessions whose files are there" if m_those else ""),
    ])]
    if explain:
        out.append(note_label(explain, DIM, 9.2))

    hours_card: Card | None = None
    grouped_card: Card | None = None
    cli_card_data: Card | None = None
    longest_card: Card | None = None
    extra_notes: list[str] = []
    seen_card = False
    for part in parts[3:]:
        if isinstance(part, Card):
            seen_card = True
            if part.title == "HOURS OF THE WEEK":
                hours_card = part
            elif part.title in ("BY DAY", "BY WEEK", "BY MONTH"):
                grouped_card = part
            elif part.title == "BY CLI":
                cli_card_data = part
            elif part.title == "LONGEST SESSIONS":
                longest_card = part
        elif seen_card:
            text = str(part).strip()
            if text:
                extra_notes.append(text)

    if hours_card is not None:
        busiest = next((str(x) for x in hours_card.body if not isinstance(x, WeekChart)), "")
        wchart = next((x for x in hours_card.body if isinstance(x, WeekChart)), None)
        h_frame, h_box = framed("")
        h_top = QHBoxLayout()
        h_top.setContentsMargins(0, 0, 0, 0)
        h_top.setSpacing(8)
        h_top.addWidget(_badge("Hours of the week"))
        h_top.addStretch(1)
        if busiest:
            h_top.addWidget(_badge(busiest.rstrip("."), SOFT))
        h_box.addLayout(h_top)
        if wchart is not None:
            h_box.addWidget(WeekGrid(wchart, accent, colours))
            if colours is not None:
                h_box.addWidget(names_line(colours))
        out.append(h_frame)

    low_items: list[tuple[QWidget, int]] = []
    if grouped_card is not None:
        g_frame, g_box = framed(grouped_card.title)
        for item in grouped_card.body:
            if isinstance(item, BarChart):
                g_box.addWidget(BarsChart(item, accent, trim_zero_tail=True, parts=colours and colours.time_bars(item.values)))
            else:
                g_box.addWidget(note_label(str(item), look.MUTED, 8.4))
        if cli_card_data is not None:
            g_box.addSpacing(14)
            g_box.addWidget(note_label("By CLI", DIM, 9.5))
            for item in cli_card_data.body:
                if isinstance(item, BarChart):
                    g_box.addWidget(BarsChart(item, accent, parts=colours and colours.cli_bars(item, time=True)))
                else:
                    g_box.addWidget(note_label(str(item), look.DIM, 8.2))
        g_box.addStretch(1)
        low_items.append((g_frame, 1))

    if longest_card is not None:
        grid = next((x for x in longest_card.body if hasattr(x, "columns")), None)
        if grid is not None:
            low_items.append((_styled_table_card("LONGEST SESSIONS", grid, accent=accent, kind="sessions",
                                                 hues=colours and [colours.hue(key) for key in colours.longest]), 1))
    if low_items:
        out.append(_bento_row(low_items))

    for note in extra_notes:
        out.append(note_label(note, look.DIM, 8.4))
    return out


def tools_widgets(parts: list, accent: str) -> list[QWidget] | None:
    """Modern Obsidian dashboard for the Tools and Files tab (built from statstext.tools_parts)."""
    if not parts or not str(parts[0]).startswith("TOOLS AND FILES"):
        return None
    sub_line = str(parts[1]) if len(parts) > 1 else ""
    m_calls = re.match(r"^([\d,]+)\s+tool calls", sub_line)
    total_calls = m_calls.group(1) if m_calls else "0"

    cards_by_title = {p.title: p for p in parts if isinstance(p, Card)}
    tools_card = cards_by_title.get("TOOLS")
    files_card = cards_by_title.get("FILES EDITED MOST")
    lines_card = cards_by_title.get("LINES CHANGED")

    top_tool_name, top_tool_cap = "—", "no calls recorded"
    tool_chart: BarChart | None = None
    if tools_card is not None:
        tool_chart = next((x for x in tools_card.body if isinstance(x, BarChart)), None)
        if tool_chart is not None and tool_chart.labels:
            top_tool_name = str(tool_chart.labels[0])
            figs = [str(f) for f in (tool_chart.figures[0] if tool_chart.figures else ()) if str(f)]
            if len(figs) >= 2:
                top_tool_cap = f"{figs[0]} calls · {figs[1]}"
            elif figs:
                top_tool_cap = f"{figs[0]} calls"
            else:
                top_tool_cap = ""

    files_grid = next((x for x in files_card.body if hasattr(x, "columns")), None) if files_card else None
    file_rows = _table_rows(files_grid) if files_grid is not None else []
    total_file_edits = int(sum(_parse_human(r[-1]) for r in file_rows))
    top_file = file_rows[0][1] if file_rows and len(file_rows[0]) >= 2 else "no file edits"

    lines_grid = next((x for x in lines_card.body if hasattr(x, "columns")), None) if lines_card else None
    line_rows = _table_rows(lines_grid) if lines_grid is not None else []
    total_add = int(sum(_parse_human(r[1]) for r in line_rows if len(r) >= 3))
    total_rem = int(sum(_parse_human(r[2]) for r in line_rows if len(r) >= 3))

    out: list[QWidget] = []
    kpi_tiles = [
        _figure(total_calls, "tool calls", tip=sub_line),
        _figure(top_tool_name, "used most", top_tool_cap),
        _figure(f"{len(file_rows)}", "files edited most" if file_rows else "files edited",
                f"{total_file_edits} edits, first {top_file}" if file_rows else ""),
    ]
    if line_rows:
        kpi_tiles.append(_figure(f"+{total_add:,}", "lines", f"{total_rem:,} removed, in {len(line_rows)} "
                                                                  f"project{'s' * (len(line_rows) != 1)}"))
    else:
        n_tools = len(tool_chart.labels) if tool_chart else 0
        kpi_tiles.append(_figure(f"{n_tools}", "different tools"))
    out.append(_kpi_strip(kpi_tiles))

    left_cards: list[QFrame] = []
    if tools_card is not None:
        t_frame, t_box = framed("TOOLS")
        for item in tools_card.body:
            if isinstance(item, BarChart):
                tool_colours = [_tool_colour(str(lbl), accent) for lbl in item.labels]
                t_box.addWidget(BarsChart(item, accent, colours=tool_colours))
            else:
                t_box.addWidget(note_label(str(item), look.DIM, 8.3))
        cat_row = QHBoxLayout()
        cat_row.setContentsMargins(0, 6, 0, 0)
        cat_row.setSpacing(12)
        for cat_lbl, cat_col in (
            ("Shell", accent),
            ("Read and search", SLATE),
            ("Edit and write", SAGE),
            ("Web", SAND),
            ("MCP", PLUM),
        ):
            cat_row.addWidget(label(look.span("● ", cat_col) + look.span(cat_lbl, DIM)))
        cat_row.addStretch(1)
        t_box.addLayout(cat_row)
        t_box.addStretch(1)
        left_cards.append(t_frame)

    if lines_grid is not None:
        l_note = next((str(x) for x in lines_card.body if not hasattr(x, "columns")), "") if lines_card else ""
        left_cards.append(_styled_table_card("LINES CHANGED", lines_grid, note=l_note, accent=accent, kind="lines"))

    columns: list[tuple[QWidget, int]] = []
    if left_cards:
        if len(left_cards) == 1:
            columns.append((left_cards[0], 1))
        else:
            stack = QWidget()
            scol = QVBoxLayout(stack)
            scol.setContentsMargins(0, 0, 0, 0)
            scol.setSpacing(10)
            for c in left_cards:
                scol.addWidget(c)
            columns.append((stack, 1))

    if files_grid is not None:
        columns.append((_styled_table_card("FILES EDITED MOST", files_grid, accent=accent, kind="files"), 1))

    if columns:
        out.append(_bento_row(columns))
    return out


def limit_card(reading: usage.Reading, readings: list[usage.Reading], now: datetime) -> QFrame:
    """One plan limit: its name and whose it is, a ring with how full, when it resets, how it is filling."""
    frame, box = framed("")
    head = QHBoxLayout()
    cli, name = usage.split_label(reading.label)
    head.addWidget(Elided(name, look.TEXT, 9.5, True), 1)  # takes the room, cut with … where it is short
    head.addWidget(_badge(clis.label(cli)))
    box.addLayout(head)
    box.addWidget(Ring(reading.percent), 0, Qt.AlignmentFlag.AlignHCenter)
    when = note_label(" · ".join(part for part in (reset_words(reading, now), read_words(reading, now)) if part))
    when.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    box.addWidget(when)
    words_, colour, bold = limit_words(reading, usage.forecast(readings, reading.label, now), now)
    forecast = label(look.span(words_, f"bold {colour}" if bold else colour), wrap=True)
    forecast.setAlignment(Qt.AlignmentFlag.AlignHCenter)
    box.addWidget(forecast)
    box.addStretch(1)
    return frame


def history_card(reading: usage.Reading, readings: list[usage.Reading], now: datetime) -> QFrame:
    """How one limit filled: its readings as bars over the last day (a limit that resets within hours) or week."""
    frame, box = framed("")
    head = QHBoxLayout()
    cli, name = usage.split_label(reading.label)
    head.addWidget(Elided(name, look.TEXT, 9.5, True), 1)
    span = "24 h" if usage.short_window(reading.label) else "7 days"
    head.addWidget(_badge(span if cli == "claude" else f"{clis.label(cli)}, {span}"))
    box.addLayout(head)
    box.addWidget(LimitHistory([r for r in readings if r.label == reading.label], reading.label, now), 1)
    return frame


def cards_row(cards: list[QFrame], columns: int = 4) -> QWidget:
    """Cards side by side, as many as there are (up to `columns`), a row of them after that."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(32)
    for at, made in enumerate(cards):
        grid.addWidget(made, at // columns, at % columns)
    for column in range(columns):
        grid.setColumnStretch(column, 1)  # two cards take half the width, not all of it
    return box


def limits_widgets(readings: list[usage.Reading], accent: str, now: datetime | None = None,
                   agy_readings: list[usage.Reading] | None = None) -> list[QWidget]:
    """The plan limits: a ring for each limit as it stands, then how each filled; Antigravity's quota
    (agy_readings, agy.quota_readings) after them, on its own, as it is read only now and then. No readings
    yet: the terminal's words for that."""
    now = now or datetime.now()
    away = [reading for reading in agy_readings or []]
    if not readings and not away:
        return [words(render_limits(readings, accent, now))]
    out: list[QWidget] = [note_label("How full each limit is, and where it heads", DIM, 9.5)]
    if readings:
        latest_at = readings[-1].at
        current = [reading for reading in readings if reading.at == latest_at]
        cols = max(2, min(len(current), 4))
        out += [note_label(f"Last read {latest_at:%a %H:%M}. Readings come every five minutes while the dashboard is "
                           "open; gaps are when it was closed.", look.DIM, 9),
                cards_row([limit_card(reading, readings, now) for reading in current], columns=cols),
                note_label("How they filled", DIM, 9.5),
                cards_row([history_card(reading, readings, now) for reading in current], columns=cols)]
    if away:
        newest = max(reading.at for reading in away)
        shown = [reading for reading in away if reading.at == newest]
        cols_agy = max(2, min(len(shown), 4))
        told = f"{newest:%a %H:%M}" if newest.date() == now.date() else f"{newest:%a %d %b %H:%M}"  # not today: its date
        out += [note_label(f"{clis.label('agy')}: how full its quota is", DIM, 9.5),
                note_label(f"Last read {told}. Refreshed every five minutes alongside plan limits while Antigravity "
                           "is enabled. A ring is how much is used, as above.",
                           look.DIM, 9),
                cards_row([limit_card(reading, away, now) for reading in shown], columns=cols_agy)]
        week = now - timedelta(days=7)
        charted = [reading for reading in shown if any(r.label == reading.label and r.at >= week for r in away)]
        if charted:  # a table read longer ago than the chart's week has no chart
            out.append(cards_row(
                [history_card(reading, away, now) for reading in charted],
                columns=max(2, min(len(charted), 4)),
            ))
    return out


# --- off the window's thread -----------------------------------------------------------------------------

class Worker(QObject):
    """Work on threads of its own (counting, the report, the export); what it came to handed back on the
    window's thread, to the callable given with it."""

    came = Signal(object, object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.workers: list[threading.Thread] = []
        self.came.connect(lambda then, value: then(value))

    def run(self, work: Callable[[], Any], then: Callable[[Any], None]) -> None:
        def body() -> None:
            value = work()
            try:
                self.came.emit(then, value)
            except RuntimeError:
                pass  # the window has gone meanwhile

        self.workers = [thread for thread in self.workers if thread.is_alive()]
        thread = threading.Thread(target=body, daemon=True, name="tabmancer-stats")
        self.workers.append(thread)
        thread.start()

    def settle(self, seconds: float = 20) -> None:
        for thread in list(self.workers):
            thread.join(seconds)


# --- the dialog --------------------------------------------------------------------------------------------

@dataclass
class Drawn:
    """A count as the painted pages show it."""

    use: teamstats.PeriodUse
    tints: dict[str, str]  # a team's name -> its colour, one on both pages
    stories: dict[str, Story]  # by "teams", by "projects"
    colours: Colours


class Word(QPushButton):
    """A word that can be clicked, with room for itself in the strong letters it has once picked: with a stylesheet
    Qt leaves room for the plain ones only, and cut the first and the last."""

    def sizeHint(self) -> QSize:
        size, strong = super().sizeHint(), QFont(self.font())
        strong.setWeight(QFont.Weight.DemiBold)
        plain, wide = (QFontMetricsF(font).horizontalAdvance(self.text()) for font in (self.font(), strong))
        return QSize(size.width() + max(0, math.ceil(wide - plain)), size.height())


class StatsDialog(QDialog):
    """1-5 a period, p P one project or all, Tab and Shift+Tab the pages, x export, r write a report, c copy it, Esc
    (or u) closes it; what else a page takes (the days, the lanes) it takes first (take_key). What it was given shows at
    once; the period is then counted with the kept days, and the one before it as long for the ▲ ▼. Window-modal, never
    waited on (open(), not exec())."""

    picked = Signal(str)  # a session's id: closed, and the window shows it in its list

    def __init__(self, parent: QWidget | None, report: Report, sessions: dict[str, Session], accent: str,
                 worker: Worker | None = None, tints: dict[str, str] | None = None,
                 had: dict[str, str] | None = None) -> None:
        super().__init__(parent)
        self.report, self.sessions, self.accent = report, dict(sessions), accent
        self.known = self.sessions  # and those of the whole period, once it is counted: the list has only its days
        self.tints = tints or {}  # the colours the teams have in Space now
        self.projects_had = {} if had is None else had  # folder key -> its tint: a project keeps it from period to
        # period, and has the same in the window's Tokens panel
        self.drawn: Drawn | None = None
        self.report_open = ""  # when the report picked from those written before was written; "": the period's own
        self.by = ""  # how the first two pages were asked to be cut, teams or projects; "": as the period is known (seen_by)
        self.period = report.days
        self.longer: Report | None = None
        self.before = None
        self.project = ""
        self.counted = ""  # the project of the numbers shown: a count that fails goes back to it
        self.shown = report
        self.projects: statsmodel.Projects = []
        self.counting = True
        self.writing = False
        self.turn = 0  # the latest count or narrowing asked: an older one that comes back late is dropped
        self._queued_period: int | None = None
        self._queued_project: str | None = None
        self._queued_project_step = 0
        self._parts: dict[str, list] = {}  # what each tab of words and charts shows
        self._stale: set[str] = set()  # the tabs to be made again when they are next looked at: one at a time
        self.worker = worker or Worker(self)
        self.setWindowTitle("tabmancer: stats")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(self._room())
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 12, 0, 10)
        box.setSpacing(0)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabs.tabBar().setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.tabBar().setFont(look.ui_font(9.5))
        self.tabs.tabBar().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tabs.setCornerWidget(self._picks(), Qt.Corner.TopRightCorner)
        self.timeline = StatsTimeline()
        self.space = StatsSpace()
        self.pages: dict[str, StatsTimeline | StatsSpace] = {"timeline": self.timeline, "teams": self.space}
        for page in self.pages.values():
            page.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the keys come here first (keyPressEvent)
            page.set_motion(teamgraph.motion())
            page.picked_session.connect(self.pick_session)
            page.picked_project.connect(self.pick_project)
        self.scrolls: dict[str, QScrollArea] = {}
        for key, name in PAGES:
            if key in self.pages:
                self.tabs.addTab(self.pages[key], name)
                continue
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.scrolls[key] = scroll
            self.tabs.addTab(scroll, name)
        self.tabs.currentChanged.connect(lambda _at: self._turned())
        box.addWidget(self.tabs, 1)
        footer = QHBoxLayout()
        footer.setContentsMargins(EDGE, 4, EDGE - 8, 0)
        footer.setSpacing(4)
        self.keys = label("")
        footer.addWidget(self.keys)
        self.note = Elided("", look.TEXT, 9)
        footer.addSpacing(16)
        footer.addWidget(self.note, 1)
        self.export_btn = self._word("Export", "Export what is shown as JSON and CSV (x)", self.export_stats)
        self.report_btn = self._word("Write a report", "Write a report on this period (r)", self.write_report)
        self.copy_btn = self._word("Copy it", "Copy the period's report (c)", self.copy_report)
        for btn in (self.export_btn, self.report_btn, self.copy_btn):
            footer.addWidget(btn)
        box.addLayout(footer)
        self.setStyleSheet(
            f"QDialog {{ background:{look.GROUND}; }} QLabel {{ color:{look.TEXT}; }}"
            "QTabWidget::pane { border:none; }"
            f"QTabWidget::tab-bar {{ left:{EDGE - 10}px; }}"
            f"QTabBar {{ background:{look.GROUND}; }}"
            f"QTabBar::tab {{ background:transparent; color:{DIM}; padding:6px 10px; border:none; }}"
            f"QTabBar::tab:selected {{ color:{INK}; font-weight:600; }}"
            f"QTabBar::tab:hover:!selected {{ color:{SOFT}; }}"
            "QTabBar[close=\"true\"]::tab { padding:6px 6px; }"
            f"QPushButton#word, QPushButton#pill {{ background:transparent; color:{DIM}; border:none;"
            f" border-bottom:2px solid transparent; padding:3px 2px; margin:0 6px; }}"
            f"QPushButton#word:hover, QPushButton#pill:hover {{ color:{INK}; }}"
            f"QPushButton#word[on=\"true\"] {{ color:{INK}; font-weight:600; border-bottom:2px solid {accent}; }}"
            "QPushButton#word[close=\"true\"], QPushButton#pill[close=\"true\"] { margin:0 3px; }"
            f"QPushButton#pill:checked {{ color:{INK}; font-weight:600; border-bottom:2px solid {accent}; }}"
            f"QScrollArea, QScrollArea > QWidget > QWidget {{ background:{look.GROUND}; border:none; }}"
            f"QScrollBar:vertical {{ background:{look.GROUND}; width:8px; border:none; }}"
            f"QScrollBar::handle:vertical {{ background:{look.LIFTED}; border-radius:{look.RADIUS_SMALL}px;"
            " min-height:24px; }"
            "QScrollBar::add-line, QScrollBar::sub-line { height:0; }"
            "QScrollBar::add-page, QScrollBar::sub-page { background:none; }")
        self.finished.connect(self.deleteLater)
        self.show_head()
        self.show_side()
        self._turned()
        self.turn += 1
        turn = self.turn

        def first():
            use, parts = statsmodel.window_parts(report, self.sessions, None, accent)
            return statsmodel.project_list(report, self.sessions), self._drawn(report, self.sessions, use), parts

        self._count(turn, first, self.shown_first)

    def _room(self) -> QSize:
        """Its size: SIZE, or what the screen has room for."""
        screen = (self.parentWidget() or self).screen()
        free = screen.availableGeometry().size() if screen is not None else SIZE
        return SIZE.boundedTo(QSize(free.width() - 40, free.height() - 60))

    def _picks(self) -> QWidget:
        """At the top right: whether it counts, the project, the periods."""
        corner = QWidget()
        row = QHBoxLayout(corner)
        row.setContentsMargins(0, 0, EDGE - 6, 0)
        row.setSpacing(0)
        self.count_words = QLabel("")
        self.count_words.setFont(look.ui_font(9))
        self.count_words.setStyleSheet(f"color:{QUIET}; background:transparent;")
        row.addWidget(self.count_words)
        row.addSpacing(12)
        self.by_pills: list[QPushButton] = []
        for by, name in BY:
            pill = self._word(name, "Whose work it was (b)" if by == "teams" else "What it was for: older days know that too (b)",
                              lambda _checked=False, by=by: self.pick_by(by), name="pill")
            pill.setCheckable(True)
            self.by_pills.append(pill)
            row.addWidget(pill)
        self.by_gap = QWidget()
        self.by_gap.setFixedWidth(18)
        row.addWidget(self.by_gap)
        self.project_btn = self._word("all projects", "One project, or all (p, and P back)", self.open_projects)
        row.addWidget(self.project_btn)
        row.addSpacing(12)
        self.pills: list[QPushButton] = []
        for key, days in enumerate(statsmodel.PERIODS, 1):
            pill = self._word("All" if days == stats.ALL_TIME else f"{days}", f"{key}: {stats.period_words(days)}",
                              lambda _checked=False, days=days: self.pick_period(days), name="pill")
            pill.setCheckable(True)
            self.pills.append(pill)
            row.addWidget(pill)
        return corner

    def _word(self, text: str, tip: str, slot, name: str = "word") -> QPushButton:
        """A word that can be clicked."""
        btn = Word(text)
        btn.setObjectName(name)
        btn.setFlat(True)
        btn.setFont(look.ui_font(9))
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(tip)
        btn.clicked.connect(slot)
        return btn

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.setFocus()

    # --- what it shows -------------------------------------------------------------------------------

    def seen_by(self) -> str:
        """How the first two pages are cut: as asked, else by project where most of the period kept no team."""
        if self.by or self.drawn is None:
            return self.by or "teams"
        use = self.drawn.use
        return "projects" if sum(use.nameless.values()) > use.total.total / 2 else "teams"

    def pick_by(self, by: str) -> None:
        """By team or by project: it stays so for every period, until the window is closed."""
        self.by = by
        self._show_by()

    def _show_by(self) -> None:
        by = self.seen_by()
        self.timeline.set_by(by)
        if self.drawn is not None and self.space.story is not self.drawn.stories[by]:
            self.space.set_story(self.drawn.stories[by])
        self.show_head()

    def pick_period(self, days: int) -> None:
        """A period picked, by its key or its word: counted again, or queued while counting."""
        if self.counting:
            self._queued_period = None if days == self.period else days
            self.show_head()
            return
        self._queued_period = None
        if days != self.period:
            self.recount(days)
        self.show_head()

    def open_projects(self) -> None:
        """The period's projects as a menu under the word, most tokens first."""
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for key, name in [("", "all projects"), *self.projects]:
            action = menu.addAction(name.replace("&", "&&"), lambda key=key: self.pick_project(key))
            action.setCheckable(True)
            action.setChecked(key == self.project)
        self.project_menu = menu
        menu.popup(self.project_btn.mapToGlobal(self.project_btn.rect().bottomLeft()))

    def pick_project(self, project: str) -> None:
        """One project (its folder key), or all of them (""): narrowed to it, or queued while counting."""
        if self.counting:
            self._queued_project = None if project == self.project else project
        elif project != self.project:
            self._queued_project = None
            self.narrow(project)
        self.show_head()

    def step_project(self, step: int) -> None:
        """p, P: the next project or the one before, queued while counting."""
        if self.counting and not self.projects:
            self._queued_project_step += step
            return
        base = self._queued_project if self._queued_project is not None else self.project
        self._queued_project_step = 0
        self.pick_project(statsmodel.stepped(self.projects, base, step))

    def pick_session(self, sid: str) -> None:
        """A session picked on a page: the dialog closes and the window shows it, where its list has it."""
        if sid not in self.sessions:
            self.say(Note("That session is older than the days the list shows (tabmancer --days).", "warning"))
            return
        self.picked.emit(sid)
        self.accept()

    def show_head(self) -> None:
        name = statsmodel.project_name(self.projects, self.project)
        if self.project_btn.property("on") != bool(name):
            self.project_btn.setProperty("on", bool(name))
            self.project_btn.style().unpolish(self.project_btn)
            self.project_btn.style().polish(self.project_btn)
        for pill, days in zip(self.pills, statsmodel.PERIODS, strict=True):
            pill.setChecked(days == self.period)
        for pill, (by, _) in zip(self.by_pills, BY, strict=True):
            pill.setChecked(by == self.seen_by())
            pill.setVisible(self.seen() in self.pages)
        self.by_gap.setVisible(self.seen() in self.pages)
        self._fit_head(name or "all projects")

    def _fit_head(self, project: str) -> None:
        """The pages' names and the picks side by side. A long project's name is always cut; where the letters are wide
        (other fonts than Windows') or the window narrow, the words come closer too, then they get shorter."""
        bar, corner = self.tabs.tabBar(), self.tabs.cornerWidget()
        metrics, counting = QFontMetricsF(look.ui_font(9)), "counting…" if self.counting else ""
        for close, words, room in HEAD_FITS:
            for widget in (bar, self.project_btn, *self.by_pills, *self.pills):
                if bool(widget.property("close")) != close:
                    widget.setProperty("close", close)
                    widget.style().unpolish(widget)
                    widget.style().polish(widget)
                    widget.updateGeometry()  # its margins are part of its size: else its old room cuts it
            self.count_words.setText(counting if words else counting[-1:])
            self.project_btn.setText(metrics.elidedText(project, Qt.TextElideMode.ElideRight, room).replace("&", "&&"))
            if EDGE - 10 + bar.sizeHint().width() + HEAD_GAP + corner.sizeHint().width() <= self.width():
                return

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self._fit_head(statsmodel.project_name(self.projects, self.project) or "all projects")

    def fill(self, key: str, widgets: list[QWidget]) -> None:
        """A tab's widgets, in place of what it showed; where it was scrolled to kept."""
        scroll = self.scrolls[key]
        at = scroll.verticalScrollBar().value()
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(EDGE, 14, EDGE, 16)
        column.setSpacing(24)
        for widget in widgets:
            column.addWidget(widget)
        column.addStretch(1)
        before = scroll.takeWidget()  # setWidget would delete it at once: a click in it may be what asked for the new one
        if before is not None:
            before.deleteLater()
        scroll.setWidget(inside)
        scroll.verticalScrollBar().setValue(at)

    def _drawn(self, report: Report, sessions: dict[str, Session], use: teamstats.PeriodUse) -> Drawn:
        """What the painted pages show of a count; off the window's thread."""
        # the teams at work first: they have the colours Space shows; then the removed ones, as they came
        order = sorted(use.teams, key=lambda t: (not t.saved, t.first))
        tints = team_tints((t.name for t in order), self.tints)
        colours = colours_of(report, use, project_tints(use, tints, self.projects_had))
        return Drawn(use, tints, stories_of(report, sessions, use, tints, colours.tints), colours)

    def _turned(self) -> None:
        """Another page: its keys in the footer, and made if it was not yet."""
        self.keys.setText(keys_html((*KEY_PAIRS, *PAGE_KEYS.get(self.seen(), OTHER_KEYS))))
        self.show_head()
        self._fill_seen()

    def seen(self) -> str:
        """The tab looked at."""
        return PAGES[self.tabs.currentIndex()][0]

    def _fill_seen(self) -> None:
        """The tab looked at, made if what it shows has changed since: the others wait until they are looked at
        (all of them at once held the window for a third of a second)."""
        key = self.seen()
        if key not in self._stale:
            return
        self._stale.discard(key)
        if key == "limits":
            self.fill(key, limits_widgets(usage.chart_history(7), NEUTRAL, agy_readings=agy.quota_readings(7)))
        elif key == "report":
            self._fill_report()
        else:
            tab = self._parts.get(key, [])
            builder = {"tokens": tokens_widgets, "work": work_widgets, "tools": tools_widgets}[key]
            coloured = {"colours": self.drawn.colours} if self.drawn is not None and key != "tools" else {}
            self.fill(key, builder(tab, NEUTRAL, **coloured) or widgets_for(tab, NEUTRAL))

    def show_parts(self, drawn: Drawn, parts: dict[str, list]) -> None:
        self.drawn = drawn
        self.timeline.set_use(drawn.use, drawn.tints, drawn.colours.tints)
        self._show_by()
        self._parts = parts
        self.report_open = ""  # it was another period's or project's
        self._stale |= {*parts, "report"}
        self._fill_seen()

    def _report_target(self) -> tuple[Report, dict[str, Session], str]:
        if self.project:
            scoped = {sid: s for sid, s in self.sessions.items() if folder_key(s.cwd) == self.project}
            return self.shown, scoped, self.project
        return (self.shown if self.shown.whole else self.report), self.sessions, ""

    def show_side(self) -> None:
        """The limits and the report: read again each time (they change on their own)."""
        self._stale |= {"limits", "report"}
        self._fill_seen()

    def _report_shown(self) -> tuple[dict | None, bool]:
        """The report on the page, and whether nothing was done since: one picked from those written before, else
        the period's own."""
        picked = next((one for one in reports.every() if one["at"] == self.report_open), None) if self.report_open else None
        return (picked, True) if picked is not None else self._own_report()

    def _own_report(self) -> tuple[dict | None, bool]:
        target_report, target_sessions, project = self._report_target()
        if not project and not target_report.whole:
            return statsmodel.latest(self.report, self.sessions)
        entry = reports.latest_for(target_report.days, whole=target_report.whole, project=project)
        return entry, entry is not None and entry.get("key") == reports.key_for(
            list(target_sessions.values()), target_report, summarize.load_cache(), project=project)

    def _fill_report(self) -> None:
        if self.drawn is None:  # nothing counted yet: made when it is (show_parts)
            return
        entry, current = self._report_shown()
        target_report, target_sessions, _ = self._report_target()
        self.fill("report", [report_page(entry, current, bool(entry and entry["at"] == self.report_open), target_report,
                                         target_sessions, self.drawn.colours, self.writing,
                                         Acts(self.write_report, self.copy_report, self.open_report))])

    def open_report(self, at: str) -> None:
        """One of the reports written before, by when it was written; "": the period's own again."""
        own, _ = (None, False) if not at else self._own_report()
        self.report_open = "" if own is not None and own.get("at") == at else at
        self.scrolls["report"].verticalScrollBar().setValue(0)
        self._stale.add("report")
        self._fill_seen()

    def say(self, note: Note) -> None:
        self.note.colour = NOTE_COLOURS.get(note.severity, look.TEXT)
        self.note.setText(note.words)
        self.note.setToolTip(look.tip(note.words))

    def _resolve_queued_project(self) -> None:
        if self._queued_project_step and self.projects and self._queued_project is None:
            target = statsmodel.stepped(self.projects, self.project, self._queued_project_step)
            self._queued_project_step = 0
            if target != self.project:
                self._queued_project = target

    def _drain_queue(self) -> bool:
        """Apply any queued period or project change after active counting completes."""
        self._resolve_queued_project()
        if self._queued_period is not None:
            period = self._queued_period
            self._queued_period = None
            if self._queued_project is not None:
                self.project = self._queued_project
                self._queued_project = None
            if period != self.period:
                self.recount(period)
                return True
        if self._queued_project is not None:
            project = self._queued_project
            self._queued_project = None
            if project != self.project:
                self.narrow(project)
                return True
        return False

    def shown_first(self, turn: int, projects: statsmodel.Projects, drawn: Drawn, parts: dict[str, list]) -> None:
        """What it was given, shown while the period counts with the kept days."""
        if turn == self.turn:
            self.projects = projects
            self._resolve_queued_project()
            if self._queued_project is not None:
                self.project = self._queued_project
                self._queued_project = None
            period = self._queued_period if self._queued_period is not None else self.period
            self._queued_period = None
            self.show_head()
            self.show_parts(drawn, parts)
            self.recount(period)

    # --- counting -----------------------------------------------------------------------------------

    def _count(self, turn: int, work: Callable[[], tuple], then: Callable[..., None]) -> None:
        """A count off the window's thread, then shown. One that fails says so: what is shown stays, and another
        period or project can be picked (else it said counting… for good)."""
        def tried() -> tuple | Exception:
            try:
                return work()
            except Exception as error:  # noqa: BLE001 - said in the window: a thread's own crash is seen by nobody
                return error

        def came(done: tuple | Exception) -> None:
            if not isinstance(done, Exception):
                then(turn, *done)
            elif turn == self.turn:
                self.counting, self.project = False, self.counted
                self.show_head()
                self.say(Note(f"This could not be counted: {type(done).__name__}: {done}", "error"))
                self._drain_queue()

        self.worker.run(tried, came)

    def recount(self, period: int) -> None:
        self.turn += 1
        turn, project = self.turn, self.project
        self.counting = True
        self.show_head()

        def work():
            counted = statsmodel.window_count(period, project, self.sessions, self.accent)
            return counted, self._drawn(counted.shown, counted.known, counted.use)

        self._count(turn, work, self.recounted)

    def recounted(self, turn: int, counted: statsmodel.WindowCounted, drawn: Drawn) -> None:
        if turn != self.turn:
            return
        self.period, self.report, self.longer = counted.period, counted.report, counted.longer
        self.shown, self.before, self.projects = counted.shown, counted.before, counted.projects
        self.known, self.counted = counted.known, self.project
        self.counting = False
        self.show_head()
        self.show_parts(drawn, counted.parts)
        self.show_side()
        self._drain_queue()

    def narrow(self, project: str) -> None:
        self.turn += 1
        turn = self.turn
        self.project, self.counting = project, True
        self.show_head()
        report, longer, known = self.report, self.longer, self.known

        def work():
            shown, before = statsmodel.narrowed(report, longer, project, known)
            use, parts = statsmodel.window_parts(shown, known, before, self.accent)
            return shown, before, self._drawn(shown, known, use), parts

        self._count(turn, work, self.narrowed)

    def narrowed(self, turn: int, shown: Report, before, drawn: Drawn, parts: dict[str, list]) -> None:
        if turn != self.turn:
            return
        self.shown, self.before, self.counting, self.counted = shown, before, False, self.project
        self.show_head()
        self.show_parts(drawn, parts)
        self.show_side()
        self._drain_queue()

    # --- the keys -----------------------------------------------------------------------------------

    def step_tab(self, step: int) -> None:
        self.tabs.setCurrentIndex((self.tabs.currentIndex() + step) % self.tabs.count())

    def focusNextPrevChild(self, forward: bool) -> bool:
        """Tab and Shift+Tab: the next page, the one before (nothing here takes the focus)."""
        self.step_tab(1 if forward else -1)
        return True

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key, text = event.key(), event.text()
        page = self.pages.get(self.seen())
        if page is not None and page.take_key(event):
            return
        if text and text in "12345":
            self.pick_period(statsmodel.PERIODS[int(text) - 1])
        elif text in ("p", "P"):
            self.step_project(1 if text == "p" else -1)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.step_tab(1 if key == Qt.Key.Key_Right else -1)
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown, Qt.Key.Key_Home,
                     Qt.Key.Key_End):
            self.scroll_by(key)
        elif text == "b" and self.seen() in self.pages:
            self.pick_by("projects" if self.seen_by() == "teams" else "teams")
        elif text == "x":
            self.export_stats()
        elif text == "r":
            self.write_report()
        elif text == "c":
            self.copy_report()
        elif text in ("u", "q"):
            self.reject()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()  # no button is the default here
        else:
            super().keyPressEvent(event)  # Esc: closed

    def scroll_by(self, key: Qt.Key) -> None:
        scroll = self.scrolls.get(self.seen())
        if scroll is None:
            return
        bar = scroll.verticalScrollBar()
        step = {Qt.Key.Key_Up: -bar.singleStep() * 3, Qt.Key.Key_Down: bar.singleStep() * 3,
                Qt.Key.Key_PageUp: -bar.pageStep(), Qt.Key.Key_PageDown: bar.pageStep()}
        if key == Qt.Key.Key_Home:
            bar.setValue(bar.minimum())
        elif key == Qt.Key.Key_End:
            bar.setValue(bar.maximum())
        else:
            bar.setValue(bar.value() + step[key])

    def export_stats(self) -> None:
        shown = self.shown
        self.worker.run(lambda: statsmodel.export(shown, self.sessions), self.say)

    def write_report(self) -> None:
        if self.writing:
            return
        self.writing, self.report_open = True, ""
        self.tabs.setCurrentIndex([key for key, _ in PAGES].index("report"))
        self.show_side()
        target_report, target_sessions, project = self._report_target()
        if not project and not target_report.whole:
            report = self.report
            self.worker.run(lambda: statsmodel.write_report(report, self.sessions), self.report_done)
            return

        def _work() -> Note:
            from ..sessions import find_sessions

            try:
                period = {s.session_id: s for s in find_sessions(target_report.days, quick=True)
                          if not project or folder_key(s.cwd) == project}
                entry = reports.write(period | target_sessions, target_report, project=project)
                path = reports.save(entry)
            except (summarize.SummaryError, OSError) as failure:
                return Note(f"The report could not be written: {failure}", "error", 10)
            return Note(f"Report saved as {path}", seconds=8)

        self.worker.run(_work, self.report_done)

    def report_done(self, note: Note) -> None:
        self.writing = False
        self.show_side()
        self.say(note)

    def copy_report(self) -> None:
        entry, _ = self._report_shown()
        text = None if entry is None else entry["text"]
        if text is None:
            self.say(statsmodel.NO_REPORT)
            return
        QGuiApplication.clipboard().setText(text)
        self.say(statsmodel.COPIED)

