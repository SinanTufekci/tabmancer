"""Tests for GitHub issue #1: multiple Claude Code account profiles (claude_accounts),
cross-account resume with transcript copying, multi-account quota readings, and allowed_folders warnings."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from tabmancer import accounts, actions, handover, prompting, sessions, store, tokens, usage
from tabmancer.config import write_json
from tabmancer.launch import Mode

WRITE_ITSELF = handover.write_itself  # real function before conftest's per-test guard


def _write_transcript(config_dir: Path, slug: str, sid: str, cwd: str, prompt: str, *,
                      tokens_out: int = 120) -> Path:
    path = config_dir / "projects" / slug / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    records = [
        {"type": "user", "cwd": cwd, "timestamp": now_iso,
         "sessionId": sid, "entrypoint": "cli",
         "message": {"role": "user", "content": prompt}},
        {"type": "assistant", "cwd": cwd, "timestamp": now_iso,
         "sessionId": sid, "requestId": f"req-{sid}",
         "message": {"id": f"msg-{sid}", "role": "assistant", "model": "claude-sonnet-4-5",
                     "content": [{"type": "text", "text": "Done."}],
                     "usage": {"input_tokens": 500, "output_tokens": tokens_out}}},
    ]
    path.write_text("\n".join(json.dumps(r, separators=(",", ":")) for r in records) + "\n", encoding="utf-8")
    return path


def _write_claude_json(config_dir: Path, email: str, org_type: str = "claude_pro",
                       org_name: str = "") -> None:
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / ".claude.json").write_text(json.dumps({
        "oauthAccount": {
            "emailAddress": email,
            "accountUuid": f"acc-{email}",
            "organizationUuid": f"org-{email}",
            "organizationName": org_name,
            "organizationType": org_type,
        }
    }), encoding="utf-8")


def test_claude_profiles_parse_dedup_and_save(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    personal = tmp_path / "claude-personal"
    work = tmp_path / "claude-work"
    write_json("config.json", {
        "claude_accounts": [
            {"name": "Personal", "dir": str(personal), "color": "#8B5CF6"},
            {"name": "Work", "dir": str(work), "color": "#F97316", "allowed_folders": [str(tmp_path / "work")]},
            {"name": "Duplicate", "dir": str(work)},
        ]
    })
    profiles = accounts.claude_profiles()
    assert [p.name for p in profiles] == ["Personal", "Work"]
    assert profiles[0].color == "#8B5CF6"
    assert profiles[1].allowed_folders == (str(tmp_path / "work"),)
    assert accounts.profile_for_name("work") == profiles[1]
    assert accounts.profile_for_dir(work / "projects" / "demo" / "abc.jsonl") == profiles[1]

    accounts.save_claude_profiles(profiles)
    assert [p.name for p in accounts.claude_profiles()] == ["Personal", "Work"]


def test_multi_account_sessions_signed_in_and_tokens(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    personal = tmp_path / "claude-personal"
    work = tmp_path / "claude-work"
    _write_claude_json(personal, "personal@example.com", "claude_pro")
    _write_claude_json(work, "work@example.com", "claude_team", "DemoCorp")
    _write_transcript(personal, "demo-personal", "11111111-1111-1111-1111-111111111111",
                      str(tmp_path / "hobby"), "Personal task", tokens_out=100)
    _write_transcript(work, "demo-work", "22222222-2222-2222-2222-222222222222",
                      str(tmp_path / "work" / "api"), "Work task", tokens_out=250)
    write_json("config.json", {
        "claude_accounts": [
            {"name": "Personal", "dir": str(personal), "color": "#8B5CF6"},
            {"name": "Work", "dir": str(work), "color": "#F97316"},
        ]
    })
    monkeypatch.setattr(sessions, "_agents_json", lambda *a, **kw: [])
    found = {s.session_id: s for s in sessions.find_sessions(days=30, quick=True)}
    assert set(found) == {"11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"}
    assert found["11111111-1111-1111-1111-111111111111"].account == "Personal"
    assert found["22222222-2222-2222-2222-222222222222"].account == "Work"

    signed = accounts.signed_in()
    assert [(a.profile, a.email, a.plan) for a in signed] == [
        ("Personal", "personal@example.com", "Pro"),
        ("Work", "work@example.com", "Team"),
    ]

    report = tokens.collect(30)
    per = report.per_session(whole_life=True)
    assert "11111111-1111-1111-1111-111111111111" in per
    assert "22222222-2222-2222-2222-222222222222" in per


def test_launch_for_own_and_cross_account_resume_and_allowed_folders(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    personal = tmp_path / "claude-personal"
    work = tmp_path / "claude-work"
    work_root = tmp_path / "work"
    hobby_root = tmp_path / "hobby"
    sid = "33333333-3333-3333-3333-333333333333"
    src_path = _write_transcript(personal, "demo-hobby", sid, str(hobby_root), "Build feature")
    write_json("config.json", {
        "claude_accounts": [
            {"name": "Personal", "dir": str(personal), "color": "#8B5CF6"},
            {"name": "Work", "dir": str(work), "color": "#F97316", "allowed_folders": [str(work_root)]},
        ]
    })
    sess = sessions.read_session(src_path)
    assert sess is not None and sess.account == "Personal"

    # Default resume keeps Personal CLAUDE_CONFIG_DIR
    own_launch = actions.launch_for(sess, Mode.RESUME, saved={})
    assert ("CLAUDE_CONFIG_DIR", str(personal)) in own_launch.env

    # Resuming on Work copies the transcript into Work's projects dir and sets CLAUDE_CONFIG_DIR
    work_profile = accounts.profile_for_name("Work")
    assert work_profile is not None
    cross_launch = actions.launch_for(sess, Mode.AUTO, saved={}, account=work_profile)
    assert ("CLAUDE_CONFIG_DIR", str(work)) in cross_launch.env
    copied = work / "projects" / "demo-hobby" / f"{sid}.jsonl"
    assert copied.is_file()
    assert copied.read_text(encoding="utf-8") == src_path.read_text(encoding="utf-8")

    # Allowed folders warning fires for hobby_root on Work, not for work_root/sub
    warn = actions.resume_account_warning(sess, work_profile)
    assert "outside Work's allowed folders" in warn
    assert accounts.folder_warning(work_profile, str(work_root / "repo")) == ""


def test_usage_read_all_labels_each_configured_profile(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    personal = tmp_path / "claude-personal"
    work = tmp_path / "claude-work"
    write_json("config.json", {
        "claude_accounts": [
            {"name": "Personal", "dir": str(personal)},
            {"name": "Work", "dir": str(work)},
        ]
    })
    seen_dirs: list[str] = []

    def fake_read_usage(timeout=45, config_dir_override=None):
        seen_dirs.append(str(config_dir_override))
        pct = 25 if str(config_dir_override) == str(personal) else 80
        return [usage.Limit("session", pct, None, "")]

    monkeypatch.setattr(usage, "read_usage", fake_read_usage)
    monkeypatch.setattr(usage, "read_codex", list)
    limits = usage.read_all()
    assert seen_dirs == [str(personal), str(work)]
    assert [(item.label, item.percent) for item in limits] == [
        ("Personal session", 25),
        ("Work session", 80),
    ]


def test_remember_skips_redundant_writes_for_profiled_account_and_allows_drive_root(tmp_path, monkeypatch):
    import os

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    root = os.path.splitdrive(str(tmp_path))[0] + os.sep if os.name == "nt" else os.sep
    prof = accounts.ClaudeProfile(name="Root", dir=tmp_path / "claude-root", allowed_folders=(root,))
    assert accounts.folder_allowed(prof, str(tmp_path / "nested" / "app"))

    acct = accounts.Account(
        cli="claude", email="dev@demo.example", plan="Max 5x",
        account_id="acc-1", org_id="org-1", org_name="Demo", org_type="claude_max",
        profile="Personal", color="#38BDF8",
    )
    writes = 0
    orig_save = accounts._save_known

    def counting_save(change, tries=None):
        nonlocal writes
        before = accounts._known_file()
        ok = orig_save(change, tries)
        if accounts._known_file() != before:
            writes += 1
        return ok

    monkeypatch.setattr(accounts, "_save_known", counting_save)
    accounts.remember(acct, "2026-06-01T10:00:00")
    accounts.remember(acct, "2026-06-01T10:00:05")
    accounts.remember(acct, "2026-06-01T10:00:10")
    assert writes == 1


def test_cross_profile_fresh_sessions_handover_and_prompting_preserve_account_dir(tmp_path, monkeypatch):
    import os
    from types import SimpleNamespace

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    p1 = tmp_path / "claude-personal"
    p2 = tmp_path / "claude-work"
    write_json("config.json", {
        "claude_accounts": [
            {"name": "Personal", "dir": str(p1)},
            {"name": "Work", "dir": str(p2)},
        ]
    })
    proj = tmp_path / "shop"
    proj.mkdir()
    old_copy = _write_transcript(p1, "shop", "sid-move", str(proj), "First prompt")
    new_copy = _write_transcript(p2, "shop", "sid-move", str(proj), "Updated prompt on work profile")
    os.utime(old_copy, (1_700_000_000, 1_700_000_000))
    os.utime(new_copy, (1_700_000_500, 1_700_000_500))

    assert sessions.transcript_path("sid-move") == new_copy
    old_sess = sessions.read_session(old_copy)
    assert old_sess is not None and old_sess.account == "Personal"
    updates = store.fresh_sessions({"sid-move": old_sess}, {"sid-move": {"sessionId": "sid-move", "status": "busy"}}, full=False)
    assert updates["sid-move"].path == new_copy and updates["sid-move"].account == "Work"
    assert updates["sid-move"].account_dir == str(p2)

    # prompting.launch_for and handover.fresh preserve CLAUDE_CONFIG_DIR
    prompted = prompting.launch_for(updates["sid-move"], "Check tests")
    assert ("CLAUDE_CONFIG_DIR", str(p2)) in prompted.env
    handed = handover.fresh(updates["sid-move"], "Goal: ship checkout")
    assert ("CLAUDE_CONFIG_DIR", str(p2)) in handed.env

    # handover.write_itself passes CLAUDE_CONFIG_DIR to claude subprocess
    seen_env: dict[str, str] = {}
    monkeypatch.setattr(handover.shutil, "which", lambda name: "claude" if name == "claude" else None)

    def fake_run(cmd, **kwargs):
        seen_env.update(kwargs.get("env") or {})
        return SimpleNamespace(returncode=0, stdout="<handover>Done</handover>", stderr="")

    monkeypatch.setattr(handover.subprocess, "run", fake_run)
    assert WRITE_ITSELF(updates["sid-move"]) == "Done"
    assert seen_env.get("CLAUDE_CONFIG_DIR") == str(p2)
