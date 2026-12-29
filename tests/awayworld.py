"""Made-up mornings for the "while you were away" summary: transcripts, a team, its bus and the live list, each
record at a time set by hand, and what the summary has to say of them. Nothing here is anyone's own record.

A scenario is written into a world (a made-up home) and gives back its Expected. NOW is the last 09:00, so a
night's work always crosses midnight and the reading of files (which looks at the last days) finds it."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tabmancer import inbox, sessions, shutdowns, teambus, teams

HOUR, MINUTE = timedelta(hours=1), timedelta(minutes=1)


def last_morning() -> datetime:
    """The last 09:00 gone by, local time."""
    now = datetime.now()
    nine = now.replace(hour=9, minute=0, second=0, microsecond=0)
    return nine if nine <= now else nine - timedelta(days=1)


def utc(at: datetime) -> str:
    return at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass
class Expected:
    """What the summary says of a scenario, by session name; a team is told in one line under its own name."""

    waiting: set[str] = field(default_factory=set)  # waits for you
    done: set[str] = field(default_factory=set)  # finished while you were away
    stuck: set[str] = field(default_factory=set)  # stopped, and will not go on by itself
    working: set[str] = field(default_factory=set)  # of done: the teams that are still at work

    @property
    def nothing(self) -> bool:
        return not (self.waiting or self.done or self.stuck)


class World:
    def __init__(self, home: Path, tmp_path: Path, monkeypatch, now: datetime | None = None):
        self.home, self.tmp_path, self.monkeypatch = home, tmp_path, monkeypatch
        self.now = now or last_morning()
        self.live: list[dict] = []
        self.shut: list[datetime] = []
        self.notes: list[inbox.Note] = []  # the inbox, as the summary is handed it
        monkeypatch.setenv("TABMANCER_BUS_DIR", str(tmp_path / "bus"))
        monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False, *more: list(self.live))
        monkeypatch.setattr(shutdowns, "recent_shutdowns", lambda limit=30: list(self.shut))

    def ago(self, hours: float = 0, minutes: float = 0) -> datetime:
        return self.now - hours * HOUR - minutes * MINUTE

    # --- records -----------------------------------------------------------------------------------------

    def asked(self, at: datetime, words: str = "do it") -> dict:
        return {"type": "user", "timestamp": utc(at), "message": {"content": words}}

    def replied(self, at: datetime, words: str = "Done.") -> dict:
        return {"type": "assistant", "timestamp": utc(at),
                "message": {"content": [{"type": "text", "text": words}], "stop_reason": "end_turn"}}

    def calls(self, at: datetime, tool: str = "Bash", **given) -> dict:
        """A tool called and no result yet: at work, or cut off there."""
        given = given or {"command": "make all"}
        return {"type": "assistant", "timestamp": utc(at), "message": {"stop_reason": "tool_use", "content": [
            {"type": "tool_use", "id": f"t{uuid.uuid4().hex[:8]}", "name": tool, "input": given}]}}

    def result(self, at: datetime, call: dict, words: str = "ok") -> dict:
        return {"type": "user", "timestamp": utc(at), "message": {"content": [
            {"type": "tool_result", "tool_use_id": call["message"]["content"][0]["id"], "content": words}]}}

    def peer(self, at: datetime, sender: str, words: str) -> list[dict]:
        """A turn a member's message starts: the message, and nothing of yours."""
        return [{"type": "user", "isMeta": True, "timestamp": utc(at), "message": {"content": words},
                 "origin": {"kind": "peer", "from": "uds:x", "name": sender, "body": words}}]

    def note(self, at: datetime, session_id: str, words: str, team: str = "", who: str = "") -> None:
        self.notes.append(inbox.Note(uuid.uuid4().hex[:8], at.timestamp(), session_id, who or session_id, team,
                                     "claude", str(self.tmp_path / (team or session_id)), words))

    def question(self, at: datetime, words: str) -> dict:
        return self.calls(at, "AskUserQuestion", questions=[{"question": words}])

    def limit(self, at: datetime, resets: datetime) -> dict:
        clock = f"{(resets.hour % 12) or 12}:{resets.minute:02d}{'am' if resets.hour < 12 else 'pm'}"
        return {"type": "assistant", "timestamp": utc(at), "error": "rate_limit", "isApiErrorMessage": True,
                "message": {"content": [{"type": "text", "text": f"You've hit your session limit · resets {clock}"}]}}

    # --- sessions ----------------------------------------------------------------------------------------

    def session(self, name: str, records: list[dict], project: str = "", live: str = "", **info) -> None:
        """A session "name" with records, its id and title the name. live: the status its open process says
        ("idle", "busy", "waiting"); "" for one that is closed."""
        folder = self.tmp_path / (project or name)
        folder.mkdir(exist_ok=True)
        kept = self.home / "projects" / (project or name)
        kept.mkdir(parents=True, exist_ok=True)
        head = records[0]
        first = datetime.fromisoformat(head["timestamp"].replace("Z", "+00:00"))
        rows = [{"type": "user", "timestamp": utc(first - MINUTE), "entrypoint": "cli",
                 "message": {"content": f"work as {name}"}},
                {"type": "custom-title", "customTitle": name}, *records]
        for row in rows:
            row.setdefault("cwd", str(folder))
        path = kept / f"{name}.jsonl"
        path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows), encoding="utf-8")
        last = max(datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")) for r in rows if "timestamp" in r)
        os.utime(path, (last.timestamp(), last.timestamp()))
        if live:
            self.live.append({"sessionId": name, "kind": "interactive", "status": live,
                              "statusUpdatedAt": int(last.timestamp() * 1000), **info})

    def team(self, name: str, members: str, since: datetime) -> None:
        folder = self.tmp_path / name
        folder.mkdir(exist_ok=True)
        made = teams.new_team(name, str(folder), "Add a checkout", teams.parse_members(members))
        made.created = since.isoformat(timespec="seconds")
        teams.save({**teams.load(), name: made})

    def message(self, team: str, at: datetime, sender: str, receiver: str, words: str) -> None:
        """A message on the team's bus at a time of its own (teambus.send stamps now)."""
        path = teambus._messages_path(team)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"id": uuid.uuid4().hex[:12], "at": utc(at), "from": sender, "to": receiver,
                                  "summary": words, "text": words}) + "\n")


