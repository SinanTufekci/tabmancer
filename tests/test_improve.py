"""Ctrl+E: a first message or a team's goal rewritten clearer by Claude, put in as one edit that
Ctrl+Z takes back; in n, one line for each line, since each line is a session."""

from __future__ import annotations

import pytest

from tabmancer import improve, summarize


def answering(monkeypatch, answer: str) -> list[tuple[str, str, str]]:
    asked: list[tuple[str, str, str]] = []
    monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180, effort="":
                        asked.append((prompt, model, effort)) or answer)
    return asked


def test_the_prompt_keeps_the_lines_and_asks_for_nothing_made_up():
    one = improve.session_prompt("fix the login page", ["shop"])
    assert "single line" in one and "fix the login page" in one and "shop" in one
    two = improve.session_prompt("fix the login page\nwrite its tests", [])
    assert "exactly 2 lines" in two and "(not chosen yet)" in two
    assert "Never add requirements" in improve.RULES and "language" in improve.RULES
    goal = improve.goal_prompt("add Stripe checkout with tests", "C:/work/shop")
    assert "each member is given all of it" in goal and "C:/work/shop" in goal


def test_a_text_too_long_to_send_whole_is_never_sent_cut(monkeypatch):
    """The rewrite takes the text's place: of one sent cut, the end would be gone."""
    asked = answering(monkeypatch, "<better>\nshorter\n</better>")
    page = "x " * improve.MAX_CHARS
    for act in (lambda: improve.better(page, []), lambda: improve.improve_goal(page, ""),
                lambda: improve.improve_message(page, [])):
        with pytest.raises(improve.NotImproved, match="longer than 12,000 characters"):
            act()
    assert not asked


def test_the_new_windows_question_shows_the_project_and_never_its_path(tmp_path, monkeypatch):
    folder = tmp_path / "shop"
    folder.mkdir()
    (folder / "README.md").write_text("# Shop\nA storefront.\n", encoding="utf-8")
    (folder / "cart.py").write_text("", encoding="utf-8")
    asked = answering(monkeypatch, "<better>\nFix `cart.py`:\n\n- \"a\"  b\n</better>\nAsk: Which cart?\n**Ask:** none\nAsk: Until when?\nAsk: More?")
    got = improve.better("fix the cart", [str(folder)])
    assert got == improve.Better('Fix `cart.py`:\n\n- "a"  b', ("Which cart?", "Until when?"))
    prompt = asked[0][0]
    assert prompt.startswith(improve.BETTER_START) and "A storefront." in prompt and "cart.py" in prompt
    assert str(tmp_path) not in prompt and "one new coding session" in prompt and "team" not in prompt.split("<message>")[0]
    assert "Claude Code" not in prompt
    improve.better("fix the cart", [], team=True)
    assert "goal of a team" in asked[1][0] and "<goal>\nfix the cart\n</goal>" in asked[1][0]


@pytest.mark.parametrize(("answer", "text", "asks"), [
    ("<better>\nSay </better> in the docs\n</better>", "Say </better> in the docs", ()),
    ("<better>\nKeep the line\nAsk: who?\n</better>\nAsk: <one question>", "Keep the line\nAsk: who?", ()),
    ("Fix it.\n\nAsk: Where?", "Fix it.", ("Where?",)),  # an asker that leaves the form out
    ("<better>Fix it.</better>\nAsk: No question needed for the title, or one?", "Fix it.",
     ("No question needed for the title, or one?",)),
])
def test_the_rewrite_and_its_questions_are_told_apart(answer, text, asks):
    assert improve.read_better(answer) == improve.Better(text, asks)


@pytest.mark.parametrize("answer", ["", "<better>\n</better>", "<better>\nFix the first half of", "Ask: Where?"])
def test_an_answer_cut_off_or_empty_is_not_used(answer):
    with pytest.raises(improve.NotImproved):
        improve.read_better(answer)


def test_the_answer_is_taken_without_its_wrapping():
    assert improve.tidy("```\nFix the login page.\n```") == "Fix the login page."
    assert improve.tidy("Rewritten prompt: Fix it.") == "Fix it."
    assert improve.tidy("**Improved:** Fix it.") == "Fix it."
    assert improve.tidy('"Fix the login page."') == "Fix the login page."
    assert improve.tidy('Fix the "login" page.') == 'Fix the "login" page.'  # quotes inside stay


def test_a_rewrite_keeps_one_line_for_each_session(monkeypatch):
    asked = answering(monkeypatch, "Fix the login form's validation.\nAdd tests for it.")
    assert improve.improve_message("fix login\nadd tests", ["shop"]) == (
        "Fix the login form's validation.\nAdd tests for it.")
    assert asked[0][1:] == (improve.MODEL, improve.EFFORT)
    answering(monkeypatch, "Fix the login form.\n\nKeep the API as it is.")
    assert improve.improve_message("fix the login form", []) == "Fix the login form. Keep the API as it is."
    answering(monkeypatch, "Only one line.")
    with pytest.raises(improve.NotImproved, match="each line is a session"):
        improve.improve_message("fix login\nadd tests", [])
