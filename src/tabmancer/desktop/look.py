"""How the desktop window looks: the dashboard's black, its colours and its accent, in Qt.

The colours are the dashboard's own (palette.py) and so are the words for a member (monitorview):
the window draws what the terminal monitor says, in its colours, from the same functions.
"""

from __future__ import annotations

import functools
import locale
import os
import re
import sys
from dataclasses import astuple, dataclass
from html import escape

from PySide6.QtGui import QColor, QFont, QFontDatabase, Qt

from .. import palette

GREEN, BLUE, AMBER, RED, ORANGE, CYAN = (palette.GREEN, palette.BLUE, palette.AMBER, palette.RED, palette.ORANGE,
                                         palette.CYAN)
# Look 2 (Sinan's pick, 2026-11-30): the window's own tones, darkest first: its floor, its cards, a row
# hovered, what is raised on a card (a button, the picked row), raised further (a button hovered, a menu's picked
# line); hairlines; the grey of words that say less. The window's alone: palette keeps the terminal dashboard's.
GROUND, CARD, HOVER, RAISED, LIFTED, LINE, QUIET = ("#09090b", "#141417", "#1a1a1f", "#202026", "#2a2a31", "#222228",
                                                   "#8f8f98")
SUBLINE, EDGE_STRONG, GLASS = "#1b1b21", "#32323c", "#101013"
TEXT, MUTED, DIM = palette.TEXT, QUIET, "#5d5d66"
TRACK, GRID_LINE, BAR_MUTED = "#34343b", "#202026", "#4a4a54"
TINT_DANGER, TINT_CYAN = "#5a2a2a", "#0f2326"
BADGE_DANGER_BG, BADGE_DANGER_EDGE = "#2a1417", "#6e2a2e"
BADGE_WARN_BG, BADGE_WARN_EDGE = "#261d10", "#5e431a"
BADGE_OK_BG, BADGE_OK_EDGE = "#11241a", "#26543a"
BADGE_INFO_BG, BADGE_INFO_EDGE = "#121d2b", "#284668"
# The older names, as look 2's tones: what sat on black sits on a card (one tone for a panel, a dialog, a list in
# it), a panel's head and a picked line are raised, a track is lifted (lighter than what it lies on), a border a line.
BLACK = SUNKEN = SURFACE = CARD
PANEL, FAINT, BORDER = RAISED, LIFTED, LINE
RADIUS, RADIUS_SMALL = 4, 3  # a card's corners; a button's, a pill's, the picked row's (he wants little rounding)
UI_FAMILIES = ("Segoe UI Variable", "Segoe UI")  # Windows 11's, then Windows 10's
HEX = re.compile(r"#[0-9a-fA-F]{6}")
SPACES = re.compile(r"(?<= ) ")  # every space after another one
EMAIL = re.compile(r"\S@\S")
MONO_FAMILIES = ("Cascadia Mono", "Cascadia Code", "Consolas", "JetBrains Mono", "DejaVu Sans Mono", "Menlo",
                 "Liberation Mono", "Courier New")


ACCENT = palette.THEMES[palette.DEFAULT_THEME][1]  # the dashboard's own orange


def accent() -> str:
    """The window's one accent (the dashboard's own orange, independent of the terminal's theme)."""
    return ACCENT


def colour_of(style: str, default: str = TEXT) -> tuple[str, bool]:
    """A Rich style the dashboard words a thing in ('bold #f85149') as (colour, bold)."""
    found = HEX.search(style or "")
    return (found.group(0) if found else default), "bold" in (style or "").split()


def span(words: str, style: str = "", default: str = TEXT, mono: bool = False) -> str:
    """Words as HTML in a style's colour, for a QLabel; mono: in the monospace family (an id, a path, a
    key), whatever the label's own font."""
    colour, bold = colour_of(style, default)
    weight = "font-weight:600;" if bold else ""
    family = f"font-family:'{mono_family()}';" if mono else ""
    text = SPACES.sub("&nbsp;", escape(words))  # 'NEEDS YOU  tests': HTML would fold the two spaces into one
    return f'<span style="color:{colour};{weight}{family}">{text}</span>'


