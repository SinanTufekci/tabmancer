"""An agy model as the dashboard names it: 'Neon (High)', never 'gemini-4-ne…'."""

from __future__ import annotations

from tabmancer import agy, context


def test_an_agy_model_is_named_by_its_label():
    assert agy.label("gemini-4-neon-high") == "Neon (High)"
    assert agy.label("Gemini 4 Hydrogen (High)") == "Hydrogen (High)"  # its display name too
    assert agy.label("gemini-3.8-flash-medium") == "Flash (Medium)"
    assert agy.label("claude-opus-5-5") == "" and agy.label("") == "" and agy.label("gpt-oss-120b") == ""
    assert context.short_model("gemini-4-neon-high") == "Neon (High)"
    assert context.short_model("gemini-4-hydrogen-high") == "Hydrogen"  # its level does not fit in 12
    assert context.short_model("gemini-4-hydrogen-high", 16) == "Hydrogen (High)"
    assert context.short_model("claude-sonnet-5-5") == "sonnet 5.5"  # Claude's as before
