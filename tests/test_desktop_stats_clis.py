"""The stats window across CLIs (desktop/stats.py): BY CLI under the top projects, Antigravity's quota as rings of
its own with how old the read is, the CLI named on each limit. Offscreen; made-up parts and readings."""

import importlib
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

from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
from rich.table import Table
from rich.text import Text

from tabmancer import usage
from tabmancer.desktop import stats as S
from tabmancer.statstext import BarChart, Card, Kpi, Kpis, Trend

ACCENT = "#d97757"
FIRST = date(2026, 11, 19)
NOW = datetime(2026, 12, 2, 17, 0)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def texts(widget: QWidget) -> str:
    labels = ([widget] if isinstance(widget, QLabel) else []) + widget.findChildren(QLabel)
    return " | ".join(unescape(re.sub(r"<[^>]*>", "", label.text())).replace("\xa0", " ") for label in labels)


def column_of(widgets) -> QWidget:
    box = QWidget()
    column = QVBoxLayout(box)
    for widget in widgets:
        column.addWidget(widget)
    box.resize(1000, 700)
    return box


def overview(with_projects=True, with_cli=True) -> list:
    last = FIRST + timedelta(days=13)
    grid = Table.grid()
    for _ in range(3):
        grid.add_column()
    grid.add_row(Text("Busiest day"), Text("16.5M"), Text("Tue 01 Dec"))
    cards = [Card("EVERY DAY", [Text("tokens"), Trend([0, 2e6, 4e6], FIRST, last, ACCENT, dates=False),
                                Text("at work"), Trend([0.0, 2200.0, 3100.0], FIRST, last, ACCENT, rows=2)])]
    if with_projects:
        cards.append(Card("TOP PROJECTS", [BarChart("", [Text("site"), Text("parts")], [12e6, 4e6],
                                                    [("75%", "12M"), ("25%", "4M")]),
                                           Text("and 5 more: the Tokens tab has them")], half=True))
    if with_cli:
        cards.append(Card("BY CLI", [
            BarChart("", [Text("Claude Code"), Text("Antigravity"), Text("Codex")], [12e6, 3e6, 1e6],
                     [("75%", "12M", Text("9 sessions · 12h")), ("19%", "3M", Text("2 sessions · 1h 5m")),
                      ("6%", "1M", Text("1 session · 20m"))]),
            Text("The days from the history are not split by CLI: only sessions counted from their files "
                 "are here.")], half=True))
    cards.append(Card("MODELS", [BarChart("", [Text("opus-5-5")], [12e6], [("75%", "12M")])], half=True))
    return [Text("OVERVIEW · last 14 days"),
            Kpis([Kpi("TOKENS", "16", "million", "", ""), Kpi("AT WORK", "17", "hours", "", ""),
                  Kpi("SESSIONS", "12", "", "", ""), Kpi("PROJECTS", "2", "", "", "")]),
            cards[0], *cards[1:]]


def test_by_cli_sits_under_the_top_projects_with_all_its_figures_and_the_card_is_one(qapp):
    box = column_of(S.overview_widgets(overview(), ACCENT))
    shown = texts(box)
    for figure in ("TOP PROJECTS", "site", "and 5 more", "BY CLI", "Claude Code", "Antigravity", "Codex", "12M",
                   "75%", "9 sessions · 12h", "3M", "19%", "2 sessions · 1h 5m", "1 session · 20m", "6%",
                   "not split by CLI"):
        assert figure in shown, figure
    assert shown.index("TOP PROJECTS") < shown.index("BY CLI") < shown.index("MODELS")
    assert len(box.findChildren(S.Meter)) == 5  # a bar for each project and each CLI
    assert not box.grab().isNull()


def test_one_project_has_no_top_projects_but_its_clis_are_still_there(qapp):
    box = column_of(S.overview_widgets(overview(with_projects=False), ACCENT))
    shown = texts(box)
    assert "TOP PROJECTS" not in shown and "BY CLI" in shown and "Antigravity" in shown
    assert len(box.findChildren(S.Meter)) == 3


