"""agy's chain in the top bar and in Bit (agy.bar_view): from the saved quota only, never an agy run;
shown only while agy is in use, first when agy is the main CLI. Fakes only: no CLI is run."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
import test_agy_picker
from test_agy_picker import BOTH_OUT, TABLE, neon_out

from tabmancer import agy
from tabmancer import viewmodel as VM

usage = test_agy_picker.usage  # agy's /usage as a test sets it: no agy is run


@pytest.fixture
def here(monkeypatch, usage):
    """agy installed, with the /usage the test sets."""
    monkeypatch.setattr(agy, "installed", lambda: "/bin/agy")
    return usage


def read(here, table: str) -> None:
    here["table"] = table
    agy._last_read = None  # a fresh read, as one after REREAD_AFTER
    assert agy.refresh_quota()


def test_nothing_read_says_so_and_agy_missing_shows_nothing(here, monkeypatch):
    assert agy.bar_view() == {"parts": [("Antigravity quota not read", "unknown")], "all_out": None, "said": ""}
    assert here["asked"] == 0  # the bar never runs agy itself
    monkeypatch.setattr(agy, "installed", lambda: None)
    assert agy.bar_view() == {}


def test_each_model_of_the_chain_with_what_is_left(here):
    read(here, TABLE)
    assert agy.bar_view()["parts"] == [("Neon 54% left", "ok"), ("Hydrogen 54% left", "ok")]
    read(here, TABLE.replace("54%", "9%", 1))
    assert agy.bar_view()["parts"] == [("Neon 9% left", "low"), ("Hydrogen 9% left", "low")]
    assert not any("Argon" in words for words, _ in agy.bar_view()["parts"])  # off the chain: not shown


def test_a_model_out_says_till_when_and_the_next_is_still_shown(here):
    read(here, TABLE)
    neon_out()
    (neon, neon_tone), hydrogen = agy.bar_view()["parts"]
    assert neon.startswith("Neon out till ") and neon_tone == "out" and hydrogen == ("Hydrogen 54% left", "ok")
    assert agy.bar_view()["all_out"] is None and agy.bar_view()["said"] == ""


def test_every_model_out_tells_bit_which_and_until_when(here):
    read(here, BOTH_OUT)
    bar = agy.bar_view()
    assert [tone for _, tone in bar["parts"]] == ["out", "out"]
    assert bar["all_out"] is not None and bar["all_out"].tzinfo is None  # local, as the bar shows it
    assert bar["said"].startswith("Antigravity: Neon and Hydrogen out until ") and "pick one or wait" in bar["said"]
    assert all(words.split("till ")[1][:3].isalpha() for words, _ in bar["parts"])  # another day: its weekday
    stale = agy.bar_view(now=datetime.now(timezone.utc) + timedelta(hours=3))  # a read too old says nothing now
    assert [tone for _, tone in stale["parts"]] == ["unknown"] and stale["parts"][0][0].startswith("Antigravity quota read ")
    assert here["asked"] == 1  # the one read the test made


def test_the_top_bar_says_agy_once_whatever_the_chain_says():
    """The bar's words before agy's chain: "Antigravity Neon 54% left · Hydrogen 31% left", and "Antigravity quota read 14:59"
    (seen as "agy agy quota read 14:59" on 2026-11-30), never its name twice."""
    def said(parts) -> str:
        return "".join(words for words, _ in VM.usage_parts([], parts))

    assert said([("Neon 54% left", "ok"), ("Hydrogen 31% left", "ok")]) == "Antigravity Neon 54% left · Hydrogen 31% left"
    assert said([("Antigravity quota read 14:59", "unknown")]) == "Antigravity quota read 14:59"
    assert said([("Antigravity quota not read", "unknown")]) == "Antigravity quota not read"