def an_email(words: str) -> bool:
    """Words with an account's email in them (or one cut in the middle): an id, so in mono (look 2)."""
    return bool(EMAIL.search(words))


@dataclass(frozen=True)
class Ink:
    """A style the dashboard's words come in ('bold #f85149 on #3d0f0d', 'dim', 'yellow'), read: what it
    sets, None where it says nothing (so a style drawn over another keeps the other's there)."""

    colour: str | None = None
    background: str | None = None
    bold: bool | None = None
    dim: bool | None = None
    italic: bool | None = None
    reverse: bool | None = None

    def over(self, under: Ink) -> Ink:
        """This style drawn over another, as rich combines them: what this one says wins."""
        return Ink(*(mine if mine is not None else theirs
                     for mine, theirs in zip(astuple(self), astuple(under), strict=True)))

    def drawn(self, default: str = TEXT) -> tuple[str, str | None, bool, bool]:
        """(colour, background, bold, italic) to draw: dim toward black (the quiet grey with no colour of
        its own), reverse the colour behind black words."""
        colour = self.colour or default
        if self.dim:
            colour = palette.mix(colour, BLACK, 0.4) if self.colour else DIM
        background = self.background
        if self.reverse:
            colour, background = BLACK, colour
        return colour, background, bool(self.bold), bool(self.italic)


# The terminal's named colours, as the dashboard's own (the live view's 'bold red' and 'yellow').
NAMED = {"red": RED, "yellow": AMBER, "green": GREEN, "blue": BLUE, "cyan": CYAN, "white": "#ffffff",
         "black": BLACK}
FLAGS = ("bold", "dim", "italic", "reverse")


@functools.lru_cache(maxsize=512)
def ink(style: str) -> Ink:
    """A rich style string read (Ink): a colour (#rrggbb or a name), 'on' a background, the flags."""
    found: dict = {}  # Ink's fields by name
    words = (style or "").split()
    for index, word in enumerate(words):
        if word == "on" or (index and words[index - 1] == "on"):
            continue
        if word in FLAGS:
            found[word] = True
        elif HEX.fullmatch(word) or word in NAMED:
            found["colour"] = NAMED.get(word, word)
    if "on" in words and words.index("on") + 1 < len(words):
        behind = words[words.index("on") + 1]
        found["background"] = NAMED.get(behind, behind if HEX.fullmatch(behind) else None)
    return Ink(**found)


def styled(words: str, style: str = "", default: str = TEXT, mono: bool = False) -> str:
    """Words as HTML in any style sessionwords and teamwords give: a colour, bold, dim (toward black,
    or the quiet grey), italic, reverse (the colour behind black words) and a background ('on');
    a line break kept. mono: in the monospace family, as span's."""
    colour, background, bold, italic = ink(style).drawn(default)
    css = (f"color:{colour};" + (f"background:{background};" if background else "")
           + ("font-weight:600;" if bold else "") + ("font-style:italic;" if italic else "")
           + (f"font-family:'{mono_family()}';" if mono else ""))
    text = SPACES.sub("&nbsp;", escape(words)).replace("\n", "<br>")
    return f'<span style="{css}">{text}</span>'


def tip(words: str) -> str:
    """Words for a tip, as they are: Qt reads a tip with a tag in it ("Fix the <div> layout") as HTML, and the tag is
    gone."""
    return f"<p>{escape(words).replace(chr(10), '<br>')}</p>" if Qt.mightBeRichText(words) else words


def percent_colour(percent: float) -> str:
    """A limit or context used: red from 85%, amber from 60%, as the terminal monitor says it."""
    return RED if percent >= 85 else AMBER if percent >= 60 else TEXT


