"""u in the window: the stats, as the terminal's stats screen shows them (StatsDialog): an overview, where the
tokens went, when you work, which tools and files, how the limits fill, and the written report. Over a period
or all of the time kept (history.py), for every project or one. What it counts and says is statsmodel.py's
and statstext.py's, one copy with the terminal's; here they are drawn. The overview and the plan limits are a
dashboard (Sinan's pick B, 2026-12-02): the big numbers beside one chart of every day, rings for the models,
where the tokens go and each limit. The charts are painted (QPainter: bars,
the hours of the week, the days' trend); the words and grids are rich's, shown as HTML in the window's
monospace. Counting, writing the report and the export run off the window's thread (Worker)."""

from __future__ import annotations

import io
import re
import threading
from collections.abc import Callable
from datetime import date, datetime, timedelta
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
    QPainterPath,
    QPaintEvent,
    QPen,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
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

from .. import agy, clis, palette, stats, statsmodel, summarize, usage
from .. import report as reports
from ..actions import Note
from ..sessions import Session, folder_key
from ..statstext import (
    CHART,
    CHARTED,
    TAB_LABELS,
    TABS,
    TILE_LOW,
    TILE_NONE,
    WEEKDAYS,
    BarChart,
    Card,
    Kpi,
    Kpis,
    Trend,
    WeekChart,
    history_slices,
    level_colour,
    limit_words,
    read_words,
    render_limits,
    render_report,
    reset_words,
)
from ..tokens import Report, duration, human
from . import look
from .formparts import keys_html
from .handover import label

