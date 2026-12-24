"""What the stats window's painted pages share (statstimeline.py, the first page; statsspace.py, the Teams tab):
words painted in the window's own letters, thin lines, and the one place that says which colour a team has.

Colour means something here: a team has its Space colour, work outside teams is grey, everything else is ink on
the ground; the accent is only for what is picked."""

from __future__ import annotations

import functools
from collections.abc import Iterable

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen

from . import look
from .graphspace import TINTS

INK, SOFT, DIM, QUIET, LINE = "#ececee", "#a2a7b0", "#767b86", "#5c616b", "#24262b"
OWN = "#8a8f9a"  # work outside teams
LIGHT, NORMAL, SEMI = QFont.Weight.Light, QFont.Weight.Normal, QFont.Weight.DemiBold
LEFT, RIGHT, MIDDLE = Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignRight, Qt.AlignmentFlag.AlignHCenter


@functools.lru_cache(maxsize=64)
def font(px: int, weight: QFont.Weight = NORMAL) -> QFont:
    out = QFont(look.ui_family())
    out.setPixelSize(px)
    out.setWeight(weight)
    out.setStyleHint(QFont.StyleHint.SansSerif)
    return out


@functools.lru_cache(maxsize=64)
def _metrics(px: int, weight: QFont.Weight) -> QFontMetricsF:
    return QFontMetricsF(font(px, weight))


def wide(text: str, px: int = 13, weight: QFont.Weight = NORMAL) -> float:
    return _metrics(px, weight).horizontalAdvance(text)


def cut(text: str, room: float, px: int = 13, weight: QFont.Weight = NORMAL) -> str:
    return _metrics(px, weight).elidedText(text, Qt.TextElideMode.ElideRight, room)


def say(p: QPainter, x: float, y: float, text: str, px: int = 13, colour: str | QColor = INK,
        weight: QFont.Weight = NORMAL, side: Qt.AlignmentFlag = LEFT, room: float = 0) -> float:
    """Words with their baseline at y, starting, ending or centred at x (side), cut to `room`; where they end."""
    if room:
        text = cut(text, room, px, weight)
    long = wide(text, px, weight)
    x = x - long if side == RIGHT else x - long / 2 if side == MIDDLE else x
    p.setFont(font(px, weight))
    p.setPen(QColor(colour))
    p.drawText(QPointF(x, y), text)
    return x + long


def hair(p: QPainter, x0: float, y0: float, x1: float, y1: float, colour: str | QColor = LINE) -> None:
    p.setPen(QPen(QColor(colour), 1))
    p.drawLine(QPointF(x0, y0), QPointF(x1, y1))


def team_tints(names: Iterable[str], space: dict[str, str] | None = None) -> dict[str, str]:
    """team -> its colour: the one Space shows it in now (`space`), else one no other team of the period has, in
    the order given. Space has six: with more teams some share one, the least used first."""
    names, space = list(dict.fromkeys(names)), space or {}
    out = {name: space[name] for name in names if space.get(name)}
    for name in names:
        if name not in out:
            taken = list(out.values())
            out[name] = min(TINTS, key=taken.count)
    return out
