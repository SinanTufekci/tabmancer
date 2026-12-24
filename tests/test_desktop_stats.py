"""u in the window (desktop/stats.py): the stats dialog shows what it was given, counts the period again off the
window's thread and shows that; 1-5, p, the arrows, x, r, c and u as the terminal's stats screen has them, its
words statsmodel.py's. Offscreen, over empty made-up reports; the history, the limits, the files and the report
writer faked, every config folder in tmp. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
import time
from datetime import date, timedelta
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

import statsworld
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel
from rich.style import Style
from rich.text import Text

from tabmancer import history, stats, statsmodel, teams, usage
from tabmancer import report as reports
from tabmancer.desktop import stats as S
from tabmancer.statstext import BarChart, WeekChart
from tabmancer.tokens import Report

ACCENT = "#d97757"
PAGES = [key for key, _ in S.PAGES]


def empty(days: int) -> Report:
    return Report(date.today() - timedelta(days=days - 1), days)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def faked(tmp_path, monkeypatch):
    """Every config folder in tmp; the kept days, the limits and the latest report faked. asked: the days
    history.collect was asked for."""
    for name in ("TABMANCER_CONFIG_DIR", "CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    asked: list = []
    monkeypatch.setattr(history, "collect", lambda days=None: asked.append(days) or empty(days or 60))
    monkeypatch.setattr(usage, "chart_history", lambda days=7, now=None: [])
    monkeypatch.setattr(reports, "latest", lambda days: None)
    return asked


def settle(qapp, dialog) -> None:
    for _ in range(4):
        dialog.worker.settle(20)
        qapp.processEvents()


def opened(qapp, days: int = 14) -> S.StatsDialog:
    dialog = S.StatsDialog(None, empty(days), {}, ACCENT)
    dialog.show()
    settle(qapp, dialog)
    return dialog


def shown_words(widget) -> str:
    return " ".join(child.text() for child in widget.findChildren(QLabel))


def test_rich_words_become_html_in_their_colours():
    made = S.html_of(Text.assemble(("big", "bold #ff0000"), " <&> ", ("dim", "dim #e6e6e6")), 20)
    assert '<span style="color:#ff0000;font-weight:600;">big</span>' in made
    assert "&nbsp;&lt;&amp;&gt;&nbsp;" in made and "dim" in made and "<br>" not in made
    assert S.css(None) == "" and "background:#e6e6e6" in S.css(Style.parse("reverse #e6e6e6"))


def test_it_shows_what_it_was_given_then_counts_the_period_again(qapp, faked):
    dialog = opened(qapp)
    assert faked == [14, 28] and not dialog.counting and dialog.period == 14
    assert dialog.pills[1].isChecked() and dialog.count_words.text() == ""
    assert dialog.tabs.count() == len(PAGES) and dialog.timeline.use.days == 14 and dialog.space.story is not None
    dialog.tabs.setCurrentIndex(PAGES.index("report"))
    assert "Nothing written yet" in shown_words(dialog.scrolls["report"])  # no report yet: how to get one
    dialog.recounted(dialog.turn - 1, None, None)  # an older count, back late: dropped, never read
    assert dialog.period == 14
    dialog.close()


def test_the_keys_pick_a_period_a_tab_and_a_project(qapp, faked):
    dialog = opened(qapp)
    faked.clear()
    QTest.keyClick(dialog, "1")
    settle(qapp, dialog)
    assert faked == [7, 14] and dialog.period == 7 and dialog.pills[0].isChecked()
    faked.clear()
    QTest.keyClick(dialog, "5")
    settle(qapp, dialog)
    assert faked == [None] and dialog.period == stats.ALL_TIME and dialog.longer is None
    QTest.keyClick(dialog, Qt.Key.Key_Backtab)
    assert dialog.seen() == "report" and "scroll" in dialog.keys.text()
    QTest.keyClick(dialog, Qt.Key.Key_Right)  # the arrows turn the pages where the page has no use for them
    assert dialog.seen() == "timeline" and "lanes" in dialog.keys.text()
    QTest.keyClick(dialog, Qt.Key.Key_Right)
    assert dialog.seen() == "timeline"  # here they step the days
    QTest.keyClick(dialog, Qt.Key.Key_Tab)
    assert dialog.seen() == "teams" and "play" in dialog.keys.text()
    QTest.keyClick(dialog, Qt.Key.Key_Tab)
    assert dialog.seen() == "tokens"
    QTest.keyClick(dialog, Qt.Key.Key_End)
    QTest.keyClick(dialog, Qt.Key.Key_Home)
    dialog.projects = [("c--work-shop", "shop")]
    QTest.keyClick(dialog, "p")
    settle(qapp, dialog)
    assert dialog.project == "c--work-shop" and dialog.project_btn.text() == "shop" and not dialog.counting
    QTest.keyClick(dialog, "p")
    settle(qapp, dialog)
    assert dialog.project == ""
    QTest.keyClick(dialog, "u")
    assert dialog.result() == QDialog.DialogCode.Rejected


def test_export_the_report_and_copying_it(qapp, faked, monkeypatch, tmp_path):
    dialog = opened(qapp)
    monkeypatch.setattr(stats, "write_files", lambda report, sessions: (tmp_path / "s.json", tmp_path / "s.csv"))
    QTest.keyClick(dialog, "x")
    settle(qapp, dialog)
    assert "Saved s.json and s.csv" in dialog.note.text()

    QTest.keyClick(dialog, "c")
    assert statsmodel.NO_REPORT.words.split(":")[0] in dialog.note.text()
    monkeypatch.setattr(reports, "latest", lambda days: {"text": f"{days} days of words", "key": "k", "at": "2026-11-27T09:00:00"})
    QTest.keyClick(dialog, "c")
    assert QApplication.clipboard().text() == "14 days of words" and "Report copied" in dialog.note.text()

    monkeypatch.setattr("tabmancer.sessions.find_sessions", lambda days, quick=False: [])
    monkeypatch.setattr(reports, "write", lambda sessions, report: {"text": "words"})
    monkeypatch.setattr(reports, "save", lambda entry: Path("r.md"))
    QTest.keyClick(dialog, "r")
    assert dialog.seen() == "report"
    settle(qapp, dialog)
    assert not dialog.writing and "Report saved as r.md" in dialog.note.text()
    dialog.close()


def test_clickable_action_buttons_and_queued_recount(qapp, faked, monkeypatch, tmp_path):
    dialog = S.StatsDialog(None, empty(14), {}, ACCENT)
    dialog.show()
    qapp.processEvents()
    # Buttons are NoFocus so dialog keyboard navigation keeps working smoothly
    for btn in (dialog.project_btn, dialog.export_btn, dialog.report_btn, dialog.copy_btn):
        assert btn.focusPolicy() == Qt.FocusPolicy.NoFocus
    # Clicking a period pill while initial counting is still in progress queues it cleanly
    assert dialog.counting is True
    dialog.pills[3].click()  # 90d
    assert dialog._queued_period == statsmodel.PERIODS[3]
    settle(qapp, dialog)
    assert dialog.period == statsmodel.PERIODS[3] and dialog.pills[3].isChecked()
    # Queuing project step while counting applies cleanly once active recount completes
    dialog.projects = [("c--work-shop", "shop")]
    dialog.counting = True
    dialog.project_btn.click()
    menu = dialog.project_menu
    assert [a.text() for a in menu.actions()] == ["all projects", "shop"] and menu.actions()[0].isChecked()
    menu.actions()[1].trigger()
    menu.close()
    assert dialog._queued_project == "c--work-shop"
    counted = statsmodel.window_count(30, "", dialog.sessions, ACCENT)
    dialog.recounted(dialog.turn, counted, dialog._drawn(counted.shown, counted.known, counted.use))
    settle(qapp, dialog)
    assert dialog.project == "c--work-shop" and "shop" in dialog.project_btn.text()
    # Clickable Export button triggers export
    monkeypatch.setattr(stats, "write_files", lambda report, sessions: (tmp_path / "b.json", tmp_path / "b.csv"))
    dialog.export_btn.click()
    settle(qapp, dialog)
    assert "Saved b.json and b.csv" in dialog.note.text()

    # Project-scoped write_report and copy_report use the narrowed project rather than global report
    from datetime import datetime as _dt

    from tabmancer.sessions import Session, Status, folder_key

    shop_key = folder_key("C:/work/shop")
    shop_sess = Session(session_id="s-shop", path=None, cwd="C:/work/shop", status=Status.DONE,
                        last_active=_dt.now(), title="Shop task")
    dialog.sessions = {"s-shop": shop_sess}
    dialog.projects = [(shop_key, "shop")]
    dialog.narrow(shop_key)
    settle(qapp, dialog)
    monkeypatch.setattr("tabmancer.sessions.find_sessions", lambda days, quick=False: [shop_sess])
    monkeypatch.setattr("tabmancer.summarize.ask", lambda prompt, model, timeout=180: "## shop\n- Done.")
    monkeypatch.setattr(reports, "save", lambda entry: tmp_path / "shop.md")
    dialog.write_report()
    settle(qapp, dialog)
    assert "Report saved as" in dialog.note.text()
    QApplication.clipboard().clear()
    dialog.copy_report()
    assert "## shop" in QApplication.clipboard().text()
    dialog.close()


def test_the_charts_are_painted(qapp):
    bars = S.BarsChart(BarChart("BY DAY", ["a", "b"], [3, 0], [("3",), ("0",)], justify=("right", "right")), ACCENT)
    week = S.WeekGrid(WeekChart([[1] * 24] + [[0] * 24] * 6, "HOURS"), ACCENT)
    for widget in (bars, week):
        widget.resize(400, 160)
        assert not widget.grab().isNull()
    assert "BY DAY" in shown_words(bars)


# --- the seams: what one page picks, the window does ---------------------------------------------------------

@pytest.fixture
def lived(faked, monkeypatch):
    """The made-up period of statsworld.py as the machine's own: its history, its session files, its teams."""
    _, sessions, saved = statsworld.world(last=date.today())
    monkeypatch.setattr(history, "collect", lambda days=None: statsworld.world(days=days or 90, last=date.today())[0])
    monkeypatch.setattr(statsmodel, "find_sessions", lambda days, quick=False: list(sessions.values()))
    monkeypatch.setattr(teams, "load", lambda: saved)
    return sessions


