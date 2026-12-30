"""A team's row of the inbox from end to end: the notes off the transcripts, the button's words typed into the lead's tab,
its line that says which are settled, and what is left in the row."""

from __future__ import annotations

import importlib
import json
import os
import re
import uuid
from datetime import datetime, timezone

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")

from test_desktop_inbox_whole import member, qapp, read, says, until, win  # noqa: F401

from tabmancer import typein
from tabmancer.desktop import inboxdesk, inboxteams


@pytest.mark.parametrize("button", ["ask", "decide"])
def test_what_the_lead_settles_goes_and_the_rest_is_left_in_the_row(qapp, win, monkeypatch, button):  # noqa: F811
    typed = []

    def types(session_id, words, *, cli):
        """As Claude Code writes down what was typed there."""
        typed.append(words)
        lead = member(win, "lead")
        assert session_id == lead.session_id
        record = {"type": "user", "uuid": str(uuid.uuid4()), "sessionId": session_id, "cwd": lead.cwd, "entrypoint": "cli",
                  "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                  "message": {"role": "user", "content": " ".join(words.split())}}
        with open(lead.path, "a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(record, separators=(",", ":")) + "\n")
        return True

    monkeypatch.setattr(typein, "type_into", types)
    monkeypatch.setattr(inboxdesk, "asks_now", lambda session: False)
    for name, words in (("api", "Shall the errors be listed by field?"), ("ui", "Does the total stand above the form?"),
                        ("lead", "Which day shall it be released?")):
        says(member(win, name), f"[inbox needs] {words}", works_on=True)
        read(qapp, win)
    notes = win.canvas.inbox_hud.notes
    row = notes.teams["shop"]
    assert row.counted() == "3 questions"
    getattr(row, button).click()
    for _ in range(inboxdesk.DECIDE_S if button == "decide" else 0):
        win.inbox.tick()
    until(qapp, lambda: typed and not win.inbox.going)
    read(qapp, win)
    assert len(typed) == 1 and notes.teams["shop"].bundle.state == (inboxteams.TOLD if button == "decide" else inboxteams.ASKED)
    called = re.search(r"\[inbox settled ([0-9a-f]+)\]", typed[0])[1]
    says(member(win, "lead"), f"Both are done.\n\n[inbox settled {called}] 1", works_on=False)
    read(qapp, win)
    row = notes.teams["shop"]
    assert (row.bundle.state, row.counted()) == (inboxteams.OPEN, "2 left")
    assert win.canvas.inbox_hud.badge.text() == "1" and row.ask.isVisible()
