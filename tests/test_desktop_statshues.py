"""The stats' colours (desktop/statshues.py), its Report page (statsreport.py), and the first two pages by project:
what the older days, which kept no team, are told by. Offscreen, over the made-up period of statsworld.py."""

import importlib
import os
from datetime import date

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import statsworld
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont, QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton
from shiboken6 import isValid

from tabmancer import history, stats, statsmodel, teams, teamstats, usage
from tabmancer import report as reports
from tabmancer.config import write_json
from tabmancer.desktop import look, statshues, statsplay, statsreport
from tabmancer.desktop import stats as S
from tabmancer.desktop.graphspace import LONE_TINTS, TINTS
from tabmancer.desktop.statslook import team_tints
from tabmancer.desktop.statsspace import StatsSpace
from tabmancer.desktop.statstimeline import StatsTimeline
from tabmancer.sessions import folder_key
from tabmancer.tokens import Tokens

look.fonts_for_offscreen()
SHOP = folder_key(f"{statsworld.ROOT}/shop")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def counted(long: bool = False, days: int = 14):
    """(report, sessions, use, colours, stories) of a made-up period; long: with older days before it."""
    report, sessions, saved = statsworld.world(days=days)
    if long:
        report = statsworld.older(report, sessions, saved)
    use = teamstats.period(report, sessions, saved)
    use.now = (report.days - 1) * 24 + 13
    tints = team_tints(t.name for t in use.teams)
    colours = statshues.colours_of(report, use, statshues.project_tints(use, tints, {}))
    return report, sessions, use, colours, statsplay.stories_of(report, sessions, use, tints, colours.tints)


# --- the colours --------------------------------------------------------------------------------------------

def test_a_project_has_its_teams_colour_and_keeps_it_from_period_to_period():
    _, _, use, _, _ = counted()
    known: dict[str, str] = {}
    first = statshues.project_tints(use, {"shop": TINTS[2]}, known)
    assert first[SHOP] == TINTS[2] and len(set(first.values())) == len(first) <= statshues.SHOWN
    assert list(first) == [lane.key for lane in use.project_lanes][:len(first)]
    week = teamstats.period(*statsworld.world(days=3))
    again = statshues.project_tints(week, {"shop": TINTS[0]}, known)
    assert again and all(tint == first[key] for key, tint in again.items() if key in first)
    assert set(statshues.NEAR) == set(LONE_TINTS) and set(statshues.NEAR.values()) <= set(statshues.FILLS)


@pytest.mark.parametrize("long, days", [(False, 14), (True, 14), (True, 90)])
def test_every_bar_is_made_of_all_of_it(long, days):
    report, _, use, colours, _ = counted(long, days)
    _, rows = stats.grouped(report)
    for made, at in ((colours.token_bars([row[1].total for row in rows]), 1), (colours.time_bars([row[2] for row in rows]), 2)):
        for parts, row in zip(made, rows, strict=True):
            whole = row[1].total if at == 1 else row[2]
            assert sum(much for _, much in parts) == pytest.approx(whole, rel=0.003, abs=1)
            assert all(much > 0 for _, much in parts)
    for name, total in use.models:
        assert sum(much for _, much in colours.split(colours.models, name)) == pytest.approx(total, rel=0.003)
    assert (statshues.OTHERS in dict(colours.names())) and ("not kept" in dict(colours.names())[statshues.OTHERS]) == long


def test_an_hours_step():
    assert statshues.step_of(0) == -1 and statshues.step_of(0.01) == 0 and statshues.step_of(1) == len(statshues.STRONG) - 1


# --- by project ----------------------------------------------------------------------------------------------