def lively(qapp, sessions) -> S.StatsDialog:
    dialog = S.StatsDialog(None, history.collect(14), sessions, ACCENT, tints={"shop": "#12ab34"})
    dialog.show()
    settle(qapp, dialog)
    return dialog


def test_both_painted_pages_show_one_count_and_the_colours_of_space(qapp, lived):
    dialog = lively(qapp, lived)
    use, story = dialog.timeline.use, dialog.space.story
    assert {t.name for t in use.teams} == {"shop", "billing", "search", "launch-page"}  # the removed ones too
    assert dialog.timeline.tints["shop"] == "#12ab34" and len(set(dialog.timeline.tints.values())) == 4
    heads = {(group.name, head.name): head.total for group, head in story.heads()}
    for team in use.teams:
        for member in team.members:
            assert heads[team.name, member.name] == member.use.total > 0
    dialog.close()


def test_a_project_picked_on_a_page_narrows_every_page(qapp, lived):
    dialog = lively(qapp, lived)
    key = next(key for key, name, _ in dialog.timeline.use.projects if name == "api-server")
    whole = dialog.timeline.use.total.total
    dialog.timeline.act("project", key)
    settle(qapp, dialog)
    assert dialog.project == key and dialog.project_btn.text() == "api-server"
    assert [t.name for t in dialog.timeline.use.teams] == ["search"]
    assert 0 < dialog.timeline.use.total.total < whole
    assert [group.name for group in dialog.space.story.groups if group.team] == ["search"]
    QTest.keyClick(dialog, "2")  # the period it shows: nothing is counted again
    assert not dialog.counting
    dialog.close()


