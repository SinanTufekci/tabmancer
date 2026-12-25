"""Whose work a count was (teamstats.py): every token has one place, by day and by hour, for saved teams, removed
ones and work outside teams; and the history keeps it for the days whose session files go (history.py)."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
import statsworld

from tabmancer import history, stats, teamstats
from tabmancer.sessions import Session
from tabmancer.statstext import work_parts
from tabmancer.tokens import Tokens


@pytest.mark.parametrize("how", [{}, {"big": True}, {"kept": 4}, {"kept": 5, "nameless": 2}, {"days": 7}])
def test_every_token_has_one_place(how):
    use = statsworld.period(**how)
    parts = use.in_teams + use.alone.use.total + use.unknown.use.total + sum(use.nameless.values())
    assert parts == use.total.total == sum(use.daily) > 0
    for team in use.teams:
        assert sum(team.days.values()) == sum(team.hours.values()) == team.use.total
        assert sum(m.use.total for m in team.members) == team.use.total
        assert all(at // 24 in team.days for at in team.hours)
        assert [m.lead for m in team.members].index(True) == 0 if any(m.lead for m in team.members) else True


def test_saved_teams_removed_ones_and_what_no_team_did():
    use = statsworld.period()
    teams = {t.name: t for t in use.teams}
    assert {n: t.saved for n, t in teams.items()} == {"shop": True, "billing": True, "search": False, "launch-page": False}
    assert (teams["shop"].members[0].name, teams["shop"].members[0].cli) == ("lead", "claude")
    assert {m.name: m.cli for m in teams["shop"].members} == {"lead": "claude", "api": "claude", "ui": "agy", "tests": "codex"}
    assert (teams["search"].first, teams["search"].last) == (4, 6)
    assert use.alone.sessions == len(statsworld.ALONE)
    assert {use.sessions[sid].title for sid in use.alone.ids} == {one[0] for one in statsworld.ALONE}
    assert use.sessions["shop-api-id"].team == teams["shop"].key and use.sessions["shop-api-id"].member == "api"


def test_a_team_at_work_side_by_side_counts_its_time_once():
    shop = statsworld.period().teams[0]
    assert max(m.seconds for m in shop.members) < shop.seconds < sum(m.seconds for m in shop.members)


def test_a_session_in_no_list_is_told_apart_and_one_that_left_is_its_teams():
    report, sessions, saved = statsworld.world()
    gone = sessions.pop("alone-0-id")
    saved["shop"].members = [m for m in saved["shop"].members if m.name != "api"]
    use = teamstats.period(report, sessions, saved)
    assert use.unknown.ids == [gone.session_id] and not use.sessions[gone.session_id].known
    api = next(m for t in use.teams for m in t.members if m.name == "api" and t.name == "shop")
    assert api.left and not api.lead


def test_one_session_that_is_called_like_a_member_is_no_team():
    report, sessions, saved = statsworld.world()
    for sid in ("search-index-id", "search-ranking-id"):
        sessions[sid].title = sessions[sid].first_prompt = "Something else"
    assert "search" not in {t.name for t in teamstats.period(report, sessions, saved).teams}


def test_a_removed_team_whose_name_begins_with_a_saved_ones_is_its_own():
    report, sessions, saved = statsworld.world()
    for sid, name in (("search-lead-id", "shop-web-lead"), ("search-index-id", "shop-web-copy"), ("alone-0-id", "shop-old")):
        sessions[sid].title, sessions[sid].cwd = name, saved["shop"].cwd
    use = teamstats.period(report, sessions, saved)
    teams = {t.name: t for t in use.teams}
    assert {m.name for m in teams["shop-web"].members} == {"lead", "copy"} and not teams["shop-web"].saved
    assert {m.name for m in teams["shop"].members} == {"lead", "api", "ui", "tests", "old"}  # one that left
    rows = teamstats.kept(report, sorted({day for _, day in report.cells}), sessions, saved)
    assert {r["team"] for day in rows.values() for r in day["rows"] if r["member"] == "copy"} == {"shop-web", "launch-page"}
    sessions["search-index-id"].title = "Something else"  # one alone is no team: shop's again, as before
    teams = {t.name: t for t in teamstats.period(report, sessions, saved).teams}
    assert "shop-web" not in teams and "web-lead" in {m.name for m in teams["shop"].members}


def test_one_project_keeps_the_kept_days_of_its_teams():
    report, sessions, saved = statsworld.world(kept=6)
    whole = {t.name: t.use.total for t in teamstats.period(report, sessions, saved).teams}
    key = teamstats.folder_key(f"{statsworld.ROOT}/api-server")
    use = teamstats.period(stats.only(report, sessions, key), sessions, saved)
    assert {t.name: t.use.total for t in use.teams} == {"search": whole["search"]}
    assert use.alone.use.total == use.unknown.use.total == 0


def test_kept_days_tell_the_same_as_their_files_did():
    files, days = statsworld.period(), statsworld.period(kept=6)
    for a, b in zip(files.teams, days.teams, strict=True):
        assert (a.key, a.use, a.days, a.hours, a.first, a.last) == (b.key, b.use, b.days, b.hours, b.first, b.last)
        assert [(m.name, m.cli, m.model) for m in a.members] == [(m.name, m.cli, m.model) for m in b.members]
        assert b.seconds == pytest.approx(a.seconds, rel=0.02)
    assert days.named_from is None and teamstats.since_words(days) == ""


def test_days_kept_without_teams_say_since_when_they_are_known():
    use = statsworld.period(kept=5, nameless=2)
    assert list(use.nameless) == [1, 2] and use.named_from == date(2026, 12, 14)
    assert teamstats.since_words(use).startswith("Teams are known since 14 Dec 2026: ")
    assert "of 2 earlier days are told by project and model only" in teamstats.since_words(use)


@pytest.fixture(scope="module")
def long():
    """The made-up two weeks as they were, and again with older days before them and some of their files gone."""
    report, sessions, saved = statsworld.world()
    old = statsworld.older(report, sessions, saved)
    return report, teamstats.period(report, sessions, saved), old, teamstats.period(old, sessions, saved)


def test_a_day_with_one_file_gone_keeps_its_other_sessions(long):
    _, whole, old, use = long
    offset, partly = old.days - whole.days, [o for o, day in old.archive.items() if day.part]
    assert len(partly) == 4 and use.daily[offset:] == whole.daily
    assert use.day_seconds[offset:] == pytest.approx(whole.day_seconds, abs=1.5)  # what was kept is in whole seconds
    for ordinal in partly:
        i = ordinal - old.first.toordinal()
        assert 0 < use.by_day[i].gone < use.daily[i] and use.day_sessions[i] == whole.day_sessions[i - offset]
        assert any(i in one.days for one in use.sessions.values())
        assert not use.by_day[i].lacks and i not in use.nameless  # whose the gone work was is kept


def test_a_team_partly_told_by_the_history_is_counted_once(long):
    _, whole, old, use = long
    offset, nameless = old.days - whole.days, set(use.nameless)
    then = {team.key: team for team in whole.teams}
    assert use.teams
    for team in use.teams:
        was = then[team.key]
        assert team.days == {i + offset: n for i, n in was.days.items() if i + offset not in nameless}
        assert team.hours == {h + offset * 24: n for h, n in was.hours.items() if (h // 24 + offset) not in nameless}
    assert old.archive is not use.archive and all(day.teams is None or old.archive[o].teams is not None
                                                  for o, day in use.archive.items())


def test_every_reading_of_a_long_period_adds_up(long):
    _, _, _, use = long
    total = use.total.total
    assert sum(t.use.total for t in use.teams) + use.alone.use.total + use.unknown.use.total + sum(use.nameless.values()) == total
    assert sum(lane.use.total for lane in use.project_lanes) == sum(day.use.total for day in use.by_day) == total
    for lane in use.project_lanes:
        assert sum(lane.days.values()) == sum(lane.teams.values()) == lane.use.total
    for i, day in enumerate(use.by_day):
        for what, much in (("projects", sum(u.total for u in day.projects.values())),
                           ("models", sum(u.total for u in day.models.values())), ("hours", sum(day.hours.values()))):
            assert much < use.daily[i] if what in day.lacks else much == use.daily[i], (i, what)
        assert day.work == pytest.approx(day.work) and sum(day.work) == pytest.approx(day.seconds, abs=1.5)


def test_an_older_day_says_what_it_does_not_know(long):
    _, whole, _, use = long
    assert use.by_day[0].lacks == {"work"} and use.by_day[1].lacks == {"work", "tools"}  # only its sessions counted
    assert use.by_day[20].lacks == {"teams", "projects", "kinds", "hours", "work", "tools"}  # Claude Code's record
    assert use.by_day[20].models and use.by_day[20].use.unsplit
    named = use.by_day[min(i for i in use.nameless if i >= 26)]
    assert named.lacks == {"teams", "hours"} and named.projects and named.tools and any(named.work)
    assert use.began == 20 and use.sessions_before == sum(2 + i % 5 for i in range(20)) and whole.began == 1
    nobody = next(lane for lane in use.project_lanes if not lane.key)
    assert set(nobody.days) == set(range(20, 26)) and nobody.teams == {"": nobody.use.total}


def test_the_lanes_by_project_are_the_teams_days_and_hours_read_another_way():
    use = statsworld.period()
    lane = next(p for p in use.project_lanes if p.name == "shop")
    team = next(t for t in use.teams if t.name == "shop")
    assert lane.days == team.days and lane.hours == team.hours and lane.teams == {team.key: team.use.total}
    assert lane.seconds == pytest.approx(team.seconds) == pytest.approx(sum(lane.day_seconds.values()))
    assert lane.sessions == len(lane.ids) == 4


def test_the_hours_page_counts_every_session_and_says_whose_length_it_knows(long):
    report, _, old, use = long
    line = str(work_parts(old, {}, "white")[1])
    assert f" · {use.session_count} sessions · a session runs " in line
    assert line.endswith(f" on average (of the {use.timed_sessions} whose files are there)")
    assert use.timed_sessions < use.session_count and "whose files" not in str(work_parts(report, {}, "white")[1])
    notes = " ".join(str(part) for part in work_parts(old, {}, "white"))
    assert "31 days of these come from the history" in notes and "On 4 days some sessions' files are gone" in notes


def test_playing_a_long_period_leaves_the_count_as_it_was(long):
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
    from tabmancer.desktop.statsplay import story_of

    _, _, old, use = long
    archive, was = old.archive, dict(old.archive)
    rows = {ordinal: repr(day) for ordinal, day in was.items()}
    story_of(old, {}, use, {})
    assert old.archive is archive == was and {ordinal: repr(day) for ordinal, day in archive.items()} == rows


def test_one_project_of_a_long_period_adds_up_too():
    report, sessions, saved = statsworld.world()
    old = statsworld.older(report, sessions, saved)
    key = teamstats.folder_key(f"{statsworld.ROOT}/shop")
    use = teamstats.period(stats.only(old, sessions, key), sessions, saved)
    whole = teamstats.period(stats.only(report, sessions, key), sessions, saved)
    assert use.total.total == whole.total.total == sum(lane.use.total for lane in use.project_lanes)
    assert [lane.key for lane in use.project_lanes] == [key]


def test_the_history_keeps_whose_work_it_was_and_reads_it_back(monkeypatch):
    report, sessions, saved = statsworld.world(last=date.today())
    monkeypatch.setattr(history, "find_sessions", lambda *_, **__: list(sessions.values()))
    monkeypatch.setattr(teamstats.teams, "load", lambda: saved)
    assert history.record(report) and not history.record(report)  # the second time there is nothing new
    days = history.load()
    ordinal = (date.today() - timedelta(days=2)).toordinal()
    rows = {(r["team"], r["member"]): r for r in days[ordinal].teams["rows"]}
    assert sum(rows["shop", "api"]["use"]) == report.cells["shop-api-id", ordinal].total
    assert sum(rows["shop", "api"]["hours"].values()) == report.cells["shop-api-id", ordinal].total
    assert date.today().toordinal() not in days


def test_a_day_kept_before_teams_were_gets_them_while_its_files_are_there(monkeypatch):
    report, sessions, saved = statsworld.world(last=date.today())
    monkeypatch.setattr(history, "find_sessions", lambda *_, **__: list(sessions.values()))
    monkeypatch.setattr(teamstats.teams, "load", lambda: saved)
    first, second = sorted({o for _, o in report.cells})[:2]
    old = {first: report.day(first), second: report.day(second)}
    old[second].use.add(Tokens(input=5))  # more was kept than the files have left: it stays as it was
    history.save(old)
    assert "teams" not in json.loads((Path(history.write_json.__globals__["config_dir"]()) / history.FILE).read_text("utf-8"))["days"][
        date.fromordinal(first).isoformat()]
    assert history.record(report)
    days = history.load()
    assert days[first].teams["rows"] and days[second].teams is None


@pytest.mark.parametrize("bad", ["x", {"rows": 3}, {"rows": ["x", {"hours": {"99": 4, "a": 1, "3": -2}, "use": "x"}], "walls": [3]}])
def test_a_history_written_wrong_is_read_with_care(bad):
    day = history._from_json({"use": [1, 0, 0, 0], "teams": bad})
    assert day.teams is None or day.teams["rows"][0]["hours"] == {"3": 0} and day.teams["walls"] == []


def test_the_words_against_the_period_before():
    assert teamstats.against(123, 100) == "▲ 23%" and teamstats.against(95, 100) == "▼ 5%"
    assert teamstats.against(320, 100) == "▲ 3.2×" and teamstats.against(200, 100) == "▲ 2×"
    assert teamstats.against(5000, 100) == "" == teamstats.against(5, 0)
    use = statsworld.period()
    assert teamstats.compared(use) == ""
    use.before = stats.Before(Tokens(), 0, 0, {}, {})
    assert teamstats.compared(use) == "nothing in the 14 days before"
    use.before = stats.Before(Tokens(input=1000), 0, 0, {}, {})
    assert teamstats.compared(use) == "too little in the 14 days before to compare" and not use.against()
    use.before = stats.Before(Tokens(input=use.total.total // 2), use.seconds / 2, 20, {"a": 1}, {})
    assert teamstats.compared(use) == "against the 14 days before" and use.against()["tokens"] == "▲ 2×"


def test_an_empty_period():
    from tabmancer.tokens import Report

    use = teamstats.period(Report(date(2026, 12, 11), 14), {}, {})
    assert not use.teams and not use.total.total and use.active_days == 0 and len(use.daily) == 14


def test_a_name_comes_from_the_title_or_the_tag_of_the_first_prompt():
    one = Session("a", Path("a"), title="Shop-API", cli="claude")
    assert teamstats.called(one) == "shop-api"
    one = Session("a", Path("a"), title="", first_prompt="[tabmancer:shop-ui] Read your role", cli="agy")
    assert teamstats.called(one) == "shop-ui"