def test_without_a_by_cli_card_the_overview_is_as_it_was(qapp):
    box = column_of(S.overview_widgets(overview(with_cli=False), ACCENT))
    assert "BY CLI" not in texts(box) and len(box.findChildren(S.Meter)) == 2


def reading(label: str, percent: int, at: datetime, resets=None) -> usage.Reading:
    return usage.Reading(at, label, percent, resets)


def test_antigravitys_quota_is_rings_of_its_own_named_for_it_and_old_reads_say_so(qapp):
    told = NOW - timedelta(days=9)
    away = [reading("agy Gemini models 5h", 23, told - timedelta(days=1), told),
            reading("agy Gemini models 5h", 23, told, told + timedelta(hours=5)),
            reading("agy Gemini models week", 7, told, told + timedelta(days=7))]
    mine = [reading("session", 40, NOW, NOW + timedelta(hours=2)), reading("week", 20, NOW, NOW + timedelta(days=3))]
    box = column_of(S.limits_widgets(mine, ACCENT, NOW, agy_readings=away))
    shown = texts(box)
    assert [r.percent for r in box.findChildren(S.Ring)] == [40, 20, 23, 7]  # the newest read of agy's quota only
    for words in ("ANTIGRAVITY · how full its quota is", "Last read Mon 23 Nov 17:00", "Gemini models 5h",
                  "Gemini models week", "Antigravity", "read 9d ago", "Its reset time has passed", "Claude",
                  "PLAN LIMITS"):
        assert words in shown, words
    assert "agy " not in shown  # the label's prefix is not shown: Antigravity is the word
    assert len(box.findChildren(S.LimitHistory)) == 2 and "Antigravity · 7 days" not in shown  # no read in the week
    assert box.layout().count() == 8  # Claude's five (note, read, rings, HOW THEY FILLED, charts), Antigravity's three: no empty row
    assert shown.count("read 9d ago") == 2  # both rings of that read; Claude's current ones say nothing of age
    assert not box.grab().isNull()


def test_a_recent_antigravity_read_gives_no_age_and_a_forecast_where_it_has_a_pace(qapp):
    now = NOW
    away = [reading("agy Gemini models week", 10, now - timedelta(hours=5), now + timedelta(days=5)),
            reading("agy Gemini models week", 20, now - timedelta(minutes=30), now + timedelta(days=5))]
    shown = texts(column_of(S.limits_widgets([], ACCENT, now, agy_readings=away)))
    assert " ago" not in shown and "Readings come every five minutes" not in shown  # no Claude readings: no Claude part
    assert "PLAN LIMITS" in shown and "Antigravity" in shown and "At 2" in shown  # the pace of its two reads
    assert "Antigravity · 7 days" in shown  # its reads in the last week: charted


def test_with_no_claude_or_antigravity_readings_the_window_says_there_are_none(qapp):
    only = S.limits_widgets([], ACCENT, NOW, agy_readings=[])
    assert len(only) == 1 and "No readings yet" in texts(only[0])
    assert len(S.limits_widgets([], ACCENT, NOW)) == 1


def test_a_ring_with_two_lines_under_it_is_taller_than_one_with_a_line(qapp):
    from tabmancer.desktop import look, widgets

    ring = widgets.LimitRing()
    ring.set("Antigravity", 0.4, "40%", "Hydrogen\nleft · week", look.GREEN)
    assert ring.height() == 104 + 30 + 13 and not ring.grab().isNull()
    image = ring.grab().toImage()
    low = [y for y in range(104 + 22, 104 + 28) if any(image.pixel(x, y) != image.pixel(1, y) for x in range(8, 96))]
    assert low  # the second line is drawn below the first, not over it
    ring.set("Claude week", 0.4, "40%", "lifts Mon 10:00", look.GREEN)
    assert ring.height() == 104 + 30


def test_a_ring_of_a_full_quota_is_drawn_full_and_an_out_one_too(qapp):
    from tabmancer.desktop import look, widgets

    ring = widgets.LimitRing()
    ring.set("Antigravity", 1.0, "out", "Hydrogen\nout till 07:02", look.RED)
    assert ring.share == 1.0 and not ring.grab().isNull()


