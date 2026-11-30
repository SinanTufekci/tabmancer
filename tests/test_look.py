"""How the dashboard looks: one meaning per colour, bold numbers with what they count beside
them, project counts lined up, and a preview whose words are indented beside their labels."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from tabmancer.tokens import Event, Report, Tokens


def test_hourly_adds_up_today_by_the_hour():
    now = datetime.now()
    midnight = datetime.combine(date.today(), datetime.min.time())
    events = [Event("a", int((midnight - timedelta(hours=23)).timestamp()), "m", Tokens(output=99), [], []),
              Event("a", int(midnight.timestamp()) + 60, "m", Tokens(output=5), [], []),
              Event("b", int(now.timestamp()) - 1, "m", Tokens(input=7), [], [])]
    report = Report(first=date.today(), days=1, events=events)
    hours = report.hourly()
    assert len(hours) == now.hour + 1 and sum(hours) == 12  # yesterday's 99 left out
    assert hours[now.hour] >= 7