# --- the mornings. Each: written into the world, gives when you left and what there is to say -----------------


def _shop(w: World, **states) -> None:
    w.team("shop", "api: endpoints; ui: screens", w.ago(12))
    for name, (records, live) in states.items():
        w.session(f"shop-{name}", records, project="shop", live=live)


def _worked(w: World, hours_ago: float, till: float) -> list[dict]:
    call = w.calls(w.ago(hours_ago - 0.5))
    return [w.asked(w.ago(hours_ago)), call, w.result(w.ago(till, 1), call), w.replied(w.ago(till))]


def night_team_done(w: World) -> tuple[datetime, Expected]:
    """1: a team worked through the night and was finished by the morning: one line, the team's."""
    _shop(w, lead=(_worked(w, 10, 3), "idle"), api=(_worked(w, 9.5, 4), "idle"), ui=(_worked(w, 9, 5), "idle"))
    w.message("shop", w.ago(4), "api", "lead", "endpoint done")
    return w.ago(10.5), Expected(done={"shop"})


def member_asked(w: World) -> tuple[datetime, Expected]:
    """2: the same night, but one member asked you something and has waited since. Both are said: the one that waits,
    and the team's line for what the others finished."""
    asks = [w.asked(w.ago(9.5)), w.question(w.ago(7), "Which currency?")]
    _shop(w, lead=(_worked(w, 10, 3), "idle"), ui=(_worked(w, 9, 5), "idle"), api=(asks, ""))
    w.session("shop-api", asks, project="shop", live="waiting", waitingFor="input needed")
    return w.ago(10.5), Expected(waiting={"shop-api"}, done={"shop"})


def only_the_question(w: World) -> tuple[datetime, Expected]:
    """2b: nothing else came of the team while you were away: the one that waits, and no line for the team."""
    before = [w.asked(w.ago(12)), w.replied(w.ago(11))]
    _shop(w, lead=(before, "idle"), ui=(list(before), "idle"))
    w.session("shop-api", [w.asked(w.ago(9)), w.question(w.ago(8), "Which currency?")], project="shop", live="waiting",
              waitingFor="input needed")
    return w.ago(10), Expected(waiting={"shop-api"})


def still_at_work(w: World) -> tuple[datetime, Expected]:
    """A team that finished something while you were away and works on: its line says it is at work."""
    at_work = [w.asked(w.ago(2)), w.calls(w.ago(0, 1))]
    _shop(w, lead=(_worked(w, 8, 6), "idle"), api=(at_work, "busy"))
    return w.ago(9), Expected(done={"shop"}, working={"shop"})


def at_work_nothing_finished(w: World) -> tuple[datetime, Expected]:
    """A team at work all along that finished nothing: no line."""
    at_work = [w.asked(w.ago(8)), w.calls(w.ago(0, 1))]
    _shop(w, lead=(list(at_work), "busy"), api=(at_work, "busy"))
    return w.ago(9), Expected()


def talk_in_turns(w: World) -> tuple[datetime, Expected]:
    """5b: members answered each other in turns a message started, and did nothing but send: nothing to say."""
    before = [w.asked(w.ago(12)), w.replied(w.ago(11))]
    send = w.calls(w.ago(7), "SendMessage", to="shop-lead", message="still here", summary="still here")
    chat = [*before, *w.peer(w.ago(7, 1), "shop-lead", "there?"), send, w.result(w.ago(7), send), w.replied(w.ago(7))]
    _shop(w, lead=(before, "idle"), api=(chat, "idle"))
    return w.ago(10), Expected()


