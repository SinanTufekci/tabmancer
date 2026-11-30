"""The terminal's quit keys (q, Ctrl+Q, Esc) with handovers queued here: the first press says they go with
the dashboard, a second within QUIT_AGAIN_SECONDS quits; nothing queued, it quits at once."""

from __future__ import annotations

from tabmancer import handoverwords


def test_the_words_count_what_goes():
    one = handoverwords.queued_on_quit(1, "q")
    assert one.words.startswith("1 handover is queued here: q again drops it. ") and one.severity == "warning"
    assert handoverwords.queued_on_quit(2, "Esc").words.startswith("2 handovers are queued here: Esc again drops them.")
    assert handoverwords.QUEUED_WHY in one.words
