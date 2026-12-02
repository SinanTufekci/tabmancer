"""The window's look (desktop/look.py), look 2 (Sinan's pick, 2026-11-30): its own tones, darkest first (the
floor, a card, a row hovered, what is raised on a card), words that say less still readable on a card, little
rounding (a card's corners at most 4 px, a button's less), and the UI font: Segoe UI Variable, Segoe UI, else the
system's own, bold as DemiBold.
Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import look


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def fresh_family():
    """ui_family looked up afresh, and again after (no stand-in kept for the tests after)."""
    look.ui_family.cache_clear()
    yield
    look.ui_family.cache_clear()


def installed(monkeypatch, families: list[str]) -> list[int]:
    """Qt's font list as these families, the system's own font 'System Sans'; how often the list is read."""
    asked = [0]

    class Fonts:
        SystemFont = look.QFontDatabase.SystemFont

        @staticmethod
        def families() -> list[str]:
            asked[0] += 1
            return families

        @staticmethod
        def systemFont(kind) -> QFont:
            assert kind == look.QFontDatabase.SystemFont.GeneralFont
            return QFont("System Sans")

    monkeypatch.setattr(look, "QFontDatabase", Fonts)
    return asked


@pytest.mark.parametrize(("families", "picked"), [
    (["Arial", "Segoe UI", "Segoe UI Variable"], "Segoe UI Variable"),  # Windows 11
    (["Arial", "Segoe UI"], "Segoe UI"),  # Windows 10
    (["DejaVu Sans", "Cantarell"], "System Sans"),  # Linux, macOS: the system's own
])
def test_the_ui_family_is_segoe_where_installed_else_the_systems(qapp, monkeypatch, fresh_family, families, picked):
    asked = installed(monkeypatch, families)
    assert look.ui_family() == picked
    assert look.ui_family() == picked and asked == [1]  # looked up once


def test_ui_font_is_that_family_in_points_bold_as_demibold(qapp, monkeypatch, fresh_family):
    mono = look.mono_family()  # the real one, looked up before the stand-in list
    installed(monkeypatch, ["Segoe UI"])
    plain, bold = look.ui_font(10), look.ui_font(9.5, bold=True)
    assert plain.family() == bold.family() == "Segoe UI"
    assert (plain.pointSizeF(), bold.pointSizeF()) == (10, 9.5)
    assert (plain.weight(), bold.weight()) == (QFont.Weight.Normal, QFont.Weight.DemiBold)
    assert look.font(9).family() == mono  # ids, numbers, models: monospace as before


def luminance(colour: str) -> float:
    """WCAG's relative luminance."""
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    made = QColor(colour)
    return 0.2126 * channel(made.red()) + 0.7152 * channel(made.green()) + 0.0722 * channel(made.blue())


def contrast(one: str, other: str) -> float:
    light, dark = sorted((luminance(one), luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def test_the_tones_go_lighter_from_the_floor_up_and_words_stay_readable():
    tones = [look.GROUND, look.CARD, look.HOVER, look.RAISED]
    assert all(QColor(tone).isValid() for tone in [*tones, look.LINE, look.QUIET])
    assert [luminance(tone) for tone in tones] == sorted(luminance(tone) for tone in tones)
    assert len(set(tones)) == len(tones)
    assert look.LINE != look.CARD  # a hairline shows on a card
    for ground in (look.CARD, look.RAISED):
        assert contrast(look.QUIET, ground) >= 4.5, ground  # WCAG AA: the quieter words still read
        assert contrast(look.TEXT, ground) >= 7, ground


def test_little_rounding():
    """Sinan: 'çok fazla radius olsun istemiyorum'."""
    assert 0 < look.RADIUS_SMALL < look.RADIUS <= 4
