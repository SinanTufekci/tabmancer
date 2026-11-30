"""The terminal's quit keys while a handover is written (minutes in life; a fake write of a second here, in the
real headless run()): the first press says so, the second waits for it, so its fresh session opens, and then
the dashboard quits. A team's handover dialog shown meanwhile stays, to be answered."""

from __future__ import annotations

from tabmancer import handoverwords


def test_the_words():
    assert handoverwords.writing_on_quit(["shop"], "q").words == (
        "The handover of shop is being written: q again waits for it, then quits.")
    assert handoverwords.writing_on_quit(["shop", "team web"], "Esc").words.startswith(
        "The handovers of shop, team web are being written: Esc again waits for them")
