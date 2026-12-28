"""What can go wrong with the inbox's notes (inbox.py): files held or half there, a session that floods it, several
writers of one session, words you have not seen yet, letters of every kind."""

import json
import os
import random
import subprocess
import sys
import time
import unicodedata
from datetime import datetime

import pytest

from tabmancer import inbox
from tabmancer.inbox import NEEDS, TELLS
from tabmancer.sessions import Exit, Session


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))


def left(words="Which colour for the cart?", session="s1", who="ui", **more):
    return inbox.leave(words, session_id=session, who=who, team="shop", cwd="C:/demo/shop", **more)


def by_id(note):
    return next((one for one in inbox.notes() if one.id == note.id), None)


def another_process(monkeypatch):
    """From here on nothing is known from before, as in a session's own `tabmancer`, which starts anew for each note."""
    monkeypatch.setattr(inbox, "_seen", {})
    monkeypatch.setattr(inbox, "_shown", {})


# --- files ----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("problem", [PermissionError, "later version"])
def test_what_you_did_with_a_note_outlives_a_moment_it_cannot_be_read(monkeypatch, problem):
    """A scanner or a backup holds the file while a session leaves another note: what you put away stays away."""
    read, away = left("Read"), left("Away")
    inbox.mark_read([read.id])
    inbox.put_away([away.id])
    another_process(monkeypatch)
    with monkeypatch.context() as held:
        def hold(path, name, real=inbox._note):
            if name in (read.id, away.id):
                if problem is PermissionError:
                    raise PermissionError(path)
                return None  # a kind this version does not know
            return real(path, name)
        held.setattr(inbox, "_note", hold)
        left("New", session="s2")
    another_process(monkeypatch)
    assert by_id(read).read and by_id(away).away


def test_marks_outlive_a_folder_that_cannot_be_listed(monkeypatch):
    away = left("Away")
    inbox.put_away([away.id])
    another_process(monkeypatch)
    real, calls = os.scandir, []

    def once(path="."):
        calls.append(path)
        if len(calls) == 1:
            raise PermissionError(path)
        return real(path)

    with monkeypatch.context() as held:
        held.setattr(inbox.os, "scandir", once)
        try:
            left("New", session="s2")
        except OSError:
            pass  # not kept, and said so, is as good
    assert by_id(away).away


def test_words_changed_in_one_tick_of_the_clock_are_seen():
    """A file's time moves in steps: newer words as long as the old ones, written within one, are newer all the same."""
    now = time.time()
    for k in range(inbox.AN_HOUR):
        left(f"Note {k}", at=now + k)
    for k in range(200):
        words = f"Over {k:03d}"
        left(words, at=now + 100 + k / 1000)
        assert inbox.notes()[0].words == words


def test_words_written_twice_within_one_step_of_a_files_time_are_seen():
    """The same with the time held still, as Linux has it for 4 ms: same time, same length, other words."""
    note = left("Over 000")
    path = inbox.folder() / f"{note.id}.json"
    was = path.stat()
    assert inbox.notes()[0].words == "Over 000"
    path.write_text(path.read_text(encoding="utf-8").replace("Over 000", "Over 001"), encoding="utf-8")
    os.utime(path, ns=(was.st_atime_ns, was.st_mtime_ns))
    assert (path.stat().st_mtime_ns, path.stat().st_size) == (was.st_mtime_ns, was.st_size)
    assert inbox.notes()[0].words == "Over 001"


def test_a_file_that_has_settled_is_read_once(monkeypatch):
    note = left()
    path = inbox.folder() / f"{note.id}.json"
    long_ago = time.time_ns() - 10 * inbox.TICK
    os.utime(path, ns=(long_ago, long_ago))
    inbox.notes()
    monkeypatch.setattr(inbox, "_note", lambda *_: pytest.fail("read again"))
    assert [one.id for one in inbox.notes()] == [note.id]


@pytest.mark.parametrize("at", [-1.0, 1.8e12, float("inf"), float("nan")])
def test_a_time_that_is_none_is_refused_or_shown(at):
    """1.8e12: milliseconds, as some records have them. Never a note that is said to be kept and does not show."""
    try:
        note = left(at=at)
    except (ValueError, OverflowError):
        assert inbox.notes() == []
        return
    assert by_id(note) is not None


def test_a_folder_of_a_notes_name_is_left_alone():
    note = left()
    (inbox.folder() / "a-folder-here.json").mkdir()
    (inbox.folder() / "b-folder-here.away").mkdir()
    assert inbox.notes() == [note]
    left("Another")
    assert (inbox.folder() / "a-folder-here.json").is_dir() and (inbox.folder() / "b-folder-here.away").is_dir()


@pytest.mark.parametrize("cwd", ["C:/demo/two  spaces", "/home/a/" + "deep/" * 120 + "end", "/home/a/می\u200cخواهم"])
def test_the_folder_of_a_session_is_kept_letter_by_letter(cwd):
    """Else 'go to' opens a folder that is not there."""
    note = inbox.leave("Shall I?", session_id="s1", cwd=cwd)
    assert note.cwd == cwd and by_id(note).cwd == cwd


