"""What the bar says of each CLI's limits: its name, and which window a share is of."""

from datetime import datetime, timedelta

from tabmancer.desktop import limitrows
from tabmancer.desktop.limitrows import UNREAD, rows
from tabmancer.usage import Limit

NOW = datetime(2026, 5, 4, 12, 0)
SOON, LATER = NOW + timedelta(hours=2, minutes=9), NOW + timedelta(days=4)


def said(found) -> list:
    return [(row.name, [(line.word, line.percent) for line in row.lines] or row.said) for row in found]


def test_each_cli_by_its_name_and_each_window_by_its_word():
    bar = {"limits": [Limit("Antigravity 5h", 47, SOON, ""), Limit("Antigravity week", 22, LATER, "")], "parts": []}
    limits = [Limit("session", 34, SOON, ""), Limit("week", 61, LATER, ""), Limit("codex week", 88, LATER, ""), Limit("codex 5h", 12, SOON, "")]
    three = [("Claude", [("5-hour", 34), ("weekly", 61)]), ("Codex", [("5-hour", 12), ("weekly", 88)]), ("Antigravity", [("5-hour", 47), ("weekly", 22)])]
    assert said(rows(limits, bar)) == three
    assert said(rows(limits, bar, agy_first=True)) == [three[2], *three[:2]]
    assert rows(limits)[1].tip(NOW) == "Codex\n5-hour: 12% used, starts anew in 2h09m\nweekly: 88% used, starts anew in 4d"


def test_only_what_was_read_is_said():
    assert said(rows([Limit("codex week", 40, None, "")])) == [("Codex", [("weekly", 40)])]  # no 5-hour line made up
    assert rows([]) == [] == rows([], {})
    assert said(rows([], {}, on=["claude", "codex"])) == [("Claude", UNREAD), ("Codex", UNREAD)]
    for words, expected in (("Antigravity quota not read", UNREAD), ("Antigravity quota read 14:59", "read 14:59")):
        assert said(rows([], {"limits": [], "parts": [(words, "unknown")]})) == [("Antigravity", expected)]


def test_a_models_own_limit_and_another_account_say_whose_they_are():
    limits = [Limit("session", 34, None, ""), Limit("week", 61, None, ""), Limit("week Fable", 72, None, ""), Limit("week Haiku", 9, None, "")]
    assert said(rows(limits)) == [("Claude", [("5-hour", 34), ("weekly", 61), ("Fable weekly", 72)])]
    work = [Limit("work session", 12, None, ""), Limit("work week", 70, None, "")]
    assert said(rows([*limits[:2], *work])) == [("Claude", [("5-hour", 34), ("weekly", 61)]), ("Claude work", [("5-hour", 12), ("weekly", 70)])]
    assert [row.name for row in rows([*limits[:2], work[0]])] == ["Claude"]  # half empty: not worth the room
    assert said(rows([Limit("codex spark 5h", 3, None, ""), Limit("codex 5h", 1, None, "")])) == [("Codex", [("5-hour", 1), ("spark 5-hour", 3)])]
    groups = [Limit("Antigravity Gemini models 5h", 5, None, ""), Limit("Antigravity Other week", 9, None, "")]
    assert [word for word, _ in said(rows([], {"limits": groups}))[0][1]] == ["Gemini models 5-hour", "Other weekly"]


def test_the_windows_words():
    assert [limitrows.window(word) for word in ("session", "5h", "day", "week", "month", "3d", "90m", "limit")] == [
        "5-hour", "5-hour", "daily", "weekly", "monthly", "3-day", "90-minute", "limit"]
