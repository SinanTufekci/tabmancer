"""End-to-end seams from files on disk through DashboardStore into MainWindow (offscreen):
two teams (one mixed: Claude lead, Antigravity member, Codex member) and one lone session.
Verifies cross-team bus flight, standing cross arc, unread letter until read, Codex user-prompt
shot, Antigravity action/model/context on both dot and table row, Bit's mail reaction, and
idempotency on a quiet third poll. Skipped without the desktop extra."""

from __future__ import annotations

import importlib
import json
import os
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from tabmancer import (
    accounts,
    actor,
    agy,
    claudeupdate,
    clis,
    codex,
    gitstate,
    rowwords,
    sessions,
    shutdowns,
    store,
    teambus,
    teams,
    usage,
    winprocs,
)
from tabmancer.desktop import bitpet, look, main, table
from tabmancer.desktop import graphspace as G

look.fonts_for_offscreen()

AGY_SID = "60652c6d-0000-4000-8000-000000000001"
CODEX_SID = "11111111-2222-3333-4444-555555555555"
SHOP_LEAD_SID = "shop-lead-id"
DOCS_LEAD_SID = "docs-lead-id"
DOCS_SITE_SID = "docs-site-id"
LONE_SID = "lone-notes-id"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-e2e-tests"])


def _iso(minutes_ago: float = 0.0) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")


def _write_claude_session(claude_dir: Path, sid: str, cwd: Path, title: str, prompt: str) -> Path:
    folder = claude_dir / "projects" / str(cwd).replace(":", "-").replace(os.sep, "-")
    folder.mkdir(parents=True, exist_ok=True)
    records = [
        {"type": "user", "cwd": str(cwd), "entrypoint": "cli", "timestamp": _iso(15),
         "message": {"content": prompt}},
        {"type": "custom-title", "customTitle": title},
        {"type": "assistant", "cwd": str(cwd), "timestamp": _iso(5), "effort": "high",
         "message": {
             "id": f"msg-{sid}",
             "model": "claude-sonnet-5-6",
             "content": [{"type": "text", "text": "Ready."}],
             "stop_reason": "end_turn",
             "usage": {"input_tokens": 10, "cache_creation_input_tokens": 500,
                       "cache_read_input_tokens": 50_000, "output_tokens": 200},
         }},
    ]
    path = folder / f"{sid}.jsonl"
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8")
    return path


def _write_agy_world(agy_home: Path, bus_dir: Path, shop_dir: Path) -> tuple[Path, Path]:
    (agy_home / "conversations").mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(agy_home / agy.INDEX)
    con.execute(
        "CREATE TABLE conversation_summaries (conversation_id text, title text, preview text, "
        "step_count integer, last_modified_time datetime, workspace_uris text, status text, "
        "nesting_depth integer, not_fully_idle numeric, killed numeric)"
    )
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.0000000+00:00")
    uris = json.dumps([(bus_dir / "shop").as_uri(), shop_dir.as_uri()])
    con.execute(
        "INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?,?,?,?)",
        (AGY_SID, "shop-ui", "[tabmancer:shop-ui] Build checkout header", 2, now, uris,
         "CASCADE_RUN_STATUS_IDLE", 0, 1, 0),
    )
    con.commit()
    con.close()

    db_path = agy_home / "conversations" / f"{AGY_SID}.db"
    con = sqlite3.connect(db_path)
    con.execute("CREATE TABLE steps (idx integer PRIMARY KEY, step_type integer, status integer)")
    con.execute("INSERT INTO steps VALUES (0, 132, 3)")
    con.commit()
    con.close()

    tpath = agy.transcript_path(AGY_SID)
    tpath.parent.mkdir(parents=True, exist_ok=True)
    initial = [
        {"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": _iso(15),
         "content": "<USER_REQUEST>[tabmancer:shop-ui] Build checkout header</USER_REQUEST>"},
        {"type": "PLANNER_RESPONSE", "status": "DONE", "model": "gemini-4-neon-high",
         "input_tokens": 430_000, "cache_read_tokens": 0, "content": "Ready to build the header."},
    ]
    tpath.write_text("".join(json.dumps(r) + "\n" for r in initial), encoding="utf-8")
    return db_path, tpath