def test_a_session_picked_closes_the_window_and_one_not_in_the_list_says_so(qapp, lived):
    listed = dict(list(lived.items())[:3])
    dialog = lively(qapp, listed)
    got = []
    dialog.picked.connect(got.append)
    older = next(sid for sid in dialog.timeline.use.sessions if sid not in listed)
    dialog.timeline.act("session", older)
    assert dialog.isVisible() and not got and "older than the days the list shows" in dialog.note.text()
    dialog.timeline.act("session", next(iter(listed)))
    assert got == [next(iter(listed))] and dialog.result() == QDialog.DialogCode.Accepted


def test_esc_steps_back_on_the_page_first_and_then_closes(qapp, lived):
    dialog = lively(qapp, lived)
    QTest.keyClick(dialog, Qt.Key.Key_Left)
    assert dialog.timeline.kept
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.isVisible() and not dialog.timeline.kept
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    assert not dialog.isVisible()


def test_the_tokens_page_compares_only_with_a_week_that_had_something():
    report, sessions, _ = statsworld.world()
    said = " ".join(str(cell) for part in statsmodel.window_parts(report, sessions, None, ACCENT)[1]["tokens"]
                    if hasattr(part, "columns") for col in part.columns for cell in col.cells)
    assert "tokens" in said and "▲" in said  # as the first page says it
    report.cells = {cell: use for cell, use in report.cells.items() if cell[1] > report.last.toordinal() - 7}
    first = next(iter(report.cells))
    report.cells[first[0], report.first.toordinal()] = type(report.cells[first])(output=1000)
    parts = statsmodel.window_parts(report, sessions, None, ACCENT)[1]["tokens"]
    said = " ".join(str(cell) for part in parts if hasattr(part, "columns") for col in part.columns for cell in col.cells)
    assert "tokens" in said and "%" not in said.split("output")[0] and "×" not in said.split("output")[0]
    assert S.tokens_widgets(parts, S.NEUTRAL)  # laid out without the words too


