"""What the window's pictures share (graphspace, teamgraph, spaceflights, faces): eases, colours, a question's."""

from __future__ import annotations

from PySide6.QtGui import QColor

NEEDS_PERIOD = 1.6  # a permission's pulse, in seconds
# A question put to you: warm white, as no state and no member is, with dark words on it; it pulses slower than a
# permission.
ASK, ASK_INK, ASK_SIGN, ASK_PERIOD = "#f3efe7", "#1a1a1f", "#b4491f", 3.0


def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def ease_out(x: float) -> float:
    return 1 - (1 - clamp(x)) ** 3


def tinted(colour: str, alpha: float) -> QColor:
    out = QColor(colour)
    out.setAlpha(max(0, min(255, int(alpha))))
    return out


def mixed(colour: str, toward: str, share: float) -> QColor:
    """colour moved share of the way toward another."""
    a, b = QColor(colour), QColor(toward)
    return QColor(round(a.red() + (b.red() - a.red()) * share), round(a.green() + (b.green() - a.green()) * share),
                  round(a.blue() + (b.blue() - a.blue()) * share))
