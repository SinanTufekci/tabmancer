"""The colours a team can have, as a menu: each on a face of it, with its name and who has it already. The one under the
pointer or the arrow keys is shown on the team meanwhile (`tried`); leaving it puts the old one back."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from PySide6.QtCore import QEvent, QPointF, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from .. import teamtints
from ..actions import clip
from .actmenu import Dress, Menu

BY_ITSELF = "Let tabmancer choose"
LONG = 18  # of the name of a team that has a colour already

Face = Callable[[QPainter, QPointF, str], None]  # a face of the team, there, in this colour


def name_of(tint: str) -> str:
    return next((name for name, one in teamtints.COLOURS.items() if one == tint), "")


class Colours(Menu):
    tried = Signal(object)  # the colour looked at ("" tabmancer's own choice); None: none any more
    chosen = Signal(str)  # clicked, or Enter: "" for tabmancer's own choice

    def __init__(self, parent: QWidget | None, face: Face, picked: str, own: str, worn: Mapping[str, str]) -> None:
        """picked: the colour you gave it, "" for none; own: the one tabmancer would; worn: the other teams' colours."""
        super().__init__(parent)
        self.looked: str | None = None
        self.tints = {self.colour(BY_ITSELF, own, "", face, not picked): ""}
        self.line()
        for name, tint in teamtints.COLOURS.items():
            has = [team for team, one in worn.items() if one == tint]
            note = f"{len(has)} teams" if len(has) > 1 else clip(has[0], LONG) if has else ""
            self.tints[self.colour(name, tint, note, face, tint == picked)] = tint
        self.hovered.connect(lambda item: self.look_at(self.tints.get(item)))
        self.triggered.connect(lambda item: self.chosen.emit(self.tints[item]))
        self.aboutToHide.connect(lambda: self.look_at(None))  # before `triggered`: what is chosen then stays

    def colour(self, words: str, tint: str, note: str, face: Face, on: bool):
        item = self.act(words, note=note)
        self.dress[item] = Dress(lambda p, at: face(p, at, tint), tint if words != BY_ITSELF else "", on)
        return item

    def look_at(self, tint: str | None) -> None:
        if tint != self.looked:
            self.looked = tint
            self.tried.emit(tint)

    def leaveEvent(self, event: QEvent) -> None:
        super().leaveEvent(event)
        self.look_at(None)
