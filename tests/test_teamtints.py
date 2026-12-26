"""The colours you gave your teams: whose they are, and what becomes of them."""

from __future__ import annotations

import pytest

from tabmancer import teams, teamtints
from tabmancer.config import config_dir, read_json, write_json

LEMON, MINT = teamtints.COLOURS["Lemon"], teamtints.COLOURS["Mint"]
FIRST, SECOND = "2026-01-01T10:00:00+00:00", "2026-02-02T10:00:00+00:00"


@pytest.fixture(autouse=True)
def tints(monkeypatch, fake_home):
    made = teamtints.Tints()
    monkeypatch.setattr(teamtints, "CHOSEN", made)
    return made


def again() -> teamtints.Tints:
    """As the next start of tabmancer has them."""
    made = teamtints.Tints()
    made.load()
    return made


def test_a_colour_is_there_at_the_next_start_and_only_for_the_team_it_was_given(tints):
    assert tints.choose("shop", FIRST, LEMON) and tints.of("shop", FIRST) == LEMON
    assert again().of("shop", FIRST) == LEMON
    assert again().of("shop", SECOND) == "" and again().of("docs", FIRST) == ""  # another team of its name
    assert tints.choose("shop", FIRST, "") and tints.of("shop", FIRST) == again().of("shop", FIRST) == ""


def test_the_demo_writes_none_down(tints):
    assert tints.choose("shop", FIRST, LEMON, keep=False) and tints.of("shop", FIRST) == LEMON
    assert not (config_dir() / teamtints.FILE).exists()


def test_another_windows_choice_is_not_written_over(tints):
    other = again()
    assert tints.choose("shop", FIRST, LEMON) and other.choose("docs", FIRST, MINT)
    assert {name: again().of(name, FIRST) for name in ("shop", "docs")} == {"shop": LEMON, "docs": MINT}


def test_a_deleted_teams_colour_goes(tints):
    team = teams.new_team("shop", ".", "a goal", teams.parse_members("lead: plans\napi: builds"))
    teams.make(team)
    tints.choose("shop", team.created, LEMON)
    tints.choose("docs", FIRST, MINT)
    teams.drop("shop")
    assert tints.of("shop", team.created) == again().of("shop", team.created) == "" and again().of("docs", FIRST) == MINT


def test_the_next_generation_of_a_team_has_its_colour_in_every_window(tints):
    tints.choose("shop", FIRST, LEMON)
    other = again()
    teamtints.follow("shop", FIRST, SECOND)
    assert tints.of("shop", SECOND) == again().of("shop", SECOND) == other.of("shop", SECOND) == LEMON
    teamtints.follow("shop", FIRST, "later")  # not of that one any more
    assert again().of("shop", SECOND) == LEMON


def test_what_is_in_the_file_and_no_colour_of_ours_is_left_out_and_left_there(tints):
    write_json(teamtints.FILE, {"later": 1, "teams": {"shop": {"tint": "#123456", "made": FIRST}, "docs": "odd", "web": {"tint": MINT, "made": FIRST}}})
    assert again().kept == {"web": (MINT, FIRST)}
    tints.choose("infra", FIRST, LEMON)
    saved = read_json(teamtints.FILE)
    assert saved["later"] == 1 and set(saved["teams"]) == {"shop", "docs", "web", "infra"}


def test_a_colour_that_cannot_be_written_down_is_told_and_stays_for_now(tints, monkeypatch):
    def refuse(*_a, **_k):
        raise OSError("full")

    monkeypatch.setattr(teamtints, "write_json", refuse)
    assert not tints.choose("shop", FIRST, LEMON) and tints.of("shop", FIRST) == LEMON
