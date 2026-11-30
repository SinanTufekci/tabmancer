"""Tooltips, prompting sessions, glyphs and the project sidebar."""



from tabmancer import launch as L


def test_run_in_background_uses_claude_bg_resume(monkeypatch, real_launch):
    calls = []

    class Result:
        returncode, stdout, stderr = 0, "backgrounded · abc12345\n  claude agents  list sessions\n", ""

    monkeypatch.setattr(L.shutil, "which", lambda name: "claude")
    monkeypatch.setattr(L.subprocess, "run", lambda argv, **kw: calls.append((argv, kw)) or Result())
    launch = L.Launch("t", "/nowhere", L.Mode.RESUME, "abc-123", prompt="go on")
    assert L.run_in_background(launch) == "backgrounded · abc12345"
    (argv, kw), = calls
    assert argv == ["claude", "--bg", "--resume", "abc-123", "go on"]
    assert "CLAUDE_CODE_CHILD_SESSION" not in kw["env"]
