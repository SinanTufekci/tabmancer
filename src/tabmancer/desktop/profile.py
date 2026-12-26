"""A Claude profile, added or changed: a second Claude Code folder (CLAUDE_CONFIG_DIR) with its own account, its name
and colour on its sessions, and the folders it is for ('claude_accounts' in config.json). Over the accounts window
(signin.py), which saves it."""

from __future__ import annotations

import os
import zlib
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QKeySequence, QMouseEvent, QPainter, QShortcut
from PySide6.QtWidgets import QFileDialog, QSizePolicy, QWidget

from ..accounts import ClaudeProfile
from . import look
from .graphspace import _ACCOUNT_FALLBACKS, LONE_TINTS, clip, tone
from .house import Act, Card, Face, Field, House, box, entry, head, page, say

PROFILE_COLORS = ("#8B5CF6", "#F97316", "#10B981", "#3B82F6", "#EC4899")
FOLDER_ABOUT = "Claude Code calls it CLAUDE_CONFIG_DIR."
ONLY_ABOUT = "A folder a line; anywhere else tabmancer warns you. Empty: any project."
KEYS = "Tab next · ←→ colour"
COLOUR_ABOUT = "Any hex colour. Empty: tabmancer picks one."
NOT_A_COLOUR = "A hex colour is # and six of 0-9 and a-f, like #8B5CF6. Empty: tabmancer picks one."


def norm_dir(path: str | Path) -> str:
    expanded = os.path.expanduser(os.path.expandvars(str(path).strip()))
    return os.path.normcase(os.path.normpath(os.path.abspath(expanded)))


def parse_folders(raw: str) -> tuple[str, ...]:
    """One a line, or with commas between; each once."""
    parts = (part.strip() for line in raw.splitlines() for part in line.split(","))
    return tuple(dict.fromkeys(part for part in parts if part))


def is_colour(raw: str) -> bool:
    return bool(look.HEX.fullmatch(raw)) and QColor(raw).isValid()


