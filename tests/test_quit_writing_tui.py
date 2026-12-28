"""The terminal dashboard's part of test_quit_writing.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import threading
import time

from tabmancer import app as app_module
from tabmancer import handover, handoverwords, teams
from tabmancer.sessions import Exit, Session, Status

WRITE = 1.0  # how long the writing goes on after the last q
AFTER = 2.0  # what follows the write has this long, then the dashboard is stopped


def run(fake_home, monkeypatch, start, presses: int) -> list[str]:
    """The dashboard, headless: start(app) once it is up, then q pressed `presses` times; what happened, in
    order. The writing ends only after the presses, however slow the machine is; the dashboard is stopped a while after
    it if it has not quit by then."""
    done: list[str] = []
    pressed = threading.Event()
    monkeypatch.setattr(app_module, "open_tabs", lambda launches, *a: done.append(f"opened {launches[0].title}") or [])
    monkeypatch.setattr(app_module.SessionPicker, "notify", lambda self, message, **kw: done.append(f"said {message}"))

    def written(*args):
        assert pressed.wait(30)
        time.sleep(WRITE)
        done.append("written")
        return "## the handover"

    monkeypatch.setattr(handover, "write_itself", written)
    monkeypatch.setattr(handover, "close", lambda session, open_ones, **kw: done.append(f"closed {session.session_id}"))
    monkeypatch.setattr(handover, "work_left", lambda team, members: "")
    monkeypatch.setattr(handover, "write_team", lambda lead, team, left: (written(), "api: a"))
    monkeypatch.setattr(app_module, "close_tabs", lambda names: ("closed", "information"))

    class Picker(app_module.SessionPicker):
        def on_ready(self) -> None:
            self.set_timer(0.3, self.go)

        def go(self) -> None:
            start(self)
            for at in range(presses):
                self.set_timer(0.2 + 0.2 * at, self.press_q)
            self.set_timer(0.2, self.until_written)

        async def press_q(self) -> None:
            done.append("q")
            if done.count("q") == presses:
                pressed.set()  # before it: the last q itself waits for the writing
            await self.run_action("quit")

        def until_written(self) -> None:
            written = "written" in done
            self.set_timer(AFTER if written else 0.2, self.stop if written else self.until_written)

        def stop(self) -> None:
            done.append(f"not quit: {type(self.screen).__name__} on top")
            super().exit(None)

        def exit(self, *args, **kwargs) -> None:
            done.append("quit")
            super().exit(*args, **kwargs)

    Picker(days=14).run(headless=True)
    return done


def opened(fake_home) -> Session:
    return Session(session_id="s1", path=fake_home / "s1.jsonl", cwd=str(fake_home), title="the work",
                   status=Status.RUNNING, exit=Exit.RUNNING, live_state="idle")


def test_q_twice_while_it_writes_its_own_waits_for_it_and_its_fresh_session(fake_home, monkeypatch):
    done = run(fake_home, monkeypatch, lambda app: app.hand_over(opened(fake_home), "self"), presses=2)
    said = [line for line in done if line.startswith("said ")]
    assert "is being written: q again waits for it, then quits." in said[0]
    assert said[1].startswith("said Finishing the handover of")
    order = [line for line in done if line in ("q", "written", "quit") or line.startswith(("opened", "closed"))]
    assert order[:4] == ["closed s1", "q", "q", "written"]  # its old session closed before writing, as h does
    assert order[4].startswith("opened ") and order[4].endswith(": handed over") and order[5:] == ["quit"]


def test_q_once_leaves_it_open_and_the_fresh_session_opens(fake_home, monkeypatch):
    done = run(fake_home, monkeypatch, lambda app: app.hand_over(opened(fake_home), "self"), presses=1)
    assert "quit" not in done and any(line.startswith("opened ") for line in done)
    assert done[-1] == "not quit: Screen on top"


def test_a_teams_handover_dialog_shown_meanwhile_stays_to_be_answered(fake_home, monkeypatch):
    def start(app):
        team = teams.new_team("shop", str(fake_home), "g", teams.parse_members("lead: steer; api: a", lead_ok=True))
        lead = Session(session_id="L", path=fake_home / "L.jsonl", cwd=str(fake_home), title="lead",
                       status=Status.RUNNING, exit=Exit.RUNNING, live_state="idle")
        app.hand_over_team(team, {"lead": lead, "api": None})

    done = run(fake_home, monkeypatch, start, presses=2)
    assert "quit" not in done and done[-1] == "not quit: TeamHandoverDialog on top"
    assert handoverwords.team_written_on_quit("shop").words in [line[len("said "):] for line in done]
