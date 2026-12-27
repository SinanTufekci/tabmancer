"""Draws the pictures of tabmancer's Windows setup, Bit and the sessions' heads as the window draws them (bitfine, faces):

    side.bmp    328 x 628  the tall one, left on its first and its last page: Bit unpacks tabmancer
    head.bmp    300 x 114  the strip at the right of its other pages' top
    setup.ico   Bit's head, as in the app's icon, with a small arrow down: 16 to 256 px

The two .bmp are shown at half their size on ordinary screens: nothing in them is finer than 2 px.

    python scripts/setup_art.py <folder>
"""

from __future__ import annotations

import os
import sys
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QApplication

from tabmancer import bitart, bithead
from tabmancer.desktop import bitfine, faces, look
from tabmancer.desktop.bitacts import hang, reach, up
from tabmancer.desktop.graphspace import TINTS
from tabmancer.desktop.poses import Pose
from tabmancer.facemarks import Own

SIDE, HEAD = (328, 628), (300, 114)
DOTS = "#1b1b21"  # the ground's, as in Space
CARD, SHADE, LIGHT, TAPE, INSIDE = "#c39a63", "#9a7647", "#d9b581", "#e3cba0", "#2a2018"  # the box
ARROW, ARROW_RIM = (52, 120, 198), bithead.PAINTS["rim"]
FLOOR = 494.0


def canvas(size: tuple[int, int]) -> tuple[QImage, QPainter]:
    image = QImage(*size, QImage.Format.Format_RGB888)  # no alpha: saved, a .bmp of 24 bits
    image.fill(QColor(look.GROUND))
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(DOTS))
    for x in range(20, size[0], 48):
        for y in range(20, size[1], 48):
            p.drawRect(x, y, 2, 2)
    return image, p


def bit(p: QPainter, x: float, y: float, k: float, pose: bitfine.Fine) -> None:
    """Bit with its feet's middle there, k times as large as in the window."""
    p.save()
    p.translate(x, y)
    bitfine.paint(p, bitart.Frame(pose), k)
    p.restore()


def session(p: QPainter, x: float, y: float, r: float, tint: str, state: str, top: str = "", q: Pose | None = None, *,
            lead: bool = False, eye: str = "oval") -> None:
    at, own, q = QPointF(x, y), Own(eye, "", top), q or Pose()
    faces.head(p, at, r, "claude", tint, state, lead=lead, q=q, own=own, kept=False)
    faces.eyes(p, at, r, state, q=q, own=own)


def poly(p: QPainter, colour: str, *points: tuple[float, float]) -> None:
    p.setPen(QPen(QColor(look.GROUND), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor(colour))
    p.drawPolygon(QPolygonF([QPointF(*point) for point in points]))


def box(p: QPainter, x: float, y: float, wide: float, high: float, inside) -> None:
    """An open box on the floor, its middle at x, its foot at y, and what looks out of it (inside)."""
    a, b, top = x - wide / 2, x + wide / 2, y - high
    poly(p, SHADE, (a + 10, top - 16), (b - 10, top - 16), (b, top), (a, top))  # its back wall
    poly(p, INSIDE, (a + 14, top - 12), (b - 14, top - 12), (b - 4, top + 2), (a + 4, top + 2))
    inside()
    poly(p, CARD, (a, top), (b, top), (b - 3, y), (a + 3, y))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(SHADE))
    p.drawRect(QRectF(a + 5, y - 10, wide - 10, 8))
    p.setBrush(QColor(TAPE))
    p.drawRect(QRectF(x - 8, top + 2, 16, high * 0.42))
    poly(p, LIGHT, (a, top), (a - 20, top + 14), (a - 14, top + 30), (a + 3, top + 14))  # its flaps, hanging open
    poly(p, LIGHT, (b, top), (b + 20, top + 14), (b + 14, top + 30), (b - 3, top + 14))


