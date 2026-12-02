"""The team monitor's fonts: Segoe UI Variable (the UI family) for words, the monospace only for ids, paths,
numbers and models. Offscreen over the made-up team, as test_desktop_monitor."""

import os
import re

import pytest

pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_desktop_monitor import plain, qapp, read, window, world  # noqa: F401  (fixtures and a helper)

from tabmancer.desktop import look, monitor


def test_fixed_puts_a_span_in_the_monospace_family_and_keeps_its_colour_and_weight(qapp):  # noqa: F811
    html = monitor.fixed("10:15", "bold", look.DIM)
    assert f"font-family:'{look.mono_family()}'" in html and look.DIM in html and "font-weight:600" in html
    assert plain(html) == "10:15" and html.count("<span") == 1


def test_the_monitors_words_are_in_the_ui_family_and_only_its_readouts_in_mono(qapp, window):  # noqa: F811
    shown = window()
    read(qapp, shown)
    ui, mono = look.ui_family(), look.mono_family()
    for label in (shown.head, shown.goal, shown.needs, shown.picked_lines, shown.bit_line):
        assert label.font().family() == ui, label.text()
    assert shown.messages.font().family() == ui and shown.menuBar().font().family() == ui
    assert all(dock.font().family() == ui for dock in shown.docks.values())
    # the head: its counts a readout in mono, the words around it not
    assert f"font-family:'{mono}'" in shown.head.text() and "4 of 4 open" in shown.head.text()
    assert shown.head.text().index("TEAM") < shown.head.text().index(mono)
    # a message: its time in mono, nothing else forced
    assert f"font-family:'{mono}'" not in shown.messages_html.split("<br>")[1]  # a message's words: the UI family
    assert f"font-family:'{mono}'" in shown.messages_html.split("<br>")[0]  # its time: mono
    document = shown.messages.document()  # what is drawn: a message's words in the UI family, its time in mono
    assert document.find("webhook").charFormat().font().family() == ui
    when = re.search(r"\b\d{1,2}:\d{2}\b", document.toPlainText())  # the demo's times move with the clock
    assert when is not None
    assert document.find(when.group()).charFormat().font().family() == mono
