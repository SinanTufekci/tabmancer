"""The terminal dashboard's part of test_first_run.py: it needs the terminal extra (skipped without it)."""


from conftest import wait_until

from tabmancer.app import SessionPicker


async def test_the_dashboard_says_what_to_do_with_no_sessions():
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await wait_until(pilot, lambda: "No Claude Code sessions yet" in str(app.detail.render()))
        assert "press n" in str(app.detail.render())
        assert any("No sessions here yet" in saying.text for saying in app.mascot.bubbles)
