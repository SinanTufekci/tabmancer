"""The terminal dashboard's part of test_report.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from conftest import wait_until

from tabmancer import report, summarize


async def test_the_report_tab_writes_saves_and_copies(fake_home, monkeypatch, tmp_path):
    from tabmancer import statsview
    from tabmancer.app import SessionPicker

    monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180: "## demo\n- Did the tasks.")
    saved, copied = [], []
    monkeypatch.setattr(report, "save", lambda entry: saved.append(entry) or tmp_path / "r.md")
    monkeypatch.setattr(statsview, "copy_text", lambda app, text: copied.append(text))
    app = SessionPicker(days=14)
    async with app.run_test(size=(150, 44)) as pilot:
        await wait_until(pilot, lambda: app.token_report is not None, "the token report")
        await pilot.press("u")
        screen = app.screen
        await pilot.press("c")  # nothing yet
        assert not copied
        await pilot.press("r")
        assert screen.query_one("TabbedContent").active == "report"
        await wait_until(pilot, lambda: saved and not screen.writing, "the written report")
        assert saved and "- Did the tasks." in saved[0]["text"]
        await pilot.press("c")
        assert copied == [saved[0]["text"]]