def test_the_timeline_by_project_tells_the_older_days(qapp):
    _, _, use, colours, _ = counted(long=True)
    page = StatsTimeline()
    page.set_motion("off")
    page.resize(1160, 730)
    page.set_use(use, {}, colours.tints)
    page.set_by("projects")
    page.grab()
    assert sum(row.tokens for row in page.rows) == use.total.total
    assert [row.kind for row in page.rows][-1] == "unplaced" and page.rows[0].tint == colours.tints[page.rows[0].member.key]
    assert page.start == use.began > 0 and not any(s.kind == "day" and s.what < use.began for s in page.spots)
    assert f"{use.sessions_before:,}" in page._since()
    picked = []
    page.picked_project.connect(picked.append)
    day = max(use.nameless)
    page.open_day(day, kept=True)
    page.grab()
    of_day = [s for s in page.spots if s.kind == "project" and "on this day" in s.said()]
    assert {s.what for s in of_day} == set(use.by_day[day].projects)
    page.act("project", of_day[0].what)
    assert picked == [of_day[0].what]
    page.act("row", page.rows[0].id)  # a project picked: what is known of it
    head, found, _ = page._done()
    lane = page.rows[0].member
    assert lane.name in head and [s.id for s, _ in found] == lane.ids
    page.set_by("teams")
    assert page.member is None and {row.kind for row in page.rows} >= {"team", "nameless"}
    page.close()


def test_a_record_with_no_project_says_so(qapp):
    _, _, use, colours, _ = counted(long=True)
    day = next(i for i, one in enumerate(use.by_day) if one.use.total and "projects" in one.lacks)
    page = StatsTimeline()
    page.resize(1160, 730)
    page.set_use(use, {}, colours.tints)
    page.open_day(day, kept=True)
    page.grab()
    assert not [s for s in page.spots if s.kind == "project" and "on this day" in s.said()]
    page.close()


@pytest.mark.parametrize("long", [False, True])
def test_the_story_by_project_comes_to_the_same(long):
    _, _, use, _, stories = counted(long)
    by_team, by_place = stories["teams"], stories["projects"]
    lanes = {lane.key: lane for lane in use.project_lanes}
    assert by_place.whole is by_team.whole and by_place.start == by_team.start == (use.began if long else 0)
    for group in by_place.groups:
        lane = lanes[group.key.removeprefix("at/")]
        assert group.tally.used(by_place.end) == pytest.approx(lane.use.total, abs=len(lane.days) + 1)
        assert sum(head.total for head in group.heads) == lane.use.total
    assert by_place.nameless == sum(lane.use.total for lane in use.project_lanes if not lane.key)
    assert [sum(n for *_, n in day) for day in by_place.bars] == use.daily
    assert any(head.name == "earlier days" for _, head in by_place.heads()) == long


def test_the_teams_page_by_project(qapp):
    _, _, use, _, stories = counted(long=True)
    page = StatsSpace()
    page.set_motion("off")
    page.resize(1160, 730)
    page.set_story(stories["projects"])
    page.grab()
    page.play()
    assert page.t == use.began * 24  # not from the empty days before
    page.stop()
    page.go(0)
    assert page.t == use.began * 24
    box = page.track()
    page.scrub(box.left())
    assert page.t == use.began * 24
    page.scrub(box.right())
    assert page.at_end()
    alone = []
    page.picked_project.connect(alone.append)
    page.pick(f"at/{SHOP}")
    page.grab()
    link = next(s for s in page.spots if s.key == f"project/{SHOP}")
    QTest.mouseClick(page, Qt.MouseButton.LeftButton, pos=link.box.center().toPoint())
    assert alone == [SHOP]
    page.set_story(stories["teams"])  # nothing of that name and kind there
    assert page.picked == ""
    page.close()


def crowded():
    """The long period with forty small projects more, and a second folder of the largest one's name."""
    report, sessions, saved = statsworld.world()
    report = statsworld.older(report, sessions, saved)
    day = max(report.archive)
    for n in range(40):
        report.archive[day].projects[f"{statsworld.ROOT}/small-{n:02d}"] = (Tokens(1, 0, 1000 + n, 1), 1, 60.0)
    report.archive[day].projects["D:/copy/shop"] = (Tokens(1, 0, 90_000, 1), 1, 60.0)
    use = teamstats.period(report, sessions, saved)
    use.now = (report.days - 1) * 24 + 13
    colours = statshues.colours_of(report, use, statshues.project_tints(use, {}, {}))
    return use, colours, statsplay.stories_of(report, sessions, use, {}, colours.tints)


