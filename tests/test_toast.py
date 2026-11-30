"""Desktop notifications: a session that wants you back is told outside the dashboard too,
unless you are looking at the dashboard."""

from __future__ import annotations

import subprocess

from tabmancer import cli, toast
from tabmancer.config import read_json
from tabmancer.toast import show as real_show  # taken before conftest stubs it out


def test_windows_shows_it_unless_the_dashboard_tab_is_in_front(monkeypatch):
    runs = []

    class Result:
        returncode = 4

    def run(argv, **kw):
        runs.append((argv, kw["env"]))
        return Result()

    monkeypatch.setattr(toast.sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "run", run)
    assert real_show("web-app: waiting for you", 'Fix the "login" <loop> & more', "tabmancer") == toast.LOOKING
    argv, env = runs[0]
    assert argv[0] == "powershell.exe"  # Windows PowerShell: pwsh cannot load the WinRT toast types
    assert env["CCR_TOAST_BODY"] == 'Fix the "login" <loop> & more'  # as is: no quoting, no escaping
    assert env["CCR_DASHBOARD"] == "tabmancer"
    Result.returncode = 0
    assert real_show("t", "b", "tabmancer") == toast.SHOWN
    Result.returncode = 1
    assert real_show("t", "b", "tabmancer") == toast.FAILED


def test_notifications_can_be_turned_off(fake_home, capsys):
    assert toast.enabled()
    cli.main(["notifications", "off"])
    assert read_json("config.json")["desktop_notifications"] is False and not toast.enabled()
    assert "off" in capsys.readouterr().out
    cli.main(["notifications", "on"])
    assert toast.enabled()