NOTE_COLOURS = {"information": look.TEXT, "warning": look.AMBER, "error": look.RED}
COLUMNS = 104  # the words' width in characters, as the terminal's large frame has it
HALF = 50  # a half card's
ROW = 20  # a bar chart's row, in pixels
CHARTS = (BarChart, WeekChart, Trend)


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
                      legacy_windows=False)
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
            grid.addWidget(Bar(value, peak, col), row, 1)
            for column, figure in enumerate(figures):
                justify = chart.justify[column + 1] if column + 1 < len(chart.justify) else "right"
                shown = words(figure, 40)
                shown.setAlignment(sides.get(justify, Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
                grid.addWidget(shown, row, 2 + column)
        if trimmed:
            quiet = label(look.span(f"+ {trimmed} earlier quiet day{'s' * (trimmed != 1)}", look.DIM))
            quiet.setFont(look.ui_font(8.2))
            grid.addWidget(quiet, top + len(rows), 0, 1, 2 + len(chart.justify))
        grid.setColumnStretch(1, 1)
        self.chart = chart


class WeekGrid(QWidget):
    """HOURS OF THE WEEK: a responsive full-width 7x24 heatmap with rounded tiles, peak ring, hover tooltip,
    and stepped intensity legend."""

    LEFT, RIGHT, TOP, BOTTOM = 42.0, 6.0, 22.0, 22.0

    def __init__(self, week: WeekChart, accent: str) -> None:
        super().__init__()
        self.week, self.accent = week, accent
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

    def hover_tip(self, day: int, hour: int) -> str:
        if not (0 <= day < 7 and 0 <= hour < 24):
            return ""
        val = self.week.slots[day][hour] if hour < len(self.week.slots[day]) else 0.0
        body = duration(val) if val > 0 else "No activity"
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

        empty_fill = look.qcolor("#1c1c22")
        empty_edge = look.qcolor("#26262e")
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
                    col = palette.mix(TILE_LOW, self.accent, 0.24 + 0.76 * ratio)
                    if peak_cell == (day, hour):
                        painter.setPen(QPen(look.qcolor(palette.mix(self.accent, "#ffffff", 0.48)), 1.5))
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
            swatches = [None, 0.28, 0.50, 0.75, 1.0]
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
                    painter.setBrush(look.qcolor(palette.mix(TILE_LOW, self.accent, level)))
                painter.drawRoundedRect(r, 2.5, 2.5)
                x += sq + gap
        painter.end()


class TrendChart(QWidget):
    """Values over the days as bars across the width (EVERY DAY's tokens, the time at work), a thin line for a
    day with none; the first and the last day under it."""

    DATES = 16

    def __init__(self, trend: Trend) -> None:
        super().__init__()
        self.trend = trend
        self.tall = 14 * trend.rows
        self.setMinimumHeight(self.tall + (self.DATES if trend.dates else 0))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(600, self.minimumHeight())

    def paintEvent(self, event: QPaintEvent) -> None:
        values, trend = self.trend.values, self.trend
        if not values:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = self.width()
        each = width / len(values)
        gap = 2.0 if each >= 6 else 0.0
        peak = max(values) or 1
        painter.setPen(Qt.PenStyle.NoPen)
        for at, value in enumerate(values):
            left = at * each
            if value <= 0:
                painter.setBrush(look.qcolor(TILE_NONE))
                painter.drawRect(QRectF(left, self.tall - 1, max(1.0, each - gap), 1))
                continue
            tall = max(2.0, value / peak * self.tall)
            painter.setBrush(look.qcolor(trend.accent))
            painter.drawRoundedRect(QRectF(left, self.tall - tall, max(1.0, each - gap), tall), 1.5, 1.5)
        if trend.dates:
            shape = "%d %b %Y" if trend.first.year != trend.last.year or (trend.last - trend.first).days > 180 \
                else "%a %d %b"
            painter.setFont(look.font(8))
            painter.setPen(look.qcolor(look.MUTED))
            under = QRectF(0, self.tall + 2, width, self.DATES - 2)
            painter.drawText(under, Qt.AlignmentFlag.AlignLeft, f"{trend.first:{shape}}")
            painter.drawText(under, Qt.AlignmentFlag.AlignRight, f"{trend.last:{shape}}")
        painter.end()

# --- the dashboard's charts, painted -------------------------------------------------------------------

def shades(accent: str) -> list[str]:
    """The colours of a donut's slices, the accent first and then what sits beside it."""
    return [accent, palette.mix(accent, "#ffffff", 0.35), palette.mix(accent, look.GROUND, 0.45), "#6b6b75",
            palette.mix(accent, "#ffffff", 0.6), "#3a3a42"]


def slice_spans(values: list[float]) -> list[tuple[int, float]]:
    """A donut's slices as (the part's number, its degrees of the 360): a part of nothing has none, a sliver at
    least two degrees so that it shows, scaling larger slices so the total stays 360°."""
    raw = [(at, value) for at, value in enumerate(values) if value > 0]
    total = sum(value for _, value in raw)
    if total <= 0:
        return []
    angles = [(at, 360.0 * value / total) for at, value in raw]
    floor = 2.0 if len(angles) * 2.0 <= 360.0 else 360.0 / len(angles)
    small = {at: floor for at, deg in angles if deg < floor}
    large = {at: deg for at, deg in angles if deg >= floor}
    room = max(0.0, 360.0 - sum(small.values()))
    large_sum = sum(large.values())
    scale = room / large_sum if large_sum > 0 else 1.0
    return [(at, small[at] if at in small else large[at] * scale) for at, _ in raw]


def date_shape(first: date, last: date) -> str:
    """How the first and the last day are written: with the year over a long span."""
    return "%d %b %Y" if first.year != last.year or (last - first).days > 180 else "%a %d %b"


class DailyChart(QWidget):
    """EVERY DAY: the tokens of each day as bars, the time at work as a line over them, each against its own
    scale (tokens on the left, time on the right); the weekday under a bar wide enough for one, the first and
    the last day under the chart."""

    LEFT, RIGHT, TOP, BOTTOM = 54, 54, 28, 38

    def __init__(self, tokens: Trend, work: Trend, accent: str) -> None:
        super().__init__()
        self.tokens, self.work, self.accent = tokens, work, accent
        self._hover: int | None = None
        self.setMouseTracking(True)
        self.setMinimumHeight(230)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:
        return QSize(560, 250)

    def plot(self) -> QRectF:
        return QRectF(self.LEFT, self.TOP, max(1, self.width() - self.LEFT - self.RIGHT),
                      max(1, self.height() - self.TOP - self.BOTTOM))

    def hover_tip(self, index: int) -> str:
        """Exact day, token total, and active duration for hovered bar index."""
        values = self.tokens.values
        if not (0 <= index < len(values)):
            return ""
        day = self.tokens.first + timedelta(days=index)
        secs = self.work.values[index] if index < len(self.work.values) else 0.0
        return f"{day:%a %d %b %Y}\nTokens: {human(values[index])}\nAt work: {duration(secs)}"

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        area = self.plot()
        values = self.tokens.values
        pos = event.position()
        if values and area.left() <= pos.x() <= area.right() and 0 <= pos.y() <= area.bottom() + 18:
            idx = min(len(values) - 1, max(0, int((pos.x() - area.left()) / area.width() * len(values))))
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
        area = self.plot()
        values, worked = self.tokens.values, self.work.values
        peak, top = max(values, default=0), max(worked, default=0)
        left_side = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        painter.setFont(look.ui_font(8))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(look.qcolor(self.accent))
        painter.drawRoundedRect(QRectF(area.right() - 118, 9, 8, 8), 2, 2)
        painter.setBrush(look.qcolor(look.BLUE))
        painter.drawEllipse(QPointF(area.right() - 46, 13), 4, 4)
        painter.setPen(look.qcolor(look.MUTED))
        painter.drawText(QRectF(area.right() - 106, 4, 50, 18), left_side, "tokens")
        painter.drawText(QRectF(area.right() - 38, 4, 50, 18), left_side, "at work")
        for step in range(4):
            y = area.top() + area.height() * step / 3
            pen = QPen(look.qcolor(look.LINE if step == 3 else look.GRID_LINE), 1)
            if step < 3:
                pen.setStyle(Qt.PenStyle.DotLine)
            painter.setPen(pen)
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            painter.setPen(look.qcolor(look.MUTED))
            painter.drawText(QRectF(0, y - 9, self.LEFT - 8, 18),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, human(peak * (3 - step) / 3))
            painter.setPen(look.qcolor(look.BLUE))
            painter.drawText(QRectF(area.right() + 8, y - 9, self.RIGHT - 8, 18), left_side,
                             duration(top * (3 - step) / 3))
        if values and self._hover is not None and 0 <= self._hover < len(values):
            each = area.width() / len(values)
            cx = area.left() + (self._hover + 0.5) * each
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 14))
            painter.drawRect(QRectF(area.left() + self._hover * each, area.top(), each, area.height()))
            cross = QPen(look.qcolor(look.MUTED), 1, Qt.PenStyle.DashLine)
            painter.setPen(cross)
            painter.drawLine(QPointF(cx, area.top()), QPointF(cx, area.bottom()))
        painter.setPen(Qt.PenStyle.NoPen)
        if values:
            each = area.width() / len(values)
            gap = 3.0 if each >= 8 else 1.0 if each >= 4 else 0.0
            for at, value in enumerate(values):
                left = area.left() + at * each + gap / 2
                if value <= 0:
                    painter.setBrush(look.qcolor(TILE_NONE))
                    painter.drawRect(QRectF(left, area.bottom() - 1.5, max(1.0, each - gap), 1.5))
                    continue
                tall = max(3.0, value / peak * area.height())
                if at == self._hover:
                    col = palette.mix(self.accent, "#ffffff", 0.22)
                elif at == len(values) - 1:
                    col = self.accent
                else:
                    col = palette.mix(self.accent, look.GROUND, 0.12)
                painter.setBrush(look.qcolor(col))
                painter.drawRoundedRect(QRectF(left, area.bottom() - tall, max(1.0, each - gap), tall), 2, 2)
            if each >= 14:
                painter.setPen(look.qcolor(look.MUTED))
                painter.setFont(look.ui_font(7.5))
                for at in range(len(values)):
                    day = self.tokens.first + timedelta(days=at)
                    painter.drawText(QRectF(area.left() + at * each, area.bottom() + 3, each, 14),
                                     Qt.AlignmentFlag.AlignHCenter, WEEKDAYS[day.weekday()][:1])
        if worked and top > 0:
            each = area.width() / len(worked)
            points = [QPointF(area.left() + (at + 0.5) * each, area.bottom() - value / top * area.height())
                      for at, value in enumerate(worked)]
            path = QPainterPath(points[0])
            for point in points[1:]:
                path.lineTo(point)
            painter.setPen(QPen(look.qcolor(look.BLUE), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            if len(worked) <= 31:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(look.qcolor(look.BLUE))
                for point, value in zip(points, worked, strict=True):
                    if value > 0:
                        painter.drawEllipse(point, 2.8, 2.8)
            if self._hover is not None and 0 <= self._hover < len(points):
                painter.setPen(QPen(look.qcolor(look.TEXT), 1.5))
                painter.setBrush(look.qcolor(look.BLUE))
                painter.drawEllipse(points[self._hover], 4.2, 4.2)
        shape = date_shape(self.tokens.first, self.tokens.last)
        painter.setFont(look.ui_font(8))
        painter.setPen(look.qcolor(look.MUTED))
        under = QRectF(area.left(), area.bottom() + 19, area.width(), 16)
        painter.drawText(under, Qt.AlignmentFlag.AlignLeft, f"{self.tokens.first:{shape}}")
        painter.drawText(under, Qt.AlignmentFlag.AlignRight, f"{self.tokens.last:{shape}}")
        painter.end()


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


class Donut(QWidget):
    """The parts of a whole as slices of a ring (the models, where the tokens go), the first share in the
    middle."""

    SIZE, THICK = 92, 12

    def __init__(self, values: list[float], colours: list[str], centre: str = "") -> None:
        super().__init__()
        self.values, self.colours, self.centre = list(values), colours, centre
        self.setFixedSize(self.SIZE, self.SIZE)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        inset = self.THICK / 2 + 1
        box = QRectF(inset, inset, self.SIZE - 2 * inset, self.SIZE - 2 * inset)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        total = sum(self.values)
        if total <= 0:
            painter.setPen(QPen(look.qcolor(look.LIFTED), self.THICK))
            painter.drawArc(box, 0, 360 * 16)
        start = 90.0
        for at, span in slice_spans(self.values):
            painter.setPen(QPen(look.qcolor(self.colours[at % len(self.colours)]), self.THICK,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            painter.drawArc(box, round((start - 0.5) * 16), -round((span - 1.0) * 16))
            start -= span
        if self.centre:
            painter.setFont(ring_font(self.centre, (box.width() - self.THICK) * 0.86, size=13))
            painter.setPen(look.qcolor(look.TEXT))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, self.centre)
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
        self.setToolTip(words_)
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

def framed(title: str, name: str = "card") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName(name)
    box = QVBoxLayout(frame)
    box.setContentsMargins(14, 10, 14, 12)
    box.setSpacing(6)
    if title:
        head = label(look.span(title, f"bold {look.MUTED}"))
        head.setFont(look.ui_font(8.5, bold=True))
        box.addWidget(head)
        rule = QFrame()
        rule.setObjectName("hairline")
        rule.setFixedHeight(1)
        box.addWidget(rule)
    return frame, box


class Sparkline(QWidget):
    """Crisp mini trend polyline + soft fill tucked inside overview KPI cards."""

    def __init__(self, values: list[float], colour: str) -> None:
        super().__init__()
        self.values = [float(v) for v in values]
        self.colour = colour
        self.setFixedHeight(16)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self.values or max(self.values, default=0.0) <= 0.0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        peak = max(self.values) or 1.0
        n = len(self.values)
        pad = 2.0
        pts = [
            QPointF(
                pad + (i / max(1, n - 1)) * max(1.0, w - 2 * pad) if n > 1 else w / 2.0,
                h - pad - (v / peak) * max(1.0, h - 2 * pad),
            )
            for i, v in enumerate(self.values)
        ]
        if len(pts) > 1:
            fill = QPainterPath(QPointF(pts[0].x(), h))
            for pt in pts:
                fill.lineTo(pt)
            fill.lineTo(QPointF(pts[-1].x(), h))
            fill.closeSubpath()
            tint = look.qcolor(self.colour)
            tint.setAlpha(42)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(tint)
            painter.drawPath(fill)
            line = QPainterPath(pts[0])
            for pt in pts[1:]:
                line.lineTo(pt)
            painter.setPen(QPen(look.qcolor(self.colour), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(line)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(look.qcolor(self.colour))
        painter.drawEllipse(pts[-1], 2.2, 2.2)
        painter.end()


class CachePill(QFrame):
    """Compact Overview pill surfacing prompt-cache efficiency (% of input served from cache)."""

    def __init__(self, saved_pct: int, cached_tokens: float, accent: str) -> None:
        super().__init__()
        self.saved_pct = saved_pct
        self.cached_tokens = cached_tokens
        self.setObjectName("cache-pill")
        self.setStyleSheet(
            f"QFrame#cache-pill {{ background:{look.CARD}; border:1px solid {look.LINE};"
            f" border-left:2px solid {look.GREEN}; border-radius:{look.RADIUS}px; }}"
        )
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 7, 12, 7)
        row.setSpacing(8)
        dot = QLabel("●")
        dot.setFont(look.ui_font(8.5, bold=True))
        dot.setStyleSheet(f"color:{look.GREEN}; background:transparent; border:none;")
        row.addWidget(dot)
        text = Elided(f"Input from cache · {human(cached_tokens)} read", look.TEXT, 8.8, bold=True)
        row.addWidget(text, 1)
        badge = QLabel(f"{saved_pct}%")
        badge.setFont(look.font(8.5, bold=True))
        badge.setStyleSheet(f"color:{accent}; background:transparent; border:none;")
        row.addWidget(badge)


class KpiCard(QFrame):
    """One of the overview's big numbers: what it counts, the number large in the accent, its unit and the
    change beside it, a line under it."""

    def __init__(self, kpi: Kpi, accent: str, spark: list[float] | None = None,
                 spark_colour: str | None = None) -> None:
        super().__init__()
        self.setObjectName("card")
        rim = {"TOKENS": accent, "AT WORK": look.BLUE, "SESSIONS": look.GREEN}.get(kpi.title, look.LINE)
        self.setStyleSheet(
            f"QFrame#card {{ background:{look.CARD}; border:1px solid {look.LINE};"
            f" border-top:2px solid {rim}; border-radius:{look.RADIUS}px; }}"
        )
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 10, 14, 12)
        box.setSpacing(3)
        title_lbl = label(look.span(kpi.title, f"bold {look.MUTED}"))
        title_lbl.setFont(look.ui_font(8.5, bold=True))
        box.addWidget(title_lbl)
        line = QHBoxLayout()
        line.setSpacing(8)
        number = QLabel(kpi.number)
        number.setFont(look.ui_font(25, bold=True))
        number.setStyleSheet(f"color:{accent}; background:transparent;")
        line.addWidget(number)
        beside = label(look.span(kpi.unit, look.MUTED) + "<br>" + look.span(kpi.change, f"bold {look.TEXT}"))
        line.addWidget(beside, 1, Qt.AlignmentFlag.AlignBottom)
        box.addLayout(line)
        caption = label(look.span(kpi.caption, look.MUTED), wrap=True)
        caption.setToolTip(kpi.caption)
        box.addWidget(caption)
        if spark and any(v > 0 for v in spark):
            box.addSpacing(2)
            box.addWidget(Sparkline(spark, spark_colour or accent))
        self.kpi = kpi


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
            out.append(BarsChart(item, accent) if isinstance(item, BarChart) else
                       WeekGrid(item, accent) if isinstance(item, WeekChart) else TrendChart(item))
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
        elif isinstance(part, Kpis):
            row = QWidget()
            line = QHBoxLayout(row)
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(10)
            for kpi in part.cards:
                line.addWidget(KpiCard(kpi, accent), 1)
            out.append(row)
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


def ranked(chart: BarChart, accent: str) -> QWidget:
    """TOP PROJECTS: a row each, the name and its figures above a thin bar."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(8)
    grid.setVerticalSpacing(1)
    peak = max(chart.values, default=0)
    for at, (name, value, figures) in enumerate(zip(chart.labels, chart.values, chart.figures, strict=False)):
        grid.addWidget(Elided(str(name), look.TEXT, size=9, mono=True), at * 2, 0)
        grid.addWidget(label(look.span(says(figures), look.MUTED, mono=True)), at * 2, 1, Qt.AlignmentFlag.AlignRight)
        grid.addWidget(Meter(value, peak, accent), at * 2 + 1, 0, 1, 2)
    grid.setColumnStretch(0, 1)
    return box


def donut_part(chart: BarChart, accent: str) -> QWidget:
    """MODELS, WHERE THE TOKENS GO: the parts of the whole as a ring, a legend beside it with each part's
    figures."""
    box = QWidget()
    line = QHBoxLayout(box)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(12)
    colours = shades(accent)
    first = str(chart.figures[0][0]) if chart.figures else ""
    line.addWidget(Donut(chart.values, colours, first), 0, Qt.AlignmentFlag.AlignTop)
    legend = QGridLayout()
    legend.setHorizontalSpacing(8)
    legend.setVerticalSpacing(3)
    for at, (name, figures) in enumerate(zip(chart.labels, chart.figures, strict=False)):
        key_row = QWidget()
        key_line = QHBoxLayout(key_row)
        key_line.setContentsMargins(0, 0, 0, 0)
        key_line.setSpacing(0)
        key_line.addWidget(label(look.span("● ", colours[at % len(colours)])))
        key_line.addWidget(Elided(str(name), look.TEXT, size=9, mono=True), 1)
        legend.addWidget(key_row, at, 0)
        legend.addWidget(label(look.span(says(figures), look.MUTED, mono=True)), at, 1, Qt.AlignmentFlag.AlignRight)
    legend.setColumnStretch(0, 1)
    line.addLayout(legend, 1)
    return box


def records_list(grid: Any) -> QWidget:
    """RECORDS: what each is and how much, big, with when under it."""
    box = QWidget()
    column = QVBoxLayout(box)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(2)
    rows = list(zip(*[[str(cell) for cell in col.cells] for col in grid.columns], strict=False))
    for at, row in enumerate(rows):
        what, much, when = (list(row) + ["", "", ""])[:3]
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(label(look.span(what, look.MUTED)))
        line.addStretch(1)
        line.addWidget(label(look.span(much, f"bold {look.TEXT}")))
        column.addLayout(line)
        if when:
            column.addWidget(Elided(when, look.DIM))
        if at < len(rows) - 1:
            rule = QFrame()
            rule.setFixedHeight(1)
            rule.setStyleSheet(f"background:{look.LINE};")
            column.addWidget(rule)
    return box


def titled(title: str, content: list[QWidget]) -> QFrame:
    frame, box = framed(title)
    for widget in content:
        box.addWidget(widget)
    box.addStretch(1)
    return frame


def donut_card(models: Card | None, flow: Card | None, accent: str) -> QFrame | None:
    """MODELS above WHERE THE TOKENS GO in one card: a ring for each, and the words that stand with them."""
    parts = [part for part in (models, flow) if part is not None]
    if not parts:
        return None
    frame, box = framed("")
    for at, part in enumerate(parts):
        if at:
            rule = QFrame()
            rule.setFixedHeight(1)
            rule.setStyleSheet(f"background:{look.LINE};")
            box.addWidget(rule)
        box.addWidget(label(look.span(part.title, f"bold {look.MUTED}")))
        for item in part.body:
            if isinstance(item, BarChart):
                box.addWidget(donut_part(item, accent))
            else:
                box.addWidget(note_label(str(item), size=8.5))
    box.addStretch(1)
    return frame


def sections(part: Card, accent: str) -> list[QWidget]:
    """A card of ranked rows: the bars, then its notes."""
    return [ranked(item, accent) if isinstance(item, BarChart) else note_label(str(item))
            for item in part.body]


def project_card(first: Card, then: Card | None, accent: str) -> QFrame:
    """TOP PROJECTS, and under it BY CLI when several CLIs are in the stats (a rule between them)."""
    frame, box = framed(first.title)
    for widget in sections(first, accent):
        box.addWidget(widget)
    if then is not None:
        rule = QFrame()
        rule.setFixedHeight(1)
        rule.setStyleSheet(f"background:{look.LINE};")
        box.addWidget(rule)
        box.addWidget(label(look.span(then.title, f"bold {look.MUTED}")))
        for widget in sections(then, accent):
            box.addWidget(widget)
    box.addStretch(1)
    return frame


def _cache_efficiency(flow: Card | None) -> tuple[int, float] | None:
    """Return (% of the input read from the cache, cache_read_tokens) from WHERE THE TOKENS GO when cache reads exist."""
    if flow is None:
        return None
    chart = next((item for item in flow.body if isinstance(item, BarChart)), None)
    if chart is None:
        return None
    totals = {str(lbl).strip().lower(): float(val) for lbl, val in zip(chart.labels, chart.values, strict=False)}
    cached = totals.get("cache reads", 0.0)
    # what was written into the cache was input not read from it: without it this said 100% for nearly everyone
    fresh = totals.get("fresh input", totals.get("input", 0.0)) + totals.get("cache writes", 0.0)
    if cached <= 0:
        return None
    return min(99 if fresh > 0 else 100, round(100.0 * cached / (cached + fresh))), cached


def overview_widgets(parts: list, accent: str) -> list[QWidget] | None:
    """The overview as the dashboard: the big numbers in a block beside one chart of every day (tokens as
    bars, time at work as a line), then the top projects, the models and where the tokens go as rings, and
    the records. None where the parts are not the overview's (no big numbers or no two daily series): the
    caller lays them out as cards."""
    kpis = next((part for part in parts if isinstance(part, Kpis)), None)
    daily = next((part for part in parts if isinstance(part, Card) and part.title == "EVERY DAY"), None)
    trends = [item for item in daily.body if isinstance(item, Trend)] if daily else []
    if kpis is None or len(trends) != 2:
        return None
    cards = {part.title: part for part in parts if isinstance(part, Card) and part.half}
    before = parts[:parts.index(kpis)]
    between = parts[parts.index(kpis) + 1:parts.index(daily)]
    used = [kpis, daily, *before, *between, *cards.values()]
    rest = [part for part in parts if not any(part is taken for taken in used)]
    out: list[QWidget] = list(widgets_for(before, accent))
    top = QWidget()
    line = QHBoxLayout(top)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(10)
    block = QWidget()
    block.setFixedWidth(330)
    tiles = QGridLayout(block)
    tiles.setContentsMargins(0, 0, 0, 0)
    tiles.setSpacing(10)
    spark_for = {
        "TOKENS": (trends[0].values, accent),
        "AT WORK": (trends[1].values, look.BLUE),
    }
    for at, kpi in enumerate(kpis.cards):
        spark_vals, spark_col = spark_for.get(kpi.title, (None, None))
        tiles.addWidget(KpiCard(kpi, accent, spark=spark_vals, spark_colour=spark_col), at // 2, at % 2)
    extra_row = 2
    efficiency = _cache_efficiency(cards.get("WHERE THE TOKENS GO"))
    if efficiency is not None:
        tiles.addWidget(CachePill(*efficiency, accent), extra_row, 0, 1, 2)
        extra_row += 1
    for at, item in enumerate(between):
        tiles.addWidget(note_label(str(item), size=8.5), extra_row + at, 0, 1, 2)
    line.addWidget(block)
    chart_card = titled("EVERY DAY", [DailyChart(trends[0], trends[1], accent)])
    line.addWidget(chart_card, 1)
    out.append(top)
    bottom = QWidget()
    row = QHBoxLayout(bottom)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(10)
    projects = cards.get("TOP PROJECTS")
    by_cli = cards.get("BY CLI")
    if projects is not None:
        charts = [item for item in projects.body if isinstance(item, BarChart)]
        if charts:
            row.addWidget(project_card(projects, by_cli, accent), 1)
        else:
            row.addWidget(card(projects, accent, HALF), 1)
    elif by_cli is not None:  # one project: no projects to rank, the CLIs on their own
        row.addWidget(project_card(by_cli, None, accent), 1)
    rings = donut_card(cards.get("MODELS"), cards.get("WHERE THE TOKENS GO"), accent)
    if rings is not None:
        row.addWidget(rings, 1)
    found = cards.get("RECORDS")
    if found is not None:
        grids = [item for item in found.body if hasattr(item, "columns")]
        row.addWidget(titled(found.title, [records_list(grids[0])]) if grids else card(found, accent, HALF), 1)
    if row.count():
        out.append(bottom)
    out.extend(widgets_for(rest, accent))
    return out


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


def _pill_badge(text: str, colour: str = look.MUTED, bg: str = look.RAISED, border: str = look.LINE) -> QLabel:
    badge = QLabel(text)
    badge.setTextFormat(Qt.TextFormat.PlainText)
    badge.setFont(look.ui_font(8.0, bold=True))
    badge.setStyleSheet(
        f"color:{colour}; background:{bg}; border:1px solid {border};"
        " border-radius:4px; padding:2px 7px;"
    )
    badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return badge


def _header_bar(title: str, span: str, subtitle: str = "", *, accent: str) -> QWidget:
    """Compact Obsidian tab header: bold title, subtle span pill, optional muted subtitle."""
    box = QWidget()
    col = QVBoxLayout(box)
    col.setContentsMargins(0, 0, 0, 2)
    col.setSpacing(3)
    top = QHBoxLayout()
    top.setContentsMargins(0, 0, 0, 0)
    top.setSpacing(8)
    head = QLabel(title)
    head.setTextFormat(Qt.TextFormat.PlainText)
    head.setFont(look.ui_font(10.5, bold=True))
    head.setStyleSheet(f"color:{look.TEXT}; background:transparent;")
    top.addWidget(head)
    if span:
        top.addWidget(_pill_badge(span, look.MUTED, look.CARD, look.LINE))
    top.addStretch(1)
    col.addLayout(top)
    if subtitle:
        col.addWidget(note_label(subtitle, look.MUTED, 8.6))
    return box


def _metric_tile(
    title: str,
    value: str,
    caption: str = "",
    *,
    rim: str,
    value_colour: str,
    badge: str = "",
    badge_colour: str = "",
) -> QFrame:
    """Single KPI tile matching Overview's KpiCard grammar (2px semantic top rim + Obsidian hairline)."""
    frame = QFrame()
    frame.setObjectName("card")
    frame.setStyleSheet(
        f"QFrame#card {{ background:{look.CARD}; border:1px solid {look.LINE};"
        f" border-top:2px solid {rim}; border-radius:{look.RADIUS}px; }}"
    )
    box = QVBoxLayout(frame)
    box.setContentsMargins(14, 10, 14, 11)
    box.setSpacing(4)
    head = QHBoxLayout()
    head.setContentsMargins(0, 0, 0, 0)
    head.setSpacing(6)
    ttl = QLabel(title)
    ttl.setTextFormat(Qt.TextFormat.PlainText)
    ttl.setFont(look.ui_font(8.2, bold=True))
    ttl.setStyleSheet(f"color:{look.MUTED}; background:transparent; border:none;")
    head.addWidget(ttl)
    head.addStretch(1)
    if badge:
        col = badge_colour or look.MUTED
        head.addWidget(_pill_badge(badge, col, look.RAISED, palette.mix(col, look.LINE, 0.55)))
    box.addLayout(head)
    num = QLabel(value)
    num.setTextFormat(Qt.TextFormat.PlainText)
    num.setFont(look.ui_font(20, bold=True))
    num.setStyleSheet(f"color:{value_colour}; background:transparent; border:none;")
    box.addWidget(num)
    if caption:
        cap = Elided(caption, look.MUTED, size=8.4)
        box.addWidget(cap)
    return frame


def _kpi_strip(tiles: list[QFrame]) -> QWidget:
    row = QWidget()
    line = QHBoxLayout(row)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(10)
    for tile in tiles:
        line.addWidget(tile, 1)
    return row


def _bento_row(items: list[tuple[QWidget, int]]) -> QWidget:
    row = QWidget()
    line = QHBoxLayout(row)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(10)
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


def _styled_table_card(title: str, grid: Any, *, note: str = "", accent: str, kind: str = "generic") -> QFrame:
    """Turn a Rich Table.grid into a crisp Obsidian hairline card with subtle row dividers and pills."""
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
            if cli_name:
                line.addWidget(_pill_badge(cli_name, look.MUTED, look.GROUND, look.LINE))
            if proj:
                line.addWidget(_pill_badge(proj, look.TEXT, look.RAISED, look.LINE))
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
            line.addWidget(label(look.span("●", col)))
            line.addWidget(Elided(model_name, look.TEXT, size=8.8, bold=True, mono=True), 1)
            if share:
                line.addWidget(_pill_badge(share, col, look.RAISED, look.LINE))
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
                line.addWidget(_pill_badge(proj, look.TEXT, look.RAISED, look.LINE))
            line.addWidget(Elided(fpath, look.MUTED, size=8.6, mono=True), 2)
            meter = Meter(_parse_human(edits), max_edits, look.AMBER, thick=5)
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
            box.addWidget(Meter(_parse_human(row[2]), max_models, model_colours[idx % len(model_colours)], thick=5))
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


def _delta_colour(delta: str) -> str:
    if delta.startswith(("+", "▲")):
        return look.GREEN
    if delta.startswith(("-", "−", "▼")):
        return look.AMBER
    return look.MUTED


def _tool_colour(name: str, accent: str) -> str:
    low = name.lower()
    if "(mcp)" in low:
        return "#a78bfa"
    base = low.split(" · ")[0].strip()
    if base in ("bash", "shell", "run_command", "terminal"):
        return accent
    if base in ("read", "grep", "glob", "find", "ls", "view_file", "grep_search", "find_by_name", "list_dir"):
        return look.BLUE
    if base in ("edit", "write", "multiedit", "notebookedit", "edit_file", "write_file", "patch"):
        return look.GREEN
    if "web" in base or "search" in base or "fetch" in base:
        return look.AMBER
    return "#94a3b8"


def tokens_widgets(parts: list, accent: str) -> list[QWidget] | None:
    """Modern Obsidian dashboard for the Tokens tab (built from statstext.tokens_parts)."""
    if not parts or not str(parts[0]).startswith("TOKENS"):
        return None
    head_text = str(parts[0])
    _, _, span = head_text.partition(" · ")

    # Parse top-line totals: "today 12.9M    7 days 62.4M    14 days 67.9M"
    totals_line = str(parts[1]) if len(parts) > 1 else ""
    pairs = re.findall(r"(today|\d+\s+days?)\s+([^\s]+)", totals_line)
    if not pairs:
        return None

    # Parse breakdown line: "64.2M cache reads · 2.5M cache writes · 1.5k fresh input · 1.2M output..."
    breakdown_line = str(parts[2]) if len(parts) > 2 else ""
    seg_specs = [
        ("Cache reads", r"([^\s·]+)\s+cache reads", accent),
        ("Cache writes", r"([^\s·]+)\s+cache writes", look.AMBER),
        ("Fresh input", r"([^\s·]+)\s+fresh input", look.BLUE),
        ("Output", r"([^\s·]+)\s+output", look.GREEN),
        ("Not split", r"([^\s·]+)\s+not split", look.MUTED),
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
                    m = re.match(r"^(tokens|output|at work|sessions)\s+(.+?)\s+\(([^)]+)\)$", cell)
                    if m:
                        wow_cells[m.group(1)] = (m.group(2), m.group(3))
                        wow_raw_order.append((m.group(1), m.group(2), m.group(3)))
        elif seen_card:
            text = str(part).strip()
            if text:
                extra_notes.append(text)

    out: list[QWidget] = [_header_bar("TOKENS", span, accent=accent)]

    # Build 4 balanced KPI tiles
    tiles: list[QFrame] = []
    today_val = pairs[0][1]
    tiles.append(_metric_tile("TODAY", today_val, "tokens today", rim=accent, value_colour=accent))
    if len(pairs) >= 3:
        lbl7, val7 = pairs[1]
        lbln, valn = pairs[2]
        tok_delta = wow_cells.get("tokens", ("", ""))[1]
        tiles.append(_metric_tile(
            lbl7.upper(), val7, "last 7 days", rim=look.BLUE, value_colour=look.TEXT,
            badge=tok_delta, badge_colour=_delta_colour(tok_delta),
        ))
        tiles.append(_metric_tile(lbln.upper(), valn, "selected window", rim="#a78bfa", value_colour=look.TEXT))
    elif len(pairs) == 2:
        lbln, valn = pairs[1]
        tok_delta = wow_cells.get("tokens", ("", ""))[1]
        tiles.append(_metric_tile(
            lbln.upper(), valn, "selected window", rim=look.BLUE, value_colour=look.TEXT,
            badge=tok_delta, badge_colour=_delta_colour(tok_delta),
        ))
        cache_val = by_kind.get("Cache reads", "0")
        tiles.append(_metric_tile("CACHE READS", cache_val, "served from cache", rim=look.AMBER, value_colour=look.TEXT))
    out_val = by_kind.get("Output", "0")
    out_delta = wow_cells.get("output", ("", ""))[1]
    tiles.append(_metric_tile(
        "OUTPUT", out_val, "generated tokens", rim=look.GREEN, value_colour=look.TEXT,
        badge=out_delta, badge_colour=_delta_colour(out_delta),
    ))
    out.append(_kpi_strip(tiles))

    # Compact week-over-week comparison pill bar when present
    if wow_raw_order:
        strip = QFrame()
        strip.setObjectName("card")
        strip.setStyleSheet(
            f"QFrame#card {{ background:{look.CARD}; border:1px solid {look.LINE};"
            f" border-radius:{look.RADIUS}px; }}"
        )
        srow = QHBoxLayout(strip)
        srow.setContentsMargins(14, 7, 14, 7)
        srow.setSpacing(14)
        srow.addWidget(label(look.span("THIS WEEK VS LAST", f"bold {look.MUTED}")))
        for metric, val, delta in wow_raw_order:
            dcol = _delta_colour(delta)
            cell_html = (
                look.span(f"{metric} ", look.MUTED)
                + look.span(val, f"bold {look.TEXT}", mono=True)
                + " "
                + look.span(f"({delta})", f"bold {dcol}", mono=True)
            )
            srow.addWidget(label(cell_html))
        srow.addStretch(1)
        out.append(strip)

    # Full-width Token Anatomy card
    if segments:
        anat_frame, anat_box = framed("TOKEN ANATOMY")
        anat_box.addWidget(TokenAnatomyBar(segments))
        total_w = sum(w for _, _, w, _ in segments) or 1.0
        leg = QHBoxLayout()
        leg.setContentsMargins(0, 2, 0, 0)
        leg.setSpacing(16)
        for lbl, raw_v, weight, col in segments:
            pct = round(weight / total_w * 100)
            pct_str = "<1%" if weight > 0 and pct == 0 else f"{pct}%"
            item_html = (
                look.span("● ", col)
                + look.span(f"{lbl} ", look.MUTED)
                + look.span(raw_v, f"bold {look.TEXT}", mono=True)
                + look.span(f" ({pct_str})", look.DIM, mono=True)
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
        for item in grouped_card.body:
            if isinstance(item, BarChart):
                g_box.addWidget(BarsChart(item, accent, trim_zero_tail=True))
            else:
                g_box.addWidget(note_label(str(item), look.MUTED, 8.4))
        g_box.addStretch(1)
        mid_items.append((g_frame, 1))

    proj_card_data = cards_by_title.get("BY PROJECT")
    cli_card_data = cards_by_title.get("BY CLI")
    if proj_card_data is not None:
        mid_items.append((project_card(proj_card_data, cli_card_data, accent), 1))
    elif cli_card_data is not None:
        mid_items.append((project_card(cli_card_data, None, accent), 1))
    if mid_items:
        out.append(_bento_row(mid_items))

    # Row 2: TOP SESSIONS (left) + BY MODEL (right)
    low_items: list[tuple[QWidget, int]] = []
    top_sess = cards_by_title.get("TOP SESSIONS")
    if top_sess is not None:
        grid = next((x for x in top_sess.body if hasattr(x, "columns")), None)
        if grid is not None:
            low_items.append((_styled_table_card("TOP SESSIONS", grid, accent=accent, kind="sessions"), 3))
    by_model = cards_by_title.get("BY MODEL")
    if by_model is not None:
        grid = next((x for x in by_model.body if hasattr(x, "columns")), None)
        if grid is not None:
            low_items.append((_styled_table_card("BY MODEL", grid, accent=accent, kind="models"), 2))
    if low_items:
        out.append(_bento_row(low_items))

    for note in extra_notes:
        out.append(note_label(note, look.DIM, 8.4))
    return out


def work_widgets(parts: list, accent: str) -> list[QWidget] | None:
    """Modern Obsidian dashboard for the When You Work tab (built from statstext.work_parts)."""
    if not parts or not str(parts[0]).startswith("WHEN YOU WORK"):
        return None
    _, _, span = str(parts[0]).partition(" · ")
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

    out: list[QWidget] = [_header_bar("WHEN YOU WORK", span, explain, accent=accent)]
    out.append(_kpi_strip([
        _metric_tile("AT WORK", at_work, over_days, rim=accent, value_colour=accent),
        _metric_tile("DAILY PACE", daily_pace, "per active day", rim=look.BLUE, value_colour=look.TEXT),
        _metric_tile("SESSIONS", sess_count, "active sessions", rim=look.GREEN, value_colour=look.TEXT),
        _metric_tile("AVG SESSION", avg_sess, "mean active run", rim=look.AMBER, value_colour=look.TEXT),
    ]))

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
        ttl = label(look.span("HOURS OF THE WEEK", f"bold {look.MUTED}"))
        ttl.setFont(look.ui_font(8.5, bold=True))
        h_top.addWidget(ttl)
        h_top.addStretch(1)
        if busiest:
            h_top.addWidget(_pill_badge(
                busiest.rstrip("."),
                accent,
                look.RAISED,
                palette.mix(accent, look.LINE, 0.55),
            ))
        h_box.addLayout(h_top)
        rule = QFrame()
        rule.setObjectName("hairline")
        rule.setFixedHeight(1)
        h_box.addWidget(rule)
        if wchart is not None:
            h_box.addWidget(WeekGrid(wchart, accent))
        out.append(h_frame)

    low_items: list[tuple[QWidget, int]] = []
    if grouped_card is not None:
        g_frame, g_box = framed(grouped_card.title)
        for item in grouped_card.body:
            if isinstance(item, BarChart):
                g_box.addWidget(BarsChart(item, look.BLUE, trim_zero_tail=True))
            else:
                g_box.addWidget(note_label(str(item), look.MUTED, 8.4))
        if cli_card_data is not None:
            sep = QFrame()
            sep.setFixedHeight(1)
            sep.setStyleSheet(f"background:{look.LINE}; border:none;")
            g_box.addWidget(sep)
            g_box.addWidget(label(look.span("BY CLI", f"bold {look.MUTED}")))
            for item in cli_card_data.body:
                if isinstance(item, BarChart):
                    g_box.addWidget(BarsChart(item, accent))
                else:
                    g_box.addWidget(note_label(str(item), look.DIM, 8.2))
        g_box.addStretch(1)
        low_items.append((g_frame, 1))

    if longest_card is not None:
        grid = next((x for x in longest_card.body if hasattr(x, "columns")), None)
        if grid is not None:
            low_items.append((_styled_table_card("LONGEST SESSIONS", grid, accent=accent, kind="sessions"), 1))
    if low_items:
        out.append(_bento_row(low_items))

    for note in extra_notes:
        out.append(note_label(note, look.DIM, 8.4))
    return out


def tools_widgets(parts: list, accent: str) -> list[QWidget] | None:
    """Modern Obsidian dashboard for the Tools and Files tab (built from statstext.tools_parts)."""
    if not parts or not str(parts[0]).startswith("TOOLS AND FILES"):
        return None
    _, _, span = str(parts[0]).partition(" · ")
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

    out: list[QWidget] = [_header_bar("TOOLS AND FILES", span, sub_line, accent=accent)]
    kpi_tiles = [
        _metric_tile("TOOL CALLS", total_calls, "recorded invocations", rim=accent, value_colour=accent),
        _metric_tile("TOP TOOL", top_tool_name, top_tool_cap, rim=look.BLUE, value_colour=look.TEXT),
        _metric_tile(
            "FILES EDITED",
            f"{len(file_rows)}" if file_rows else "0",
            f"{total_file_edits} edits · {top_file}" if file_rows else top_file,
            rim=look.AMBER,
            value_colour=look.TEXT,
        ),
    ]
    if line_rows:
        kpi_tiles.append(_metric_tile(
            "LINES CHANGED",
            f"+{total_add:,}",
            f"−{total_rem:,} removed across {len(line_rows)} projects",
            rim=look.GREEN,
            value_colour=look.GREEN,
        ))
    else:
        n_tools = len(tool_chart.labels) if tool_chart else 0
        kpi_tiles.append(_metric_tile(
            "TOOLS USED",
            f"{n_tools}",
            "distinct tools & MCP servers",
            rim="#a78bfa",
            value_colour=look.TEXT,
        ))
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
            ("Read/Search", look.BLUE),
            ("Edit/Write", look.GREEN),
            ("Web", look.AMBER),
            ("MCP", "#a78bfa"),
        ):
            cat_row.addWidget(label(look.span("● ", cat_col) + look.span(cat_lbl, look.DIM)))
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
    rim = level_colour(reading.percent)
    frame.setStyleSheet(
        f"QFrame#card {{ background:{look.CARD}; border:1px solid {look.LINE};"
        f" border-top:2px solid {rim}; border-radius:{look.RADIUS}px; }}"
    )
    head = QHBoxLayout()
    cli, name = usage.split_label(reading.label)
    head.addWidget(Elided(name, look.TEXT, 9.5, True), 1)  # takes the room, cut with … where it is short
    head.addWidget(_pill_badge(clis.label(cli), look.MUTED, look.RAISED, look.LINE))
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
    head.addWidget(_pill_badge(span if cli == "claude" else f"{clis.label(cli)} · {span}", look.MUTED, look.RAISED, look.LINE))
    box.addLayout(head)
    box.addWidget(LimitHistory([r for r in readings if r.label == reading.label], reading.label, now), 1)
    return frame


def cards_row(cards: list[QFrame], columns: int = 4) -> QWidget:
    """Cards side by side, as many as there are (up to `columns`), a row of them after that."""
    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(10)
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
    out: list[QWidget] = [note_label("PLAN LIMITS · how they filled, and where they head", look.MUTED, 9.5)]
    if readings:
        latest_at = readings[-1].at
        current = [reading for reading in readings if reading.at == latest_at]
        cols = max(2, min(len(current), 4))
        out += [note_label(f"Last read {latest_at:%a %H:%M}. Readings come every five minutes while the dashboard is "
                           "open; gaps are when it was closed.", look.DIM, 9),
                cards_row([limit_card(reading, readings, now) for reading in current], columns=cols),
                note_label("HOW THEY FILLED", look.MUTED, 9.5),
                cards_row([history_card(reading, readings, now) for reading in current], columns=cols)]
    if away:
        newest = max(reading.at for reading in away)
        shown = [reading for reading in away if reading.at == newest]
        cols_agy = max(2, min(len(shown), 4))
        told = f"{newest:%a %H:%M}" if newest.date() == now.date() else f"{newest:%a %d %b %H:%M}"  # not today: its date
        out += [note_label(f"{clis.label('agy').upper()} · how full its quota is", look.MUTED, 9.5),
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

class StatsDialog(QDialog):
    """1-5 a period, p P one project or all, ← → the tabs, x export, r write a report, c copy it, Esc (or u)
    closes it. What it was given shows at once; the period is then counted with the kept days, and the one
    before it as long for the overview's ▲ ▼. Window-modal, never waited on (open(), not exec())."""

    def __init__(self, parent: QWidget | None, report: Report, sessions: dict[str, Session], accent: str,
                 worker: Worker | None = None) -> None:
        super().__init__(parent)
        self.report, self.sessions, self.accent = report, dict(sessions), accent
        self.period = report.days
        self.longer: Report | None = None
        self.before = None
        self.project = ""
        self.shown = report
        self.projects: statsmodel.Projects = []
        self.counting = True
        self.writing = False
        self.turn = 0  # the latest count or narrowing asked: an older one that comes back late is dropped
        self._queued_period: int | None = None
        self._queued_project: str | None = None
        self._queued_project_step = 0
        self.worker = worker or Worker(self)
        self.setWindowTitle("tabmancer: stats")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(1040, 760)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 12)
        box.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.head = label("")
        self.head.setFont(look.ui_font(12))
        top.addWidget(self.head, 1)
        self.project_btn = self._action_btn(
            "Project: All (p)", "Cycle project filter (p forward, P back)", lambda: self.step_project(1),
            object_name="filter-pill",
        )
        top.addWidget(self.project_btn)
        period_strip = QFrame()
        period_strip.setObjectName("period-strip")
        strip_row = QHBoxLayout(period_strip)
        strip_row.setContentsMargins(2, 2, 2, 2)
        strip_row.setSpacing(2)
        self.pills: list[QPushButton] = []
        for key, days in enumerate(statsmodel.PERIODS, 1):
            pill = QPushButton("All" if days == stats.ALL_TIME else f"{days}d")
            pill.setObjectName("pill")
            pill.setCheckable(True)
            pill.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.setToolTip(f"{key}: {stats.period_words(days)}")
            pill.clicked.connect(lambda _checked=False, days=days: self.pick_period(days))
            self.pills.append(pill)
            strip_row.addWidget(pill)
        top.addWidget(period_strip)
        box.addLayout(top)
        self.tabs = QTabWidget()
        self.tabs.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabs.tabBar().setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scrolls: dict[str, QScrollArea] = {}
        for key, name in zip(TABS, TAB_LABELS, strict=True):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.scrolls[key] = scroll
            self.tabs.addTab(scroll, name)
            self.fill(key, [])
        box.addWidget(self.tabs, 1)
        self.note = label("", wrap=True)
        box.addWidget(self.note)
        footer_rule = QFrame()
        footer_rule.setObjectName("hairline")
        footer_rule.setFixedHeight(1)
        box.addWidget(footer_rule)
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 2, 0, 0)
        footer.setSpacing(8)
        footer.addWidget(label(keys_html(statsmodel.KEY_PAIRS), wrap=True), 1)
        self.export_btn = self._action_btn("Export (x)", "Export stats as JSON and CSV (x)", self.export_stats)
        self.report_btn = self._action_btn("Report (r)", "Write a markdown report for this period (r)",
                                           self.write_report)
        self.copy_btn = self._action_btn("Copy (c)", "Copy the current report to the clipboard (c)", self.copy_report)
        for btn in (self.export_btn, self.report_btn, self.copy_btn):
            footer.addWidget(btn)
        box.addLayout(footer)
        self.setStyleSheet(
            f"QDialog {{ background:{look.GROUND}; }} QLabel {{ color:{look.TEXT}; }}"
            f"QFrame#hairline {{ background:{look.LINE}; border:none; }}"
            f"QFrame#period-strip {{ background:{look.CARD}; border:1px solid {look.LINE};"
            f" border-radius:{look.RADIUS}px; }}"
            f"QTabWidget::pane {{ border:none; border-top:1px solid {look.LINE}; margin-top:-1px; }}"
            f"QTabBar::tab {{ background:transparent; color:{look.MUTED}; padding:7px 14px; margin:0 2px 0 0;"
            f" border:none; border-bottom:2px solid transparent;"
            f" border-top-left-radius:{look.RADIUS_SMALL}px; border-top-right-radius:{look.RADIUS_SMALL}px; }}"
            f"QTabBar::tab:selected {{ background:{look.RAISED}; color:{look.TEXT}; font-weight:600;"
            f" border-bottom:2px solid {accent}; }}"
            f"QTabBar::tab:hover:!selected {{ background:{look.HOVER}; color:{look.TEXT}; }}"
            f"QPushButton#pill {{ background:transparent; color:{look.MUTED}; border:1px solid transparent;"
            f" border-radius:{look.RADIUS_SMALL}px; padding:4px 11px; min-width:24px; }}"
            f"QPushButton#pill:hover {{ background:{look.HOVER}; color:{look.TEXT}; }}"
            f"QPushButton#pill:checked {{ background:{look.LIFTED}; color:{look.TEXT};"
            f" border:1px solid {accent}; font-weight:600; }}"
            f"QPushButton#filter-pill {{ background:{look.CARD}; color:{look.TEXT}; border:1px solid {look.LINE};"
            f" border-radius:{look.RADIUS}px; padding:5px 11px; }}"
            f"QPushButton#filter-pill:hover {{ background:{look.RAISED}; border-color:{accent}; }}"
            f"QPushButton#action {{ background:{look.CARD}; color:{look.TEXT}; border:1px solid {look.LINE};"
            f" border-radius:{look.RADIUS_SMALL}px; padding:4px 10px; }}"
            f"QPushButton#action:hover {{ background:{look.RAISED}; border-color:{accent}; }}"
            f"QScrollArea, QScrollArea > QWidget > QWidget {{ background:{look.GROUND}; border:none; }}"
            f"QFrame#card {{ background:{look.CARD}; border:1px solid {look.LINE};"
            f" border-radius:{look.RADIUS}px; }}"
            f"QFrame#card QLabel {{ border:none; }}"
            f"QScrollBar:vertical {{ background:{look.GROUND}; width:10px; border:none; }}"
            f"QScrollBar::handle:vertical {{ background:{look.LIFTED}; border-radius:{look.RADIUS_SMALL}px;"
            " min-height:24px; }"
            "QScrollBar::add-line, QScrollBar::sub-line { height:0; }"
            "QScrollBar::add-page, QScrollBar::sub-page { background:none; }")
        self.finished.connect(self.deleteLater)
        self.show_head()
        self.show_side()
        self.turn += 1
        turn = self.turn
        self.worker.run(lambda: (statsmodel.project_list(report, self.sessions),
                                 statsmodel.tab_parts(report, self.sessions, None, "", accent, True)),
                        lambda first: self.shown_first(turn, *first))

    def _action_btn(self, text: str, tip: str, slot, *, object_name: str = "action") -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName(object_name)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(tip)
        btn.clicked.connect(slot)
        return btn

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.setFocus()

    # --- what it shows -------------------------------------------------------------------------------

    def pick_period(self, days: int) -> None:
        """A period picked, by its key or its pill: counted again, or queued while counting."""
        if self.counting:
            self._queued_period = None if days == self.period else days
            self.show_head()
            return
        self._queued_period = None
        if days != self.period:
            self.recount(days)
        self.show_head()

    def step_project(self, step: int) -> None:
        """Cycle the active project filter forward or backward, queuing while counting."""
        if self.counting:
            if self.projects:
                base = self._queued_project if self._queued_project is not None else self.project
                target = statsmodel.stepped(self.projects, base, step)
                self._queued_project = None if target == self.project else target
            else:
                self._queued_project_step += step
            self.show_head()
            return
        self._queued_project = None
        self._queued_project_step = 0
        target = statsmodel.stepped(self.projects, self.project, step)
        if target != self.project:
            self.narrow(target)

    def show_head(self) -> None:
        name = statsmodel.project_name(self.projects, self.project)
        span = stats.period_words(self.period)
        self.head.setText(look.span("Stats", f"bold {look.TEXT}") + look.span(
            f"  ·  {span if self.period == stats.ALL_TIME else 'last ' + span}  ·  "
            + (f"project {name}" if name else "all projects") + ("  ·  counting…" if self.counting else ""),
            look.MUTED))
        self.project_btn.setText(f"Project: {name or 'All'} (p)")
        for pill, days in zip(self.pills, statsmodel.PERIODS, strict=True):
            pill.setChecked(days == self.period)

    def fill(self, key: str, widgets: list[QWidget]) -> None:
        """A tab's widgets, in place of what it showed; where it was scrolled to kept."""
        scroll = self.scrolls[key]
        at = scroll.verticalScrollBar().value()
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(6, 10, 6, 10)
        column.setSpacing(10)
        for widget in widgets:
            column.addWidget(widget)
        column.addStretch(1)
        scroll.setWidget(inside)  # the old one deleted with it
        scroll.verticalScrollBar().setValue(at)

    def show_parts(self, parts: dict[str, list]) -> None:
        builders = {
            "overview": overview_widgets,
            "tokens": tokens_widgets,
            "work": work_widgets,
            "tools": tools_widgets,
        }
        for key, tab in parts.items():
            if key in CHARTED:
                builder = builders.get(key)
                self.fill(key, (builder(tab, self.accent) if builder else None)
                          or widgets_for(tab, self.accent))

    def _report_target(self) -> tuple[Report, dict[str, Session], str]:
        if self.project:
            scoped = {sid: s for sid, s in self.sessions.items() if folder_key(s.cwd) == self.project}
            return self.shown, scoped, self.project
        return (self.shown if self.shown.whole else self.report), self.sessions, ""

    def show_side(self) -> None:
        """The limits and the report: read again each time (they change on their own)."""
        self.fill("limits", limits_widgets(usage.chart_history(7), self.accent, agy_readings=agy.quota_readings(7)))
        target_report, target_sessions, project = self._report_target()
        if not project and not target_report.whole:
            entry, current = statsmodel.latest(self.report, self.sessions)
        else:
            entry = reports.latest_for(target_report.days, whole=target_report.whole, project=project)
            current = (entry is not None
                       and entry.get("key") == reports.key_for(list(target_sessions.values()), target_report,
                                                               summarize.load_cache(), project=project))
        rep_frame, rep_box = framed("")
        rep_box.addWidget(words(render_report(entry, current, target_report.days, self.writing, self.accent)))
        self.fill("report", [rep_frame])

    def say(self, note: Note) -> None:
        self.note.setText(look.span(note.words, NOTE_COLOURS.get(note.severity, look.TEXT)))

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

    def shown_first(self, turn: int, projects: statsmodel.Projects, parts: dict[str, list]) -> None:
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
            self.show_parts(parts)
            self.recount(period)

    # --- counting -----------------------------------------------------------------------------------

    def recount(self, period: int) -> None:
        self.turn += 1
        turn, project = self.turn, self.project
        self.counting = True
        self.show_head()
        self.worker.run(lambda: statsmodel.recount(period, project, self.sessions, self.accent, True),
                        lambda counted: self.recounted(turn, counted))

    def recounted(self, turn: int, counted: statsmodel.Counted) -> None:
        if turn != self.turn:
            return
        self.period, self.report, self.longer = counted.period, counted.report, counted.longer
        self.shown, self.before, self.projects = counted.shown, counted.before, counted.projects
        self.counting = False
        self.show_head()
        self.show_parts(counted.parts)
        self.show_side()
        self._drain_queue()

    def narrow(self, project: str) -> None:
        self.turn += 1
        turn = self.turn
        self.project, self.counting = project, True
        self.show_head()
        report, longer, projects = self.report, self.longer, self.projects

        def work():
            shown, before = statsmodel.narrowed(report, longer, project, self.sessions)
            name = statsmodel.project_name(projects, project)
            return shown, before, statsmodel.tab_parts(shown, self.sessions, before, name, self.accent, True)

        self.worker.run(work, lambda done: self.narrowed(turn, *done))

    def narrowed(self, turn: int, shown: Report, before, parts: dict[str, list]) -> None:
        if turn != self.turn:
            return
        self.shown, self.before, self.counting = shown, before, False
        self.show_head()
        self.show_parts(parts)
        self.show_side()
        self._drain_queue()

    # --- the keys -----------------------------------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key, text = event.key(), event.text()
        if text and text in "12345":
            self.pick_period(statsmodel.PERIODS[int(text) - 1])
        elif text in ("p", "P"):
            self.step_project(1 if text == "p" else -1)
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            step = 1 if key == Qt.Key.Key_Right else -1
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + step) % self.tabs.count())
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown, Qt.Key.Key_Home,
                     Qt.Key.Key_End):
            self.scroll_by(key)
        elif text == "x":
            self.export_stats()
        elif text == "r":
            self.write_report()
        elif text == "c":
            self.copy_report()
        elif text in ("u", "q"):
            self.reject()
        else:
            super().keyPressEvent(event)  # Esc: closed

    def scroll_by(self, key: Qt.Key) -> None:
        bar = self.scrolls[TABS[self.tabs.currentIndex()]].verticalScrollBar()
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
        self.writing = True
        self.tabs.setCurrentIndex(TABS.index("report"))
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
        target_report, _, project = self._report_target()
        if not project and not target_report.whole:
            text = statsmodel.report_text(self.report)
        else:
            entry = reports.latest_for(target_report.days, whole=target_report.whole, project=project)
            text = None if entry is None else entry["text"]
        if text is None:
            self.say(statsmodel.NO_REPORT)
            return
        QGuiApplication.clipboard().setText(text)
        self.say(statsmodel.COPIED)

