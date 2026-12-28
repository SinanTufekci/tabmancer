"""The inbox (inbox.py): notes to you from the sessions, kept until you have dealt with them."""

import json
import os
import subprocess
import sys
import threading
import time

import pytest

from tabmancer import config, inbox
from tabmancer.inbox import NEEDS, TELLS


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))


def left(words="Which colour for the cart?", session="s1", **more):
    return inbox.leave(words, session_id=session, who="ui", team="shop", cwd="C:/demo/shop", **more)


def files():
    return sorted(p.name for p in inbox.folder().iterdir())


def unread():
    return [n.words for n in inbox.notes() if not (n.read or n.away)]


def older(path, seconds):
    then = time.time() - seconds
    os.utime(path, (then, then))


def test_none_yet():
    assert inbox.notes() == [] and unread() == []


def test_a_note_is_kept_as_it_was_left():
    note = left(kind=TELLS)
    assert inbox.notes() == [note] and files() == [f"{note.id}.json"]
    assert (note.session_id, note.who, note.team, note.cli, note.cwd) == ("s1", "ui", "shop", "claude", "C:/demo/shop")
    assert note.words == "Which colour for the cart?" and note.kind == TELLS and note.left and not note.read and not note.away
    assert abs(note.at - time.time()) < 5


def test_newest_first():
    now = time.time()
    for ago, words in ((50, "second"), (90, "first"), (10, "third")):
        left(words, at=now - ago)
    assert [n.words for n in inbox.notes()] == ["third", "second", "first"]


def test_read_away_and_back():
    one, two = left("One"), left("Two")
    assert unread() == ["Two", "One"]
    before = (inbox.folder() / f"{one.id}.json").read_bytes()
    assert inbox.mark_read([one.id]) and unread() == ["Two"]
    assert inbox.put_away([two.id]) and unread() == []
    kept = {n.words: n for n in inbox.notes()}
    assert kept["One"].read and not kept["One"].away and kept["Two"].read and kept["Two"].away
    assert inbox.bring_back([two.id, two.id]) and inbox.bring_back([two.id])
    assert not {n.words: n for n in inbox.notes()}["Two"].away
    assert (inbox.folder() / f"{one.id}.json").read_bytes() == before  # never written again


@pytest.mark.parametrize("name", ["", "not-there-1", "../../config", "..\\config", "C:x", "con", "x" * 300, "a\0b"])
def test_an_id_from_elsewhere_does_nothing(name):
    left()
    before = files()
    assert inbox.mark_read([name]) and inbox.put_away([name]) and inbox.bring_back([name])
    assert files() == before and not any((inbox.folder().parent / n).exists() for n in ("config.read", "config.away"))


def test_a_session_id_from_elsewhere_is_no_path():
    note = left(session="../../config")
    left("Shall I?", session="../../config", left=False, key="../k")
    assert len(files()) == 2 and note.session_id == "../../config"


@pytest.mark.parametrize("words", ["", "  \n ", "\x1b[31m\x1b[0m", "\u200b\u202e"])
def test_nothing_said_is_no_note(words):
    with pytest.raises(ValueError):
        left(words)
    assert inbox.notes() == []


def test_no_other_kinds():
    with pytest.raises(ValueError):
        left(kind="orders")


def test_words_are_plain_text():
    note = left("\x1b[31mRed\x1b[0m \x1b]0;title\x07and\u202e   turned\x00\r\n\r\n\r\n\n<b>bold</b> ğüşıöç 👩\u200d🚀")
    assert note.words == "Red and turned\n\n<b>bold</b> ğüşıöç 👩\u200d🚀"


def test_a_long_one_is_cut_behind_a_word():
    note = left("word " * 400)
    assert len(note.words) <= inbox.MOST and note.words.endswith("word…")
    assert left("x" * 700).words == "x" * 599 + "…"
    assert left("y" * 598 + "👩\u200d🚀 and more").words == "y" * 598 + "…"
    assert left("z" * 598 + "e\u0301e\u0301").words == "z" * 598 + "…"
    began = time.perf_counter()
    left("a " * 1_000_000)
    assert time.perf_counter() - began < 2


