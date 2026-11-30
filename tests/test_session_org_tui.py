"""The terminal dashboard's part of test_session_org.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from test_accounts import MINE, MINE_NAME, TEAM_A, claude_in
from test_limits import stopped_at
from test_limits_tui import wait_for
from test_session_org import TEAM_B, called, credential, owner, prompt, transcript


async def test_c_says_where_a_conversation_from_another_organisation_goes(fake_home):
    from textual.widgets import Label, OptionList

    from tabmancer.app import LimitDialog, SessionPicker

    claude_in(fake_home, org=MINE, kind="claude_max", name=MINE_NAME)  # signed in to the personal plan now
    transcript(fake_home, "lim", [owner(TEAM_A), credential(TEAM_A), prompt(), called("mcp__claude-in-chrome__find"),
                                  stopped_at("You've hit your session limit · resets 11:59pm")])
    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 50)) as pilot:
        await wait_for(pilot, lambda: "lim" in app.sessions and app.account is not None)
        await pilot.press("c")
        await wait_for(pilot, lambda: isinstance(app.screen, LimitDialog))
        said = str(app.screen.query_one(".away", Label).render())
        assert said == ("One of the ticked ran on another organisation: its conversation goes to your personal "
                        "account if it goes on (browser content in it).")
        ways = app.screen.query_one("#ways", OptionList)
        assert ways.get_option_at_index(ways.highlighted).id == "handover"  # the handover first
        assert "only a digest goes" in str(ways.get_option_at_index(ways.highlighted).prompt)
        await pilot.press("escape")


async def test_c_says_nothing_within_one_organisation_or_when_it_is_not_known(fake_home):
    from textual.widgets import Label, OptionList

    from tabmancer.app import LimitDialog, SessionPicker

    claude_in(fake_home, account="acc-2")  # another seat in the same Team: the same organisation
    transcript(fake_home, "lim", [owner(TEAM_A), credential(TEAM_A), prompt(), called("mcp__claude-in-chrome__find"),
                                  stopped_at("You've hit your session limit · resets 11:59pm")])
    transcript(fake_home, "old", [prompt(), stopped_at("You've hit your session limit · resets 11:59pm")])
    app = SessionPicker(days=14)
    async with app.run_test(size=(160, 50)) as pilot:
        await wait_for(pilot, lambda: {"lim", "old"} <= app.sessions.keys() and app.account is not None)
        await pilot.press("c")
        await wait_for(pilot, lambda: isinstance(app.screen, LimitDialog))
        assert str(app.screen.query_one(".away", Label).render()) == ""
        ways = app.screen.query_one("#ways", OptionList)
        assert ways.get_option_at_index(ways.highlighted).id != "handover"
        assert "only a digest goes" not in str(ways.get_option_at_index(2).prompt)
        await pilot.press("escape")


async def test_a_handover_and_a_summary_say_where_it_goes_and_go_on(fake_home, monkeypatch):
    from tabmancer.app import SessionPicker

    claude_in(fake_home, org=TEAM_B, name="Other Co")
    transcript(fake_home, "a", [owner(TEAM_A), credential(TEAM_A), prompt(), called("mcp__claude_ai_Gmail__get_message")])
    app = SessionPicker(days=14)
    said, handed, summed = [], [], []
    async with app.run_test(size=(160, 50)) as pilot:
        await wait_for(pilot, lambda: "a" in app.sessions and app.account is not None)
        monkeypatch.setattr(app, "notify", lambda text, **_: said.append(text))
        monkeypatch.setattr(app, "hand_over", lambda session, how: handed.append(how))
        monkeypatch.setattr(app, "run_summary", lambda session: summed.append(session.session_id))
        app.start_handover(app.sessions["a"], "transcript")
        assert handed == ["transcript"]  # said, not stopped
        assert said[0] == "demo ran on another organisation: a digest of it goes to the Other Co organisation (mail content in it)."
        app.start_handover(app.sessions["a"], "self")
        assert "its whole conversation goes" in said[2]
        monkeypatch.setattr(app, "current", lambda: app.sessions["a"])
        app.action_summarize()  # s on its row
        assert summed == ["a"] and said[-1].startswith("demo ran on another organisation: a digest of it goes")
        claude_in(fake_home, org=TEAM_A)  # back on the organisation it ran on: nothing to say
        app.account = None
        app.show_accounts()
        said.clear()
        app.tell_elsewhere(app.sessions["a"], "a digest of it")
        assert said == []
