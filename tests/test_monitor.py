"""The team monitor (`tabmancer team watch`, M): a team on a screen of its own that only shows it and
does what you ask there, never the list, never anything by itself."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from tabmancer import (
    cli,
    teams,
    teamwatch,
    usage,
)


@pytest.fixture
def shop(tmp_path):
    team = teams.new_team("shop", str(tmp_path), "Add a checkout", teams.parse_members("api: the API; ui: the pages"))
    other = teams.new_team("docs", str(tmp_path), "Write the docs", teams.parse_members("writer: the guide"))
    teams.save({"shop": team, "docs": other})
    return team


def test_the_dashboards_own_launcher_names_its_window(monkeypatch):
    from tabmancer import shortcuts

    monkeypatch.setattr(shortcuts, "_windows_terminal", lambda: "wt.exe")
    monkeypatch.setattr(shortcuts.shutil, "which", lambda name: {"tabmancer": "tabmancer.exe"}.get(name))
    assert shortcuts.picker_argv([]) == ["wt.exe", "-w", "tabmancer", "new-tab", "--title", "tabmancer",
                                         "tabmancer.exe", "--tabs-window", "tabmancer"]
    workspace = shortcuts.picker_argv(["open", "pcb"], title="pcb (Claude)")
    assert workspace[:3] == ["wt.exe", "-w", "new"] and "--tabs-window" not in workspace
    monkeypatch.setattr(teams, "_tabmancer_cmd", lambda: ("tabmancer",))
    line = teamwatch.wt_command("shop", "", None, tabs_window="tabmancer")
    assert line[-7:] == ["tabmancer", "--terminal", "--tabs-window", "tabmancer", "team", "watch", "shop"]


def test_the_monitors_window_runs_tabmancer_itself(monkeypatch, tmp_path):
    monkeypatch.setattr(teams, "_tabmancer_cmd", lambda: ("tabmancer",))
    line = teamwatch.wt_command("shop;now", str(tmp_path), (-1920, 0))
    assert line[:3] == ["wt.exe", "-w", "tabmancer-watch-shop-now"]
    assert line[3:5] == ["--pos", "-1880,40"] and "--maximized" in line
    assert line[line.index("--title") + 1] == r"tabmancer · shop\;now"
    assert line[-5:] == ["tabmancer", "--terminal", "team", "watch", r"shop\;now"]  # no shell: q closes the tab
    assert not any(word in line for word in ("pwsh.exe", "powershell.exe", "-Command", "--"))
    assert "--suppressApplicationTitle" not in line  # T retitles the tab, and M finds it by the new name
    assert "--pos" not in teamwatch.wt_command("shop", "", None)


def test_d_with_no_dashboard_opens_it_in_a_window_of_its_own(monkeypatch):
    started = []
    monkeypatch.setattr(teamwatch.desktop, "available", lambda: False)  # no Qt: the terminal dashboard
    monkeypatch.setattr(teamwatch, "terminal_kind", lambda: "windows-terminal")
    monkeypatch.setattr(teamwatch.subprocess, "Popen", lambda args, **kw: started.append(args))
    monkeypatch.setattr(teams, "_tabmancer_cmd", lambda: ("tabmancer",))
    assert teamwatch.open_dashboard("tabmancer") == "The dashboard opens in a new tab."
    assert started[0][:3] == ["wt.exe", "-w", "tabmancer"]  # named ("0" would be the monitor's own window)
    assert started[0][-4:] == ["tabmancer", "--terminal", "--tabs-window", "tabmancer"]  # told the name, and
    # the terminal dashboard, as the monitor is the terminal one
    monkeypatch.setattr(teamwatch.focus, "focus_tab", lambda title: True)
    assert teamwatch.open_dashboard("tabmancer") == "" and len(started) == 1


def test_d_with_qt_brings_the_window_never_a_second_terminal_dashboard(monkeypatch):
    """The window is the dashboard: D runs the window's own command, which brings an open window to the front
    (its knock) or opens it. A terminal dashboard's tab open (tabmancer --terminal) is still brought first."""
    from tabmancer import shortcuts

    started = []
    monkeypatch.setattr(teamwatch.desktop, "available", lambda: True)
    monkeypatch.setattr(teamwatch, "terminal_kind", lambda: "windows-terminal")
    monkeypatch.setattr(teamwatch.subprocess, "Popen", lambda args, **kw: started.append((args, kw["env"])))
    monkeypatch.setattr(teamwatch.focus, "focus_tab", lambda title: False)
    monkeypatch.setattr(shortcuts, "window_argv", lambda: ["C:/bin/tabmancer-desktop.exe"])
    monkeypatch.setenv("WT_SESSION", "the-monitors-tab")
    assert teamwatch.open_dashboard("tabmancer").startswith("The dashboard's window")
    (args, env), = started
    assert args == ["C:/bin/tabmancer-desktop.exe"]  # no wt.exe, no --terminal
    assert "WT_SESSION" not in env and env.get("PATH")  # as the shortcut starts it: tabs to its named window
    monkeypatch.setattr(teamwatch.focus, "focus_tab", lambda title: True)
    assert teamwatch.open_dashboard("tabmancer") == "" and len(started) == 1


def test_team_watch_picks_the_team(monkeypatch, shop):
    assert cli.watched_team("SHOP") == ("shop", "")
    assert cli.watched_team("nope")[1].startswith("There is no team nope")
    monkeypatch.setattr(teams, "live_names", lambda: {shop.session_name(shop.members[0]): {}})
    assert cli.watched_team("") == ("shop", "")  # the one team with members open
    monkeypatch.setattr(teams, "live_names", dict)
    assert cli.watched_team("") == ("", "")  # none or several: the monitor asks with the list



def test_the_monitor_takes_the_dashboards_fresh_reading(fake_home):
    now = datetime(2026, 11, 20, 12, 0)
    assert usage.latest(now=now) is None  # nothing recorded yet
    usage.record([usage.Limit("session", 40, datetime(2026, 11, 20, 14, 0), "2pm")], now=now - timedelta(minutes=4))
    (limit,) = usage.latest(now=now)
    assert (limit.label, limit.percent, limit.resets) == ("session", 40, datetime(2026, 11, 20, 14, 0))
    assert usage.latest(now=now + timedelta(minutes=12)) is None  # too old: read again
