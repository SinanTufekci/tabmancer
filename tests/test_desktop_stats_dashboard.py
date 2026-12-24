"""The stats window's dashboard (desktop/stats.py, Sinan's pick B): the overview's big numbers beside one chart
of every day with the top projects, the rings and the records under it, the plan limits as a ring each with
how it filled, the period pills and the tab pills. Offscreen; made-up parts and readings, every config folder
in tmp. Nothing the old overview and limits showed may go: each figure is looked for in the widgets."""

import importlib
import math
import os
import re
from datetime import date, datetime, timedelta
from html import unescape

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget
from rich.table import Table
from rich.text import Text

from tabmancer import history, stats, statsmodel, usage
from tabmancer import report as reports
from tabmancer.desktop import look
from tabmancer.desktop import stats as S
from tabmancer.statstext import BarChart, Card, Kpi, Kpis, Trend
from tabmancer.tokens import Report

ACCENT = "#d97757"
FIRST = date(2026, 11, 19)
NOW = datetime(2026, 12, 2, 17, 0)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def faked(tmp_path, monkeypatch):
    for name in ("TABMANCER_CONFIG_DIR", "CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    asked: list = []
    monkeypatch.setattr(history, "collect",
                        lambda days=None: asked.append(days) or Report(date.today() - timedelta(days=(days or 60) - 1), days or 60))
    monkeypatch.setattr(usage, "chart_history", lambda days=7, now=None: [])
    monkeypatch.setattr(reports, "latest", lambda days: None)
    return asked


def texts(widget: QWidget) -> str:
    """Every label's words in the widget (itself too), the HTML taken off them."""
    labels = ([widget] if isinstance(widget, QLabel) else []) + widget.findChildren(QLabel)
    return " | ".join(unescape(re.sub(r"<[^>]*>", "", label.text())).replace(" ", " ") for label in labels)


def of(widget: QWidget, kind: type) -> list:
    return widget.findChildren(kind)


def parts() -> list:
    """The overview's parts as statstext lays them out, small and made up."""
    days = 14
    last = FIRST + timedelta(days=days - 1)
    grid = Table.grid()
    for column in range(3):
        grid.add_column()
    grid.add_row(Text("Busiest day"), Text("16.5M"), Text("Tue 01 Dec"))
    grid.add_row(Text("Longest session"), Text("3h 14m"), Text("mobile-app: Ask for notification permission at the right moment"))
    return [
        Text("OVERVIEW · last 14 days"),
        Kpis([Kpi("TOKENS", "68", "million", "▲ 23%", "95% read from cache"),
              Kpi("AT WORK", "17", "hours", "", "9 days, 1h 55m a day"),
              Kpi("SESSIONS", "14", "", "", "1h 19m on average"),
              Kpi("PROJECTS", "11", "", "", "most: mobile-app")]),
        Text("Nothing in the 14 days before to set these against."),
        Card("EVERY DAY", [Text("tokens"), Trend([0] * 5 + [2e6, 3e6, 4e6, 6e6, 1e6, 8e6, 12e6, 16e6, 12e6], FIRST, last, ACCENT, dates=False),
                           Text("at work"), Trend([0.0] * 5 + [2200.0, 3100.0, 3500.0, 3300.0, 2100.0, 7800.0, 11500.0, 14700.0, 14000.0],
                                                  FIRST, last, ACCENT, rows=2)]),
        Card("TOP PROJECTS", [BarChart("", [Text("mobile-app"), Text("docs-site")], [12.7e6, 12.1e6],
                                       [("19%", "12.7M", Text("▲ 5%")), ("18%", "12.1M", Text(""))]),
                              Text("and 5 more: the Tokens tab has them")], half=True),
        Card("MODELS", [BarChart("", [Text("opus-5-5"), Text("sonnet-5-5"), Text("haiku-5-5")], [59.5e6, 6.8e6, 1.6e6],
                                 [("88%", "59.5M"), ("10%", "6.8M"), ("2%", "1.6M")])], half=True),
        Card("WHERE THE TOKENS GO", [BarChart("", [Text("cache reads"), Text("output")], [64.2e6, 1.2e6],
                                              [("95%", "64.2M"), ("2%", "1.2M")]),
                                     Text("Each reply reads the whole conversation again.")], half=True),
        Card("RECORDS", [grid], half=True),
        Text("Some of those days come from Claude Code's own record."),
    ]


def test_the_overview_is_a_dashboard_and_every_figure_of_it_is_there(qapp):
    made = S.overview_widgets(parts(), ACCENT)
    assert made is not None
    box = QWidget()
    column = QVBoxLayout(box)
    for widget in made:
        column.addWidget(widget)
    box.resize(1000, 700)
    everything = texts(box)
    for figure in ("OVERVIEW", "TOKENS", "68", "million", "▲ 23%", "95% read from cache", "AT WORK", "17", "hours",
                   "9 days, 1h 55m a day", "SESSIONS", "14", "1h 19m on average", "PROJECTS", "11", "most: mobile-app",
                   "Nothing in the 14 days before", "EVERY DAY", "TOP PROJECTS", "mobile-app", "docs-site", "12.7M",
                   "19%", "▲ 5%", "12.1M", "18%", "and 5 more", "MODELS", "opus-5-5", "59.5M", "88%", "sonnet-5-5",
                   "haiku-5-5", "WHERE THE TOKENS GO", "cache reads", "64.2M", "95%", "output", "1.2M",
                   "Each reply reads the whole conversation again.", "RECORDS", "Busiest day", "16.5M", "Tue 01 Dec",
                   "Longest session", "3h 14m", "mobile-app: Ask for notification permission", "Some of those days"):
        assert figure in everything, figure
    assert len(of(box, S.KpiCard)) == 4 and len(of(box, S.DailyChart)) == 1
    assert len(of(box, S.Donut)) == 2 and len(of(box, S.Meter)) == 2  # models and the flow; a bar for each project
    chart = of(box, S.DailyChart)[0]
    assert chart.tokens.values[-1] == 12e6 and chart.work.values[-1] == 14000.0
    assert not box.grab().isNull()


def test_a_record_too_long_for_its_card_is_cut_and_whole_in_the_tooltip(qapp):
    made = S.overview_widgets(parts(), ACCENT)
    box = QWidget()
    column = QVBoxLayout(box)
    for widget in made:
        column.addWidget(widget)
    box.resize(1000, 700)
    box.show()
    qapp.processEvents()
    long = next(e for e in of(box, S.Elided) if e.text().startswith("mobile-app: Ask"))
    assert long.toolTip() == long.text() and long.width() < long.fontMetrics().horizontalAdvance(long.text())
    assert not long.grab().isNull()
    box.close()


def test_a_card_that_is_not_the_overviews_shape_stays_a_card_and_the_rest_is_kept(qapp):
    assert S.overview_widgets([Text("x"), Card("EVERY DAY", [])], ACCENT) is None  # no big numbers
    assert S.overview_widgets(parts()[:2], ACCENT) is None  # no daily chart
    odd = parts() + [Card("ODD ONE", [Text("kept all the same")])]
    box = QWidget()
    column = QVBoxLayout(box)
    for widget in S.overview_widgets(odd, ACCENT):
        column.addWidget(widget)
    assert "ODD ONE" in texts(box) and "kept all the same" in texts(box)
    one = [p for p in parts() if not (isinstance(p, Card) and p.title == "TOP PROJECTS")]  # one project: no top projects
    box = QWidget()
    column = QVBoxLayout(box)
    for widget in S.overview_widgets(one, ACCENT):
        column.addWidget(widget)
    assert "TOP PROJECTS" not in texts(box) and "RECORDS" in texts(box) and "MODELS" in texts(box)


def test_the_daily_chart_paints_with_the_latest_day_in_the_accent_and_any_number_of_days(qapp):
    chart = S.DailyChart(Trend([0, 5, 10], FIRST, FIRST + timedelta(days=2), ACCENT), Trend([0.0, 600.0, 1200.0], FIRST,
                                                                                         FIRST + timedelta(days=2), ACCENT), ACCENT)
    chart.resize(400, 260)
    image = chart.grab().toImage()
    area = chart.plot()
    each = area.width() / 3
    x, y = int(area.left() + 2.5 * each), int(area.bottom() - 4)
    assert QColor(image.pixel(x, y)).name() == ACCENT  # the last day's bar, in the accent
    assert QColor(image.pixel(int(area.left() + 1.5 * each), y)).name() != ACCENT  # the one before it, a shade down
    for values in ([], [0, 0, 0], [5], list(range(1, 400))):
        wide = S.DailyChart(Trend(values, FIRST, FIRST + timedelta(days=max(0, len(values) - 1)), ACCENT),
                            Trend([float(v) for v in values], FIRST, FIRST + timedelta(days=max(0, len(values) - 1)), ACCENT),
                            ACCENT)
        wide.resize(500, 260)
        assert not wide.grab().isNull()
    assert S.date_shape(FIRST, FIRST + timedelta(days=13)) == "%a %d %b"
    assert S.date_shape(FIRST, FIRST + timedelta(days=181)) == "%d %b %Y"
    assert S.date_shape(date(2026, 12, 20), date(2027, 1, 2)) == "%d %b %Y"  # another year


def test_a_ring_is_the_colour_of_how_full_it_is_and_never_past_its_ends(qapp):
    for percent, colour in ((12, look.GREEN), (83, look.AMBER), (97, look.RED)):
        ring = S.Ring(percent)
        image = ring.grab().toImage()
        assert QColor(image.pixel(S.Ring.SIZE // 2, int(S.Ring.THICK / 2 + 1))).name() == colour  # the arc's start, at the top
    assert S.Ring(-5).percent == 0 and S.Ring(180).percent == 100
    assert not S.Ring(0).grab().isNull()


def test_a_donut_gives_every_part_a_slice_and_shows_an_empty_whole_as_a_track(qapp):
    donut = S.Donut([88, 10, 2], S.shades(ACCENT), "88%")
    assert not donut.grab().isNull() and S.shades(ACCENT)[0] == ACCENT
    image = donut.grab().toImage()
    top = QColor(image.pixel(S.Donut.SIZE // 2 + 6, 7)).name()  # just after the start, going round: the first part
    assert top == ACCENT
    empty = S.Donut([0, 0], S.shades(ACCENT), "")
    track = QColor(empty.grab().toImage().pixel(S.Donut.SIZE // 2, 7)).name()
    assert track == look.LIFTED


def test_a_meter_is_as_long_as_its_value_against_the_largest(qapp):
    half = S.Meter(5, 10, ACCENT)
    half.resize(200, half.height())
    image = half.grab().toImage()
    y = half.height() // 2
    assert QColor(image.pixel(50, y)).name() == ACCENT and QColor(image.pixel(150, y)).name() == look.LIFTED
    nothing = S.Meter(0, 10, ACCENT)
    nothing.resize(200, nothing.height())
    assert QColor(nothing.grab().toImage().pixel(10, nothing.height() // 2)).name() == look.LIFTED


def reading(label: str, percent: int, minutes_ago: int = 0, resets=None) -> usage.Reading:
    return usage.Reading(NOW - timedelta(minutes=minutes_ago), label, percent, resets or NOW + timedelta(hours=2))


def readings() -> list[usage.Reading]:
    out = []
    for label, base, step in (("session", 10, 1.0), ("week", 50, 0.2), ("codex 5h", 4, 0.3), ("codex 7d", 8, 0.05)):
        for n in range(48, -1, -1):
            out.append(reading(label, min(100, int(base + step * (48 - n))), n * 5))
    return out


def test_every_limit_is_a_ring_with_how_it_filled_and_codex_is_one_too(qapp):
    box = QWidget()
    column = QVBoxLayout(box)
    for widget in S.limits_widgets(readings(), ACCENT, NOW):
        column.addWidget(widget)
    box.resize(1000, 700)
    shown = texts(box)
    assert [r.percent for r in of(box, S.Ring)] == [58, 59, 18, 10]  # session 10+48, week 50+9, codex 5h 4+14, 7d 8+2
    assert len(of(box, S.LimitHistory)) == 4
    for words in ("PLAN LIMITS", "how they filled", "Last read Wed 17:00", "session", "week", "5h", "7d",
                  "Claude", "Codex", "resets Wed 19:00 (2h00m)", "HOW THEY FILLED", "24 h", "7 days"):
        assert words in shown, words
    assert shown.count("Codex") == 4 and shown.count("Claude") == 2  # a ring and its history each; Claude as is
    assert not box.grab().isNull()


def test_a_limit_that_is_not_in_the_latest_reading_is_not_a_ring_and_none_at_all_says_so(qapp):
    old = [reading("session", 40, 90), reading("week", 30, 90), reading("session", 41, 5)]  # the week is missing now
    box = QWidget()
    column = QVBoxLayout(box)
    for widget in S.limits_widgets(old, ACCENT, NOW):
        column.addWidget(widget)
    assert [r.percent for r in of(box, S.Ring)] == [41] and len(of(box, S.LimitHistory)) == 1
    nothing = S.limits_widgets([], ACCENT, NOW)
    assert len(nothing) == 1 and "No readings yet" in texts(nothing[0])


def test_a_limit_history_is_the_highest_reading_of_each_slice_of_its_window(qapp):
    # a session is charted over a day, a week over seven: 84 slices of that
    session = S.LimitHistory([reading("session", 30, 1)], "session", NOW)
    assert session.start == NOW - timedelta(hours=24) and session.slices[-1] == 30 and session.slices[:-1] == [None] * 83
    week = S.LimitHistory([reading("week", 70, 10)], "week", NOW)
    assert week.start == NOW - timedelta(days=7) and 70 in week.slices
    five = S.LimitHistory([reading("codex 5h", 20, 1)], "codex 5h", NOW)
    assert five.start == NOW - timedelta(hours=24)  # Codex's 5 h window is charted over a day, as the session
    seven = S.LimitHistory([reading("codex 7d", 20, 1)], "codex 7d", NOW)
    assert seven.start == NOW - timedelta(days=7)
    for widget in (session, week):
        widget.resize(300, 130)
        assert not widget.grab().isNull()


def opened(qapp, faked) -> S.StatsDialog:
    dialog = S.StatsDialog(None, Report(date.today() - timedelta(days=13), 14), {}, ACCENT)
    dialog.show()
    for _ in range(4):
        dialog.worker.settle(20)
        qapp.processEvents()
    return dialog


def test_the_period_pills_show_the_period_and_a_click_counts_another(qapp, faked):
    dialog = opened(qapp, faked)
    assert [p.text() for p in dialog.pills] == ["7d", "14d", "30d", "90d", "All"]
    assert [p.isChecked() for p in dialog.pills] == [False, True, False, False, False]
    faked.clear()
    dialog.pills[2].click()
    for _ in range(4):
        dialog.worker.settle(20)
        qapp.processEvents()
    assert faked == [30, 60] and dialog.period == 30
    assert [p.isChecked() for p in dialog.pills] == [False, False, True, False, False]
    assert "last 30 days" in dialog.head.text()
    faked.clear()
    dialog.pills[2].click()  # the period shown: not counted again, and still marked
    qapp.processEvents()
    assert faked == [] and dialog.pills[2].isChecked()
    dialog.counting = True  # while it counts, a click changes nothing
    dialog.pills[0].click()
    assert faked == [] and dialog.period == 30 and not dialog.pills[0].isChecked() and dialog.pills[2].isChecked()
    dialog.counting = False
    dialog.pills[4].click()
    for _ in range(4):
        dialog.worker.settle(20)
        qapp.processEvents()
    assert dialog.period == stats.ALL_TIME and "all time" in dialog.head.text() and "last all" not in dialog.head.text()
    assert dialog.pills[4].isChecked() and dialog.pills[4].text() == "All"
    dialog.close()


def test_the_window_counts_with_the_split_by_cli_on(qapp, faked, monkeypatch):
    asked = []
    real = statsmodel.recount
    monkeypatch.setattr(statsmodel, "recount", lambda *args: asked.append(args[-1]) or real(*args))
    dialog = opened(qapp, faked)
    dialog.pills[2].click()
    for _ in range(4):
        dialog.worker.settle(20)
        qapp.processEvents()
    assert asked and set(asked) == {True}
    dialog.close()


def test_the_head_says_the_period_the_project_and_that_it_is_counting(qapp, faked):
    dialog = opened(qapp, faked)
    assert "Stats" in dialog.head.text() and "last 14 days" in dialog.head.text() and "all projects" in dialog.head.text()
    dialog.projects = [("c--work-shop", "shop")]
    dialog.project = "c--work-shop"
    dialog.counting = True
    dialog.show_head()
    assert "project shop" in dialog.head.text() and "all projects" not in dialog.head.text() and "counting…" in dialog.head.text()
    dialog.counting = False
    dialog.show_head()
    assert "counting" not in dialog.head.text()
    assert all(isinstance(p, QPushButton) for p in dialog.pills)
    dialog.close()


def test_the_dashboard_fills_the_overview_and_the_limits_tab_of_the_dialog(qapp, faked, monkeypatch):
    monkeypatch.setattr(usage, "chart_history", lambda days=7, now=None: readings())
    dialog = opened(qapp, faked)
    dialog.show_parts({"overview": parts()})
    assert of(dialog.scrolls["overview"].widget(), S.DailyChart) and of(dialog.scrolls["overview"].widget(), S.Donut)
    dialog.show_side()
    assert len(of(dialog.scrolls["limits"].widget(), S.Ring)) == 4
    dialog.show_parts({"overview": [Text("nothing here")], "tokens": [Text("tokens words")]})  # not the overview's shape: cards as before
    assert not of(dialog.scrolls["overview"].widget(), S.DailyChart)
    assert "nothing here" in texts(dialog.scrolls["overview"].widget())
    dialog.close()


# --- the painted details, one pixel at a time ----------------------------------------------------------------

def shot(widget: QWidget, wide: int, high: int):
    widget.resize(wide, high)
    return widget.grab().toImage()


def pixel(image, x: float, y: float) -> str:
    return QColor(image.pixel(int(x), int(y))).name()


def near(found: str, wanted: str, by: int = 8) -> bool:
    """A colour as drawn, the edge of a stroke a shade off."""
    return all(abs(int(found[at:at + 2], 16) - int(wanted[at:at + 2], 16)) <= by for at in (1, 3, 5))


def daily(values: list, worked: list, wide: int = 400, high: int = 260) -> tuple[S.DailyChart, object]:
    last = FIRST + timedelta(days=max(0, len(values) - 1))
    chart = S.DailyChart(Trend(values, FIRST, last, ACCENT), Trend(worked, FIRST, last, ACCENT), ACCENT)
    return chart, shot(chart, wide, high)


def test_the_daily_chart_keeps_a_gap_between_bars_and_the_tallest_fills_the_plot(qapp):
    chart, image = daily([0, 5, 10], [0.0, 600.0, 1200.0])
    area, each = chart.plot(), chart.plot().width() / 3
    low = area.bottom() - 4
    assert pixel(image, area.left() + 1.5 * each, low) != pixel(image, area.left() + 2 * each, low)  # a gap, then a bar
    assert pixel(image, area.left() + 2 * each, low) == pixel(image, 2, low)  # the gap is the ground
    assert pixel(image, area.left() + 2.5 * each - 12, area.top() + 4) == ACCENT  # the tallest reaches the top
    assert pixel(image, area.left() + 1.5 * each - 12, area.top() + 6) == pixel(image, 2, low)  # half as much: not that high
    assert pixel(image, area.left() + 1.5 * each - 12, area.bottom() - area.height() * 0.5 + 6) != pixel(image, 2, low)
    # a day with next to nothing is still a bar of 3 px, a day of nothing a thin stub of the tile colour
    chart, image = daily([1, 1000, 0], [0.0, 0.0, 0.0])
    area, each = chart.plot(), chart.plot().width() / 3
    assert pixel(image, area.left() + 0.5 * each, area.bottom() - 2) != pixel(image, 2, low)
    assert pixel(image, area.left() + 0.5 * each, area.bottom() - 5) == pixel(image, 2, low)
    assert pixel(image, area.left() + 2.5 * each, area.bottom() - 1) == S.TILE_NONE


def test_the_daily_chart_names_the_weekday_under_a_bar_wide_enough_for_one(qapp):
    def lettered(days: int, wide: int) -> bool:
        chart, image = daily([5] * days, [0.0] * days, wide)
        area = chart.plot()
        return any(pixel(image, x, y) != pixel(image, 2, y)
                   for x in range(int(area.left()), int(area.right())) for y in range(int(area.bottom()) + 4, int(area.bottom()) + 16))

    assert lettered(3, 400) and lettered(14, 800)
    assert not lettered(30, 500)  # 13 px a bar: no room


def test_the_time_at_work_is_a_line_over_the_bars_with_a_dot_on_each_day(qapp):
    chart, image = daily([0, 5, 10], [0.0, 600.0, 1200.0])
    area, each = chart.plot(), chart.plot().width() / 3
    top = (area.left() + 2.5 * each, area.top())  # the busiest day, at the top of the time scale
    assert near(pixel(image, *top), look.BLUE)
    assert near(pixel(image, top[0] + 2, top[1]), look.BLUE)  # the dot is wider than the line
    middle = (area.left() + 1.5 * each, area.bottom() - area.height() / 2)  # half the time: half the way up
    assert near(pixel(image, *middle), look.BLUE)
    chart, image = daily([5] * 40, [float(n) for n in range(1, 41)], 800)  # past a month: a line only
    area, each = chart.plot(), chart.plot().width() / 40
    end = (area.left() + 39.5 * each, area.top())
    assert near(pixel(image, *end), look.BLUE) and not near(pixel(image, end[0] + 2, end[1]), look.BLUE)


def test_a_long_span_is_written_with_its_year_and_a_short_one_without(qapp):
    assert S.date_shape(date(2026, 1, 1), date(2026, 6, 30)) == "%a %d %b"  # 180 days
    assert S.date_shape(date(2026, 1, 1), date(2026, 7, 1)) == "%d %b %Y"  # 181


def test_a_ring_is_filled_clockwise_from_the_top(qapp):
    image = S.Ring(25).grab().toImage()
    middle, edge = S.Ring.SIZE // 2, S.Ring.THICK // 2 + 1
    assert pixel(image, S.Ring.SIZE - edge, middle - 4) == look.GREEN  # a quarter: the top right
    assert pixel(image, edge, middle) == look.LIFTED  # not the left, the track
    assert pixel(S.Ring(1).grab().toImage(), middle + 3, edge) == look.GREEN  # one per cent shows


def test_a_donuts_slices_are_degrees_of_the_circle_and_a_sliver_still_shows(qapp):
    assert S.slice_spans([50, 25, 25]) == [(0, 180.0), (1, 90.0), (2, 90.0)]
    assert S.slice_spans([1000, 1, 0, 1000]) == [(0, pytest.approx(179.0, abs=0.1)), (1, 2.0), (3, pytest.approx(179.0, abs=0.1))]
    assert S.slice_spans([0, 0]) == [] and S.slice_spans([]) == []
    image = S.Donut([25, 25, 50], ["#ff0000", "#00ff00", "#0000ff"], "").grab().toImage()
    middle, radius = S.Donut.SIZE / 2, (S.Donut.SIZE - 2 * (S.Donut.THICK / 2 + 1)) / 2
    for degrees, colour in ((45, "#ff0000"), (-45, "#00ff00"), (180, "#0000ff")):
        x = middle + radius * math.cos(math.radians(degrees))
        y = middle - radius * math.sin(math.radians(degrees))
        assert pixel(image, x, y) == colour, degrees  # each slice in its own colour, round from the top


def test_a_meter_with_nothing_in_it_shows_only_its_track(qapp):
    nothing = S.Meter(0, 10, ACCENT)
    nothing.resize(200, nothing.height())
    assert pixel(nothing.grab().toImage(), 3, nothing.height() // 2) == look.LIFTED


def test_a_limits_history_bars_are_as_high_as_the_reading_and_the_colour_of_how_full(qapp):
    full = S.LimitHistory([reading("session", 100, 1)], "session", NOW)
    image = shot(full, 300, 130)
    last = 300 - 300 / 84 / 2
    assert pixel(image, last, 3) == look.RED  # a full limit reaches the top
    assert pixel(image, last, 60) == look.RED
    half = S.LimitHistory([reading("session", 50, 1)], "session", NOW)
    image = shot(half, 300, 130)
    assert pixel(image, last, 110 - 55 - 4) != look.GREEN and pixel(image, last, 110 - 55 + 4) == look.GREEN
    none = S.LimitHistory([reading("session", 0, 1)], "session", NOW)
    assert pixel(shot(none, 300, 130), last, 109) == look.GREEN  # 0 % is a sliver, not nothing


def test_words_too_long_for_their_card_end_in_an_ellipsis(qapp):
    line = S.Elided("mobile-app: Ask for notification permission at the right moment", look.DIM)
    line.resize(120, line.height())
    assert line.shown().endswith("…") and len(line.shown()) < len(line.text())
    line.resize(900, line.height())
    assert line.shown() == line.text()


def test_a_rows_figures_read_how_much_then_its_share_then_the_change(qapp):
    assert S.says((Text("19%"), Text("12.7M"), Text("▲ 5%"))) == "12.7M  19%  ▲ 5%"
    assert S.says((Text("88%"), Text("59.5M"))) == "59.5M  88%" and S.says((Text("1%"),)) == "1%" and S.says(()) == ""


def test_each_project_bar_is_against_the_largest_and_the_records_are_ruled_between(qapp):
    chart = BarChart("", [Text("a"), Text("b")], [12.0, 6.0], [("50%", "12M"), ("25%", "6M")])
    meters = of(S.ranked(chart, ACCENT), S.Meter)
    assert [(m.value, m.peak) for m in meters] == [(12.0, 12.0), (6.0, 12.0)]
    grid = Table.grid()
    for _ in range(3):
        grid.add_column()
    for row in range(3):
        grid.add_row(Text(f"what {row}"), Text(f"{row}"), Text(""))
    box = S.records_list(grid)
    rules = [f for f in of(box, S.QFrame) if f.minimumHeight() == 1]
    assert len(rules) == 2  # between three records, not after the last


def test_the_overview_is_only_for_the_big_numbers_with_exactly_two_daily_series(qapp):
    base = parts()
    every = next(p for p in base if isinstance(p, Card) and p.title == "EVERY DAY")
    trend = next(item for item in every.body if isinstance(item, Trend))
    one = [Card("EVERY DAY", [trend]) if p is every else p for p in base]
    three = [Card("EVERY DAY", [*every.body, trend]) if p is every else p for p in base]
    assert S.overview_widgets(one, ACCENT) is None and S.overview_widgets(three, ACCENT) is None
    assert S.overview_widgets([p for p in base if not isinstance(p, Kpis)], ACCENT) is None
    assert S.overview_widgets([p for p in base if p is not every], ACCENT) is None


def test_the_big_numbers_sit_two_by_two(qapp):
    made = S.overview_widgets(parts(), ACCENT)
    box = QWidget()
    column = QVBoxLayout(box)
    for widget in made:
        column.addWidget(widget)
    places = []
    for one in of(box, S.KpiCard):
        layout = one.parentWidget().layout()
        row, col, _, _ = layout.getItemPosition(layout.indexOf(one))
        places.append((row, col))
    assert places == [(0, 0), (0, 1), (1, 0), (1, 1)]


def test_a_limit_card_says_how_it_is_filling_and_few_cards_do_not_stretch_over_the_row(qapp):
    box = QWidget()
    column = QVBoxLayout(box)
    for widget in S.limits_widgets(readings(), ACCENT, NOW):
        column.addWidget(widget)
    assert "an hour" in texts(box)  # the forecast of the readings, not "not enough readings"
    two = S.cards_row([S.limit_card(r, readings(), NOW) for r in readings()[-2:]])
    two.resize(1000, 400)
    two.show()
    qapp.processEvents()
    assert all(card.width() < 300 for card in two.findChildren(S.QFrame, "card"))
    two.close()


def test_a_ring_card_has_its_first_share_in_the_middle_and_a_rule_only_between_two_rings(qapp):
    models = next(p for p in parts() if isinstance(p, Card) and p.title == "MODELS")
    flow = next(p for p in parts() if isinstance(p, Card) and p.title == "WHERE THE TOKENS GO")
    donut = of(S.donut_part(models.body[0], ACCENT), S.Donut)[0]
    assert donut.centre == "88%" and donut.values == [59.5e6, 6.8e6, 1.6e6]

    def rules(card) -> int:
        return len([f for f in of(card, S.QFrame) if f.minimumHeight() == 1 or f.maximumHeight() == 1])

    assert rules(S.donut_card(models, flow, ACCENT)) == 1 and rules(S.donut_card(models, None, ACCENT)) == 0
    assert S.donut_card(None, None, ACCENT) is None


def test_a_full_limit_card_says_it_is_full_and_one_past_its_reset_says_so(qapp):
    full = [reading("week", 100, 0, NOW + timedelta(days=2, hours=5))]
    shown = texts(S.limit_card(full[0], full, NOW))
    assert "Full: it resets Fri 22:00 (2d)." in shown and "reaches about" not in shown and "resets Fri 22:00 (2d)" in shown
    past = [reading("session", 58, 0, NOW - timedelta(minutes=20))]
    shown = texts(S.limit_card(past[0], past, NOW))
    assert "was due to reset Wed 16:40" in shown and "next reading shows where it stands" in shown
    fresh = [reading("session", 0, 0, NOW + timedelta(hours=5))]
    assert "Nothing used yet." in texts(S.limit_card(fresh[0], fresh, NOW))
    stale = [reading("session", 30, 0, None)]
    assert "Not enough readings" in texts(S.limit_card(stale[0], stale, NOW))


def test_donut_slices_never_exceed_full_circle_and_long_names_elide(qapp):
    spans = S.slice_spans([99.5, 0.2, 0.15, 0.15])
    assert abs(sum(deg for _, deg in spans) - 360.0) < 1e-6 and all(deg >= 2.0 for _, deg in spans)

    long_proj = "very-long-repository-name-that-would-otherwise-widen-half-cards"
    r_widget = S.ranked(BarChart("", [Text(long_proj)], [10.0], [("100%", "10M")]), ACCENT)
    d_widget = S.donut_part(BarChart("", [Text(long_proj)], [10.0], [("100%", "10M")]), ACCENT)
    assert any(e.text() == long_proj for e in of(r_widget, S.Elided))
    assert any(e.text() == long_proj for e in of(d_widget, S.Elided))


def test_charts_track_hover_crosshairs_and_overview_shows_cache_efficiency_and_sparklines(qapp):
    # DailyChart hover crosshair & tooltip
    daily = S.DailyChart(
        Trend([1000, 5000, 10000], FIRST, FIRST + timedelta(days=2), ACCENT),
        Trend([60.0, 600.0, 1800.0], FIRST, FIRST + timedelta(days=2), ACCENT),
        ACCENT,
    )
    daily.resize(400, 240)
    assert daily.hasMouseTracking()
    area = daily.plot()
    mid_pt = QPointF(area.left() + area.width() * 0.5, area.center().y())
    ev = QMouseEvent(QEvent.Type.MouseMove, mid_pt, daily.mapToGlobal(mid_pt), Qt.MouseButton.NoButton,
                     Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    daily.mouseMoveEvent(ev)
    assert daily._hover == 1
    tip = daily.hover_tip(1)
    assert "Tokens: 5k" in tip and "At work: 10m" in tip
    assert not daily.grab().isNull()
    daily.leaveEvent(QEvent(QEvent.Type.Leave))
    assert daily._hover is None

    # LimitHistory hover crosshair & tooltip
    lim = S.LimitHistory([usage.Reading(NOW - timedelta(hours=1), "session", 42, None)], "session", NOW)
    lim.resize(300, 120)
    assert lim.hasMouseTracking()
    lim_pt = QPointF(150.0, 40.0)
    lim.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, lim_pt, lim.mapToGlobal(lim_pt), Qt.MouseButton.NoButton,
                                   Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    assert lim._hover is not None
    assert "session:" in lim.hover_tip(lim._hover)
    assert not lim.grab().isNull()
    lim.leaveEvent(QEvent(QEvent.Type.Leave))
    assert lim._hover is None

    # Overview CachePill + Sparkline widgets without changing KpiCard (4) or Meter (2) counts
    made = S.overview_widgets(parts(), ACCENT)
    box = QWidget()
    col = QVBoxLayout(box)
    for w in made:
        col.addWidget(w)
    assert len(of(box, S.KpiCard)) == 4 and len(of(box, S.Meter)) == 2
    assert len(of(box, S.CachePill)) == 1 and "Input from cache" in texts(of(box, S.CachePill)[0])
    assert len(of(box, S.Sparkline)) == 2
    assert not box.grab().isNull()
    assert S._cache_efficiency(Card("WHERE THE TOKENS GO", [
        BarChart("", [Text("cache reads"), Text("fresh input")], [95.0, 5.0], [("95%", "95"), ("5%", "5")])
    ])) == (95, 95.0)


def flow(**kinds: float) -> Card:
    names = [kind.replace("_", " ") for kind in kinds]
    return Card("WHERE THE TOKENS GO", [
        BarChart("", [Text(name) for name in names], list(kinds.values()), [("", "") for _ in names])])


def test_the_cache_pill_counts_what_was_written_into_the_cache_as_input():
    assert S._cache_efficiency(flow(cache_reads=64.2, cache_writes=2.5, fresh_input=0.0015)) == (96, 64.2)
    assert S._cache_efficiency(flow(cache_reads=9999.0, cache_writes=1.0))[0] == 99  # never 100% while some was not
    assert S._cache_efficiency(flow(cache_reads=10.0))[0] == 100
    assert S._cache_efficiency(flow(cache_reads=0.0, cache_writes=5.0)) is None


def test_stats_dialog_look2_cohesion_header_tabs_cards_and_footer(qapp, faked):
    dialog = S.StatsDialog(None, Report(date.today() - timedelta(days=13), 14), {}, ACCENT)
    dialog.show()
    qapp.processEvents()
    strip = dialog.findChild(QFrame, "period-strip")
    assert strip is not None
    # Project filter pill sits beside the segmented period strip in the unified top bar
    assert dialog.project_btn.objectName() == "filter-pill"
    assert abs(dialog.project_btn.y() - strip.y()) <= 4
    assert dialog.project_btn.geometry().right() < strip.geometry().left()
    # Hairline card & tab grammar without borderless flat cards
    css = dialog.styleSheet()
    assert f"QFrame#card {{ background:{look.CARD}; border:1px solid {look.LINE};" in css
    assert f"border-bottom:2px solid {ACCENT};" in css
    assert "#000000" not in css
    # Hairline footer places action buttons below the tabs
    assert dialog.findChild(QFrame, "hairline") is not None
    assert dialog.export_btn.y() > dialog.tabs.geometry().bottom()
    assert dialog.minimumSizeHint().width() <= dialog.width()
    for _ in range(4):
        dialog.worker.settle(20)
        qapp.processEvents()
    dialog.close()


def test_tokens_work_and_tools_tabs_build_modern_dashboard_layouts(qapp):
    from tabmancer import statstext
    from tabmancer.sessions import Session, Status
    from tabmancer.tokens import Event, Tokens

    last = FIRST + timedelta(days=13)
    rep = Report(FIRST, 14)
    day_ord = last.toordinal()
    use = Tokens(cache_read=7_000_000, cache_write=200_000, input=50_000, output=280_000)
    rep.cells[("s1", day_ord)] = use
    rep.models["claude-opus-5-5"] = use
    rep.folders["s1"] = "C:/work/demo-app"
    rep.clis["s1"] = "claude"
    base_ts = int(datetime.combine(last, datetime.min.time()).timestamp()) + 13 * 3600
    rep.events = [
        Event("s1", base_ts + i * 120, "claude-opus-5-5", Tokens(cache_read=1_000_000, output=40_000),
              ["Bash", "Read", "Edit", "WebSearch", "mcp__kicad__route"], ["src/app.py", "README.md"])
        for i in range(6)
    ]
    sess = {
        "s1": Session(
            session_id="s1", path=None, cwd="C:/work/demo-app", status=Status.DONE,
            last_active=datetime.combine(last, datetime.min.time()) + timedelta(hours=13, minutes=12),
            title="Build modern stats dashboard", lines_added=240, lines_removed=45,
        )
    }

    tok_parts = statstext.tokens_parts(rep, sess, ACCENT)
    tok_widgets = S.tokens_widgets(tok_parts, ACCENT)
    assert tok_widgets is not None
    tok_box = QWidget()
    tok_col = QVBoxLayout(tok_box)
    for w in tok_widgets:
        tok_col.addWidget(w)
    tok_box.resize(1040, 760)
    assert len(of(tok_box, S.TokenAnatomyBar)) == 1
    assert "TOKEN ANATOMY" in texts(tok_box) and "BY MODEL" in texts(tok_box)
    assert not tok_box.grab().isNull()

    wk_parts = statstext.work_parts(rep, sess, ACCENT)
    wk_widgets = S.work_widgets(wk_parts, ACCENT)
    assert wk_widgets is not None
    wk_box = QWidget()
    wk_col = QVBoxLayout(wk_box)
    for w in wk_widgets:
        wk_col.addWidget(w)
    wk_box.resize(1040, 760)
    grid = of(wk_box, S.WeekGrid)[0]
    assert grid.hasMouseTracking()
    assert f"{S.WEEKDAYS[last.weekday()]} 13:00" in grid.hover_tip(last.weekday(), 13)
    assert "HOURS OF THE WEEK" in texts(wk_box) and "DAILY PACE" in texts(wk_box)
    assert not wk_box.grab().isNull()

    tl_parts = statstext.tools_parts(rep, sess, ACCENT)
    tl_widgets = S.tools_widgets(tl_parts, ACCENT)
    assert tl_widgets is not None
    tl_box = QWidget()
    tl_col = QVBoxLayout(tl_box)
    for w in tl_widgets:
        tl_col.addWidget(w)
    tl_box.resize(1040, 760)
    assert "TOOL CALLS" in texts(tl_box) and "FILES EDITED MOST" in texts(tl_box) and "LINES CHANGED" in texts(tl_box)
    assert len(of(tl_box, S._DiffMeter)) >= 1
    assert not tl_box.grab().isNull()

    # Non-matching fallback shapes return None so callers fall back to widgets_for cleanly
    assert S.tokens_widgets([Text("other")], ACCENT) is None
    assert S.work_widgets([Text("other")], ACCENT) is None
    assert S.tools_widgets([Text("other")], ACCENT) is None
