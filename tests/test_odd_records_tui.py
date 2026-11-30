"""The terminal dashboard's part of test_odd_records.py: it needs the terminal extra (skipped without it)."""


from conftest import wait_until
from test_odd_records import ODD, PROMPT, REPLY, transcript

from tabmancer import errorlog, sessions, tokens
from tabmancer.app import SessionPicker
from tabmancer.config import config_dir


async def test_the_dashboard_opens_over_odd_records_and_says_what_it_left_out(fake_home, monkeypatch):
    for name, odd in ODD.items():
        transcript(fake_home, name, PROMPT, REPLY, odd)
    sessions.UNREADABLE.clear()
    sessions.UNREADABLE["TypeError: made up"] += 2  # as if two could not be read
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        for _ in range(200):
            await pilot.pause(0.05)
            # notify() only posts a message: the note is in the list a moment after the sessions are
            if len(app.sessions) == 2 + len(ODD) and any("could not be read" in note.message
                                                         for note in app._notifications):
                break
        assert app.is_running and len(app.sessions) == 2 + len(ODD), sorted(app.sessions)
        notes = [note.message for note in app._notifications]
        assert any("2 transcripts could not be read" in note for note in notes), notes
    sessions.UNREADABLE.clear()


async def test_an_error_in_the_background_is_told_and_logged_and_the_dashboard_stays(fake_home, monkeypatch):
    def broken(days):
        raise ValueError("the token count fell over")

    monkeypatch.setattr(tokens, "collect", broken)
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        app.refresh_tokens()
        await wait_until(pilot, lambda: any("went wrong" in note.message for note in app._notifications))
        assert app.is_running
        told = [note.message for note in app._notifications if "went wrong" in note.message]
        assert told and "the token count fell over" in told[0] and errorlog.LOG in told[0]
    log = (config_dir() / errorlog.LOG).read_text(encoding="utf-8")
    assert "refresh_tokens" in log and "ValueError: the token count fell over" in log
