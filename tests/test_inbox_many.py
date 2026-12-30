"""Many notes at once: what Ask me and You decide send, and the mark they leave (inbox.ask_me, decide, mark_asked)."""

import os
import time

import pytest

from tabmancer import asks, inbox


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))


def left(words, **more):
    return inbox.leave(words, **({"session_id": "s1", "who": "api", "team": "shop"} | more))


@pytest.mark.parametrize("make", [inbox.ask_me, inbox.decide])
def test_what_is_sent_numbers_the_notes_and_is_known_as_tabmancers(make):
    notes = [left("Which city?\nUntil then: a \"setting\"."), left("Which colour for the cart?", session_id="s2", who="ui")]
    said = make(notes)
    assert asks.PRESS.match(said)[1] == said.id and said.numbers == {notes[0].id: 1, notes[1].id: 2}
    assert said.splitlines()[1:3] == ["1. api: \"Which city? Until then: a 'setting'.\"", '2. ui: "Which colour for the cart?"']
    assert f"[inbox settled {said.id}] 1, 3" in said and said.id != make(notes).id
    assert make([]) == ""


def test_many_long_ones_are_clipped_so_that_all_of_them_fit():
    said = inbox.ask_me([left(f"Matter {n} " + "long words " * 50, session_id=f"s{n}") for n in range(20)])
    assert all(f"Matter {n} " in said for n in range(20)) and len(said) < 3500


def test_only_claude_code_is_told_of_the_dialog():
    note = left("Which city?")
    assert "AskUserQuestion" in inbox.ask_me([note]) and "AskUserQuestion" not in inbox.ask_me([note], "agy")


def test_one_asked_for_waits_no_more_for_an_hour():
    note = left("Which city?")
    assert note.waits and inbox.mark_asked(first := inbox.ask_me([note]))
    asked = inbox.notes()[0]
    assert asked.asked and asked.press == f"{first.id} 1" and not (asked.waits or asked.away or asked.read)
    path = inbox.folder() / f"{note.id}.asked"
    os.utime(path, (time.time() - inbox.ASKED - 1,) * 2)
    assert inbox.notes()[0].waits
    assert inbox.mark_asked(then := inbox.decide([note])) and not inbox.notes()[0].waits  # pressed again, from now
    assert inbox.notes()[0].press == f"{then.id} 1 decide"
    assert inbox.not_asked([note.id]) and inbox.notes()[0].waits


def test_the_mark_goes_with_its_note():
    note = left("Which city?")
    inbox.mark_asked(inbox.ask_me([note]))
    (inbox.folder() / f"{note.id}.json").unlink()
    left("Another one, please?")
    assert not (inbox.folder() / f"{note.id}.asked").exists()


@pytest.mark.parametrize(("line", "numbers"), [
    ("[inbox settled ab12cd] 1, 3", {1, 3}), ("- **[inbox settled ab12cd]** 1 and 3", {1, 3}), ("[Inbox Settled ab12cd]: 1-3.", {1, 2, 3}),
    ("[inbox settled ab12cd] none", set()), ("[inbox settled ab12cd] 2 (3 stays open)", {2})])
def test_the_line_that_says_what_is_settled(line, numbers):
    reply = f"Done, blue it is.\n\n{line}\n\nOn with the cart."
    assert asks.settled(reply) == [("ab12cd", numbers)]
    assert asks.rest(reply) == "Done, blue it is.\n\nOn with the cart." and not asks.left(reply)


def test_a_line_that_only_speaks_of_it_settles_nothing():
    assert asks.settled("```\n[inbox settled ab12cd] 1\n```\nI will write [inbox settled ab12cd] 1 then.") == []
    assert asks.settled("[inbox settled] 1") == [("", {1})]


@pytest.mark.parametrize("words", ["Shall I publish 0.4 to PyPI?", "May I push the branch?", "Delete the old table?", "It needs a Stripe test key.",
                                   "Yeni sürümü yayınlayayım mı?", "Eski dosyaları sileyim mi?", "Please sign in to the store."])
def test_what_no_session_may_settle_for_you(words):
    assert asks.yours_alone(words)


@pytest.mark.parametrize("words", ["Which colour for the cart?", "Should the list stay sorted by date?", "Sepet hangi renk olsun?"])
def test_what_one_may(words):
    assert not asks.yours_alone(words)
