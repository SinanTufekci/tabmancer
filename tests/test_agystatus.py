"""agy's status line: the tee that keeps what agy tells it, installing it, reading it back.

Everything runs on made-up JSON and on settings under the tests' own agy home (conftest), never agy's real ones.
The field names are the ones a status-line script of the person's own reads; no real agy run has checked them yet.
"""

import json
import sys

import pytest

from tabmancer import agy, agystatus, config

CONVERSATION = "11111111-2222-3333-4444-555555555555"
SAMPLE = {
    "model": {"id": "gemini-4-neon-high", "display_name": "Gemini 4 Neon (High)", "effort": "high"},
    "context_window": {"used_percentage": 12.345, "context_window_size": 1_000_000, "total_input_tokens": 123450,
                       "current_usage": {"input_tokens": 5}},
    "quota": {"gemini": {"remaining_fraction": 0.73519, "reset_time": "2026-12-02T15:00:00Z"},
              "other": {"remaining_fraction": 0.2, "reset_in_seconds": 3600, "disabled": False}},
    "plan_tier": "Pro",
    "task_count": 2,
    "artifact_count": 4,
    "cost": {"total_cost_usd": 1.5},
    "cwd": "C:/Users/someone/secret-project",
    "workspace": {"current_dir": "C:/Users/someone/secret-project"},
    "transcript_path": f"C:\\Users\\someone\\.gemini\\antigravity-cli\\brain\\{CONVERSATION}\\transcript.jsonl",
    "prompt_cache": {"hit": 3},
}


def raw(data=None) -> bytes:
    return json.dumps(SAMPLE if data is None else data).encode()


# --- what is kept ----------------------------------------------------------------------------------

def test_the_fields_tabmancer_shows_are_kept_and_nothing_else():
    kept = agystatus.keep(SAMPLE)
    assert kept == {
        "model": {"id": "gemini-4-neon-high", "display_name": "Gemini 4 Neon (High)", "effort": "high"},
        "context_window": {"used_percentage": 12.3, "context_window_size": 1_000_000, "total_input_tokens": 123450},
        "quota": {"gemini": {"remaining_fraction": 0.7352, "reset_time": "2026-12-02T15:00:00Z"},
                  "other": {"remaining_fraction": 0.2, "reset_in_seconds": 3600, "disabled": False}},
        "plan_tier": "Pro", "task_count": 2, "artifact_count": 4,
    }
    text = json.dumps(kept)
    for private in ("secret-project", "someone", "cost", "prompt_cache", "transcript", "input_tokens\": 5"):
        assert private not in text


@pytest.mark.parametrize("data", [None, [], "text", 3, {}, {"cost": 1}, {"model": "x", "context_window": [], "quota": 5}])
def test_what_is_no_status_line_object_keeps_nothing(data):
    assert agystatus.keep(data) == {}


def test_a_field_that_is_not_the_type_it_should_be_is_left_out_alone():
    kept = agystatus.keep({
        "model": {"id": 5, "display_name": "  Named  ", "effort": ""},
        "context_window": {"used_percentage": "40", "context_window_size": True, "total_input_tokens": -3.0},
        "quota": {"a": {"remaining_fraction": 1.5}, "b": "text", "": {"remaining_fraction": 0.5},
                  "c": {"remaining_fraction": 0.5, "disabled": "no", "reset_in_seconds": -1}},
        "plan_tier": ["Pro"], "task_count": "2", "artifact_count": -1,
    })
    assert kept == {"model": {"display_name": "Named"}, "quota": {"c": {"remaining_fraction": 0.5}}}


def test_a_percentage_outside_the_range_and_a_nan_are_not_figures():
    assert agystatus.keep({"context_window": {"used_percentage": 120}}) == {}
    assert agystatus.keep({"context_window": {"used_percentage": float("nan"), "context_window_size": 200}}) == {
        "context_window": {"context_window_size": 200}}
    assert agystatus.keep({"context_window": {"used_percentage": 0}}) == {"context_window": {"used_percentage": 0}}
    assert agystatus.keep({"task_count": 0}) == {"task_count": 0}


def test_long_words_are_cut_and_the_buckets_are_capped():
    kept = agystatus.keep({"plan_tier": "x" * 500, "quota": {f"b{i}": {"remaining_fraction": 0.5} for i in range(60)}})
    assert len(kept["plan_tier"]) == 80 and len(kept["quota"]) == agystatus.QUOTA_BUCKETS