def fonts_for_offscreen() -> None:
    """Qt's offscreen platform finds no fonts on Windows unless told where they are (measured)."""
    if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))


def english_days() -> None:
    """Right after Qt's application is made: on Linux and macOS that takes on the system's language, and with it %a and %b
    ("15 Ara" in an English window). The days and months are English again, as all else in it."""
    try:
        locale.setlocale(locale.LC_TIME, "C")
    except locale.Error:
        pass  # they stay in the system's language


@functools.cache
def mono_family() -> str:
    """The first monospace family installed (Cascadia on Windows), else Qt's fixed font. Looked up once: the
    list of families is long, and a picture that moves asks for its fonts many times a second."""
    families = set(QFontDatabase.families())
    found = next((f for f in MONO_FAMILIES if f in families), None)
    return found or QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()


@functools.cache
def ui_family() -> str:
    """The family the window's words are in: Segoe UI Variable, Segoe UI, else the system's own (Linux,
    macOS). Looked up once, as mono_family."""
    families = set(QFontDatabase.families())
    found = next((f for f in UI_FAMILIES if f in families), None)
    return found or QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()


def ui_font(size: float, bold: bool = False) -> QFont:
    """The window's words: the UI family at this size in points, bold as DemiBold (Segoe's semibold). Ids,
    paths, numbers and model names stay in font's monospace."""
    out = QFont(ui_family())
    out.setPointSizeF(size)
    out.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    out.setStyleHint(QFont.StyleHint.SansSerif)
    return out


def font(size: float, bold: bool = False, family: str = "") -> QFont:
    out = QFont(family or mono_family())
    out.setPointSizeF(size)
    out.setBold(bold)
    out.setStyleHint(QFont.StyleHint.Monospace)
    return out


def qcolor(colour: str) -> QColor:
    return QColor(colour)


def button_qss(kind: str = "secondary", accent_colour: str = ACCENT, *, pad: str = "5px 12px") -> str:
    """Shared Look 2 button stylesheet across dialogs, drawers, and HUDs."""
    r = RADIUS_SMALL
    if kind == "primary":
        return (
            f"QPushButton {{ background: {accent_colour}; color: {GROUND}; border: 1px solid {accent_colour};"
            f" border-radius: {r}px; padding: {pad}; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {TEXT}; border-color: {TEXT}; color: {GROUND}; }}"
            f"QPushButton:pressed {{ background: {MUTED}; border-color: {MUTED}; }}"
            f"QPushButton:disabled {{ background: {HOVER}; color: {DIM}; border-color: {LINE}; }}"
        )
    if kind == "danger":
        return (
            f"QPushButton {{ background: {RAISED}; color: {RED}; border: 1px solid {TINT_DANGER};"
            f" border-radius: {r}px; padding: {pad}; }}"
            f"QPushButton:hover {{ background: {BADGE_DANGER_BG}; border-color: {RED}; color: {RED}; }}"
            f"QPushButton:disabled {{ background: {HOVER}; color: {DIM}; border-color: {LINE}; }}"
        )
    if kind == "ghost":
        return (
            f"QPushButton {{ background: transparent; color: {MUTED}; border: 1px solid {LINE};"
            f" border-radius: {r}px; padding: {pad}; }}"
            f"QPushButton:hover {{ background: {RAISED}; color: {TEXT}; border-color: {EDGE_STRONG}; }}"
            f"QPushButton:disabled {{ color: {DIM}; border-color: {SUBLINE}; }}"
        )
    if kind == "active":
        return (
            f"QPushButton {{ background: {LIFTED}; color: {TEXT}; border: 1px solid {accent_colour};"
            f" border-radius: {r}px; padding: {pad}; font-weight: 600; }}"
            f"QPushButton:hover {{ background: {LIFTED}; border-color: {TEXT}; }}"
        )
    return (
        f"QPushButton {{ background: {RAISED}; color: {TEXT}; border: 1px solid {LINE};"
        f" border-radius: {r}px; padding: {pad}; }}"
        f"QPushButton:hover {{ background: {LIFTED}; border-color: {EDGE_STRONG}; }}"
        f"QPushButton:pressed {{ background: {HOVER}; }}"
        f"QPushButton:disabled {{ background: {HOVER}; color: {DIM}; border-color: {LINE}; }}"
    )


