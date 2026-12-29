"""What the teams said, kept on the disk between two dashboards (teams.keep_said), and a first reading that does not
wait for it (TeamState.heard)."""

import contextlib
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from tabmancer import alerts, config, store, teambus, teams, tokens
from tabmancer import sessions as S


def stamp(minutes: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def sends(text: str, minutes: float = 5) -> dict:
    return {"type": "assistant", "timestamp": stamp(minutes), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "name": "SendMessage", "input": {"to": "lead", "message": text, "summary": "s"}}]}}


def hears(text: str, minutes: float = 4) -> dict:
    return {"type": "user", "timestamp": stamp(minutes), "origin": {"kind": "peer", "name": "shop-lead", "body": text, "msg_id": text}}


def asked(text: str, minutes: float = 9) -> dict:
    return {"type": "user", "timestamp": stamp(minutes), "message": {"role": "user", "content": text}}


def lines(*records: dict) -> str:
    return "".join(json.dumps(r, separators=(",", ":"), ensure_ascii=False) + "\n" for r in records)


@pytest.fixture
def kept(tmp_path, monkeypatch):
    """A transcript, and a new dashboard each time it is asked for: how many bytes it read, and what it found."""
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(teams, "SAID_AFTER", 1)
    path = tmp_path / "one.jsonl"
    path.write_text(lines(asked("yap şunu ✓"), sends("done"), hears("thanks")), encoding="utf-8")

    def begin() -> None:
        monkeypatch.setattr(teams, "_cache", {})
        monkeypatch.setattr(teams, "_kept", None)
        monkeypatch.setattr(teams, "_unsaved", 0)

    def dashboard() -> tuple[int, list[dict]]:
        begin()
        todo = teams.unread([S.Session(session_id="one", path=path, cwd="")])
        found = teams._events(path)
        teams.keep_said()
        return todo, found

    def anew() -> list[dict]:
        begin()
        monkeypatch.setattr(teams, "_kept", {})
        return teams._events(path)

    begin()
    return SimpleNamespace(path=path, dashboard=dashboard, anew=anew, file=lambda: config.config_dir() / teams.SAID_FILE)


def test_a_transcript_is_read_once_and_then_only_what_is_new(kept):
    whole, first = kept.dashboard()
    assert whole == kept.path.stat().st_size and [e["kind"] for e in first] == ["you", "out", "in"]
    assert kept.dashboard() == (0, first) and first == kept.anew()
    more = lines(sends("one more", 1))
    with kept.path.open("a", encoding="utf-8", newline="") as f:
        f.write(more + '{"type":"user","timest')  # and half a line
    todo, found = kept.dashboard()
    assert todo < whole and [e["text"] for e in found[3:]] == ["one more"] and found == kept.anew()
    with kept.path.open("a", encoding="utf-8", newline="") as f:
        f.write(f'amp":"{stamp(0)}","message":{{"role":"user","content":"the rest"}}}}\n')
    assert kept.dashboard()[1][-1]["text"] == "the rest"


def test_a_transcript_written_anew_is_read_anew(kept):
    kept.dashboard()
    for records in ([asked("short")], [asked("another"), *(sends(f"{n}") for n in range(9))]):  # shorter, then longer
        kept.path.write_text(lines(*records), encoding="utf-8")
        todo, found = kept.dashboard()
        assert todo == kept.path.stat().st_size and len(found) == len(records) and found == kept.anew()