def test_many_projects_are_folded_not_lost(qapp):
    use, colours, stories = crowded()
    assert colours.tints[folder_key("D:/copy/shop")] == colours.tints[SHOP]  # one name, one colour
    assert len({name for _, name in colours.names()}) == len(colours.names()) == statshues.SHOWN + 1
    page = StatsTimeline()
    page.set_motion("off")
    page.resize(1160, 730)
    page.set_use(use, {}, colours.tints)
    page.set_by("projects")
    page.grab()
    kinds = [row.kind for row in page.rows]
    assert kinds[-2:] == ["unplaced", "others"] and not page._most()  # all of it in view
    whole = sum(lane.use.total for lane in use.project_lanes)
    assert sum(row.tokens for row in page.rows) == whole
    page.act("row", page.rows[-1].id)
    page.grab()
    minor = [row for row in page.rows if row.kind == "minor"]
    assert page._most() and len(minor) + kinds.count("project") == sum(bool(lane.key) for lane in use.project_lanes)
    page.act("row", minor[-1].id)
    assert minor[-1].name in page._done()[0]
    for row in page.rows:
        assert page._row_said(row)
    page.close()
    story = stories["projects"]
    more = story.groups[-1]
    assert len(story.groups) == statsplay.PLACES + 1 and more.key == "more" and more.name.startswith(str(sum(bool(lane.key) for lane in use.project_lanes) - statsplay.PLACES))
    assert len(more.heads) == statsplay.HEADS + 1 and sum(head.total for head in more.heads) == more.total
    assert more.tally.used(story.end) == pytest.approx(more.total, abs=60)
    space = StatsSpace()
    space.set_motion("off")
    space.resize(1160, 730)
    space.set_story(story)
    one = next(head for head in more.heads if head.key.startswith("at/"))
    space.pick(one.key)
    space.grab()
    assert any(s.key == "project/" + one.key.removeprefix("at/") for s in space.spots)
    space.close()


# --- the window ------------------------------------------------------------------------------------------------