def test_the_same_words_again_are_the_same_note():
    note = left(kind=TELLS)
    assert left(kind=TELLS) == note and left().id != note.id and left(kind=TELLS, session="s2").id != note.id
    inbox.put_away([note.id])
    assert left(kind=TELLS).id != note.id  # said again after you put it away


def test_the_same_words_an_hour_after_you_read_them_are_new():
    now = time.time()
    first = left(at=now - inbox.HOUR - 60)
    assert left(at=now - 30).id == first.id  # not read yet
    inbox.mark_read([first.id])
    again = left(at=now)
    assert again.id == first.id and again.at == now and inbox.notes() == [again] and not again.read
    inbox.mark_read([again.id])
    assert left(at=now + 5).read and inbox.notes()[0].at == now


def test_a_line_read_again_is_the_same_note_even_past_ten():
    now = time.time()
    for _ in range(3):  # a window reads the same replies at each start
        for k in range(inbox.AN_HOUR + 4):
            left(f"Note {k}", key=f"reply {k}", at=now + k)
        kept = inbox.notes()
        assert len(kept) == inbox.AN_HOUR + 1 and kept[0].more == 3 and kept[0].words == f"Note {inbox.AN_HOUR + 3}"


def test_past_ten_in_an_hour_they_share_one():
    now = time.time()
    for k in range(inbox.AN_HOUR):
        left(f"Note {k}", kind=TELLS, at=now - 100 + k)
    first = left("Over 1", kind=TELLS, at=now)
    assert first.more == 0 and len(inbox.notes()) == 11
    inbox.mark_read([first.id])
    second = left("Over 2", kind=TELLS, at=now + 1)
    assert second.id == first.id and second.more == 1 and inbox.notes()[0] == second  # newer words: unread again
    asks = left("Over 3", at=now + 2)
    assert asks.id != first.id and len(inbox.notes()) == 12  # what is needed never hides in what is told
    assert left("Over 4", at=now + 3).id == asks.id
    assert {n.words for n in inbox.notes()} == {*(f"Note {k}" for k in range(10)), "Over 2", "Over 4"}
    inbox.put_away([asks.id])
    again = left("Over 5", at=now + 4)
    assert again.id != asks.id and next(n for n in inbox.notes() if n.id == asks.id).away
    assert left("Another's", session="s2", at=now).more == 0
    assert not left("Later", at=now + inbox.HOUR + 5).id.startswith(inbox.OVER)


def test_words_you_have_not_seen_are_not_marked():
    now = time.time()
    for k in range(inbox.AN_HOUR + 1):
        left(f"Note {k}", at=now + k)
    seen = inbox.notes()[0]
    shown = inbox._shown
    left("Newer", at=now + 20)
    inbox._shown = shown  # another process wrote it: this window has not looked again yet
    assert inbox.put_away([seen.id])
    assert inbox.notes()[0].words == "Newer" and not inbox.notes()[0].read and not inbox.notes()[0].away


def test_one_note_for_a_turn_however_often_it_is_read():
    note = left("Shall I go on?", left=False, key="turn-1")
    assert not note.left
    inbox.put_away([note.id])
    assert left("Shall I go on?", left=False, key="turn-1").away and len(inbox.notes()) == 1
    assert left("Shall I go on?", session="forked", left=False, key="turn-1").id == note.id  # its history copied
    left("Shall I go on?", left=False, key="turn-2")
    assert len(inbox.notes()) == 2


def test_they_go_two_weeks_after_you_put_them_away():
    long = inbox.KEEP + 60
    _, gone, back = (left(words, at=time.time() - long) for words in ("Lies", "Gone", "Back"))
    inbox.put_away([gone.id, back.id])
    for path in inbox.folder().iterdir():
        older(path, long)
    inbox.bring_back([back.id])
    for name in ("half.json.1.tmp", "1234567890123-aa.json.77.tmp", "theirs.txt", "theirs.json", "gone-long-ago.read"):
        (inbox.folder() / name).write_text("{", encoding="utf-8")
        older(inbox.folder() / name, long)
    left("New")
    assert {n.words for n in inbox.notes()} == {"Lies", "Back", "New"}
    assert not [n for n in files() if n.startswith(gone.id)]
    assert set(files()) >= {"half.json.1.tmp", "theirs.txt", "theirs.json"}  # not the inbox's
    assert not {"1234567890123-aa.json.77.tmp", "gone-long-ago.read"} & set(files())


