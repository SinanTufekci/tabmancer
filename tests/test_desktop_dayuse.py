"""A day at the window, key by key: what it says and does where nobody looked before. Skipped without the desktop
extra."""

import importlib
import os
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_desktop_main import qapp, read, window, world  # noqa: F401 (fixtures)

from tabmancer import sessions
from tabmancer import viewmodel as VM
from tabmancer.desktop import look, main

look.fonts_for_offscreen()


def heard(shown, monkeypatch) -> list[str]:
    """What the window says from here on, in order."""
    words: list[str] = []
    monkeypatch.setattr(shown, "say", lambda said, *_, **__: words.append(said))
    return words


@pytest.mark.parametrize("workspace", ["canvas", "classic"])
def test_a_key_names_the_place_to_go_to_that_this_window_has(qapp, window, monkeypatch, workspace):  # noqa: F811
    shown = window(workspace=workspace, view="table")
    read(qapp, shown)
    if workspace == "canvas":
        shown.canvas.set_mode("list")
    lone = next(s.session_id for s in shown.snap.sessions.values() if not shown.table.listing.grouped.members.get(s.session_id))
    assert shown.reveal(lone)
    words = heard(shown, monkeypatch)
    for key in "gdHT":
        shown.actions_by_key[key].trigger()
    assert len(words) == 4
    for said in words:
        assert ("Teams panel" in said) == (workspace == "classic") and ("Space" in said) == (workspace == "canvas"), said
    assert set(words) == set(main.IN_SPACE.values() if workspace == "canvas" else main.IN_SPACE)


def test_up_next_says_till_when_a_limit_holds_and_that_it_lifted(qapp, window):  # noqa: F811
    shown = window(workspace="canvas", view="table")
    read(qapp, shown)
    one = next(s for s in shown.snap.sessions.values() if s.status is sessions.Status.LIMIT and VM.at_limit(s))

    def said(resets) -> str:
        snap = replace(shown.snap, sessions={one.session_id: replace(one, resets=resets)}, team_states={})
        shown.take(shown.store, snap, False, "")
        qapp.processEvents()
        [item] = [i for i in shown.canvas.activity_hud._items if i.key == one.session_id]
        return item.said()[0]

    now = datetime.now()
    assert said(now + timedelta(hours=1))== f"limit until {VM.lifts(now + timedelta(hours=1))}"
    assert said(now - timedelta(minutes=5)) == "limit lifted"