def _write_codex_rollout(codex_home: Path, shop_dir: Path) -> Path:
    now = datetime.now()
    day = codex_home / "sessions" / f"{now:%Y}" / f"{now:%m}" / f"{now:%d}"
    day.mkdir(parents=True, exist_ok=True)
    path = day / f"rollout-{now:%Y-%m-%d}T10-00-00-{CODEX_SID}.jsonl"
    records = [
        {"timestamp": _iso(15), "type": "session_meta",
         "payload": {"id": CODEX_SID, "cwd": str(shop_dir), "source": "cli", "originator": "codex-tui"}},
        {"timestamp": _iso(14), "type": "turn_context",
         "payload": {"model": "gpt-5-codex", "collaboration_mode": {"settings": {"reasoning_effort": "high"}}}},
        {"timestamp": _iso(14), "type": "event_msg",
         "payload": {"type": "user_message", "message": "[tabmancer:shop-api] Build items API"}},
        {"timestamp": _iso(10), "type": "event_msg",
         "payload": {"type": "token_count", "info": {
             "last_token_usage": {"input_tokens": 130_000, "output_tokens": 6_000, "total_tokens": 136_000},
             "model_context_window": 272_000,
         }}},
        {"timestamp": _iso(9), "type": "event_msg",
         "payload": {"type": "task_complete", "last_agent_message": "Items endpoint ready."}},
    ]
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8")
    return path


def _table_row_cells(win: main.MainWindow, sid: str) -> dict[str, str]:
    """Plain text of each column for `sid` in MainWindow's Table."""
    model = win.table.model()
    for r in range(model.rowCount()):
        if model.item(r, 0).data(table.KEY) == sid:
            return {
                col: "".join(w for w, _ in (model.item(r, idx).data(table.PARTS) or ()))
                for idx, col in enumerate(rowwords.COLUMNS)
            }
    return {}


