"""What closes a note by itself and what brings it back (0.9.2): the answer in the tab, the settled line after Ask me or
You decide, a turn cut off. Made-up transcripts of Claude Code. A need lost is worse than one too many."""

import time

import pytest
from test_inbox_take import began, claude, reply, result, whose, you

from tabmancer import inbox
from tabmancer.sessions import Exit

CITY = "Which city is the office in, for the contact page?"
COLOUR = "Which colour for the cart button?"


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(inbox, "_done", set())
    began(time.time() - 3600)


def left(words, ago=100):
    return inbox.leave(words, session_id="s1", who="cart", cwd="/demo/shop", at=time.time() - ago)


def press(make=None, *these):
    made = (make or inbox.ask_me)(list(these))
    assert inbox.mark_asked(made)
    return made


def heard(made, after=1):
    """The message as it arrives: typed into a tab it is one line."""
    return you(" ".join(made.split()), time.time() + after)


def look(tmp_path, *records, exit=Exit.RUNNING):
    session = claude(tmp_path, you("go", time.time() - 200), *records, exit=exit)
    inbox.take([session], whose)
    return session


def state():
    """Each note's words: "closed", "asked" or "open"."""
    return {n.words: "closed" if n.away else "asked" if n.asked else "open" for n in inbox.notes()}


def settled(made, numbers, after=2):
    return reply(f"Both noted.\n\n[inbox settled {made.id}] {numbers}", time.time() + after)


def test_only_those_the_line_names_close_and_the_others_come_back(tmp_path):
    made = press(None, left(CITY), left(COLOUR))
    look(tmp_path, heard(made), settled(made, "1"))
    assert state() == {CITY: "closed", COLOUR: "open"}


def test_while_it_is_still_at_it_they_stay_asked(tmp_path):
    made = press(None, left(CITY), left(COLOUR))
    look(tmp_path, heard(made), reply("Looking.", time.time() + 2, tool=True), result(time.time() + 2))
    assert state() == {CITY: "asked", COLOUR: "asked"}


def test_a_turn_that_ended_before_the_message_reached_it_changes_nothing(tmp_path):
    press(None, left(CITY))
    look(tmp_path, reply("Done, it is in.", time.time() - 50))
    assert state() == {CITY: "asked"}


def test_no_line_and_they_all_wait_again(tmp_path):
    made = press(None, left(CITY), left(COLOUR))
    look(tmp_path, heard(made), reply("I will think about it.", time.time() + 2))
    assert state() == {CITY: "open", COLOUR: "open"}


@pytest.mark.parametrize("how", ["limit", "closed tab", "interrupted"])
def test_a_turn_cut_off_brings_them_back(tmp_path, how):
    made = press(None, left(CITY))
    busy = reply("Looking.", time.time() + 2, tool=True)
    records = {"limit": [reply("You've hit your limit · resets 3pm", time.time() + 2, isApiErrorMessage=True, error="rate_limit")],
               "closed tab": [busy], "interrupted": [busy, you("[Request interrupted by user]", time.time() + 3)]}[how]
    look(tmp_path, heard(made), *records, exit=Exit.CLEAN if how == "closed tab" else Exit.RUNNING)
    assert state() == {CITY: "open"}


def test_one_that_came_after_the_press_is_not_closed_with_them(tmp_path):
    made = press(None, left(CITY))
    left(COLOUR, ago=0)
    look(tmp_path, heard(made), settled(made, "1, 2"))
    assert state() == {CITY: "closed", COLOUR: "open"}


@pytest.mark.parametrize("numbers", ["7", "0", "none"])
def test_a_number_nobody_has_closes_nothing(tmp_path, numbers):
    made = press(None, left(CITY), left(COLOUR))
    look(tmp_path, heard(made), settled(made, numbers))
    assert state() == {CITY: "open", COLOUR: "open"}


def test_the_numbers_of_an_older_press_close_nothing_of_the_newer(tmp_path):
    city, colour = left(CITY), left(COLOUR)
    old = press(None, city, colour)
    new = press(None, colour, city)  # pressed again: 1 is the colour now
    look(tmp_path, heard(old), heard(new, 2), settled(old, "1", 3))
    assert state() == {CITY: "open", COLOUR: "open"}