@pytest.mark.parametrize("before", [0, inbox.AN_HOUR, inbox.AN_HOUR + 2])
def test_a_line_that_could_not_be_kept_is_kept_the_next_time(monkeypatch, before):
    """The disk is full for a moment: the same line, read again later, is no known one."""
    now = time.time()
    for k in range(before):
        left(f"Note {k}", at=now + k)

    def full(*args, **named):
        raise OSError("No space left on device")

    with monkeypatch.context() as broken:
        broken.setattr(inbox.config, "write_json", full)
        with pytest.raises(OSError):
            left("I need the key", key="line-1", at=now + 50)
    left("I need the key", key="line-1", at=now + 50)
    assert "I need the key" in [note.words for note in inbox.notes()]


# --- too many ---------------------------------------------------------------------------------------------------

def test_a_new_name_is_no_new_hour():
    now = time.time()
    for k in range(3 * inbox.AN_HOUR):
        left(f"Note {k}", who=f"name {k // inbox.AN_HOUR}", at=now + k)
    assert len(inbox.notes()) == inbox.AN_HOUR + 1


def test_a_flood_from_several_processes_of_one_session_is_counted_whole():
    code = ("import sys; from tabmancer import inbox\n"
            "for k in range(10): inbox.leave(f'{sys.argv[1]} {k}', session_id='s1', who='ui')")
    writers = [subprocess.Popen([sys.executable, "-c", code, name], env=dict(os.environ)) for name in "abc"]
    assert [w.wait(60) for w in writers] == [0, 0, 0]
    kept = inbox.notes()
    shared = [note for note in kept if note.id.startswith(inbox.OVER)]
    assert len(kept) == inbox.AN_HOUR + 1 and len(shared) == 1
    assert inbox.AN_HOUR + 1 + shared[0].more == 30  # none unsaid


def test_a_note_that_tells_is_not_put_away_as_it_comes(monkeypatch):
    monkeypatch.setattr(inbox, "STAY", 3)
    now = time.time()
    for k in range(3):
        left(f"Needs {k}", at=now + k)
    new = left("Know this", kind=TELLS, at=now + 5)
    assert not by_id(new).away


def test_your_window_marks_only_words_it_has_given_you():
    """The window itself leaves notes too (READ), on a thread of its own: that is no look of yours."""
    now = time.time()
    for k in range(inbox.AN_HOUR + 1):
        left(f"Note {k}", at=now + k)
    seen = inbox.notes()[0]
    code = "from tabmancer import inbox; inbox.leave('Newer', session_id='s1', who='ui', team='shop')"
    subprocess.run([sys.executable, "-c", code], env=dict(os.environ), check=True)
    left("Shall I?", session="s2", left=False, key="turn-1")
    inbox.put_away([seen.id])
    newer = by_id(seen)
    assert newer.words == "Newer" and not newer.read and not newer.away


def test_what_you_put_away_comes_not_back_with_its_reply():
    """The reply is still the session's last one, at each look and each start."""
    note = left("Shall I?", left=False, key="turn-1", at=time.time() - 13 * 86_400)
    inbox.put_away([note.id])
    for _ in range(3):
        assert left("Shall I?", left=False, key="turn-1").away
    assert len(inbox.notes()) == 1


# --- letters ------------------------------------------------------------------------------------------------------

ODD = ["<img src=http://127.0.0.1:9/x>", "&amp;", "[red]", "[link=file:///c]x[/link]", "\x1b[31m", "\x1b]8;;http://x\x07", "\x9b1m",
       "\u202e", "\u2066", "\u200b", "\ufeff", "\x00", "\r", "\n", "\n\n\n", "\t", "\u2028", "\ud83d", "\udc4d", "e\u0301", "👩\u200d🚀",
       "👍🏽", "🇹🇷", "1\ufe0f\u20e3", "İıŞğ", "漢字", "مرحبا", "می\u200cخواهم", " ", "  ", "word", "x" * 40, "…", "\\n", "`rm -rf /`", "$(x)"]