@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    """The stats over the made-up world, its long count for every period but 14 days."""
    for name in ("TABMANCER_CONFIG_DIR", "CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setattr(reports, "FILE", tmp_path / "reports.json")
    report, sessions, saved = statsworld.world()
    monkeypatch.setattr(teams, "load", lambda: saved)
    monkeypatch.setattr(usage, "chart_history", lambda days=7, now=None: [])

    def collect(days=None):
        fresh = statsworld.world()[0]
        return fresh if days in (7, 14) else statsworld.older(fresh, sessions, saved)

    monkeypatch.setattr(history, "collect", collect)
    dialog = S.StatsDialog(None, report, sessions, "#d97757")
    dialog.show()

    def settle() -> None:
        for _ in range(4):
            dialog.worker.settle(20)
            qapp.processEvents()

    dialog.settled = settle
    settle()
    yield dialog
    dialog.close()


def page_of(dialog, key: str) -> None:
    dialog.tabs.setCurrentIndex([k for k, _ in S.PAGES].index(key))


def words(widget) -> str:
    return " ".join(child.text() for child in widget.findChildren(QLabel))


def test_a_period_with_few_names_goes_by_project_until_asked_otherwise(window):
    assert window.seen_by() == window.timeline.by == "teams" and window.by_pills[0].isChecked()
    window.pick_period(stats.ALL_TIME)
    window.settled()
    assert window.seen_by() == window.timeline.by == "projects" and window.space.story is window.drawn.stories["projects"]
    QTest.keyClicks(window, "b")
    assert window.by == window.timeline.by == "teams" and window.space.story is window.drawn.stories["teams"]
    window.pick_period(14)
    window.settled()
    window.pick_period(stats.ALL_TIME)
    window.settled()
    assert window.seen_by() == "teams"  # it stays as asked
    page_of(window, "tokens")
    assert not any(pill.isVisible() for pill in window.by_pills)  # that page has no such choice
    QTest.keyClicks(window, "b")
    assert window.by == "teams"


@pytest.mark.parametrize("period", [14, stats.ALL_TIME])
def test_the_pages_say_which_colour_is_which_project(window, period):
    if period != 14:
        window.pick_period(period)
        window.settled()
    for key in ("tokens", "work"):
        page_of(window, key)
        said = words(window.scrolls[key])
        assert all(hue in said for hue, _ in window.drawn.colours.names()) and "&amp;" not in said
        assert window.scrolls[key].findChildren(statshues.Stack)


def entry(first: date, last: date, at: str, period: str, text: str) -> dict:
    return {"text": text, "key": "old", "days": 14, "first": first.isoformat(), "last": last.isoformat(),
            "model": "sonnet", "at": at, "period": period}


TABLE = ("| Project | Sessions | Time at work | Tokens | Output |\n|---|---:|---:|---:|---:|\n"
         + "".join(f"| project-{n} | 1 | {n}m | {20 - n}M | {n}k |\n" for n in range(1, 11))
         + "| All | 10 | 40m | 155M | 55k |\n\n_Projects worked on side by side overlap, so their times add up to more than the total._\n")


def test_the_report_page_tells_the_report_as_it_was_written(window):
    day = date(2026, 12, 24)
    now = entry(day, day, "2026-12-24T10:00:00", "14", f"# Two weeks\n\nThe **shop** pays.\n\n## shop\n- Done.\n- Open: a test.\n\n## Numbers\n\n{TABLE}")
    old = entry(day, day, "2026-12-10T10:00:00", "14", "# Older\n\nThe search began.\n")
    write_json(reports.FILE, {"14": now, reports.EARLIER: [old]})
    page_of(window, "report")
    window.show_side()
    scroll = window.scrolls["report"]
    said = words(scroll)
    assert all(f"project-{n} " in said for n in range(1, 11)) and "155M" in said and "overlap" in said  # every row and the sum
    assert "|" not in said and len(scroll.findChildren(statshues.Stack)) == 10
    rows = scroll.findChildren(statsreport.Written)
    assert [row.entry["at"] for row in rows] == [now["at"], old["at"]]
    QTest.mouseClick(rows[1], Qt.MouseButton.LeftButton)
    assert "The search began." in words(scroll) and "155M" not in words(scroll)
    QApplication.clipboard().setText("")
    window.copy_report()
    assert "The search began." in QApplication.clipboard().text()
    next(b for b in scroll.findChildren(QPushButton) if b.text().startswith("Back")).click()
    assert "155M" in words(scroll) and window.report_open == ""


def test_the_row_clicked_outlives_its_own_click(window, qapp):
    """Picking an earlier report puts a new page in place of the one clicked in: that one goes afterwards."""
    day = date(2026, 12, 24)
    write_json(reports.FILE, {"14": entry(day, day, "2026-12-24T10:00:00", "14", "# Now\n"),
                              reports.EARLIER: [entry(day, day, "2026-12-10T10:00:00", "14", "# Older\n")]})
    page_of(window, "report")
    window.show_side()
    row = window.scrolls["report"].findChildren(statsreport.Written)[1]
    QTest.mousePress(row, Qt.MouseButton.LeftButton)
    assert "Older" in words(window.scrolls["report"]) and isValid(row)
    QTest.mouseRelease(row, Qt.MouseButton.LeftButton)
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert not isValid(row)


def test_a_report_without_our_table_is_told_all_the_same(window):
    day = date(2026, 12, 24)
    write_json(reports.FILE, {"14": entry(day, day, "2026-12-24T10:00:00", "14", "# Free\n\n| a | b |\n|---|---|\n| one | two |\n\nThe <b>end</b>.")})
    page_of(window, "report")
    window.show_side()
    said = words(window.scrolls["report"])
    assert "one   two" in said and "The &lt;b&gt;end&lt;/b&gt;." in said


def test_with_no_report_it_says_what_one_would_be_about(window):
    page_of(window, "report")
    window.show_side()
    said = words(window.scrolls["report"])
    assert "Nothing written yet" in said and "Speed up the nightly CSV import" in said
    assert statsmodel.project_name(window.projects, SHOP) in said and "All" in said


def test_a_picked_word_has_room_for_its_strong_letters(window):
    for pill in (*window.by_pills, *window.pills):
        strong = QFont(pill.font())
        strong.setWeight(QFont.Weight.DemiBold)
        assert pill.sizeHint().width() >= QFontMetricsF(strong).horizontalAdvance(pill.text()) + 16  # its margins and padding
