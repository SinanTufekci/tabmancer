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
    assert len(improve.session_prompt("x " * 20000, [])) < 14000  # a pasted page is sent cut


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