def test_words_of_every_kind_come_out_plain_and_the_same_each_time():
    chance = random.Random(61)
    for _ in range(400):
        words = "".join(chance.choice(ODD) for _ in range(chance.choice((1, 3, 12, 90, 300))))
        kept = inbox.clip(inbox.plain(words))
        assert len(kept) <= inbox.MOST and inbox.clip(inbox.plain(kept)) == kept
        assert not [c for c in kept if c != "\n" and c not in "\u200c\u200d" and unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp")]
        kept.encode("utf-8")


def test_markup_and_commands_are_kept_as_letters():
    words = "<b>x</b> &amp; [red]y[/red] [a](http://x) $(calc) `rm -rf /`"
    note = left(words)
    assert by_id(note).words == words


@pytest.mark.parametrize("sign", ["🇹🇷", "👍🏽", "👩\u200d🚀", "1\ufe0f\u20e3", "e\u0301"])
def test_no_sign_is_cut_in_half(sign):
    for before in range(inbox.MOST - 2 * len(sign) - 1, inbox.MOST):
        kept = inbox.clip("y" * before + sign + "z" * 30)
        rest = kept.rstrip("…").lstrip("y")
        assert rest in ("", sign) or rest.startswith(sign), (before, rest.encode("unicode_escape"))


@pytest.mark.parametrize("words", ["Tamam \U0001fae1", "\U0001fae8", "می\u200cخواهم"])
def test_letters_this_python_does_not_know_stay(words, monkeypatch):
    """Python 3.10's tables end with Unicode 13: a later emoji has no kind there (Cn). And the joiner that Persian needs."""
    real = unicodedata.category
    monkeypatch.setattr(inbox.unicodedata, "category", lambda c: "Cn" if ord(c) in (0x1FAE1, 0x1FAE8) else real(c))
    assert inbox.plain(words) == words


# --- how long it takes ----------------------------------------------------------------------------------------------

def test_leaving_one_beside_many_holds_the_others_up_only_shortly(monkeypatch):
    note = left()
    data = json.loads((inbox.folder() / f"{note.id}.json").read_text(encoding="utf-8"))
    for k in range(600):
        name = f"many-{k:05d}"
        (inbox.folder() / f"{name}.json").write_text(json.dumps(data | {"id": name, "session_id": f"o{k}"}), encoding="utf-8")
        (inbox.folder() / f"{name}.away").touch()
    inbox.notes()  # Windows looks through a new file the first time it is opened: 5 ms each, and none of ours
    another_process(monkeypatch)
    began = time.perf_counter()
    left("New", kind=NEEDS, session="s9")
    took = time.perf_counter() - began
    print(f"{1000 * took:.0f} ms")
    assert took < 1.0  # so long another session waits for its turn


# --- taken off the sessions (inbox.take) ----------------------------------------------------------------------------------

def asked(at, words="Shall I commit this?", key="", prompt=None, sid="s1", left_it=False, exit=Exit.RUNNING):
    """A session whose turn ended with that; prompt: when you last wrote to it."""
    session = Session(sid, None, exit=exit, for_you=[[key or f"r{at}", at, NEEDS, words, left_it]])
    session.prompt_at = datetime.fromtimestamp(prompt if prompt is not None else at - 20)
    return session


def take(*sessions):
    inbox.take(sessions, lambda session: ("cart", "", True))
    return [(note.words, note.away) for note in inbox.notes()]


@pytest.fixture
def since(monkeypatch):
    monkeypatch.setattr(inbox, "_done", set())
    inbox.folder().mkdir(parents=True)
    path = inbox.folder() / inbox.SINCE
    path.write_text(str(time.time() - 5 * 86_400), encoding="utf-8")
    return path


def test_the_same_question_about_the_next_thing_is_a_new_one(since):
    """'Shall I commit this?' ends every other turn: answered yesterday, it is asked again today."""
    now = time.time()
    assert take(asked(now - 90_000)) == [("Shall I commit this?", False)]
    assert take(asked(now - 90_000, prompt=now - 80_000)) == [("Shall I commit this?", True)]  # you answered
    assert take(asked(now - 50, prompt=now - 300))[0] == ("Shall I commit this?", False)


def test_the_same_question_after_you_put_it_away_is_asked_again_only_after_a_word_of_yours(since):
    """A lead its team wakes says it again at each turn's end: once put away, that is dealt with till you write to it."""
    now = time.time()
    take(asked(now - 900, prompt=now - 1000))
    inbox.put_away([inbox.notes()[0].id])
    assert take(asked(now - 600, prompt=now - 1000)) == [("Shall I commit this?", True)]


@pytest.mark.parametrize("text", ["", "soon", "nan"])
def test_a_broken_start_does_not_stop_the_inbox_for_good(since, text):
    since.write_text(text, encoding="utf-8")
    take(asked(time.time() - 50, words="From before?"))
    inbox._done.clear()  # the next start
    time.sleep(0.05)
    late = asked(time.time(), words="Shall I go on?")
    time.sleep(0.05)
    assert ("Shall I go on?", False) in take(late)


def test_no_note_of_a_session_no_tab_shows(since):
    """`claude -p`, or an intern's: neither what its turn ends with nor a line it leaves."""
    from tabmancer import store

    now, dash = time.time(), store.DashboardStore()
    dash.sessions = {sid: asked(now - 50, sid=sid, key=sid, left_it=left_it) for sid, left_it in (("p1", True), ("p2", False))}
    for session in dash.sessions.values():
        session.entrypoint = "sdk-cli"
    dash.take_notes()
    assert inbox.notes() == []
