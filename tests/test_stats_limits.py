"""The plan limits' words, shared by the terminal's stats and the window's rings (statstext.py): the colour a
limit takes as it fills, how it is filling said in words, and the history cut into slices of time."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from tabmancer import usage
from tabmancer.palette import AMBER, GREEN, MUTED, RED
from tabmancer.statstext import (
    _forecast_line,
    _history_chart,
    forecast_words,
    history_slices,
    level_colour,
    limit_words,
    render_limits,
    reset_words,
)

NOW = datetime(2026, 12, 2, 12, 0)


@pytest.mark.parametrize("percent, colour", [(0, GREEN), (59, GREEN), (60, AMBER), (84, AMBER), (85, RED), (100, RED)])
def test_a_limit_is_green_then_amber_from_60_then_red_from_85(percent, colour):
    assert level_colour(percent) == colour


def forecast(percent=40, per_hour=5.0, full_at=None, resets=None):
    return usage.Forecast("session", percent, per_hour, full_at, resets)


def test_how_a_limit_is_filling_is_said_in_words_with_a_colour_and_whether_it_is_bold():
    assert forecast_words(None) == ("Not enough readings since the last reset to tell how fast it fills.", MUTED, False)
    assert forecast_words(forecast(per_hour=0.0)) == ("Not filling right now.", MUTED, False)
    assert forecast_words(forecast(per_hour=0.01))[0] == "Not filling right now."  # the pace's edge
    # full before it resets: red, bold, the moment it is full
    full = NOW + timedelta(hours=3)
    words, colour, bold = forecast_words(forecast(per_hour=20.0, full_at=full, resets=full + timedelta(hours=1)))
    assert words == f"At 20% an hour it is full around {full:%a %H:%M}, before it resets."
    assert (colour, bold) == (RED, True)
    # resets first: where it ends up, amber from 85 %, green below
    soon = datetime.now() + timedelta(hours=2)
    words, colour, bold = forecast_words(forecast(percent=40, per_hour=5.0, resets=soon))
    assert words == "At 5.0% an hour it reaches about 50% by the reset." and (colour, bold) == (GREEN, False)
    words, colour, _ = forecast_words(forecast(percent=60, per_hour=12.5, resets=soon))
    assert words == "At 12% an hour it reaches about 85% by the reset." and colour == AMBER  # 85 is amber
    # no reset time known: only the pace
    assert forecast_words(forecast(per_hour=0.5)) == ("Filling at 0.5% an hour.", GREEN, False)
    # full at its pace and no reset time known: it fills before it resets, as far as anyone can tell
    far = forecast(per_hour=10.0, full_at=NOW + timedelta(hours=9), resets=None)
    assert forecast_words(far)[0].startswith("At 10% an hour it is full around")


def read(percent=40, resets=None, label="session") -> usage.Reading:
    return usage.Reading(NOW, label, percent, resets)


def test_the_terminals_line_is_the_same_words_under_the_charts_gutter():
    full = NOW + timedelta(hours=3)
    guess = forecast(per_hour=20.0, full_at=full, resets=full + timedelta(hours=1))
    line = _forecast_line(read(40, full + timedelta(hours=1)), guess, NOW)
    assert line.plain == " " * 14 + forecast_words(guess)[0]
    assert str(line.style) == f"bold {RED}"
    assert str(_forecast_line(read(40), None, NOW).style) == MUTED
    assert _forecast_line(read(100, NOW + timedelta(days=2)), None, NOW).plain.strip().startswith("Full: it resets")


def test_when_a_limit_resets_how_far_off_or_that_the_time_has_passed():
    assert reset_words(read(resets=NOW + timedelta(hours=2, minutes=5)), NOW) == "resets Wed 14:05 (2h05m)"
    assert reset_words(read(resets=NOW + timedelta(days=3)), NOW) == "resets Sat 12:00 (3d)"
    assert reset_words(read(resets=NOW - timedelta(minutes=1)), NOW) == "was due to reset Wed 11:59"
    assert reset_words(read(resets=NOW), NOW) == "was due to reset Wed 12:00"  # this very moment: passed
    assert reset_words(read(resets=None), NOW) == ""


def test_a_full_limit_says_it_is_full_in_red_and_when_it_resets():
    soon = NOW + timedelta(days=2, hours=5)
    pace = forecast(percent=100, per_hour=1.1, resets=soon)
    assert limit_words(read(100, soon), pace, NOW) == ("Full: it resets Fri 17:00 (2d).", RED, True)
    assert limit_words(read(100, soon), None, NOW)[0] == "Full: it resets Fri 17:00 (2d)."  # no pace needed to say it
    assert limit_words(read(100, None), None, NOW) == ("Full.", RED, True)  # no reset time known
    assert limit_words(read(99, soon), forecast(percent=99, per_hour=1.1, resets=soon), NOW)[0].startswith("At 1.1% an hour")


def test_a_limit_with_nothing_used_says_so_unless_it_is_filling():
    soon = datetime.now() + timedelta(hours=2)
    assert limit_words(read(0, soon), None, NOW) == ("Nothing used yet.", MUTED, False)
    assert limit_words(read(0, soon), forecast(percent=0, per_hour=0.0, resets=soon), NOW)[0] == "Nothing used yet."
    assert limit_words(read(0, soon), forecast(percent=0, per_hour=0.01, resets=soon), NOW)[0] == "Nothing used yet."  # the edge
    filling = limit_words(read(0, soon), forecast(percent=0, per_hour=3.0, resets=soon), NOW)
    assert filling[0].startswith("At 3.0% an hour it reaches") and filling[1] == GREEN
    assert limit_words(read(5, soon), forecast(percent=5, per_hour=0.0, resets=soon), NOW)[0] == "Not filling right now."


def test_a_limit_without_a_pace_yet_says_there_are_too_few_readings():
    soon = NOW + timedelta(hours=2)
    assert limit_words(read(40, soon), None, NOW) == forecast_words(None)
    assert limit_words(read(40, None), None, NOW)[0].startswith("Not enough readings")


def test_a_limit_whose_reset_has_passed_does_not_forecast_from_an_old_reading():
    gone = NOW - timedelta(minutes=30)
    words = ("Its reset time has passed: the next reading shows where it stands.", MUTED, False)
    assert limit_words(read(58, gone), forecast(percent=58, per_hour=5.0, resets=gone), NOW) == words
    assert limit_words(read(100, gone), None, NOW) == words  # not "Full" either: it has reset since
    assert limit_words(read(0, gone), None, NOW) == words
    assert limit_words(read(58, NOW), None, NOW) == words  # the moment itself
    assert limit_words(read(58, NOW + timedelta(seconds=1)), None, NOW) != words


def test_the_history_is_cut_into_slices_of_time_the_highest_reading_in_each():
    start = NOW - timedelta(hours=10)
    reads = [usage.Reading(start + timedelta(minutes=m), "session", p, None)
             for m, p in ((5, 10), (20, 30), (21, 20), (299, 55), (599, 90))]
    slices = history_slices(reads, start, NOW, 10)  # an hour a slice
    assert slices == [30, None, None, None, 55, None, None, None, None, 90]
    # a reading before the start or after the end is not in any slice
    outside = [usage.Reading(start - timedelta(minutes=1), "session", 99, None),
               usage.Reading(NOW + timedelta(minutes=1), "session", 98, None)]
    assert history_slices(outside, start, NOW, 10) == [None] * 10
    assert history_slices([], start, NOW, 4) == [None] * 4
    assert history_slices([usage.Reading(NOW - timedelta(seconds=1), "week", 0, None)], start, NOW, 2) == [None, 0]  # 0 % is a reading


def test_the_terminals_bar_and_history_take_the_colour_of_how_full_the_limit_is():
    start = NOW - timedelta(hours=4)
    reads = [usage.Reading(start + timedelta(minutes=m), "session", p, None) for m, p in ((10, 20), (70, 70), (130, 90))]
    chart = _history_chart(reads, start, NOW, 4)
    assert [str(span.style) for span in chart.spans] == [GREEN, AMBER, RED]
    now = [usage.Reading(NOW, "session", 90, NOW + timedelta(hours=1))]
    line = next(item for item in render_limits(now, "#d97757", NOW).renderables if "▰" in getattr(item, "plain", ""))
    assert [str(span.style) for span in line.spans if "▰" in line.plain[span.start:span.end]] == [RED]
    assert f"bold {RED}" in [str(span.style) for span in line.spans]  # the percent too


def test_the_terminals_limits_still_show_what_they_showed():
    reads = [usage.Reading(NOW - timedelta(minutes=5 * n), "session", 30 + n, NOW + timedelta(hours=2))
             for n in range(30, -1, -1)]
    lines = [item.plain for item in render_limits(reads, "#d97757", NOW).renderables if hasattr(item, "plain")]
    text = "\n".join(lines)
    assert "PLAN LIMITS" in text and "session" in text and "▰" in text and "resets" in text
    assert any(line.strip().startswith("At ") or line.strip().startswith("Not ") for line in lines)  # the forecast
    assert "No readings yet" in render_limits([], "#d97757", NOW).renderables[1].plain


def test_the_terminals_limit_with_a_passed_reset_says_it_was_due_and_a_full_one_says_full():
    gone = [usage.Reading(NOW, "session", 58, NOW - timedelta(minutes=20))]
    text = "\n".join(item.plain for item in render_limits(gone, "#d97757", NOW).renderables if hasattr(item, "plain"))
    assert "was due to reset Wed 11:40" in text and "resets Wed" not in text and "Its reset time has passed" in text
    full = [usage.Reading(NOW, "week", 100, NOW + timedelta(days=2))]
    text = "\n".join(item.plain for item in render_limits(full, "#d97757", NOW).renderables if hasattr(item, "plain"))
    assert "Full: it resets Fri 12:00 (2d)." in text and "reaches about" not in text
