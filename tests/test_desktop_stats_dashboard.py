"""The stats window's pages of charts (desktop/stats.py): the plan limits as a ring each with how it filled, the
tokens, hours and tools without boxes, and the row of pages, project and period over them. Offscreen; made-up parts
and readings, every config folder in tmp. The first two pages have their own tests (test_desktop_stats_timeline.py,
test_desktop_statsspace.py)."""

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

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
from rich.text import Text

from tabmancer import history, stats, usage
from tabmancer import report as reports
from tabmancer.desktop import look
from tabmancer.desktop import stats as S
from tabmancer.statstext import BarChart, Card
from tabmancer.tokens import Report

look.fonts_for_offscreen()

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


def test_a_ring_is_the_colour_of_how_full_it_is_and_never_past_its_ends(qapp):
    for percent, colour in ((12, look.GREEN), (83, look.AMBER), (97, look.RED)):
        ring = S.Ring(percent)
        image = ring.grab().toImage()
        assert QColor(image.pixel(S.Ring.SIZE // 2, int(S.Ring.THICK / 2 + 1))).name() == colour  # the arc's start, at the top
    assert S.Ring(-5).percent == 0 and S.Ring(180).percent == 100
    assert not S.Ring(0).grab().isNull()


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
    for words in ("How full each limit is", "Last read Wed 17:00", "session", "week", "5h", "7d",
                  "Claude", "Codex", "resets Wed 19:00 (2h00m)", "How they filled", "24 h", "7 days"):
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
    assert [p.text() for p in dialog.pills] == ["7", "14", "30", "90", "All"]
    assert [p.isChecked() for p in dialog.pills] == [False, True, False, False, False]
    faked.clear()
    dialog.pills[2].click()
    for _ in range(4):
        dialog.worker.settle(20)
        qapp.processEvents()
    assert faked == [30, 60] and dialog.period == 30
    assert [p.isChecked() for p in dialog.pills] == [False, False, True, False, False]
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
    assert dialog.period == stats.ALL_TIME
    assert dialog.pills[4].isChecked() and dialog.pills[4].text() == "All"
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


def test_a_ring_is_filled_clockwise_from_the_top(qapp):
    image = S.Ring(25).grab().toImage()
    middle, edge = S.Ring.SIZE // 2, S.Ring.THICK // 2 + 1
    assert pixel(image, S.Ring.SIZE - edge, middle - 4) == look.GREEN  # a quarter: the top right
    assert pixel(image, edge, middle) == look.LIFTED  # not the left, the track
    assert pixel(S.Ring(1).grab().toImage(), middle + 3, edge) == look.GREEN  # one per cent shows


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
    assert all(card.width() < 300 for card in two.findChildren(S.QFrame, "part"))
    two.close()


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
    assert len(of(tok_box, S.TokenAnatomyBar)) == 2  # and the small kinds larger
    assert "Where the tokens go" in texts(tok_box) and "By model" in texts(tok_box)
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
    assert "Hours of the week" in texts(wk_box) and "a day you worked" in texts(wk_box)
    assert not wk_box.grab().isNull()

    tl_parts = statstext.tools_parts(rep, sess, ACCENT)
    tl_widgets = S.tools_widgets(tl_parts, ACCENT)
    assert tl_widgets is not None
    tl_box = QWidget()
    tl_col = QVBoxLayout(tl_box)
    for w in tl_widgets:
        tl_col.addWidget(w)
    tl_box.resize(1040, 760)
    assert "tool calls" in texts(tl_box) and "files edited most" in texts(tl_box) and "lines" in texts(tl_box)
    assert len(of(tl_box, S._DiffMeter)) >= 1
    assert not tl_box.grab().isNull()

    # Non-matching fallback shapes return None so callers fall back to widgets_for cleanly
    assert S.tokens_widgets([Text("other")], ACCENT) is None
    assert S.work_widgets([Text("other")], ACCENT) is None
    assert S.tools_widgets([Text("other")], ACCENT) is None


def test_a_project_has_a_bar_against_the_largest_and_a_long_name_is_cut(qapp):
    chart = BarChart("", [Text("a"), Text("b")], [12.0, 6.0], [("50%", "12M"), ("25%", "6M")])
    assert [(m.value, m.peak) for m in of(S.ranked(chart, ACCENT), S.Meter)] == [(12.0, 12.0), (6.0, 12.0)]
    long = "very-long-repository-name-that-would-otherwise-widen-half-cards"
    box = S.ranked(BarChart("", [Text(long)], [1.0], [("100%", "1M")]), ACCENT)
    assert any(e.text() == long for e in of(box, S.Elided))


def test_the_pointer_on_a_limits_history_says_its_reading(qapp):
    lim = S.LimitHistory([usage.Reading(NOW - timedelta(hours=1), "session", 42, None)], "session", NOW)
    lim.resize(300, 120)
    at = QPointF(150.0, 40.0)
    lim.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, at, lim.mapToGlobal(at), Qt.MouseButton.NoButton,
                                   Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
    assert lim._hover is not None and "session:" in lim.hover_tip(lim._hover)
    assert not lim.grab().isNull()
    lim.leaveEvent(QEvent(QEvent.Type.Leave))
    assert lim._hover is None


def test_the_head_says_the_project_and_that_it_is_counting(qapp, faked):
    dialog = opened(qapp, faked)
    assert dialog.project_btn.text() == "all projects" and not dialog.project_btn.property("on")
    dialog.projects, dialog.project, dialog.counting = [("c--work-shop", "shop")], "c--work-shop", True
    dialog.show_head()
    assert dialog.project_btn.text() == "shop" and dialog.project_btn.property("on")
    assert dialog.count_words.text() == "counting…"
    dialog.counting = False
    dialog.show_head()
    assert dialog.count_words.text() == ""
    dialog.close()


def test_the_accent_is_only_for_what_is_picked(qapp, faked):
    """He asked why it was so heavy on orange: the project and the period picked have it, nothing else."""
    dialog = opened(qapp, faked)
    rules = [rule.split("{")[0].strip() for rule in dialog.styleSheet().split("}") if ACCENT in rule]
    assert rules == ['QPushButton#word[on="true"]', "QPushButton#pill:checked"]
    made = S.widgets_for([Card("BY DAY", [BarChart("", [Text("a")], [1.0], [("1",)])])], S.NEUTRAL)
    assert not made[0].styleSheet() and "By day" in texts(made[0])  # a name over it, no box round it
    dialog.close()


def test_a_page_is_made_when_it_is_looked_at_and_the_limits_too(qapp, faked, monkeypatch):
    monkeypatch.setattr(usage, "chart_history", lambda days=7, now=None: readings())
    dialog = opened(qapp, faked)
    pages = [key for key, _ in S.PAGES]
    assert pages == ["timeline", "teams", "tokens", "work", "tools", "limits", "report"]
    assert all(scroll.widget() is None for scroll in dialog.scrolls.values())
    dialog.tabs.setCurrentIndex(pages.index("limits"))
    assert len(of(dialog.scrolls["limits"].widget(), S.Ring)) == 4
    assert dialog.scrolls["tokens"].widget() is None
    dialog._parts["tokens"] = [Text("tokens words")]  # not the page's shape: laid out as it comes
    dialog.tabs.setCurrentIndex(pages.index("tokens"))
    assert "tokens words" in texts(dialog.scrolls["tokens"].widget())
    dialog.close()


def test_the_head_and_the_footer_fit_the_smallest_window(qapp, faked):
    dialog = opened(qapp, faked)
    dialog.projects, dialog.project, dialog.counting = [("k", "a-project-with-a-rather-long-name-of-its-own")], "k", True
    dialog.show_head()
    dialog.resize(1040, 760)
    qapp.processEvents()
    assert dialog.width() == 1040 and dialog.minimumSizeHint().width() <= 1040
    bar, corner = dialog.tabs.tabBar(), dialog.tabs.cornerWidget()
    assert "…" in dialog.project_btn.text()
    assert bar.x() + bar.tabRect(bar.count() - 1).right() < corner.x()  # the pages' names and the picks side by side
    assert dialog.export_btn.y() > dialog.tabs.geometry().bottom()
    dialog.close()


def test_the_heads_words_give_way_where_they_have_no_room_and_come_back(qapp, faked):
    """Closer first, then shorter: on Linux the letters are wider. Nothing of the pages' names is lost."""
    dialog = opened(qapp, faked)
    dialog.projects, dialog.project, dialog.counting = [("k", "a-project-with-a-rather-long-name-of-its-own")], "k", True
    dialog.resize(2400, 760)
    dialog.show_head()
    qapp.processEvents()
    bar, corner = dialog.tabs.tabBar(), dialog.tabs.cornerWidget()

    def head() -> tuple:
        return dialog.project_btn.text(), dialog.count_words.text(), bar.sizeHint().width(), corner.sizeHint().width()

    def needs() -> int:
        return S.EDGE - 10 + bar.sizeHint().width() + S.HEAD_GAP + corner.sizeHint().width()

    def whole() -> bool:  # each word the room it asks for now, not what it had with the other margins (cut, or too wide)
        return all(word.width() == word.sizeHint().width() for word in corner.findChildren(S.Word) if word.isVisible())

    roomy, seen = head(), [needs()]
    assert roomy[1] == "counting…"
    for _ in S.HEAD_FITS[1:]:  # each time a pixel less than it takes
        dialog.setMinimumWidth(1)
        dialog.resize(needs() - 1, 760)
        qapp.processEvents()
        seen.append(needs())
        assert whole()
        assert bar.sizeHint().width() <= bar.width() and bar.x() + bar.tabRect(bar.count() - 1).right() < corner.x()
    assert seen == sorted(seen, reverse=True) and len(set(seen)) == len(S.HEAD_FITS)
    assert dialog.count_words.text() == "…" and dialog.project_btn.text().startswith("a-") and head() != roomy
    dialog.resize(2400, 760)
    qapp.processEvents()
    assert head() == roomy and whole()
    dialog.close()