@pytest.mark.parametrize("spoil", [
    lambda text: text[:len(text) // 2], lambda text: "[]", lambda text: "", lambda text: text.replace(teams._said_stamp(), "0:0"),
    lambda text: text.replace('"read"', '"raed"'), lambda text: text.replace('"at": ', '"at": "x", "ta": '),
    lambda text: json.dumps({"stamp": teams._said_stamp(), "entries": {k: 7 for k in json.loads(text)["entries"]}})])
def test_a_spoiled_or_older_file_only_costs_a_reading(kept, spoil):
    _, first = kept.dashboard()
    kept.file().write_text(spoil(kept.file().read_text(encoding="utf-8")), encoding="utf-8")
    assert kept.dashboard() == (kept.path.stat().st_size, first)
    assert kept.dashboard() == (0, first)  # and it is whole again


def test_words_go_with_their_transcript_and_the_file_stays_small(kept, monkeypatch, tmp_path):
    kept.dashboard()
    other = tmp_path / "two.jsonl"
    other.write_text(lines(asked("newer")), encoding="utf-8")
    os.utime(kept.path, (1, 1))
    teams._events(other)
    teams.keep_said()
    assert set(json.loads(kept.file().read_text(encoding="utf-8"))["entries"]) == {str(kept.path), str(other)}
    monkeypatch.setattr(teams, "SAID_MOST", 400)
    teams._unsaved = 1
    teams.keep_said()
    assert set(json.loads(kept.file().read_text(encoding="utf-8"))["entries"]) == {str(other)}  # the last one written
    other.unlink()
    kept.dashboard()
    assert "newer" not in kept.file().read_text(encoding="utf-8")


def test_the_first_reading_does_not_wait_for_long_transcripts(monkeypatch, tmp_path):
    """What was said is not there yet, which is not that nothing was: no first look is taken at it, so that it does not
    fly as new when it is in. Who waits for whom goes by what was said last."""
    monkeypatch.setenv("TABMANCER_BUS_DIR", str(tmp_path / "bus"))
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    path = tmp_path / "api.jsonl"
    path.write_text(lines(asked("go"), sends("done")), encoding="utf-8")
    team = teams.new_team("shop", str(tmp_path), "Build it", teams.parse_members("api: endpoints"))
    api = S.Session(session_id="one", path=path, cwd=str(tmp_path), title="shop-api", exit=S.Exit.RUNNING, live_state="idle")
    monkeypatch.setattr(teams, "load", lambda: {"shop": team})
    monkeypatch.setattr(teams, "live_names", dict)
    monkeypatch.setattr(teams, "member_sessions", lambda *_: {"lead": None, "api": api})
    early = store.read_team_states([api], 14, soon=True)[0]["shop"]
    assert early.heard and len(early.said) == 2  # short: read at once
    monkeypatch.setattr(teams, "_cache", {})
    monkeypatch.setattr(store, "HEARD_AT_ONCE", 10)
    early = store.read_team_states([api], 14, soon=True)[0]["shop"]
    assert not early.heard and early.said == [] and [m.text for m in early.lately] == ["go", "done"]
    events, seen = alerts.team_events({"shop": early}, {})
    assert (events, seen) == ([], {})
    whole = store.read_team_states([api], 14)[0]["shop"]
    assert whole.heard and len(whole.said) == 2
    events, seen = alerts.team_events({"shop": whole}, seen)
    assert events == [] and set(seen) == {"shop"}


def test_what_was_said_does_not_wait_for_the_tokens(monkeypatch, tmp_path):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    read = []

    class Dash(store.DashboardStore):
        def read_listed(self):
            pass

        def read_live(self, full):
            pass

        def read_teams(self, *, refresh_agy=True, soon=False):
            self.team_states = {"shop": teams.TeamState(teams.Team("shop", str(tmp_path), ""), {}, [], heard=not soon)}

        def read_tokens(self):
            read.append("tokens")

        def read_limits(self):
            read.append("limits")

    dash = Dash(quick_first=True)
    told = []
    for _ in range(3):
        snap = dash.poll()
        told.append((snap.team_states["shop"].heard, dash.more, len(read)))
    assert told == [(False, True, 0), (True, True, 0), (True, False, 2)]


def test_counted_tokens_are_saved_only_where_they_were_counted(monkeypatch, tmp_path):
    """At exit, in a process whose config folder is another by then (a test's was gone), they took the real file's place."""
    monkeypatch.setattr(tokens, "_memory", {"stamp": None, "entries": None, "saved": 0.0})
    for name in ("one", "two"):
        monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / name))
        config.write_json(tokens.CACHE_FILE, {"format": tokens.CACHE_FORMAT, "entries": {name: {}}})
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "one"))
    tokens._keep_entries({**tokens._load_entries(), "new": {}}, changed=True)
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "two"))
    tokens.save()
    assert set(config.read_json(tokens.CACHE_FILE)["entries"]) == {"two"}
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "one"))
    tokens.save()
    assert set(config.read_json(tokens.CACHE_FILE)["entries"]) == {"one", "new"}


def test_two_windows_saving_at_once_leave_a_whole_file(kept):
    """The last one's stays; whoever reads meanwhile finds the one or the other, never half of one."""
    kept.dashboard()
    texts = [json.dumps({"stamp": teams._said_stamp(), "entries": {f"{n}": {"words": f"{n}" * 200_000}}}) for n in range(2)]
    code = "import sys\nfrom tabmancer import config, teams\ntext = sys.stdin.read()\nfor _ in range(40):\n    try:\n        config.write_text(teams.SAID_FILE, text)\n    except OSError:\n        pass"
    writers = []
    for text in texts:
        writers.append(subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, text=True))
        writers[-1].stdin.write(text)
    for writer in writers:
        writer.stdin.close()
    seen = set()
    while any(writer.poll() is None for writer in writers):
        with contextlib.suppress(PermissionError):  # being replaced
            seen.add(kept.file().read_text(encoding="utf-8"))
    seen.add(kept.file().read_text(encoding="utf-8"))
    assert all(isinstance(json.loads(text)["entries"], dict) for text in seen)
    assert kept.file().read_text(encoding="utf-8") in texts and not list(kept.file().parent.glob("*.tmp"))


def test_messages_are_made_again_only_when_something_is_said(kept, monkeypatch, tmp_path):
    monkeypatch.setenv("TABMANCER_BUS_DIR", str(tmp_path / "bus"))
    team = teams.new_team("shop", str(tmp_path), "Build it", teams.parse_members("api: endpoints"))
    who = {"api": S.Session(session_id="one", path=kept.path, cwd=str(tmp_path))}
    first = teams.conversation(team, who, {})
    again = teams.conversation(team, who, {})
    assert first == again and first is not again and all(a is b for a, b in zip(first, again, strict=True))
    with kept.path.open("a", encoding="utf-8", newline="") as f:
        f.write(lines(sends("more", 1)))
    assert [m.text for m in teams.conversation(team, who, {})] == [*(m.text for m in first), "more"]
    teambus.install("shop", created=team.created, members=["lead", "api"])
    teambus.send("shop", "lead", "api", "by the bus")
    told = teams.conversation(team, who, {})
    assert (told[-1].text, told[-1].delivered) == ("by the bus", False)
    teambus.unread("shop", "api", mark_read=True)
    assert teams.conversation(team, who, {})[-1].delivered
    team.members = [m for m in team.members if m.name != "api"]
    team.members[0].name = "one"
    assert teams.conversation(team, {"one": who["api"]}, {})[0].receiver == "one"