def test_the_conversation_is_the_id_it_names_or_the_one_in_its_transcript_path():
    assert agystatus.conversation_of({"conversation_id": CONVERSATION}) == CONVERSATION
    assert agystatus.conversation_of({"sessionId": "abcdef12-0000"}) == "abcdef12-0000"
    assert agystatus.conversation_of(SAMPLE) == CONVERSATION
    posix = {"transcript_path": f"/home/x/.gemini/antigravity-cli/brain/{CONVERSATION}/transcript.jsonl"}
    assert agystatus.conversation_of(posix) == CONVERSATION
    assert agystatus.conversation_of({"conversation_id": "../../x"}) == ""  # never a path
    assert agystatus.conversation_of({"transcript_path": "C:/brain/../x.jsonl"}) == ""
    assert agystatus.conversation_of({"transcript_path": 5}) == ""
    assert agystatus.conversation_of({}) == ""


# --- keeping it and reading it back -----------------------------------------------------------------------

def test_what_is_kept_reads_back_under_its_conversation():
    assert agystatus.save(SAMPLE, now=1000.0)
    entry = agystatus.read(CONVERSATION)
    assert entry == {"saved_at": 1000.0, **agystatus.keep(SAMPLE)}
    assert agystatus.context_size(CONVERSATION) == 1_000_000
    assert agystatus.context_size("99999999-0000") == 0
    assert (config.config_dir() / "agy-statusline" / f"{CONVERSATION}.json").exists()


def test_nothing_to_keep_writes_no_file():
    assert not agystatus.save({"cost": 3, "cwd": "x"})
    assert not agystatus.save(None)
    assert not (config.config_dir() / "agy-statusline").exists()


def test_a_status_line_naming_no_conversation_is_kept_under_one_name_of_its_own():
    no_path = {k: v for k, v in SAMPLE.items() if k != "transcript_path"}
    assert agystatus.save(no_path, now=1.0)
    assert (config.config_dir() / "agy-statusline" / "_unknown.json").exists()
    assert agystatus.read("_unknown")["plan_tier"] == "Pro"


def test_the_same_fields_redrawn_at_once_are_not_written_again_but_changed_ones_are():
    assert agystatus.save(SAMPLE, now=100.0)
    assert not agystatus.save(SAMPLE, now=100.5)
    assert agystatus.save(SAMPLE, now=100.0 + agystatus.SAVE_EVERY + 0.1)  # a while later: the time moves on
    changed = {**SAMPLE, "task_count": 3}
    assert agystatus.save(changed, now=100.0 + agystatus.SAVE_EVERY + 0.2)
    assert agystatus.read(CONVERSATION)["task_count"] == 3