class Swatches(QWidget):
    """A few colours side by side: a click or ←→ picks one."""

    changed = Signal(str)
    WIDE, HIGH = 34, 28

    def __init__(self, colours: tuple[str, ...], value: str) -> None:
        super().__init__()
        self.colours, self.value = colours, value
        self.setFixedSize(self.WIDE * len(colours), self.HIGH)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def at(self) -> int:
        """Which one it is; -1: a colour of your own."""
        return next((i for i, c in enumerate(self.colours) if c.casefold() == self.value.casefold()), -1)

    def show_value(self, value: str) -> None:
        self.value = value
        self.setAccessibleDescription(value)
        self.update()

    def pick(self, at: int) -> None:
        self.show_value(self.colours[at % len(self.colours)])
        self.changed.emit(self.value)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.pick(min(int(event.position().x() // self.WIDE), len(self.colours) - 1))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if step is None:
            event.ignore()
        else:
            self.pick(self.at() + step if self.at() >= 0 else 0)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, colour in enumerate(self.colours):
            if i == self.at():
                box(p, QRectF(i * self.WIDE + 0.5, 1.5, 25, 25), "", look.TEXT if self.hasFocus() else look.QUIET, 4)
            box(p, QRectF(i * self.WIDE + 4, 5, 18, 18), colour, "", 2)
        p.end()


class Shown(QWidget):
    """One of its sessions as Space has it: its dot on the head, its name after the model."""

    def __init__(self) -> None:
        super().__init__()
        self.name, self.colour = "", ""
        self.setFixedHeight(48)

    def show_one(self, name: str, colour: str) -> None:
        self.name = clip(name, 12) or "…"
        self.colour = colour or _ACCOUNT_FALLBACKS[zlib.crc32(name.casefold().encode("utf-8")) % len(_ACCOUNT_FALLBACKS)]
        self.setAccessibleName(f"A session of {name}")
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        at, r = QPointF(28, 23), 15.0
        head(p, at, r, Face("claude", LONE_TINTS[0], "working", key="profile"))
        p.setPen(Qt.PenStyle.NoPen)
        dot = at + QPointF(-(r + 0.8) * 0.74, (r + 0.8) * 0.74)
        for half, colour in ((4.8, look.CARD), (3.4, self.colour)):
            p.setBrush(QColor(colour))
            p.drawEllipse(dot, half, half)
        x = 58.0
        say(p, x, 14, "The invoice page in two languages", look.TEXT, 9.8, True, room=self.width() - x - 10)
        wide = say(p, x, 32, "opus 5.6 · ", look.QUIET, 9, mono=True)
        say(p, x + wide, 32, self.name, tone(self.colour, look.TEXT, 0.22), 9, mono=True)
        p.end()


class ProfileDialog(House):
    """Accepted, its profile is in result_profile (None: left as it was)."""

    def __init__(self, parent: QWidget, accent: str, profile: ClaudeProfile | None = None,
                 existing: list[ClaudeProfile] | None = None) -> None:
        super().__init__(parent, f"Edit {profile.name}" if profile is not None else "Add a Claude profile",
                         "a second Claude Code folder, with its own account", bit="box", wide=640, accent=accent)
        self.editing, self.existing = profile, list(existing or [])
        self.result_profile: ClaudeProfile | None = None
        self.name_input = entry(profile.name if profile is not None else "", "Work, Personal …", accent=accent)
        self.dir_input = entry(str(profile.dir) if profile is not None else "", "~/.claude-work", mono=True, accent=accent)
        self.browse_btn = Act("Browse", "Ctrl+O", accent=accent)
        self.browse_btn.setFixedHeight(28)
        self.browse_btn.clicked.connect(self.browse)
        colour = profile.color if profile is not None else PROFILE_COLORS[0]
        self.swatches = Swatches(PROFILE_COLORS, colour)
        self.color_input = entry(colour, PROFILE_COLORS[0], mono=True, wide=92, accent=accent)
        self.allowed_input = page("\n".join(profile.allowed_folders) if profile is not None else "", edit=True,
                                  high=62, mono=True, accent=accent)
        card = self.add(Card())
        card.box.setContentsMargins(5, 9, 5, 9)
        self.named = card.add(Field("Name", self.name_input))
        self.where = card.add(Field("Its folder", self.dir_input, self.browse_btn, about=FOLDER_ABOUT))
        self.hue = card.add(Field("Its colour", self.swatches, self.color_input, QWidget()))
        self.only = card.add(Field("Only for", self.allowed_input, about=ONLY_ABOUT))
        looks = self.add(Card("Its sessions in Space"))
        self.shown = looks.add(Shown())
        self.cancel_btn = self.act("Cancel", "Esc", do=self.reject)
        self.save_btn = self.act("Save" if profile is not None else "Add profile", "Enter", "start", do=self.save)
        self.swatches.changed.connect(self.color_input.setText)
        for box_ in (self.name_input, self.dir_input, self.color_input, self.allowed_input):
            box_.textChanged.connect(self.draw)
        for keys, do in (("Ctrl+O", self.browse), ("Return", self.save), ("Enter", self.save)):
            QShortcut(QKeySequence(keys), self, do).setAutoRepeat(False)  # an Enter still held from the list is none here
        self.finished.connect(self.deleteLater)
        self.draw()
        self.name_input.setFocus()

    def taken(self) -> str:
        """The profile that has this folder already."""
        raw = self.dir_input.text().strip()
        if not raw:
            return ""
        others = (p for p in self.existing if p != self.editing)
        return next((p.name for p in others if norm_dir(p.dir) == norm_dir(raw)), "")

    def missing(self) -> list[tuple[str, QWidget]]:
        """What it needs yet, and where that is filled in."""
        boxes = (("a name", self.name_input), ("a folder", self.dir_input))
        return [(what, box_) for what, box_ in boxes if not box_.text().strip()]

    def wrong(self) -> QWidget | None:
        """The first box with something in it that cannot be."""
        colour = self.color_input.text().strip()
        return self.dir_input if self.taken() else self.color_input if colour and not is_colour(colour) else None

    def draw(self) -> None:
        name, colour, taken = self.name_input.text().strip(), self.color_input.text().strip(), self.taken()
        bad = bool(colour) and not is_colour(colour)
        self.swatches.show_value(colour)
        self.shown.show_one(name, "" if bad else colour)
        if taken:
            self.where.wrong(f"The profile {taken} has this folder already.")
        else:
            self.where.say(FOLDER_ABOUT)
        if bad:
            self.hue.wrong(NOT_A_COLOUR)
        else:
            self.hue.say(COLOUR_ABOUT)
        does, folders = "Saves" if self.editing is not None else "Adds", len(parse_folders(self.allowed_input.toPlainText()))
        if missing := self.missing():
            self.tell(f"Still needed: {' and '.join(what for what, _ in missing)}.", look.AMBER, KEYS)
        elif self.wrong() is not None:
            self.tell("Not yet: see what is red.", look.AMBER, KEYS)
        else:
            self.tell(f"{does} {name}, for {f'{folders} folder' + 's' * (folders != 1) if folders else 'any project'}.",
                      look.GREEN, KEYS)

    def browse(self) -> None:
        now = os.path.expanduser(self.dir_input.text().strip() or str(Path.home()))
        picked = QFileDialog.getExistingDirectory(self, "Select Claude config folder", now)
        if picked:
            self.dir_input.setText(picked)

    def save(self) -> None:
        """Enter: kept, unless something is missing or cannot be: there then."""
        stops = [box_ for _, box_ in self.missing()] or [self.wrong()]
        if stops[0] is not None:
            stops[0].setFocus()
            return
        folder = Path(os.path.expanduser(os.path.expandvars(self.dir_input.text().strip())))
        self.result_profile = ClaudeProfile(name=self.name_input.text().strip(), dir=folder,
                                            color=self.color_input.text().strip(),
                                            allowed_folders=parse_folders(self.allowed_input.toPlainText()))
        self.accept()