def card_qss(name: str = "card", *, bg: str = CARD, border: str = LINE, radius: int = RADIUS) -> str:
    """Shared Look 2 1 px hairline card stylesheet."""
    return f"QFrame#{name} {{ background: {bg}; border: 1px solid {border}; border-radius: {radius}px; }}"


def tab_qss(active: bool, accent_colour: str = ACCENT, *, pad: str = "6px 12px") -> str:
    """Shared Look 2 accent-underlined tab button stylesheet (matches StatsDialog)."""
    if active:
        return (
            f"QPushButton {{ color: {TEXT}; background: {RAISED}; border: none;"
            f" border-bottom: 2px solid {accent_colour}; border-top-left-radius: {RADIUS_SMALL}px;"
            f" border-top-right-radius: {RADIUS_SMALL}px; padding: {pad}; font-weight: 600; }}"
        )
    return (
        f"QPushButton {{ color: {MUTED}; background: transparent; border: none;"
        f" border-bottom: 2px solid transparent; padding: {pad}; }}"
        f"QPushButton:hover {{ color: {TEXT}; background: {HOVER};"
        f" border-top-left-radius: {RADIUS_SMALL}px; border-top-right-radius: {RADIUS_SMALL}px; }}"
    )


def segment_qss(active: bool, accent_colour: str = ACCENT, *, pad: str = "3px 10px") -> str:
    """Shared Look 2 segmented toggle button stylesheet (period pickers, view switchers)."""
    if active:
        return (
            f"QPushButton {{ color: {TEXT}; background: {LIFTED}; border: 1px solid {accent_colour};"
            f" border-radius: {RADIUS_SMALL}px; padding: {pad}; font-weight: 600; }}"
        )
    return (
        f"QPushButton {{ color: {MUTED}; background: transparent; border: 1px solid transparent;"
        f" border-radius: {RADIUS_SMALL}px; padding: {pad}; }}"
        f"QPushButton:hover {{ color: {TEXT}; background: {RAISED}; }}"
    )