def test_you_decide_never_closes_what_is_yours_alone(tmp_path):
    release = "Shall I publish 0.4 to PyPI?"
    made = press(inbox.decide, left(release), left(COLOUR))
    look(tmp_path, heard(made), settled(made, "1, 2"))
    assert state() == {release: "open", COLOUR: "closed"}


def test_one_you_brought_back_stays(tmp_path):
    made = press(None, left(CITY))
    session = look(tmp_path, heard(made), settled(made, "1"))
    inbox.bring_back([note.id for note in inbox.notes()])
    inbox.take([session], whose)
    assert state() == {CITY: "open"}


@pytest.mark.parametrize("record", [
    {"origin": {"kind": "peer"}, "isMeta": True}, {"origin": {"kind": "task-notification"}}, {"isMeta": True}, {"isSidechain": True}],
    ids=["a teammate", "a background task", "claude's own", "a helper's"])
def test_what_is_not_your_word_closes_nothing(tmp_path, record):
    left(CITY)
    look(tmp_path, you("yes", time.time() + 1, **record), reply("Fine.", time.time() + 2))
    assert state() == {CITY: "open"}


@pytest.mark.parametrize("words", ["devam et", "continue", "Now write the tests for the login form, then run them all."])
def test_going_on_or_another_task_is_no_answer(tmp_path, words):
    left(CITY)
    look(tmp_path, you(words, time.time() + 1), reply("On it.", time.time() + 2))
    assert state() == {CITY: "open"}


def test_what_you_type_about_it_closes_that_one_alone(tmp_path):
    left(CITY), left(COLOUR)
    look(tmp_path, you("The office is in Izmir, put that city on the contact page.", time.time() + 1), reply("In.", time.time() + 2))
    assert state() == {CITY: "closed", COLOUR: "open"}


def dialog(question, picked, at, refused=False):
    asked = [{"question": question, "header": "Pick", "options": [{"label": picked, "description": ""}], "multiSelect": False}]
    call = {"type": "assistant", "uuid": f"q{at}", "timestamp": reply("", at)["timestamp"], "message": {
        "role": "assistant", "stop_reason": "tool_use", "content": [{"type": "tool_use", "id": f"t{at}", "name": "AskUserQuestion", "input": {"questions": asked}}]}}
    block = {"type": "tool_result", "tool_use_id": f"t{at}", "content": "User has answered your questions."}
    if refused:
        block |= {"is_error": True, "content": "The user doesn't want to proceed with this tool use. The tool use was rejected."}
        return [call, you([block], at + 1, toolUseResult="User rejected tool use")]
    return [call, you([block], at + 1, toolUseResult={"questions": asked, "answers": {question: picked}})]


@pytest.mark.parametrize("refused", [False, True], ids=["answered", "turned down"])
def test_a_question_dialog_closes_what_it_matches_once_answered(tmp_path, refused):
    left(CITY), left(COLOUR)
    look(tmp_path, *dialog("Which city is the office in?", "Izmir", time.time() + 1, refused), reply("Right.", time.time() + 3))
    assert state() == {CITY: "open" if refused else "closed", COLOUR: "open"}


def test_an_answer_from_before_the_note_closes_nothing(tmp_path):
    left(CITY, ago=10)
    look(tmp_path, *dialog("Which city is the office in?", "Izmir", time.time() - 100), reply("Right.", time.time() - 90))
    assert state() == {CITY: "open"}


@pytest.mark.parametrize("picked", ["Not done yet", "Henüz yapmadım", "Later", "Skip"])
def test_a_dialog_answered_with_not_yet_settles_nothing(tmp_path, picked):
    left("The maps key for the contact page is missing.")
    look(tmp_path, *dialog("Have you added the maps key for the contact page?", picked, time.time() + 1), reply("All right.", time.time() + 3))
    assert state() == {"The maps key for the contact page is missing.": "open"}
