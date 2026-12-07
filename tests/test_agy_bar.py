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
    assert agy.bar_view() == {
        "limits": [], "parts": [("Antigravity quota not read", "unknown")], "all_out": None, "said": "",
    }
    assert here["asked"] == 0  # the bar never runs agy itself
    monkeypatch.setattr(agy, "installed", lambda: None)
    assert agy.bar_view() == {}


def test_shared_gemini_quota_deduplicates_neon_and_hydrogen_and_uses_used_percent(here):
    read(here, TABLE)
    bar = agy.bar_view()
    assert len(bar["limits"]) == 1  # Neon and Hydrogen share Gemini Models: never shown twice
    assert bar["limits"][0].label == "Antigravity week" and bar["limits"][0].percent == 46
    assert bar["parts"] == [("Antigravity week 46%", "ok")]

    # Both 5h and week rows: 5h first, week second, rendered in the exact same 8-cell bar style as Claude/Codex
    both = (
        "Gemini Models\tWeekly Limit Remaining\t86%\t2099-11-25T08:53:36Z\n"
        "Gemini Models\tFive Hour Limit Remaining\t48%\t2099-11-25T06:53:36Z\n"
        "Claude and GPT models\tWeekly Limit Remaining\t100%\t1970-01-01T00:00:00Z\n"
    )
    read(here, both)
    bar = agy.bar_view()
    assert [(lim.label, lim.percent) for lim in bar["limits"]] == [("Antigravity 5h", 52), ("Antigravity week", 14)]
    rendered = "".join(words for words, _ in VM.usage_parts([], VM.agy_bar_items(bar)))
    assert "Antigravity 5h ▰▰▰▰▱▱▱▱ 52%" in rendered
    assert "   week ▰▱▱▱▱▱▱▱ 14%" in rendered
    assert "Neon" not in rendered and "Hydrogen" not in rendered and "Claude" not in rendered

    read(here, TABLE.replace("54%", "9%", 1))
    assert agy.bar_view()["limits"][0].percent == 91
    assert agy.bar_view()["parts"] == [("Antigravity week 91%", "out")]
    assert not any("Argon" in lim.label for lim in agy.bar_view()["limits"])  # off the chain: not shown


def test_one_model_out_keeps_bar_and_does_not_alert_all_out(here):
    read(here, TABLE)
    neon_out()
    bar = agy.bar_view()
    assert bar["all_out"] is None and bar["said"] == ""
    assert bar["limits"][0].label == "Antigravity week" and bar["limits"][0].percent == 46


def test_every_model_out_tells_bit_which_and_until_when(here):
    read(here, BOTH_OUT)
    bar = agy.bar_view()
    assert bar["limits"][0].percent == 100 and bar["parts"][0][1] == "out"
    assert bar["all_out"] is not None and bar["all_out"].tzinfo is None  # local, as the bar shows it
    assert bar["said"].startswith("Antigravity: Neon and Hydrogen out until ") and "pick one or wait" in bar["said"]
    stale = agy.bar_view(now=datetime.now(timezone.utc) + timedelta(hours=3))  # a read too old says nothing now
    assert stale["limits"] == []
    assert [tone for _, tone in stale["parts"]] == ["unknown"] and stale["parts"][0][0].startswith("Antigravity quota read ")
    assert here["asked"] == 1  # the one read the test made


def test_the_top_bar_says_agy_once_whatever_the_chain_says():
    """The bar's words render Antigravity bars in Claude/Codex style without repeating 'Antigravity', and
    fallback status lines never double-prefix 'Antigravity'."""
    from tabmancer.usage import Limit

    def said(parts) -> str:
        return "".join(words for words, _ in VM.usage_parts([], parts))

    bars = [Limit("Antigravity 5h", 52, None, ""), Limit("Antigravity week", 14, None, "")]
    assert said(bars) == "Antigravity 5h ▰▰▰▰▱▱▱▱ 52%   week ▰▱▱▱▱▱▱▱ 14%"
    assert said([("Antigravity quota read 14:59", "unknown")]) == "Antigravity quota read 14:59"
    assert said([("Antigravity quota not read", "unknown")]) == "Antigravity quota not read"


def test_local_ignores_1970_epoch_and_usage_short_window_handles_agy_5h():
    from tabmancer import usage as usage_mod

    epoch = datetime(1970, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    assert agy._local(epoch) is None
    assert usage_mod.short_window("agy Gemini models 5h") is True
    assert usage_mod.short_window("agy Gemini models 7d") is False


def test_store_uses_agy_when_enabled_and_acting_store_refreshes_quota(here, monkeypatch, tmp_path):
    from tabmancer import clis, store
    from tabmancer import usage as usage_mod

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(clis, "enabled", lambda: ["claude", "agy"])
    assert store.uses_agy([], {}) is True

    here["table"] = TABLE
    agy._last_read = None
    monkeypatch.setattr(usage_mod, "read_all", lambda *a, **kw: [])

    watcher = store.DashboardStore()
    watcher.acts = False
    watcher.read_limits()
    assert here["asked"] == 0  # watcher never spawns agy -p /usage

    actor = store.DashboardStore()
    actor.acts = True
    actor.read_limits()
    assert here["asked"] == 1
    assert [(lim.label, lim.percent) for lim in actor.agy_bar["limits"]] == [("Antigravity week", 46)]