def sheet(accent_colour: str) -> str:
    """The window's style sheet (look 2): Obsidian hairline cards on a dark floor, small corners,
    the accent where something is picked or primary."""
    return f"""
    QMainWindow, QWidget#central {{ background: {GROUND}; }}
    QMainWindow::separator {{ background: transparent; width: 8px; height: 8px; }}
    QWidget {{ color: {TEXT}; }}
    QDialog, QMessageBox {{ background: {GROUND}; color: {TEXT}; }}
    QMessageBox QLabel {{ color: {TEXT}; background: transparent; }}
    QPushButton {{ background: {RAISED}; color: {TEXT}; border: 1px solid {LINE};
                   border-radius: {RADIUS_SMALL}px; padding: 5px 12px; }}
    QPushButton:hover {{ background: {LIFTED}; border-color: {EDGE_STRONG}; }}
    QPushButton:pressed {{ background: {HOVER}; }}
    QPushButton:disabled {{ background: {HOVER}; color: {DIM}; }}
    QPushButton:default {{ border-color: {accent_colour}; }}
    QCheckBox {{ color: {TEXT}; spacing: 8px; background: transparent; }}
    QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {LINE};
                            border-radius: {RADIUS_SMALL}px; background: {CARD}; }}
    QCheckBox::indicator:hover {{ border-color: {QUIET}; }}
    QCheckBox::indicator:checked {{ background: {accent_colour}; border-color: {accent_colour}; }}
    QComboBox {{ background: {CARD}; color: {TEXT}; border: 1px solid {LINE};
                 border-radius: {RADIUS_SMALL}px; padding: 4px 10px; }}
    QComboBox:hover, QComboBox:focus {{ border-color: {accent_colour}; }}
    QComboBox QAbstractItemView {{ background: {RAISED}; color: {TEXT}; border: 1px solid {LINE};
                                   selection-background-color: {LIFTED}; selection-color: {accent_colour}; }}
    QMenuBar {{ background: transparent; color: {QUIET}; padding: 3px 8px; }}
    QMenuBar::item {{ padding: 4px 9px; background: transparent; border-radius: {RADIUS_SMALL}px; }}
    QMenuBar::item:selected {{ background: {RAISED}; color: {TEXT}; }}
    QMenu {{ background: {RAISED}; color: {TEXT}; border: 1px solid {EDGE_STRONG}; border-radius: {RADIUS}px; padding: 4px; }}
    QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: {RADIUS_SMALL}px; margin: 1px 2px; }}
    QMenu::item:selected {{ background: {LIFTED}; color: {accent_colour}; }}
    QMenu::item:disabled {{ color: {DIM}; }}
    QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 8px; }}
    QDockWidget {{ color: {TEXT}; }}
    QDockWidget::title {{ background: {CARD}; padding: 12px 16px 6px 16px; text-align: left;
                          border-top-left-radius: {RADIUS}px; border-top-right-radius: {RADIUS}px; }}
    QDockWidget::close-button, QDockWidget::float-button {{ border: none; background: transparent; padding: 0; }}
    QMainWindow > QTabBar {{ background: {GROUND}; }}
    QMainWindow > QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 5px 14px; border: none;
                                  border-radius: {RADIUS_SMALL}px; margin: 4px 2px; }}
    QMainWindow > QTabBar::tab:selected {{ background: {RAISED}; color: {TEXT}; }}
    QMainWindow > QTabBar::tab:hover {{ color: {TEXT}; }}
    QTabBar#teams {{ background: transparent; }}
    QTabBar#teams::tab {{ background: transparent; color: {MUTED}; padding: 6px 14px; border: none;
                          border-bottom: 2px solid transparent; }}
    QTabBar#teams::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {accent_colour}; }}
    QTabBar#teams::tab:hover {{ color: {TEXT}; }}
    QSplitter::handle {{ background: {LINE}; }}
    QFrame#lane {{ background: {GLASS}; border: 1px solid {SUBLINE}; border-radius: {RADIUS}px; }}
    QFrame#commandbar {{ background: {CARD}; border: 1px solid {accent_colour}; border-radius: {RADIUS}px; }}
    QLineEdit#commandline {{ background: {GROUND}; color: {TEXT}; border: 1px solid {LINE};
                             border-radius: {RADIUS_SMALL}px; padding: 6px 10px;
                             selection-background-color: {accent_colour}; selection-color: {CARD}; }}
    QListWidget#commands {{ background: transparent; border: none; outline: none; }}
    QLineEdit#filter {{ background: {CARD}; color: {TEXT}; border: 1px solid {LINE}; border-radius: {RADIUS_SMALL}px;
                        padding: 4px 10px; selection-background-color: {accent_colour}; selection-color: {CARD}; }}
    QLineEdit#filter:hover {{ border-color: {EDGE_STRONG}; }}
    QLineEdit#filter:focus {{ border-color: {accent_colour}; }}
    QStatusBar {{ background: {GROUND}; border-top: 1px solid {SUBLINE}; }}
    QStatusBar::item {{ border: none; }}
    QScrollArea, QTextBrowser {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {RAISED}; border-radius: {RADIUS_SMALL}px; min-height: 24px; }}
    QScrollBar::handle:vertical:hover {{ background: {LIFTED}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {EDGE_STRONG}; border-radius: {RADIUS_SMALL}px; }}
    """
