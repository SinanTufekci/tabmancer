"""Plan limit readings are an account's: each one names the Claude account signed in while it was read,
the stats chart and forecast one account's, and where you choose to go on says how the other
accounts' limits stood when last read."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from test_accounts import MINE, MINE_NAME, TEAM_A, claude_in

from tabmancer import usage
from tabmancer.accounts import Account
from tabmancer.config import config_dir
from tabmancer.usage import Limit

NOW = datetime(2026, 11, 23, 12, 0)
TEAM = Account("claude", "s@example.com", "Team", "acc-1", TEAM_A, "Example Labs", "claude_team")
PERSONAL = Account("claude", "s@example.com", "Max 5x", "acc-1", MINE, MINE_NAME, "claude_max")


def lines() -> list[dict]:
    path = config_dir() / usage.HISTORY_FILE
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def test_a_reading_names_its_account_and_the_history_is_filtered_by_it():
    usage.record([Limit("session", 10, None, "")], now=NOW - timedelta(hours=3))  # from before: no account
    usage.record([Limit("session", 20, None, "")], now=NOW - timedelta(hours=2), account=TEAM.key)
    usage.record([Limit("session", 70, None, "")], now=NOW - timedelta(hours=1), account=PERSONAL.key)
    assert [line.get("account") for line in lines()] == [None, TEAM.key, PERSONAL.key]
    assert [r.percent for r in usage.history(1, NOW)] == [10, 20, 70]  # no filter: all, the old line too
    assert [r.percent for r in usage.history(1, NOW, TEAM.key)] == [20]  # the old line is no one's
    assert [r.account for r in usage.history(1, NOW)] == ["", TEAM.key, PERSONAL.key]


def test_the_forecast_is_one_accounts():
    readings = [usage.Reading(NOW - timedelta(minutes=60 - m), "session", p, NOW + timedelta(hours=2), who)
                for m, p, who in [(0, 10, TEAM.key), (10, 90, PERSONAL.key), (30, 20, TEAM.key),
                                  (40, 95, PERSONAL.key), (60, 30, TEAM.key)]]
    team = usage.forecast(readings, "session", NOW, TEAM.key)
    assert team is not None and team.percent == 30 and round(team.per_hour) == 20
    assert usage.forecast(readings, "session", NOW, "someone-else") is None


def test_the_monitor_takes_no_other_accounts_reading():
    usage.record([Limit("session", 40, None, "")], now=NOW - timedelta(minutes=4), account=PERSONAL.key)
    assert usage.latest(now=NOW, account=TEAM.key) is None  # signed in with the Team since: read again
    assert [lim.percent for lim in usage.latest(now=NOW, account=PERSONAL.key)] == [40]
    assert [lim.percent for lim in usage.latest(now=NOW)] == [40]
    usage.record([Limit("session", 50, None, "")], now=NOW - timedelta(minutes=2))  # a line from before
    assert [lim.percent for lim in usage.latest(now=NOW, account=TEAM.key)] == [50]


def test_each_accounts_last_reading():
    usage.record([Limit("session", 99, None, "")], now=NOW - timedelta(hours=5))  # no account: not in it
    usage.record([Limit("session", 20, None, "")], now=NOW - timedelta(hours=4), account=TEAM.key)
    usage.record([Limit("session", 100, NOW + timedelta(hours=1), ""), Limit("codex 5h", 3, None, "")],
                 now=NOW - timedelta(hours=3), account=PERSONAL.key)
    usage.record([Limit("session", 35, None, "")], now=NOW - timedelta(hours=2), account=TEAM.key)
    last = usage.last_by_account()
    assert set(last) == {TEAM.key, PERSONAL.key}
    assert last[TEAM.key][0] == NOW - timedelta(hours=2) and [lim.percent for lim in last[TEAM.key][1]] == [35]
    assert [lim.label for lim in last[PERSONAL.key][1]] == ["session"]  # Codex's are not this account's


def test_the_last_reading_in_words():
    read = NOW - timedelta(hours=2)
    full = [Limit("session", 100, NOW.replace(hour=16), ""), Limit("week", 40, NOW + timedelta(days=3), ""),
            Limit("week Fable", 12, None, "")]
    assert usage.last_words(read, full, NOW) == "session 100% · opens 16:00 · week 40%, resets Thu 12:00 · read 2h00m ago"
    passed = [Limit("session", 100, NOW - timedelta(minutes=5), ""), Limit("week", 40, NOW - timedelta(hours=1), "")]
    assert usage.last_words(read, passed, NOW) == "session probably open · week reset since · read 2h00m ago"
    tomorrow = [Limit("week Fable", 100, datetime(2026, 11, 24, 9, 0), "")]  # a model's week, in the way
    assert usage.last_words(NOW, tomorrow, NOW) == "week Fable 100% · opens Tue 09:00 · read just now"


def test_the_last_reading_for_two_columns():
    def said(*limits):
        return usage.window_words([Limit(label, percent, resets, "") for label, percent, resets in limits], NOW)

    soon, later, past = NOW.replace(hour=16), NOW + timedelta(days=3, hours=2), NOW - timedelta(hours=1)  # NOW is a Monday
    assert said(("session", 70, soon), ("week", 41, later)) == [("70% · resets 16:00", False), ("41% · resets Thu 14:00", False)]
    assert said(("session", 100, soon), ("week", 100, later)) == [("100% · opens 16:00", True), ("100% · opens Thu 14:00", True)]
    assert said(("session", 100, past), ("week", 41, past)) == [("probably open", False), ("reset since", False)]
    assert said(("session", 9, NOW + timedelta(hours=13)), ("week", 41, None)) == [("9% · resets 01:00", False), ("41%", False)]
    assert said(("week", 41, later), ("week Fable", 100, later)) == [("", False), ("Fable 100% · opens Thu 14:00", True)]
    assert said(("week", 41, later), ("week Fable", 100, past))[1] == ("41% · resets Thu 14:00", False)
    assert said(("week", 100, None))[1] == ("100%", True)


def test_the_chart_is_the_signed_in_accounts_once_there_are_two():
    usage.record([Limit("session", 10, None, "")], now=NOW - timedelta(hours=2))
    assert usage.chart_account(TEAM.key, 1, NOW) is None  # old lines only: all of them
    usage.record([Limit("session", 20, None, "")], now=NOW - timedelta(hours=1), account=TEAM.key)
    assert usage.chart_account(TEAM.key, 1, NOW) is None  # one account: still all
    usage.record([Limit("session", 90, None, "")], now=NOW - timedelta(minutes=30), account=PERSONAL.key)
    assert usage.chart_account(TEAM.key, 1, NOW) == TEAM.key
    assert usage.chart_account(None, 1, NOW) is None


def test_an_export_names_no_account_by_its_ids(fake_home):
    """An export gets shared: whose each reading is says "account 1", "account 2", never their ids."""
    import re
    import uuid

    from tabmancer import stats, tokens

    ids = [str(uuid.uuid4()) for _ in range(3)]
    claude_in(fake_home, account=ids[0], org=ids[2])  # signed in now: the second account below
    now = datetime.now()
    usage.record([Limit("session", 10, None, "")], now=now - timedelta(hours=3))  # from before: no one's
    usage.record([Limit("session", 20, None, "")], now=now - timedelta(hours=2), account=f"{ids[0]}:{ids[1]}")
    usage.record([Limit("session", 30, None, "")], now=now - timedelta(hours=1), account=f"{ids[0]}:{ids[2]}")
    data = stats.export(tokens.collect(7), {})
    assert [{k: v for k, v in r.items() if k in ("percent", "account", "current")} for r in data["limits"]] == [
        {"percent": 10}, {"percent": 20, "account": "account 1"},
        {"percent": 30, "account": "account 2", "current": True}]
    text = json.dumps(data)
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text)
    assert not any(one in text for one in ids)


# --- F3: a limit's note says how the other account stood -----------------------------------------
def clock(moment: datetime) -> str:
    return f"{moment:%H:%M}"


def test_a_limits_note_names_the_other_account_with_room():
    opens = NOW.replace(hour=16)
    room = ("b@example.com", NOW - timedelta(minutes=45), [Limit("session", 12, NOW + timedelta(hours=2), ""),
                                                           Limit("week", 40, NOW + timedelta(days=2), "")])
    full = ("c@example.com", NOW - timedelta(hours=1), [Limit("session", 100, NOW.replace(hour=14), "")])
    line, part = usage.other_accounts("a@example.com", opens, [full, room], clock, NOW)
    assert line == "a@example.com: limit reached (opens 16:00) · b@example.com has room (session 12%, 45m ago): A to switch"
    assert part == "b@example.com has room (session 12%, 45m ago): A to switch"
    lifted = ("c@example.com", NOW - timedelta(hours=6), [Limit("session", 100, NOW - timedelta(hours=1), "")])
    assert usage.other_accounts("a@example.com", opens, [lifted], clock, NOW)[1] == \
        "c@example.com has room (session probably open, 6h00m ago): A to switch"  # its reset has passed
    stale = ("c@example.com", NOW - timedelta(hours=6), [Limit("session", 30, NOW - timedelta(hours=1), "")])
    assert usage.other_accounts("a@example.com", opens, [stale], clock, NOW)[1] == \
        "c@example.com has room (session reset since, 6h00m ago): A to switch"  # as A says it (last_words)


def test_a_limits_note_says_when_all_are_full_and_nothing_with_no_reading():
    opens = NOW.replace(hour=16)
    full = ("c@example.com", NOW - timedelta(hours=1), [Limit("session", 100, NOW.replace(hour=14), "")])
    assert usage.other_accounts("a@example.com", opens, [full], clock, NOW) == ("both full · earliest 14:00",) * 2
    week = ("d@example.com", NOW, [Limit("week", 100, NOW + timedelta(days=1), "")])
    assert usage.other_accounts("a@example.com", opens, [full, week], clock, NOW)[0] == "all full · earliest 14:00"
    assert usage.other_accounts("a@example.com", opens, [], clock, NOW) == ("", "")