def thread(p: QPainter, a: tuple[float, float], b: tuple[float, float], tint: str) -> None:
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(tint).darker(230), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(*a), QPointF(*b))


def side() -> QImage:
    """Bit unpacks tabmancer: a team hangs in the air already, tied together, one is in its hand on the way up, and one
    looks out of the box, to see whether it is its turn."""
    image, p = canvas(SIDE)
    team = TINTS[0]
    lead, build, docs, new = (164, 88), (64, 152), (264, 152), (208, 268)
    for one in (build, docs):
        thread(p, lead, one, team)
    down = Pose(look_y=0.9)
    session(p, *lead, 34, team, "working", q=down, lead=True)
    session(p, *build, 27, team, "working", "helmet", replace(down, look_x=0.7), eye="square")
    session(p, *docs, 27, team, "working", "pencil", replace(down, look_x=-0.5))
    session(p, *new, 27, team, "waiting", "beanie", Pose(glad=1.0, tilt=8))
    pose = replace(bitfine.fine(bitart.Pose()), left=hang(16), right=up(10), look=(3.0, -3.0), turn=12.0, tilt=4.0, beacon=0.8)
    bit(p, 104, FLOOR, 3.1, pose)
    box(p, 244, FLOOR, 112, 74, lambda: session(p, 244, FLOOR - 84, 25, team, "waiting", q=Pose(look_y=-0.9, look_x=-0.4)))
    p.setPen(QColor(look.TEXT))
    font = look.ui_font(10, bold=True)
    font.setPixelSize(46)
    p.setFont(font)
    p.drawText(QRectF(0, FLOOR + 30, SIDE[0], 70), Qt.AlignmentFlag.AlignCenter, "tabmancer")
    p.end()
    return image


def head() -> QImage:
    """Bit looks over the strip's lower edge, to what the page says at its left."""
    image, p = canvas(HEAD)
    pose = replace(bitfine.fine(bitart.Pose()), left=reach(36, 64), right=reach(74, 64), look=(-3.0, 0.6), turn=-14.0, tilt=-3.0,
                   beacon=0.8)
    bit(p, 214, 158, 3.0, pose)
    p.end()
    return image


def arrow(size: int) -> dict[tuple[int, int], str]:
    """The sign over a head of this size, in whole pixels, at its lower right corner: an arrow down, a dark line round it."""
    unit = max(1, round(size / 26))
    rows = ("#########", "#..ooo..#", "#..ooo..#", "#..ooo..#", "#ooooooo#", "#.ooooo.#", "#..ooo..#", "#...o...#", "#########")
    if size < 24:
        rows = ("######", "#..o..", "#..o..", "#ooooo", "#.ooo.", "#..o..")  # small: it leaves both eyes free
    x, y, out = size - len(rows[0]) * unit, size - len(rows) * unit, {}
    for down, row in enumerate(rows):
        for across, what in enumerate(row):
            for i in range(unit * unit):
                out[x + across * unit + i % unit, y + down * unit + i // unit] = what
    return out


def icon(size: int) -> list[bytes]:
    paints = {"#": ARROW_RIM, ".": ARROW, "o": (255, 255, 255)}
    rows = [bytearray(row) for row in bithead.rgba(size)]
    for (x, y), what in arrow(size).items():
        if what != " ":
            rows[y][4 * x:4 * x + 4] = bytes((*paints[what], 255))
    return [bytes(row) for row in rows]


def main(folder: str) -> None:
    look.fonts_for_offscreen()
    app = QApplication.instance() or QApplication([])  # noqa: F841  (held while it draws)
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    for name, image in (("side.bmp", side()), ("head.bmp", head())):
        if not image.save(str(out / name), "BMP"):
            raise SystemExit(f"{out / name} could not be written")
    (out / "setup.ico").write_bytes(bithead.packed_ico([icon(size) for size in bithead.ICO_SIZES]))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