def test_a_save_that_fails_never_raises(monkeypatch):
    def broken(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(config, "write_json", broken)
    assert agystatus.save(SAMPLE) is False


def test_only_the_newest_conversations_are_kept(monkeypatch):
    monkeypatch.setattr(agystatus, "KEEP", 3)
    folder = config.config_dir() / "agy-statusline"
    for index in range(6):
        data = {"task_count": index, "conversation_id": f"conv-{index:04d}-aaaa"}
        agystatus.save(data, now=float(index))
        stamp = 1_000_000 + index
        import os

        os.utime(folder / f"conv-{index:04d}-aaaa.json", (stamp, stamp))
    left = sorted(p.stem for p in folder.glob("*.json"))
    assert left == ["conv-0003-aaaa", "conv-0004-aaaa", "conv-0005-aaaa"]


def test_reading_is_defensive_about_a_file_that_is_not_what_it_should_be():
    folder = config.config_dir() / "agy-statusline"
    folder.mkdir(parents=True)
    (folder / "bad.json").write_text("{not json", encoding="utf-8")
    (folder / "list.json").write_text("[1]", encoding="utf-8")
    (folder / "nofields.json").write_text(json.dumps({"saved_at": 1, "fields": {"cost": 1}}), encoding="utf-8")
    (folder / "notime.json").write_text(json.dumps({"fields": {"task_count": 1}}), encoding="utf-8")
    (folder / "hostile.json").write_text(json.dumps({"saved_at": 5, "fields": {
        "task_count": "many", "context_window": {"context_window_size": "big"}, "plan_tier": {"x": 1}}}), encoding="utf-8")
    for name in ("bad", "list", "nofields", "notime", "hostile", "missing", "", "../x", "a/b", "a b"):
        assert agystatus.read(name) is None
    assert agystatus.context_size("bad") == 0


def test_a_file_is_read_again_only_when_it_changed(monkeypatch):
    agystatus.save(SAMPLE, now=1.0)
    first = agystatus.read(CONVERSATION)
    calls = []
    real = type(config.config_dir() / "x").read_text

    def counted(self, *args, **kwargs):
        calls.append(self.name)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(type(config.config_dir() / "x"), "read_text", counted)
    assert agystatus.read(CONVERSATION) == first and calls == []
    agystatus.save({**SAMPLE, "task_count": 9}, now=50.0)
    calls.clear()
    assert agystatus.read(CONVERSATION)["task_count"] == 9 and len(calls) == 1
    assert agystatus.read(CONVERSATION)["task_count"] == 9 and len(calls) == 1


def test_the_latest_entry_of_any_conversation():
    assert agystatus.latest() is None
    agystatus.save({"task_count": 1, "conversation_id": "conv-0001-aaaa"}, now=1.0)
    agystatus.save({"task_count": 2, "conversation_id": "conv-0002-aaaa"}, now=2.0)
    import os

    folder = config.config_dir() / "agy-statusline"
    os.utime(folder / "conv-0001-aaaa.json", (1_000, 1_000))
    os.utime(folder / "conv-0002-aaaa.json", (2_000, 2_000))
    assert agystatus.latest()["task_count"] == 2


def test_an_entry_is_described_in_words_for_the_fields_it_has():
    assert agystatus.describe(agystatus.keep(SAMPLE)) == [
        "Gemini 4 Neon (High) (high)", "context 12.3% of 1,000,000 tokens", "gemini 74% left", "other 20% left",
        "plan Pro", "2 background tasks"]
    assert agystatus.describe({"context_window": {"context_window_size": 200000}, "task_count": 1,
                               "quota": {"x": {"disabled": True}}}) == [
        "context window 200,000 tokens", "x (off)", "1 background task"]
    assert agystatus.describe({}) == []


# --- the tee ------------------------------------------------------------------------------------------

UPPER = [sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read().upper()); sys.exit(3)"]


def test_the_tee_keeps_the_fields_and_runs_the_command_with_the_same_input(capfd):
    code = agystatus.tee(UPPER, raw())
    out = capfd.readouterr().out
    assert code == 3  # its exit code, as it was
    assert json.loads(out.lower())["plan_tier"] == "pro"  # its stdin was the whole JSON; its output goes out as is
    assert agystatus.read(CONVERSATION)["plan_tier"] == "Pro"


def test_with_no_command_the_tee_prints_nothing_but_still_keeps(capfd):
    assert agystatus.tee([], raw()) == 0
    assert capfd.readouterr() == ("", "")
    assert agystatus.context_size(CONVERSATION) == 1_000_000


def test_input_that_is_no_json_is_passed_on_and_keeps_nothing(capfd):
    assert agystatus.tee([sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"], b"not json \xff") == 0
    assert capfd.readouterr().out.startswith("not json")
    assert not (config.config_dir() / "agy-statusline").exists()


def test_a_command_that_cannot_run_says_so_on_stderr(capfd):
    assert agystatus.tee(["tabmancer-no-such-program-xyz"], raw()) == 127
    out = capfd.readouterr()
    assert out.out == "" and "cannot run the status line command" in out.err


def test_the_command_install_kept_runs_through_a_shell_as_it_was_written(capfd):
    config.write_json(agystatus.SIDECAR, {"inner": f'"{sys.executable}" -c "print(\'inner ran\')" | "{sys.executable}" -c "import sys; print(sys.stdin.read().strip().upper())"'})
    assert agystatus.tee([], raw()) == 0
    assert capfd.readouterr().out.strip() == "INNER RAN"


def test_main_reads_stdin_and_a_command_after_the_dashes_is_run_as_it_stands(monkeypatch, capfd):
    import io

    class Stdin:
        buffer = io.BytesIO(raw())

    monkeypatch.setattr(sys, "stdin", Stdin)
    assert agystatus.main(["--", *UPPER]) == 3
    assert "PRO" in capfd.readouterr().out.upper()
    Stdin.buffer = io.BytesIO(raw())
    assert agystatus.main(["--", sys.executable, "-c", "pass"]) == 0


def test_main_reads_no_more_than_the_cap(monkeypatch):
    import io

    seen = []

    class Buffer(io.BytesIO):
        def read(self, size=-1):
            seen.append(size)
            return super().read(size)

    class Stdin:
        buffer = Buffer(b"{}")

    monkeypatch.setattr(sys, "stdin", Stdin)
    agystatus.main([])
    assert seen == [agystatus.MAX_STDIN]


def test_main_with_no_readable_stdin_still_returns(monkeypatch):
    class Stdin:
        buffer = None

    monkeypatch.setattr(sys, "stdin", Stdin)
    assert agystatus.main([]) == 0


# --- installing it, on settings under the tests' home -------------------------------------------------------------

def put(value) -> None:
    path = agystatus.settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value, indent=2), encoding="utf-8")


def settings() -> dict:
    return json.loads(agystatus.settings_file().read_text(encoding="utf-8"))


def test_the_settings_are_the_tests_own():
    assert agystatus.settings_file() == agy.home() / "settings.json" and "no-agy-home" in str(agystatus.settings_file())


def test_the_wrapper_is_this_interpreter_isolated_never_pythonw(monkeypatch):
    monkeypatch.setattr(sys, "executable", "C:\\Python\\pythonw.exe" if sys.platform == "win32" else "/usr/bin/pythonw.exe")
    word = agystatus.wrapper()
    assert "pythonw" not in word.lower() and "python.exe" in word.lower()
    assert word.endswith(" -I -m tabmancer.agystatus") and agystatus.is_ours(word)


def test_with_no_status_line_one_is_added_that_only_keeps(capfd):
    put({"permissions": {"allow": ["x"]}, "theme": "dark"})
    done, said = agystatus.install()
    assert done and "runs nothing" in said
    now = settings()
    assert now["statusLine"] == {"type": "command", "command": agystatus.wrapper()}
    assert now["permissions"] == {"allow": ["x"]} and now["theme"] == "dark"
    assert config.read_json(agystatus.SIDECAR) == {"inner": "", "added": True}
    assert agystatus.status() == "installed"


def test_with_no_settings_file_at_all_it_is_made():
    assert not agystatus.settings_file().exists()
    assert agystatus.install()[0] and settings() == {"statusLine": {"type": "command", "command": agystatus.wrapper()}}


def test_a_status_line_he_has_is_wrapped_and_kept_to_be_run_as_it_was():
    put({"statusLine": {"type": "command", "command": 'python "C:/me/line.py" | tee x', "padding": 2}, "other": 1})
    done, said = agystatus.install()
    assert done and "yours as before" in said
    now = settings()
    assert now["statusLine"] == {"type": "command", "command": agystatus.wrapper(), "padding": 2}
    assert now["other"] == 1
    assert config.read_json(agystatus.SIDECAR) == {"inner": 'python "C:/me/line.py" | tee x', "added": False}


def test_installing_twice_changes_nothing_and_keeps_what_he_had():
    put({"statusLine": {"type": "command", "command": "mine"}})
    agystatus.install()
    text = agystatus.settings_file().read_bytes()
    done, said = agystatus.install()
    assert done and "already wrapped" in said and agystatus.settings_file().read_bytes() == text
    assert config.read_json(agystatus.SIDECAR)["inner"] == "mine"  # not overwritten by the wrapper itself


def test_a_wrapper_naming_another_interpreter_is_pointed_at_this_one_and_keeps_the_inner(monkeypatch):
    put({"statusLine": {"type": "command", "command": "mine"}})
    agystatus.install()
    put({"statusLine": {"type": "command", "command": '"C:\\old\\python.exe" -I -m tabmancer.agystatus'}})
    done, said = agystatus.install()
    assert done and "this tabmancer's interpreter" in said
    assert settings()["statusLine"]["command"] == agystatus.wrapper()
    assert config.read_json(agystatus.SIDECAR)["inner"] == "mine"


def test_remove_puts_his_status_line_back_and_drops_what_was_kept():
    put({"statusLine": {"type": "command", "command": "mine", "padding": 2}, "other": 1})
    agystatus.install()
    agystatus.save(SAMPLE, now=1.0)
    done, said = agystatus.remove()
    assert done and "as it was" in said
    assert settings() == {"statusLine": {"type": "command", "command": "mine", "padding": 2}, "other": 1}
    assert not (config.config_dir() / agystatus.SIDECAR).exists()
    assert not list((config.config_dir() / "agy-statusline").glob("*.json"))
    assert agystatus.status() == "missing"


def test_remove_of_a_line_that_was_added_removes_it():
    put({"other": 1})
    agystatus.install()
    assert agystatus.remove()[0] and settings() == {"other": 1}


def test_remove_where_nothing_is_installed_changes_nothing():
    put({"statusLine": {"type": "command", "command": "mine"}})
    text = agystatus.settings_file().read_bytes()
    done, said = agystatus.remove()
    assert done and "not wrapped" in said and agystatus.settings_file().read_bytes() == text


@pytest.mark.parametrize("value", ["{broken", "[]", {"statusLine": "text"}, {"statusLine": {"type": "plugin"}},
                                   {"statusLine": {"type": "command", "command": 5}}])
def test_settings_that_cannot_be_wrapped_are_left_exactly_as_they_are(value):
    put(value)
    text = agystatus.settings_file().read_bytes()
    for act in (agystatus.install, agystatus.remove):
        done, said = act()
        assert not done and said.startswith("not changed")
        assert agystatus.settings_file().read_bytes() == text
    assert agystatus.status() == "unreadable"
    assert not (config.config_dir() / agystatus.SIDECAR).exists()


def test_status_without_settings_is_missing():
    assert agystatus.status() == "missing"


def test_a_failed_write_of_the_settings_loses_nothing_he_had(monkeypatch):
    put({"statusLine": {"type": "command", "command": "mine"}})
    text = agystatus.settings_file().read_bytes()

    def broken(settings):
        raise OSError("read-only")

    monkeypatch.setattr(agystatus, "_write_settings", broken)
    with pytest.raises(OSError, match="read-only"):
        agystatus.install()
    assert agystatus.settings_file().read_bytes() == text
    assert config.read_json(agystatus.SIDECAR)["inner"] == "mine"  # kept first: a rerun finds it


def test_the_command_line_installs_removes_and_says_what_is_there(capsys):
    put({"statusLine": {"type": "command", "command": "mine"}})
    assert agystatus.main(["status"]) == 0 and "not installed" in capsys.readouterr().out
    assert agystatus.main(["install"]) == 0 and "goes through tabmancer" in capsys.readouterr().out
    assert agystatus.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "installed: agy's status line goes through tabmancer" in out and "last seen" not in out
    agystatus.save(SAMPLE, now=1.0)
    agystatus.main(["status"])
    assert "last seen: Gemini 4 Neon (High) (high), context 12.3%" in capsys.readouterr().out
    assert agystatus.main(["remove"]) == 0 and "as it was" in capsys.readouterr().out
    put("{broken")
    assert agystatus.main(["install"]) == 1
    captured = capsys.readouterr()
    assert captured.out == "" and "not changed" in captured.err
    assert agystatus.main(["status"]) == 0 and "cannot be read" in capsys.readouterr().out


# --- the dashboard's side ---------------------------------------------------------------------------------------

def test_a_conversation_the_status_line_was_seen_for_gets_its_window_size_and_one_it_was_not_keeps_none(tmp_path, monkeypatch):
    import sqlite3
    from datetime import datetime, timezone

    home = tmp_path / "agy"
    home.mkdir()
    con = sqlite3.connect(home / agy.INDEX)
    con.execute("CREATE TABLE conversation_summaries (conversation_id text, title text, preview text, "
                "step_count integer, last_modified_time datetime, workspace_uris text, status text, "
                "nesting_depth integer, not_fully_idle numeric, killed numeric)")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.1234567+00:00")
    con.executemany("INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?,?,?,?)", [
        (CONVERSATION, "Seen", "Seen", 4, now, '["file:///C:/work/parts"]', "CASCADE_RUN_STATUS_IDLE", 0, 0, 0),
        ("other-conversation-1", "Unseen", "Unseen", 4, now, '["file:///C:/work/parts"]', "CASCADE_RUN_STATUS_IDLE", 0, 0, 0),
    ])
    con.commit()
    con.close()
    monkeypatch.setattr(agy, "home", lambda: home)
    agystatus.save(SAMPLE, now=1.0)
    found = {s.session_id: s for s in agy.find(14)}
    assert found[CONVERSATION].context_size == 1_000_000
    assert found["other-conversation-1"].context_size == 0


def test_infinity_is_no_figure_and_does_not_break_keeping():
    inf = float("inf")
    assert agystatus.keep({"context_window": {"context_window_size": inf}}) == {}
    assert agystatus.keep({"task_count": inf}) == {}


def test_a_bucket_with_nothing_left_is_kept_and_a_long_reset_time_is_cut():
    kept = agystatus.keep({"quota": {"a": {"remaining_fraction": 0, "reset_time": "x" * 100}}})
    assert kept == {"quota": {"a": {"remaining_fraction": 0.0, "reset_time": "x" * 40}}}


def test_a_command_after_the_dashes_wins_over_the_one_install_kept(capfd):
    config.write_json(agystatus.SIDECAR, {"inner": f'"{sys.executable}" -c "print(\'kept\')"'})
    assert agystatus.tee([sys.executable, "-c", "print('given')"], raw()) == 0
    assert capfd.readouterr().out.strip() == "given"


def test_a_name_that_leaves_the_folder_reads_nothing_even_where_a_file_is(tmp_path):
    (config.config_dir()).mkdir(parents=True, exist_ok=True)
    (config.config_dir() / "outside.json").write_text(json.dumps({"saved_at": 1, "fields": {"task_count": 1}}), encoding="utf-8")
    (config.config_dir() / "agy-statusline").mkdir(exist_ok=True)
    assert agystatus.read("../outside") is None and agystatus.read("..\\outside") is None


def test_a_file_changed_to_the_same_size_is_read_again_by_its_time():
    import os

    agystatus.save({"task_count": 1, "conversation_id": "conv-0001-aaaa"}, now=5.0)
    assert agystatus.read("conv-0001-aaaa")["task_count"] == 1
    path = config.config_dir() / "agy-statusline" / "conv-0001-aaaa.json"
    before = path.stat()
    path.write_text(path.read_text(encoding="utf-8").replace('"task_count": 1', '"task_count": 2'), encoding="utf-8")
    assert path.stat().st_size == before.st_size
    os.utime(path, ns=(before.st_mtime_ns + 5_000_000_000, before.st_mtime_ns + 5_000_000_000))
    assert agystatus.read("conv-0001-aaaa")["task_count"] == 2


def test_camelcase_and_mixed_keys_are_accepted_defensively():
    camel = {
        "model": {"id": "gemini-4-neon-high", "displayName": "Gemini 4 Neon (High)", "effort": "high"},
        "contextWindow": {"usedPercentage": 24.56, "contextWindowSize": 1_000_000, "totalInputTokens": 245600},
        "quota": {
            "gemini": {"remainingFraction": 0.625, "resetTime": "2026-12-10T18:00:00Z"},
            "extra": {"remainingFraction": 0.5, "resetInSeconds": 1800, "disabled": False},
        },
        "planTier": "Ultra",
        "taskCount": 3,
        "artifactCount": 5,
        "transcriptPath": f"C:/Users/demo/.gemini/antigravity-cli/brain/{CONVERSATION}/transcript.jsonl",
    }
    assert agystatus.conversation_of(camel) == CONVERSATION
    kept = agystatus.keep(camel)
    assert kept == {
        "model": {"id": "gemini-4-neon-high", "display_name": "Gemini 4 Neon (High)", "effort": "high"},
        "context_window": {"used_percentage": 24.6, "context_window_size": 1_000_000, "total_input_tokens": 245600},
        "quota": {
            "gemini": {"remaining_fraction": 0.625, "reset_time": "2026-12-10T18:00:00Z"},
            "extra": {"remaining_fraction": 0.5, "reset_in_seconds": 1800, "disabled": False},
        },
        "plan_tier": "Ultra",
        "task_count": 3,
        "artifact_count": 5,
    }
    # Invalid camelCase types are dropped cleanly without breaking valid sibling fields
    bad = {"contextWindow": {"usedPercentage": "bad", "contextWindowSize": 500_000}, "taskCount": -2, "planTier": 9}
    assert agystatus.keep(bad) == {"context_window": {"context_window_size": 500_000}}
