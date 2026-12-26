"""The window's look (desktop/look.py), look 2 (Sinan's pick, 2026-11-30): its own tones, darkest first (the
floor, a card, a row hovered, what is raised on a card), words that say less still readable on a card, little
rounding (a card's corners at most 4 px, a button's less), and the UI font: Segoe UI Variable, Segoe UI, else the
system's own, bold as DemiBold.
Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import ast
import importlib
import locale
import os
import re
from datetime import date
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtGui import QColor, QFont, Qt, QTextDocument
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


def test_lifted_is_lighter_still_and_the_older_names_are_look_2s_tones():
    tones = [look.GROUND, look.CARD, look.HOVER, look.RAISED, look.LIFTED]
    assert [luminance(tone) for tone in tones] == sorted(luminance(tone) for tone in tones)
    assert len(set(tones)) == len(tones)
    assert look.BLACK == look.SUNKEN == look.SURFACE == look.CARD  # what sat on black sits on a card
    assert (look.PANEL, look.FAINT, look.BORDER, look.MUTED) == (look.RAISED, look.LIFTED, look.LINE, look.QUIET)
    assert luminance(look.FAINT) > luminance(look.PANEL)  # a track (FAINT) still shows on a raised row (PANEL)
    assert luminance(look.CARD) < luminance(look.DIM) < luminance(look.QUIET)


RADII = re.compile(r"border(?:-[a-z]+)*-radius:\s*(\d+(?:\.\d+)?)px")


def test_the_sheet_rounds_little_and_the_floor_is_the_ground():
    made = look.sheet(look.ACCENT)
    found = [float(r) for r in RADII.findall(made)]
    assert found and max(found) <= look.RADIUS
    assert f"QMainWindow, QWidget#central {{ background: {look.GROUND}; }}" in made
    assert "#000000" not in made  # no black left in the window's own look


DESKTOP = Path(look.__file__).parent


def test_no_corner_in_the_window_is_rounder_than_a_card():
    """Every border-radius a sheet writes and every rounded rectangle drawn with a number for its corners, in the
    window's code: at most a card's 4 px ('çok fazla radius olsun istemiyorum')."""
    rounder = []
    for path in sorted(DESKTOP.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        rounder += [f"{path.name}: {r}px" for r in RADII.findall(source) if float(r) > look.RADIUS]
        for node in ast.walk(ast.parse(source)):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr.endswith("RoundedRect") and len(node.args) >= 3):
                rounder += [f"{path.name}:{node.lineno}: {arg.value}" for arg in node.args[1:3]
                            if isinstance(arg, ast.Constant) and isinstance(arg.value, int | float)
                            and arg.value > look.RADIUS]
    assert rounder == []


def test_sheet_styles_dialogs_and_keeps_desktop_accent(monkeypatch):
    from tabmancer import palette

    monkeypatch.setattr(palette, "saved_theme", lambda: "tabmancer-black-green")
    assert look.accent() == look.ACCENT

    made = look.sheet(look.ACCENT)
    for selector in ("QDialog", "QMessageBox", "QPushButton", "QCheckBox", "QComboBox"):
        assert selector in made
    for token in (look.TRACK, look.GRID_LINE, look.BAR_MUTED, look.TINT_DANGER, look.TINT_CYAN):
        assert QColor(token).isValid()


@pytest.fixture
def spoken():
    """The days' language, put back after the test."""
    before = locale.setlocale(locale.LC_TIME)
    yield
    locale.setlocale(locale.LC_TIME, before)


def test_the_days_are_english_after_qt_took_on_the_systems_language(spoken):
    """Qt does so on Linux where its application is made. Tried from another language, where the machine has one."""
    for language in ("tr_TR.UTF-8", "tr_TR", "de_DE.UTF-8", "de_DE", "fr_FR.UTF-8"):
        try:
            locale.setlocale(locale.LC_TIME, language)
        except locale.Error:
            continue
        if f"{date(2026, 12, 15):%b}" != "Dec":
            break
    look.english_days()
    assert f"{date(2026, 12, 15):%a %d %b}" == "Tue 15 Dec"


def test_a_system_that_refuses_keeps_its_own_days(monkeypatch):
    asked = []

    def refused(*which):
        asked.append(which)
        raise locale.Error("unsupported locale setting")

    monkeypatch.setattr(look.locale, "setlocale", refused)
    look.english_days()
    assert asked == [(locale.LC_TIME, "C")]


def test_wherever_qts_application_is_made_its_days_are_english():
    """english_days on the line after it, or 63 places in the window speak the system's language on Linux."""
    made = 0
    for file in Path(look.__file__).parents[1].rglob("*.py"):
        rows = file.read_text(encoding="utf-8").splitlines()
        for row, after in zip(rows, [*rows[1:], ""]):
            if re.search(r"\bQ(Gui|Core)?Application\(", row):
                made += 1
                assert after.strip() == "look.english_days()", f"{file.name}: {row.strip()}"
    assert made == 2


@pytest.mark.parametrize("words", ["Fix the <div> layout", "<b>bold</b> it is\nand a second line", "a < b", "List<String> & more", "plain"])
def test_a_tip_says_the_words_as_they_are_also_with_a_tag_in_them(qapp, words):
    label = QTextDocument()
    shown = look.tip(words)
    if not Qt.mightBeRichText(shown):
        assert shown == words
        return
    label.setHtml(shown)
    assert label.toPlainText() == words
