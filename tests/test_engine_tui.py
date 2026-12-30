"""The terminal dashboard's part of test_engine.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from tabmancer import (
    actor,
    engine,
)


def test_the_dashboards_state_is_the_engines():
    """Each forwarded name set on the dashboard is the engine's, and back: one copy, never two."""
    from tabmancer.app import SessionPicker

    app = SessionPicker(days=14)
    assert engine.FORWARDED == ("acts", "sessions", "queued", "queued_elsewhere", "unasked", "handover_targets", "notes",
                                "told_crowded", "reopened", "told_idle",
                                "background_live", "openings", "full_poll_due", "full_polls", "armed", "armed_unsaved",
                                "told_limit", "stopped_on", "limits_said", "actor_misses", "ended", "told_alone", "told_update", "updating_claude",
                                "after_claude_update", "account", "signed_as", "told_agy_out",
                                "handing_team", "kept_handovers", "team_seen", "team_presses")
    for name in engine.FORWARDED:
        value = object()
        setattr(app, name, value)
        assert getattr(app.engine.state, name) is value and name not in vars(app), name
        other = object()
        setattr(app.engine.state, name, other)
        assert getattr(app, name) is other, name
    assert app.engine.front is app


async def test_the_dashboards_timers_are_the_schedule(fake_home, monkeypatch):
    """engine.SCHEDULE is what the terminal dashboard runs: each timer at its seconds, the acting ones
    only while it acts."""
    from tabmancer import claudeupdate, wrapped
    from tabmancer.app import SessionPicker

    started: list[tuple[str, float, str]] = []
    for kind in ("set_interval", "set_timer"):
        real = getattr(SessionPicker, kind)

        def timed(self, seconds, callback=None, *a, kind=kind, real=real, **k):
            started.append((kind, seconds, getattr(callback, "__name__", "")))
            return real(self, seconds, callback, *a, **k)
        monkeypatch.setattr(SessionPicker, kind, timed)
    for name in ("poll_tick", "tick_actor", "refresh_usage", "refresh_tokens", "show_accounts", "refresh_git",
                 "check_updates", "continue_due", "tell_wrapped", "update_claude"):
        def quiet(self, *a, **k):
            return None
        quiet.__name__ = name
        monkeypatch.setattr(SessionPicker, name, quiet)
    monkeypatch.setattr(claudeupdate, "due", lambda *a, **k: False)
    monkeypatch.setattr(wrapped, "due", lambda now=None: False)
    monkeypatch.setattr(actor, "release", lambda: None)
    for acts in (True, False):
        started.clear()
        monkeypatch.setattr(actor, "claim", lambda acts=acts: acts)
        app = SessionPicker(days=14)
        async with app.run_test(size=(120, 30)) as pilot:
            for _ in range(8):
                await pilot.pause(0.05)
            assert app.acts is acts
            for every in engine.SCHEDULE:
                runs = every.acting <= acts
                assert (("set_interval", every.seconds, every.name) in started) is runs, every
                if every.first is not None:
                    assert (("set_timer", every.first, every.name) in started) is runs, every
            assert len(app.actor_timers) == (sum(1 + (e.first is not None) for e in engine.SCHEDULE if e.acting)
                                             if acts else 0)
