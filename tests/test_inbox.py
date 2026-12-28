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
    inbox._seen.clear()


def left(words="Which colour for the cart?", session="s1", **more):
    return inbox.leave(words, session_id=session, who="ui", team="shop", cwd="C:/demo/shop", **more)


def files():
    return sorted(p.name for p in inbox.folder().iterdir())


def test_none_yet():
    assert inbox.notes() == [] and inbox.stamp() == 0 and inbox.unread() == 0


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
    assert inbox.unread() == 2
    assert inbox.mark_read([one.id]) and inbox.unread() == 1
    assert inbox.put_away([two.id]) and inbox.unread() == 0
    kept = {n.words: n for n in inbox.notes()}
    assert kept["One"].read and not kept["One"].away and kept["Two"].read and kept["Two"].away
    assert inbox.bring_back([two.id])
    assert not {n.words: n for n in inbox.notes()}["Two"].away
    assert inbox.mark_read([]) and inbox.put_away(["not-there"])


def test_the_stamp_tells_of_each_change():
    seen = [inbox.stamp()]
    note = left()
    for change in (lambda: None, lambda: inbox.mark_read([note.id]), lambda: inbox.put_away([note.id])):
        time.sleep(0.02)
        change()
        seen.append(inbox.stamp())
    assert len(set(seen)) == len(seen)
    assert inbox.stamp() == seen[-1]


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


def test_a_long_one_is_cut():
    note = left("word " * 400)
    assert len(note.words) <= inbox.MOST and note.words.endswith("word…")


def test_the_same_words_again_are_the_same_note():
    note = left(kind=TELLS)
    assert left(kind=TELLS) == note
    assert left().kind == NEEDS and len(inbox.notes()) == 1  # it needs an answer after all
    assert left(session="s2").id != note.id
    inbox.put_away([note.id])
    assert left().id != note.id  # asked again after you put it away


def test_past_ten_in_an_hour_they_join_the_last():
    now = time.time()
    for k in range(inbox.AN_HOUR):
        left(f"Note {k}", kind=TELLS, at=now - 100 + k)
    last = inbox.notes()[0]
    inbox.put_away([last.id])
    more = left("One more", at=now)
    assert more.id == last.id and more.words == "Note 9\nOne more" and more.kind == NEEDS and not more.read and not more.away
    assert len(inbox.notes()) == inbox.AN_HOUR
    long = left("x" * 590, at=now)
    assert len(long.words) <= inbox.MOST and long.words.endswith("x" * 590)
    assert left("y" * 700, at=now).words == "y" * 599 + "…"
    assert left("Another's", session="s2", at=now).words == "Another's"
    assert left("Later", at=now + inbox.HOUR).words == "Later"


def test_one_note_for_a_turn_however_often_it_is_read():
    note = left("Shall I go on?", left=False, key="turn-1")
    assert not note.left
    inbox.put_away([note.id])
    assert left("Shall I go on?", left=False, key="turn-1").away and len(inbox.notes()) == 1
    left("Shall I go on?", left=False, key="turn-2")
    assert len(inbox.notes()) == 2


def test_they_go_after_two_weeks():
    old = left("Old")
    path = inbox.folder() / f"{old.id}.json"
    data = json.loads(path.read_text(encoding="utf-8")) | {"at": time.time() - inbox.KEEP - 60}
    path.write_text(json.dumps(data), encoding="utf-8")
    long_ago = time.time() - inbox.KEEP - 60
    os.utime(path, (long_ago, long_ago))
    half = inbox.folder() / "half.json.1.tmp"
    half.write_text("{", encoding="utf-8")
    os.utime(half, (long_ago, long_ago))
    assert inbox.notes() == []
    new = left("New")
    assert files() == [f"{new.id}.json"]


@pytest.mark.parametrize("text", ["", "{", "[]", '{"id": "broken-one"}', '{"id": "another"}', None])
def test_a_broken_file_costs_only_itself(text):
    note = left()
    good = json.loads((inbox.folder() / f"{note.id}.json").read_text(encoding="utf-8"))
    for name, data in (("broken-one", text if text is not None else json.dumps(good | {"id": "broken-one", "at": "now"})),
                       ("broken-two", json.dumps(good | {"id": "broken-two", "kind": "orders"})),
                       ("broken-three", json.dumps(good | {"id": "broken-three", "read": "yes"}))):
        (inbox.folder() / f"{name}.json").write_text(data, encoding="utf-8")
    assert inbox.notes() == [note]


def test_a_later_versions_field_is_no_harm():
    note = left()
    path = inbox.folder() / f"{note.id}.json"
    path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")) | {"mood": "calm"}), encoding="utf-8")
    assert inbox.notes() == [note]


def test_a_change_that_cannot_be_made_says_so(monkeypatch):
    note = left()
    monkeypatch.setattr(config, "BUSY_TRIES", 2)
    with config.locked(inbox.FOLDER):
        assert not inbox.mark_read([note.id], tries=1)
        with pytest.raises(OSError):
            left("Another")
    assert inbox.notes() == [note]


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
