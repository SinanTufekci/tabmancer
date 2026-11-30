"""The terminal dashboard's part of test_usage.py: it needs the terminal extra (skipped without it)."""


from conftest import wait_until
from test_usage import NOW, SAMPLE

from tabmancer import usage


async def test_top_bar_shows_session_and_week_limits(fake_home, monkeypatch):
    from tabmancer.app import SessionPicker

    monkeypatch.setattr(usage, "read_usage", lambda: usage.parse(SAMPLE, NOW))
    app = SessionPicker(days=14)
    async with app.run_test() as pilot:
        await wait_until(pilot, lambda: "33%" in str(app.topbar.query_one("#usage").render()))
        shown = str(app.topbar.query_one("#usage").render())
    assert "session" in shown and "33%" in shown and "week" in shown and "74%" in shown
    assert "Fable" not in shown  # a per-model week at 0 % is left out


def test_the_top_bar_always_shows_codex_limits():
    from tabmancer.widgets import TopBar

    shown = []
    bar = TopBar()
    bar.put = lambda part, content: shown.append(content.plain)
    bar.show_usage([usage.Limit("week Fable", 10, None, ""), usage.Limit("codex month", 10, None, "")])
    assert "codex month" in shown[0] and "Fable" not in shown[0]  # a per-model week shows only once it fills