def work_a_member_asked_for(w: World) -> tuple[datetime, Expected]:
    """A turn a message started, with real work in it: the team finished something."""
    before = [w.asked(w.ago(12)), w.replied(w.ago(11))]
    call = w.calls(w.ago(6))
    _shop(w, lead=(before, "idle"),
          api=([*before, *w.peer(w.ago(7), "shop-lead", "build it"), call, w.result(w.ago(5), call), w.replied(w.ago(5))], "idle"))
    return w.ago(10), Expected(done={"shop"})


def needs_note(w: World) -> tuple[datetime, Expected]:
    """It finished its turn and left you a note that it needs something: it waits."""
    w.session("release", _worked(w, 5, 3), live="idle")
    w.note(w.ago(3), "release", "The signing key is missing")
    return w.ago(6), Expected(waiting={"release"}, done={"release"})


def permission(w: World) -> tuple[datetime, Expected]:
    """Stopped at a permission prompt since the night."""
    w.session("publish", [w.asked(w.ago(8)), w.calls(w.ago(7), command="npm publish")], live="waiting",
              waitingFor="permission prompt")
    return w.ago(9), Expected(waiting={"publish"})


def asked_before_you_left(w: World) -> tuple[datetime, Expected]:
    """A question you had seen before you left is no news."""
    w.session("old", [w.asked(w.ago(9)), w.question(w.ago(8), "Which one?")], live="waiting", waitingFor="input needed")
    return w.ago(5), Expected()


def thrice_in_an_hour(w: World) -> tuple[datetime, Expected]:
    """One session finished three times within the same hour: one line, and one mark in that hour of the strip."""
    records = []
    for minutes in (50, 35, 20):
        records += [w.asked(w.ago(3, minutes + 5)), w.replied(w.ago(3, minutes))]
    w.session("quick", records, live="idle")
    return w.ago(9), Expected(done={"quick"})


def closed_alone(w: World) -> tuple[datetime, Expected]:
    """3: a session on its own that finished and was closed meanwhile."""
    w.session("notes", _worked(w, 5, 3))
    return w.ago(6), Expected(done={"notes"})


def limit_went_on(w: World) -> tuple[datetime, Expected]:
    """4a: stopped at a usage limit, went on by itself when it lifted, and finished: not stuck."""
    w.session("data", [w.asked(w.ago(8)), w.limit(w.ago(7), w.ago(5)), w.asked(w.ago(5), "continue"),
                       w.replied(w.ago(3))], live="idle")
    return w.ago(9), Expected(done={"data"})


def limit_still_there(w: World) -> tuple[datetime, Expected]:
    """4b: stopped at a usage limit and nothing has gone on since."""
    w.session("data", [w.asked(w.ago(8)), w.limit(w.ago(7), w.ago(-2))])
    return w.ago(9), Expected(stuck={"data"})


def only_talk(w: World) -> tuple[datetime, Expected]:
    """5: members wrote to each other and no work was done: nothing to say."""
    before = [w.asked(w.ago(12)), w.replied(w.ago(11))]
    _shop(w, lead=(before, "idle"), api=(list(before), "idle"), ui=(list(before), "idle"))
    for at, sender, receiver in ((8, "api", "lead"), (7, "lead", "ui"), (6, "ui", "lead")):
        w.message("shop", w.ago(at), sender, receiver, "still here")
    return w.ago(10), Expected()


def shut_midway(w: World) -> tuple[datetime, Expected]:
    """6: the computer was shut down under a session at work."""
    w.session("build", [w.asked(w.ago(7)), w.calls(w.ago(6))])
    w.shut = [w.ago(6, -1)]
    return w.ago(8), Expected(stuck={"build"})


def two_days(w: World) -> tuple[datetime, Expected]:
    """8: away for two days: what ended on the first is told as well."""
    w.session("old", _worked(w, 40, 38))
    w.session("new", _worked(w, 5, 3), live="idle")
    return w.ago(48), Expected(done={"old", "new"})


def before_you_left(w: World) -> tuple[datetime, Expected]:
    """What was finished before you left is no news."""
    w.session("seen", _worked(w, 9, 8), live="idle")
    return w.ago(5), Expected()


MORNINGS = (night_team_done, member_asked, only_the_question, still_at_work, at_work_nothing_finished, closed_alone, thrice_in_an_hour, talk_in_turns, work_a_member_asked_for, needs_note, permission, asked_before_you_left, limit_went_on, limit_still_there, only_talk,
            shut_midway, two_days, before_you_left)

# 7: how long away, and what comes of it: nothing, Bit's one line, or the summary opened.
LENGTHS = ((59, ""), (60, "line"), (61, "line"), (239, "line"), (240, "summary"), (241, "summary"))