def test_space_end_to_end_mixed_teams_bus_codex_agy_and_bit(qapp, tmp_path, monkeypatch):
    claude_dir = tmp_path / "claude"
    cfg_dir = tmp_path / "config"
    codex_dir = tmp_path / "codex"
    bus_dir = tmp_path / "bus"
    agy_dir = tmp_path / "agy"
    shop_dir = tmp_path / "work" / "shop"
    docs_dir = tmp_path / "work" / "docs"
    notes_dir = tmp_path / "work" / "notes"
    for d in (claude_dir, cfg_dir, codex_dir, bus_dir, agy_dir, shop_dir, docs_dir, notes_dir):
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(claude_dir))
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(cfg_dir))
    monkeypatch.setenv("CODEX_HOME", str(codex_dir))
    monkeypatch.setenv(teambus.BUS_ENV, str(bus_dir))
    monkeypatch.setattr(agy, "home", lambda: agy_dir)
    monkeypatch.setattr(G, "motion", lambda: "full")
    monkeypatch.setattr(bitpet, "MAIL_FLY", 0.0)

    # Clear module caches so this test reads purely from tmp_path.
    monkeypatch.setattr(agy, "_held", {})
    monkeypatch.setattr(agy, "_step_info_cache", {})
    monkeypatch.setattr(agy, "_transcript_cache", {})
    monkeypatch.setattr(codex, "_held", {})
    monkeypatch.setattr(codex, "_read_last", {})
    monkeypatch.setattr(teams, "_cache", {})

    clis.set_enabled(["claude", "codex", "agy"])

    # Two teams on disk: 'shop' (mixed: Claude lead, Antigravity ui, Codex api) and 'docs' (Claude).
    created = (datetime.now().astimezone() - timedelta(minutes=30)).isoformat(timespec="seconds")
    shop = teams.new_team("shop", str(shop_dir), "Build checkout",
                          teams.parse_members("ui: header @agy; api: endpoints @codex"))
    shop.created = created
    docs = teams.new_team("docs", str(docs_dir), "Write checkout docs",
                          teams.parse_members("site: pages"))
    docs.created = created
    teams.save({"shop": shop, "docs": docs})
    teambus.install("shop", created=created, members=["lead", "ui", "api"])
    teambus.save_binding("shop", "ui", AGY_SID, cli="agy", created=created)
    teambus.save_binding("shop", "api", CODEX_SID, cli="codex", created=created)
    teambus.write_presence("shop", "ui", cli="agy", session_id=AGY_SID, pid=os.getpid(), state="idle")

    # Write real CLI session files on disk.
    _write_claude_session(claude_dir, SHOP_LEAD_SID, shop_dir, "shop-lead", "Plan checkout")
    _write_claude_session(claude_dir, DOCS_LEAD_SID, docs_dir, "docs-lead", "Plan docs")
    _write_claude_session(claude_dir, DOCS_SITE_SID, docs_dir, "docs-site", "Draft guide")
    _write_claude_session(claude_dir, LONE_SID, notes_dir, "tidy notes", "Tidy release notes")
    agy_db, agy_transcript = _write_agy_world(agy_dir, bus_dir, shop_dir)
    codex_rollout = _write_codex_rollout(codex_dir, shop_dir)

    # Stand-ins only for external OS/process/network boundaries (never fake snapshots or messages).
    claude_live = [
        {"sessionId": SHOP_LEAD_SID, "name": "shop-lead", "kind": "interactive", "status": "idle"},
        {"sessionId": DOCS_LEAD_SID, "name": "docs-lead", "kind": "interactive", "status": "idle"},
        {"sessionId": DOCS_SITE_SID, "name": "docs-site", "kind": "interactive", "status": "idle"},
        {"sessionId": LONE_SID, "name": "tidy notes", "kind": "interactive", "status": "idle"},
    ]
    live_by_id = {entry["sessionId"]: entry for entry in claude_live}
    monkeypatch.setattr(sessions, "live_sessions", lambda: dict(live_by_id))
    monkeypatch.setattr(sessions, "_registry_sessions", lambda: list(claude_live))
    monkeypatch.setattr(store, "live_sessions", lambda: dict(live_by_id))
    monkeypatch.setattr(store, "_registry_sessions", lambda: list(claude_live))
    monkeypatch.setattr(teams, "_registry_sessions", lambda: list(claude_live))
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(201, AGY_SID)])
    monkeypatch.setattr(agy, "_running_agys", lambda: [AGY_SID])
    monkeypatch.setattr(codex, "_live_codex_processes", lambda: (True, frozenset({CODEX_SID})))
    monkeypatch.setattr(codex, "_windows_codexes", lambda: frozenset({301}))
    monkeypatch.setattr(winprocs, "may_wait", lambda: True)
    monkeypatch.setattr(winprocs, "holders", lambda path: {301} if path.name == codex_rollout.name else set())
    monkeypatch.setattr(gitstate, "read_all", lambda folders: ({}, set()))
    monkeypatch.setattr(usage, "latest", lambda account=None: None)
    monkeypatch.setattr(usage, "read_all", list)
    monkeypatch.setattr(accounts, "signed_in", list)
    monkeypatch.setattr(accounts, "shared_emails", set)
    monkeypatch.setattr(shutdowns, "recent_shutdowns", list)
    monkeypatch.setattr(agy, "installed", lambda: False)
    monkeypatch.setattr(claudeupdate, "due", lambda today=None: False)
    monkeypatch.setattr(actor, "holder", lambda: None)

    # Spy on Bit's real mail handler BEFORE MainWindow is made, leaving MainWindow's own on_mail wiring intact.
    bit_calls: list[tuple[str, str, str]] = []
    real_pet_mail = bitpet.Pet.mail

    def spy_mail(self, kind, sender, to, where, there):
        bit_calls.append((kind, sender, to))
        return real_pet_mail(self, kind, sender, to, where, there)

    monkeypatch.setattr(bitpet.Pet, "mail", spy_mail)

    dash_store = store.DashboardStore(days=14, ask_limits=False)
    win = main.MainWindow(start=False, workspace="canvas")
    try:
        win.resize(1400, 860)
        win.show()
        qapp.processEvents()

        # Poll 1: initial read through real DashboardStore -> real MainWindow.
        snap1 = dash_store.poll()
        win.take(dash_store, snap1, False, "")
        qapp.processEvents()
        for _ in range(3000):
            if not win.pet.life.moving():
                break
            win.pet.step()
        win.bit_asked()  # dismiss the non-acting startup banner so Bit is at rest for Poll 2

        space = win.teams.space
        space.gathered_till = 0.0  # the first reading's heads are home: their words are up
        assert {"shop/lead", "shop/ui", "shop/api", "docs/lead", "docs/site", f"/{LONE_SID}"} <= set(space.space.nodes)
        assert space.flights == [] and space.user_shots == []
        assert space.mail == {}
        assert bit_calls == []

        # --- Write to disk as the CLIs would ---
        # 1) Cross-team bus message from shop/lead -> docs-lead (unread so far).
        bus_rec = teambus.send("shop", "lead", "docs-lead", "sync checkout schema", summary="checkout schema")

        # 2) User prompt written into the Codex member's rollout.
        with codex_rollout.open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "timestamp": _iso(0),
                "type": "event_msg",
                "payload": {"type": "user_message", "message": "add pagination to /items"},
            }, separators=(",", ":")) + "\n")

        # 3) Antigravity member starts a tool call: transcript PLANNER_RESPONSE + active db step.
        with agy_transcript.open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "type": "PLANNER_RESPONSE",
                "status": "DONE",
                "model": "gemini-4-neon-high",
                "input_tokens": 430_000,
                "cache_read_tokens": 0,
                "tool_calls": [{
                    "name": "edit_file",
                    "args": {"Path": json.dumps(str(shop_dir / "src" / "header.tsx"))},
                }],
            }) + "\n")
        con = sqlite3.connect(agy_db)
        con.execute("INSERT INTO steps VALUES (1, 132, 2)")
        con.commit()
        con.close()
        now_ts = time.time() + 2.0
        os.utime(agy_db, (now_ts, now_ts))

        # --- Poll 2: changes flow through store -> MainWindow -> Space, Table, and Bit ---
        snap2 = dash_store.poll()
        win.take(dash_store, snap2, False, "")
        qapp.processEvents()

        # Cross-team flight + Codex user shot.
        assert [(f.a, f.b, f.letter) for f in space.flights] == [("shop/lead", "docs/lead", True)]
        assert [(s.a, s.b) for s in space.user_shots] == [(G.YOU, "shop/api")]

        # Standing cross-team arc link between shop/lead and docs/lead.
        arc_key = G.pair("shop/lead", "docs/lead")
        assert arc_key in space.space.links
        arc = space.space.links[arc_key]
        assert (arc.kind, arc.count, arc.last) == ("cross", 1, "shop/lead")

        # Unread letter badge on docs/lead until read; full Space canvas paints cleanly with all FX active.
        assert space.mail == {"docs/lead": 1}
        assert not space.grab().isNull()

        # Antigravity dot: live action, model, and context % (and rendered under the dot).
        ui_dot = space.space.nodes["shop/ui"]
        assert ui_dot.state == "working"
        assert ui_dot.activity == "Edit header.tsx"
        assert ui_dot.model == "Neon (High)"
        assert ui_dot.context == pytest.approx(0.43)
        spots = space.word_spots(space.now(), list(space.space.nodes.values()), set())
        ui_words = ["".join(r[0] for r in runs) for n, runs, _, _ in spots if n.key == "shop/ui"]
        assert "editing" in ui_words
        space.hovered = "shop/ui"  # the whole of it under the pointer
        spots = space.word_spots(space.now(), list(space.space.nodes.values()), {"shop/ui"})
        assert "Edit header.tsx · 43%" in ["".join(r[0] for r in runs) for n, runs, _, _ in spots if n.key == "shop/ui"]
        space.hovered = None
        assert space.space.nodes["shop/api"].context == pytest.approx(0.50)

        # Antigravity row in MainWindow's Table + hover pill status text: action, model, and context %.
        win.table.unfolded.add("shop")
        win.toggle_canvas_mode()  # switch to List mode so Table lays out at full width
        qapp.processEvents()
        ui_cells = _table_row_cells(win, AGY_SID)
        assert ui_cells, "expected Antigravity member row in MainWindow table"
        assert "working" in ui_cells["status"].lower()
        assert "Neon (High)" in ui_cells["model"]
        assert "Antigravity 43%" in ui_cells["exit"]
        win.toggle_canvas_mode()  # back to Space mode
        qapp.processEvents()
        assert win.snap.sessions[AGY_SID].last_action == "Edit header.tsx"
        win.canvas_node_hovered("shop", AGY_SID, QPointF(400, 300), True, 0.43, True, True)
        assert win.canvas.action_pill.status_lbl.text() == "Edit header.tsx"

        # Bit was told of the cross-team message exactly once (and Codex prompt once).
        assert [c for c in bit_calls if c[0] == "cross"] == [("cross", "shop/lead", "docs")]
        assert [c for c in bit_calls if c[0] == "you"] == [("you", G.YOU, "api")]
        win.pet.sorter.stop()
        win.pet.sort_mail()
        assert win.pet.speech is not None and "docs" in win.pet.speech[0]

        # --- Poll 3: nothing new on disk -> nothing played twice ---
        flights_before = list(space.flights)
        shots_before = list(space.user_shots)
        bit_count_before = len(bit_calls)

        snap3 = dash_store.poll()
        win.take(dash_store, snap3, False, "")
        qapp.processEvents()

        assert space.flights == flights_before
        assert space.user_shots == shots_before
        assert len(bit_calls) == bit_count_before
        assert space.mail == {"docs/lead": 1}

        # --- Poll 4: receiver reads the bus message -> unread letter clears, no second flight ---
        teambus.ack("shop", "docs-lead", [bus_rec["id"]])
        snap4 = dash_store.poll()
        win.take(dash_store, snap4, False, "")
        qapp.processEvents()

        assert space.mail == {}
        assert space.flights == flights_before
        assert len(bit_calls) == bit_count_before
    finally:
        win.settle()
        win.close()
        win.deleteLater()
        qapp.processEvents()