def test_with_too_many_the_oldest_are_put_away(monkeypatch):
    monkeypatch.setattr(inbox, "STAY", 4)
    now = time.time()
    a, _, c, d = (left(f"N{k}", kind=TELLS if k == 2 else NEEDS, at=now + k) for k in range(4))
    inbox.mark_read([d.id])
    for k, gone in ((4, d), (5, c), (6, a)):  # the read one first, then the one that only tells, then the oldest
        left(f"N{k}", at=now + k)
        assert next(n for n in inbox.notes() if n.id == gone.id).away
    assert unread() == ["N6", "N5", "N4", "N1"]


@pytest.mark.parametrize("text", ["", "{", "[]", '{"id": "broken-one"}', '{"id": "another"}', None])
def test_a_broken_file_costs_only_itself(text):
    note = left()
    good = json.loads((inbox.folder() / f"{note.id}.json").read_text(encoding="utf-8"))
    for name, data in (("broken-one", text if text is not None else json.dumps(good | {"id": "broken-one", "at": "now"})),
                       ("broken-two", json.dumps(good | {"id": "broken-two", "kind": "orders"})),
                       ("broken-three", json.dumps(good | {"id": "broken-three", "more": True})),
                       ("broken-four", json.dumps(good | {"id": "broken-four", "at": float("nan")}))):
        (inbox.folder() / f"{name}.json").write_text(data, encoding="utf-8")
    assert inbox.notes() == [note]


def test_a_later_versions_field_is_no_harm():
    note = left()
    path = inbox.folder() / f"{note.id}.json"
    path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")) | {"mood": "calm"}), encoding="utf-8")
    assert inbox.notes() == [note]


def test_what_cannot_be_kept_says_so(monkeypatch, tmp_path):
    note = left()
    monkeypatch.setattr(config, "BUSY_TRIES", 2)
    with config.locked(inbox.FOLDER), pytest.raises(OSError):
        left("Another")
    assert inbox.notes() == [note]
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "other"))
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / inbox.FOLDER).write_text("a file", encoding="utf-8")
    with pytest.raises(OSError):
        left()
    assert inbox.notes() == [] and inbox.mark_read([note.id])


def test_two_thousand_are_read_once(monkeypatch):
    note = left()
    data = json.loads((inbox.folder() / f"{note.id}.json").read_text(encoding="utf-8"))
    for k in range(2000):
        (inbox.folder() / f"many-{k:05d}.json").write_text(json.dumps(data | {"id": f"many-{k:05d}"}), encoding="utf-8")
    time.sleep(2 * inbox.TICK / 1e9)  # one written just now is read once more
    assert len(inbox.notes()) == 2001
    monkeypatch.setattr(inbox, "_note", None)  # none is opened again
    began = time.perf_counter()
    assert len(inbox.notes()) == 2001
    print(f"{1000 * (time.perf_counter() - began):.1f} ms")


def test_no_window_is_loaded_for_it():
    code = "import sys, tabmancer.inbox; print([m for m in ('PySide6', 'textual') if m in sys.modules])"
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip() == "[]"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX rights")
def test_the_folder_is_yours_alone():
    left()
    assert inbox.folder().stat().st_mode & 0o077 == 0


def test_several_writers_lose_nothing():
    code = ("import sys; from tabmancer import inbox\n"
            "for k in range(8): inbox.leave(f'{sys.argv[1]} {k}', session_id=sys.argv[1])")
    note = left("Read me")
    writers = [subprocess.Popen([sys.executable, "-c", code, name], env=dict(os.environ)) for name in ("a", "b")]
    own = threading.Thread(target=lambda: [left(f"c {k}", session="c") for k in range(8)])
    own.start()
    assert inbox.mark_read([note.id])
    own.join(60)
    assert [w.wait(60) for w in writers] == [0, 0]
    kept = inbox.notes()
    assert {n.words for n in kept} == {"Read me", *(f"{w} {k}" for w in "abc" for k in range(8))}
    assert next(n for n in kept if n.words == "Read me").read
    assert not list(inbox.folder().glob("*.tmp"))
