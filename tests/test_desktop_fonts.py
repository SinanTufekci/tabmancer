"""Look 2's fonts in the window's parts: words in the UI family (Segoe UI Variable), mono only for ids, paths,
numbers, models, times and the keys' caps. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication, QLabel

from tabmancer.desktop import board, formparts, look, peek, widgets

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def drawn(monkeypatch):
    """What the widgets draw as text: (the text, the family it is in)."""
    seen: list[tuple[str, str]] = []

    class Spy(QPainter):
        def drawText(self, *args):
            seen.append((str(args[-1]), self.font().family()))
            return super().drawText(*args)

    monkeypatch.setattr(widgets, "QPainter", Spy)
    return seen


def family_of(seen, text):
    return next(family for words, family in seen if text in words)


def test_a_label_is_in_the_ui_family_unless_it_is_mono(qapp):
    words = widgets.text_label("Reading your sessions", size=9.5, bold=True)
    assert words.font().family() == look.ui_family() and words.font().bold()
    assert widgets.text_label("14:32", mono=True).font().family() == look.mono_family()
    assert widgets.Pill("working").font().family() == look.ui_family()


def test_a_member_card_has_its_words_in_the_ui_family_and_its_model_in_mono(qapp):
    card = widgets.MemberCard()
    assert card.title.font().family() == card.focus.font().family() == look.ui_family()
    assert card.facts.font().family() == card.last.font().family() == look.ui_family()
    assert card.model.font().family() == look.mono_family()
    assert card.state.font().family() == card.cli.font().family() == look.ui_family()


def test_the_hour_chart_and_a_limit_ring_say_their_words_in_the_ui_family_and_their_numbers_in_mono(qapp, drawn):
    chart = widgets.HourChart("#d97757")
    chart.resize(500, 160)
    chart.set([0] * 9 + [1200, 5400])
    chart.grab()
    assert family_of(drawn, "Tokens an hour") == look.ui_family()
    assert family_of(drawn, "06:00") == look.mono_family()
    numbers = [family for words, family in drawn if words[:1].isdigit() and ":" not in words]
    assert numbers and set(numbers) == {look.mono_family()}  # the scale's
    ring = widgets.LimitRing()
    ring.set("5-hour", 0.42, "42%", "lifts at 14:00", look.GREEN)
    ring.grab()
    assert family_of(drawn, "42%") == look.mono_family()
    assert family_of(drawn, "5-hour") == family_of(drawn, "lifts at") == look.ui_family()


def test_the_key_bar_has_its_caps_in_mono_and_their_words_in_the_ui_family(qapp):
    bar = widgets.KeyBar([("Enter", "its tab"), ("j", "needs you")], note="more in ?")
    labels = {label.text(): label.font().family() for label in bar.findChildren(QLabel)}
    assert labels["Enter"] == labels["j"] == look.mono_family()
    assert labels["its tab"] == labels["needs you"] == labels["more in ?"] == look.ui_family()


def test_a_boards_card_has_its_words_in_the_ui_family_and_its_meta_line_in_mono(qapp):
    for spec in (board.HEAD, board.TITLE, board.CHIP):
        assert board.made(spec).family() == look.ui_family()
        assert board.made(spec).pointSizeF() == spec[0] and board.made(spec).bold() == spec[1]
    assert board.made(board.META).family() == look.mono_family()


def test_bits_bubble_and_a_forms_card_title_are_in_the_ui_family(qapp):
    assert peek.Bubble().font().family() == look.ui_family()
    assert formparts.Card("Model", "what it runs on").title.font().family() == look.ui_family()


def test_a_dialogs_words_are_in_the_ui_family_its_keys_and_emails_in_mono_on_the_windows_ground(qapp):
    from PySide6.QtWidgets import QWidget

    from tabmancer.desktop.closing import CloseDialog, waits
    from tabmancer.desktop.house import Act

    assert look.mono_family() in look.span("C:/work", mono=True) and look.mono_family() not in look.span("Close")
    assert look.mono_family() in look.styled("[x]", mono=True) and look.mono_family() not in look.styled("[x]")
    assert look.an_email("signed in as you@example.com") and look.an_email("you@exa…com")
    assert not look.an_email("Claude Code") and not look.an_email("@ the top")
    keys = formparts.keys_html([("Enter", "save")])
    assert keys.count(look.mono_family()) == 1 and keys.index(look.mono_family()) < keys.index("Enter")
    parent = QWidget()
    asked = CloseDialog(parent, [waits("a", "shop · api")], "#d97757")
    assert {word.font().family() for word in (asked.title, asked.now)} == {look.ui_family()} and len(asked.findChildren(Act)) == 2
    assert f"background:{look.GROUND}" in asked.styleSheet()  # the window's ground, as its cards stand on
    card = formparts.Card("Model")
    assert f"background: {look.CARD}; border: 1px solid {look.LINE}" in card.styleSheet()  # Obsidian hairline card
    choice = formparts.Choice(["low", "high"], "high", "#d97757")
    lifted, flat = choice.group.button(1).styleSheet(), choice.group.button(0).styleSheet()
    assert f"background:{look.LIFTED}" in lifted and f"background:{look.RAISED}" in flat  # the pick lifted
    asked.reject()
    parent.deleteLater()
