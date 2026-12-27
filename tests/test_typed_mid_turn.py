"""Your words typed while a session is at work: Claude Code writes them as a queued_command attachment only, no user
record. They are its last prompt (sessions.py) and part of its team's conversation (teams.py)."""

import json
from datetime import datetime, timedelta, timezone

from tabmancer import sessions as S
from tabmancer import teams


def stamp(minutes: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def typed(prompt, minutes: float = 3, origin: str = "human") -> dict:
    return {"type": "attachment", "timestamp": stamp(minutes), "attachment": {
        "type": "queued_command", "prompt": prompt, "commandMode": "prompt", "origin": {"kind": origin}}}


def asked(text: str, minutes: float = 9) -> dict:
    return {"type": "user", "timestamp": stamp(minutes), "message": {"role": "user", "content": text}}


def log(tmp_path, *records: dict):
    path = tmp_path / "one.jsonl"
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8")
    return path


def test_words_typed_mid_turn_are_the_last_prompt(tmp_path):
    assert S.read_session(log(tmp_path, asked("build it"), typed("and test it"))).last_prompt == "and test it"
    blocks = [{"type": "text", "text": "like this"}, {"type": "image", "source": {}}]
    assert S.read_session(log(tmp_path, asked("build it"), typed(blocks))).last_prompt == "like this"


def test_what_is_not_yours_is_not_taken_for_your_words(tmp_path):
    other_attachment = {"type": "attachment", "timestamp": stamp(2), "attachment": {
        "type": "hook_note", "prompt": "not queued", "origin": {"kind": "human"}}}
    others = (typed("a member's words", origin="peer"), typed("<task-notification>x</task-notification>"),
              typed("done", origin="task-notification"), typed(""), dict(typed("a subagent's"), isSidechain=True),
              other_attachment)
    assert [S.typed_mid_turn(r) for r in others] == [""] * len(others)
    assert S.read_session(log(tmp_path, asked("build it"), *others)).last_prompt == "build it"


def test_they_are_in_the_teams_conversation(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_BUS_DIR", str(tmp_path / "bus"))
    team = teams.new_team("shop", str(tmp_path), "Build it", teams.parse_members("api: endpoints"))
    path = log(tmp_path, asked("build it"), typed("and test it"))
    said = teams.conversation(team, {"api": S.Session(session_id="one", path=path, cwd=str(tmp_path))}, {})
    assert [(m.sender, m.receiver, m.text) for m in said] == [("you", "api", "build it"), ("you", "api", "and test it")]


def test_whether_your_words_came_with_a_picture(tmp_path, monkeypatch):
    """Only that: neither the picture nor where it lies is kept."""
    monkeypatch.setenv("TABMANCER_BUS_DIR", str(tmp_path / "bus"))
    team = teams.new_team("shop", str(tmp_path), "Build it", teams.parse_members("api: endpoints"))
    shown = [{"type": "text", "text": "like this"}, {"type": "image", "source": {"type": "base64", "data": "c2VjcmV0"}}]
    result = asked([{"type": "tool_result", "tool_use_id": "t1", "content": [shown[1]]}], 1)  # one a tool gave it

    def told(*records):
        path = log(tmp_path, *records)
        said = teams.conversation(team, {"api": S.Session(session_id="one", path=path, cwd=str(tmp_path))}, {})
        teams._cache.clear()
        kept = S.read_session(path)
        assert "c2VjcmV0" not in repr((said, S._to_cache(kept))) and S._from_cache(S._to_cache(kept)) == kept
        return kept.prompt_picture, [m.picture for m in said]

    assert told(asked(shown)) == told(asked(shown), result) == (True, [True])
    assert told(asked("build it"), typed(shown)) == (True, [False, True])
    assert told(asked(shown), typed("and test it")) == told(asked(shown), asked("and test it")) == (False, [True, False])
    assert told(asked("build it"), result) == (False, [False])