def test_a_ring_figure_shrinks_until_it_fits_inside_the_ring(qapp):
    from PySide6.QtGui import QFontMetricsF

    short, wide = S.ring_font("5%", 70), S.ring_font("100000%", 70)
    assert short.pointSizeF() == 17 and wide.pointSizeF() < 17
    assert QFontMetricsF(S.ring_font("100%", 70)).horizontalAdvance("100%") <= 70 or S.ring_font("100%", 70).pointSizeF() == 9
    assert S.ring_font("100000%", 1).pointSizeF() == 9  # never below the floor
    assert not S.Ring(100).grab().isNull()


def test_codexs_limits_are_named_by_their_window_with_codex_beside_them(qapp):
    mine = [reading("codex 5h", 18, NOW, NOW + timedelta(hours=2)), reading("session", 40, NOW, NOW + timedelta(hours=1))]
    box = column_of(S.limits_widgets(mine, ACCENT, NOW))
    shown = texts(box)
    assert "5h" in shown and "codex 5h" not in shown and shown.count("Codex") >= 2  # a ring and its history
    assert shown.count("Claude") == 1  # the session ring only: its history says '24 h' alone


def test_ring_and_limit_ring_100_percent_fit_inside_inner_diameter(qapp):
    from PySide6.QtGui import QFontMetricsF

    from tabmancer.desktop import look, widgets

    ring = S.Ring(100)
    inset = S.Ring.THICK / 2 + 1
    box_w = S.Ring.SIZE - 2 * inset
    inner_diameter = box_w - S.Ring.THICK
    room = inner_diameter * 0.86
    chosen = S.ring_font("100%", room)
    fm = QFontMetricsF(chosen)
    assert fm.horizontalAdvance("100%") <= inner_diameter
    assert fm.tightBoundingRect("100%").width() <= inner_diameter
    ring_img = ring.grab().toImage()
    assert not ring_img.isNull()
    # Center strip inside the inner diameter has painted "100%" pixels
    cx = ring.width() // 2
    cy = ring.height() // 2
    bg = ring_img.pixel(0, 0)
    assert any(ring_img.pixel(x, y) != bg for x in range(cx - 28, cx + 29) for y in range(cy - 8, cy + 9))

    limit_ring = widgets.LimitRing()
    limit_ring.set("Claude session", 1.0, "100%", "lifts 16:00", look.RED)
    limit_inner = (limit_ring.width() - 24) - 9
    fm_limit = QFontMetricsF(look.font(12, True))
    assert fm_limit.horizontalAdvance("100%") <= limit_inner
    assert fm_limit.tightBoundingRect("100%").width() <= limit_inner
    limit_img = limit_ring.grab().toImage()
    assert not limit_img.isNull()
    l_bg = limit_img.pixel(0, 0)
    l_cx = limit_ring.width() // 2
    l_cy = 6 + (limit_ring.width() - 24) // 2
    assert any(limit_img.pixel(x, y) != l_bg for x in range(l_cx - 24, l_cx + 25) for y in range(l_cy - 8, l_cy + 9))

    donut = S.Donut([100], S.shades(ACCENT), "100%")
    d_inset = S.Donut.THICK / 2 + 1
    d_inner = (S.Donut.SIZE - 2 * d_inset) - S.Donut.THICK
    d_font = S.ring_font("100%", d_inner * 0.86, size=13)
    d_fm = QFontMetricsF(d_font)
    assert d_fm.horizontalAdvance("100%") <= d_inner
    assert d_fm.tightBoundingRect("100%").width() <= d_inner
    donut_img = donut.grab().toImage()
    assert not donut_img.isNull()
    d_bg = donut_img.pixel(0, 0)
    d_cx, d_cy = donut.width() // 2, donut.height() // 2
    assert any(donut_img.pixel(x, y) != d_bg for x in range(d_cx - 22, d_cx + 23) for y in range(d_cy - 8, d_cy + 9))
