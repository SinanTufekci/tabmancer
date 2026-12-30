"""The made-up mornings (awayworld.py) are read as they are meant: what the "while you were away" summary is told of
them stands on this."""

from __future__ import annotations

from datetime import datetime

import awayworld
import pytest

from tabmancer import sessions, shutdowns, teambus
from tabmancer.sessions import Exit, Status


@pytest.fixture
def world(fake_home, tmp_path, monkeypatch) -> awayworld.World:
    return awayworld.World(fake_home, tmp_path, monkeypatch)


def read() -> dict:
    return {s.session_id: s for s in sessions.find_sessions(days=14)}


@pytest.mark.parametrize("morning", awayworld.MORNINGS, ids=lambda m: m.__name__)
def test_every_morning_is_written_and_read(world, morning):
    since, expected = morning(world)
    found = read()
    assert found and since < world.now
    for name in expected.waiting | expected.stuck | expected.done:
        assert name in found or any(s.startswith(f"{name}-") for s in found), name


def test_the_one_that_asked_waits_and_the_others_had_their_answer(world):
    awayworld.member_asked(world)
    found = read()
    assert found["shop-api"].exit is Exit.RUNNING and found["shop-api"].live_state == "waiting"
    assert "Which currency?" in found["shop-api"].asked
    assert found["shop-ui"].live_state == "idle"


def test_a_limit_gone_on_is_done_and_one_left_is_a_limit(world):
    awayworld.limit_went_on(world)
    assert read()["data"].last_reply == "Done."
    world.live.clear()
    assert read()["data"].status is Status.DONE
    awayworld.limit_still_there(world)
    stopped = read()["data"]
    assert stopped.status is Status.LIMIT and stopped.resets > world.now


def test_shut_under_it_the_session_was_cut_off_at_the_shutdown(fake_home, tmp_path, monkeypatch):
    # A killed session went down with the machine only within a day of the real clock: seven hours before a nine in the
    # morning that is yesterday's is more than that from three to nine at night (CI, 2026-12-30).
    world = awayworld.World(fake_home, tmp_path, monkeypatch, now=datetime.now())
    awayworld.shut_midway(world)
    build = read()["build"]
    assert build.status is Status.CUT_OFF and build.exit is not Exit.RUNNING
    assert shutdowns.open_at_shutdown([build], shutdowns.recent_shutdowns()) == {"build"}


def test_talk_alone_is_on_the_bus_at_its_own_times(world):
    awayworld.only_talk(world)
    said = teambus.messages("shop")
    assert [m["from"] for m in said] == ["api", "lead", "ui"]
    assert said[0]["at"] == world.ago(8)
