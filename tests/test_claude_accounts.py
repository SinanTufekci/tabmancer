"""Tests for GitHub issue #1: multiple Claude Code account profiles (claude_accounts),
cross-account resume with transcript copying, multi-account quota readings, and allowed_folders warnings."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from tabmancer import accounts, actions, sessions, tokens, usage
from tabmancer.config import write_json
from tabmancer.launch import Mode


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
