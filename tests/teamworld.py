"""A team "shop" at work, written as Claude Code writes it: its transcripts, the messages its members
send and get, and the live list. For the core tests and the terminal dashboard's alike."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from tabmancer import sessions, teams


def stamp(minutes):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def transcript(home, folder, sid, name, records):
    project = home / "projects" / "shop"
    project.mkdir(parents=True, exist_ok=True)
    head = [{"type": "user", "cwd": str(folder), "entrypoint": "cli", "timestamp": stamp(30),
             "message": {"content": f"work as {name}"}},
            {"type": "custom-title", "customTitle": name},
            {"type": "assistant", "cwd": str(folder), "timestamp": stamp(20),
             "message": {"content": [{"type": "text", "text": "On it."}], "stop_reason": "end_turn"}}]
    (project / f"{sid}.jsonl").write_text(
        "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in head + records), encoding="utf-8")


def send(to, text, minutes):
    return {"type": "assistant", "timestamp": stamp(minutes), "message": {"content": [
        {"type": "tool_use", "id": "t", "name": "SendMessage", "input": {"to": to, "message": text, "summary": text}}]}}


def peer(sender, text, minutes):
    return {"type": "user", "isMeta": True, "timestamp": stamp(minutes),
            "origin": {"kind": "peer", "from": "uds:x", "name": sender, "body": text},
            "message": {"content": text}}


def shop(home, tmp_path, monkeypatch, api_open=True):
    """A team "shop" (lead, api, ui) at work: the lead and api open, ui closed; and one other
    open session that is in no team."""
    folder = tmp_path / "shop"
    folder.mkdir()
    made = teams.new_team("shop", str(folder), "Add a checkout", teams.parse_members("api: endpoints; ui: screens"))
    made.created = (datetime.now() - timedelta(hours=1)).isoformat(timespec="seconds")  # before its sessions
    teams.save({"shop": made})
    transcript(home, folder, "lead-1", "shop-lead", [send("shop-api", "make the endpoint", 9),
                                                    peer("shop-api", "endpoint done", 2)])
    transcript(home, folder, "api-1", "shop-api", [peer("shop-lead", "make the endpoint", 8),
                                                  send("shop-lead", "endpoint done", 3)])
    transcript(home, folder, "ui-1", "shop-ui", [{"type": "cost-state", "totalLinesAdded": 1, "totalLinesRemoved": 0}])
    live = [{"sessionId": "lead-1", "kind": "interactive", "status": "idle"},
            {"sessionId": "one", "kind": "interactive", "status": "busy"}]
    if api_open:
        live.append({"sessionId": "api-1", "kind": "interactive", "status": "busy"})
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: live)
    return made
