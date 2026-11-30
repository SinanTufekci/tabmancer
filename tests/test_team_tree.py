"""Teams in the dashboard's list: a team's one row in OPEN NOW with its members as chips, unfolded
into a tree under it; a closed team's row in EARLIER; the team's preview with its wires and
messages, and the members' own rows keeping every key."""

from __future__ import annotations

import json

from teamworld import stamp

from tabmancer import teams
from tabmancer.sessions import Session

# --- the team view (T) ---------------------------------------------------------------------------


def test_tabmancers_own_prompts_are_not_taken_for_yours(tmp_path):
    folder = tmp_path / "shop"
    folder.mkdir()
    made = teams.new_team("shop", str(folder), "Add a checkout", teams.parse_members("api: endpoints"))
    lead_log, api_log = tmp_path / "lead.jsonl", tmp_path / "api.jsonl"
    joined = teams.joining(made, [made.members[1]])[0].prompt
    started = teams.launch(made, made.lead).prompt

    def prompt(text, minutes):
        return {"type": "user", "timestamp": stamp(minutes), "message": {"content": text}}

    for path, records in ((lead_log, [prompt(started, 9), prompt("also add tests", 5)]), (api_log, [prompt(joined, 8)])):
        path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8")
    found = {"lead": Session(session_id="l", path=lead_log, cwd=made.cwd),
             "api": Session(session_id="a", path=api_log, cwd=made.cwd)}
    said = teams.conversation(made, found, {})
    assert [(m.sender, m.receiver) for m in said] == [("tabmancer", "lead"), ("tabmancer", "api"), ("you", "lead")]
