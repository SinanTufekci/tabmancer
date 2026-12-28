"""What a session leaves in your inbox is for you: no word of it goes on in what tabmancer writes to be shown or sent (the
report, what its model is shown, the numbers it saves, Wrapped's pictures and words) nor in errors.log. And a note of a
session under a second account: whose it is, and whose process an answer to it finds. Made-up transcripts only."""

import json
import time
from datetime import date, datetime, timedelta, timezone

import pytest

from tabmancer import errorlog, inbox, report, share, stats, tokens, typein, wrapped
from tabmancer import sessions as S
from tabmancer.config import write_json

WORD = "Quetzalcoatl"  # stands in the note alone
LINE = f"[inbox needs] May I tell {WORD} the price?"


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    monkeypatch.setattr(inbox, "_done", set())
    inbox.folder().mkdir(parents=True, exist_ok=True)
    (inbox.folder() / inbox.SINCE).write_text(str(time.time() - 3600), encoding="utf-8")


def transcript(folder, sid: str, *replies: str):
    """A session that was asked for a cart and said these, a minute apart, the last just now."""
    cwd, began = "C:/work/demo", datetime.now(timezone.utc) - timedelta(minutes=len(replies))
    records = [{"type": "user", "uuid": f"{sid}-u", "sessionId": sid, "cwd": cwd, "entrypoint": "cli", "timestamp": began.isoformat(),
                "message": {"role": "user", "content": "Build the cart"}}]
    for k, words in enumerate(replies):
        records.append({"type": "assistant", "uuid": f"{sid}-{k}", "sessionId": sid, "cwd": cwd, "entrypoint": "cli",
                        "timestamp": (began + timedelta(minutes=k + 1)).isoformat(),
                        "message": {"id": f"{sid}-m{k}", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": "end_turn",
                                    "content": [{"type": "text", "text": words}],
                                    "usage": {"input_tokens": 5, "output_tokens": 50}}})
    path = folder / "projects" / "C--work-demo" / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8")
    return path


@pytest.fixture
def found(tmp_path):
    """One session whose last reply holds a note, taken into the inbox."""
    transcript(tmp_path / "claude", "s1", f"The cart is built.\n\n{LINE}\n\nThe tests pass.")
    sessions = {s.session_id: s for s in S.find_sessions(days=30, quick=True)}
    inbox.take(sessions.values(), lambda session: ("cart", "", True))
    assert [WORD in note.words for note in inbox.notes()] == [True]
    return sessions


def test_the_report_s_model_is_not_shown_a_note(found):
    today = date.today()
    shown = report.digest(list(found.values()), today - timedelta(days=7), today, {})
    assert "The cart is built." in shown and "The tests pass." in shown
    assert WORD not in shown and "[inbox" not in shown


def test_a_row_s_closing_words_do_not_show_the_sign_of_a_note(found):
    """What a reply comes to, in the List and the Preview: the sign is for tabmancer, not to be read."""
    assert "[inbox" not in found["s1"].closing


def test_the_numbers_and_wrapped_hold_no_word_of_a_note(found, tmp_path):
    counted = tokens.collect(14)
    assert WORD not in report.numbers(counted, found)
    for path in stats.write_files(counted, found, tmp_path):
        assert WORD not in path.read_text(encoding="utf-8")
    week = wrapped.week(counted, found, opened=[])
    written = [repr(week), wrapped.words(week), *(share.page(place, wrapped.words(week)) for place in share.PLACES)]
    for slide in wrapped.SLIDES[:-1]:  # the last is the card, made of the week's own parts
        head, big, lines = wrapped._slide_words(week, week, slide, True)
        written += [head, big, *lines]
    assert week.tokens and not [words for words in written if WORD.casefold() in str(words).casefold()]


def test_an_error_with_the_inbox_is_logged_without_its_words(found, monkeypatch):
    note = inbox.notes()[0]
    (inbox.folder() / f"{note.id}.json").write_text(f'{{"id": "{note.id}", "words": "{WORD}", "at": ', encoding="utf-8")
    errorlog.guarded("inbox", inbox.notes)  # cut short: none, or an error, but not its words
    monkeypatch.setattr(inbox, "leave", lambda words, *given, **more: json.loads("{" + words))
    errorlog.guarded("inbox", inbox.leave, WORD, "needs")
    log = errorlog.config_dir() / errorlog.LOG
    assert "JSONDecodeError" in log.read_text(encoding="utf-8") and WORD not in log.read_text(encoding="utf-8")


def test_a_note_of_a_second_account_s_session_is_answered_in_that_session(tmp_path, monkeypatch):
    usual, work = tmp_path / "claude", tmp_path / "claude-work"
    transcript(usual, "one", "[inbox needs] Which price?")
    transcript(work, "two", "[inbox needs] Which price?")
    write_json("config.json", {"claude_accounts": [{"name": "usual", "dir": str(usual)}, {"name": "work", "dir": str(work)}]})
    for folder, sid, pid in ((usual, "one", 111), (work, "two", 222)):
        (folder / "sessions").mkdir()
        (folder / "sessions" / f"{pid}.json").write_text(json.dumps({"sessionId": sid, "pid": pid, "cwd": "C:/work/demo"}), encoding="utf-8")
    monkeypatch.setattr(S, "_alive", lambda info: True)
    sessions = {s.session_id: s for s in S.find_sessions(days=30, quick=True)}
    inbox.take(sessions.values(), lambda session: (session.title, "", True))
    of = {note.session_id: sessions[note.session_id].account for note in inbox.notes()}
    assert of == {"one": "usual", "two": "work"}  # the same words of two sessions: two notes
    typed = []
    monkeypatch.setattr(typein.sys, "platform", "win32")
    monkeypatch.setattr(typein, "write_keys", lambda pid, words: typed.append((pid, words)) or True)
    assert typein.type_into("two", "Ten.") and typed == [(222, "Ten.")]