def test_a_count_that_fails_says_so_and_another_can_be_picked(qapp, lived, monkeypatch):
    dialog = lively(qapp, lived)
    real = S.stories_of

    def broken(*args):
        raise ValueError("a file read half")

    monkeypatch.setattr(S, "stories_of", broken)
    dialog.pick_period(30)
    settle(qapp, dialog)
    assert not dialog.counting and dialog.count_words.text() == "" and "a file read half" in dialog.note.text()
    assert dialog.period == 14 and dialog.pills[1].isChecked() and dialog.timeline.use.days == 14  # what it showed
    key = dialog.timeline.use.projects[0][0]
    dialog.pick_project(key)
    settle(qapp, dialog)
    assert dialog.project == "" and dialog.project_btn.text() == "all projects"  # and can be picked again
    monkeypatch.setattr(S, "stories_of", real)
    dialog.pick_period(30)
    settle(qapp, dialog)
    assert dialog.period == 30 and dialog.timeline.use.days == 30
    dialog.close()


def test_no_page_holds_the_window_for_long(qapp, lived):
    dialog = lively(qapp, lived)
    slow = {}
    for at, key in enumerate(PAGES):
        start = time.perf_counter()
        dialog.tabs.setCurrentIndex(at)
        qapp.processEvents()
        slow[key] = time.perf_counter() - start
    assert max(slow.values()) < 0.5, slow  # 0.1 s here; a busy CI machine is given room
    dialog.close()
