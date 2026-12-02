"""tabmancer's icon (Sinan's pick, 2026-11-30): Bit's head, drawn pixel by pixel for each size it is shown at,
hard edges, never scaled: the white helmet with a dark rim (it holds on a light tray as on a dark one), the grey
antenna with the orange beacon on top, the dark visor and its two eyes. One QIcon holds every size, for the tray
and every window (run sets it as the application's icon)."""

from __future__ import annotations

import functools

from PySide6.QtGui import QColor, QIcon, QImage, QPixmap

from .. import bitart

# The tray at 100, 125, 150 and 200 %, title bars, Alt+Tab: each drawn for itself.
SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 64)
RIM: bitart.Colour = (27, 31, 36)  # dark: the white head holds on a light tray
ANTENNA: bitart.Colour = (154, 163, 173)  # grey: seen on dark and light
PAINTS = {"helmet": bitart.HELMET, "shade": bitart.HELMET_SHADE, "rim": RIM, "visor": bitart.VISOR,
          "eye": bitart.EYE, "antenna": ANTENNA, "beacon": bitart.ACCENT}
SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))


def head(size: int) -> QImage:
    """Bit's head drawn for this size, size x size pixels, clear round it."""
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(0)
    ink = {name: QColor(*rgb).rgba() for name, rgb in PAINTS.items()}
    bulb = max(2, round(size * 0.12))  # the beacon, square
    stalk = max(1, round(size * 0.06))
    top = bulb + stalk  # where the helmet starts
    cx, cy, rx, ry = size / 2, top + (size - top) / 2, size / 2, (size - top) / 2
    helmet = {(x, y) for y in range(top, size) for x in range(size)
              if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1.0}
    low = top + (size - top) * 0.78  # the shaded band at its foot
    for x, y in helmet:
        rim = any((x + dx, y + dy) not in helmet for dx, dy in SIDES)
        image.setPixel(x, y, ink["rim"] if rim else ink["shade"] if y >= low else ink["helmet"])
    middle = size // 2
    for y in range(bulb, top):  # the antenna: one pixel wide below 24, two from there
        for x in range(middle - 1, middle - 1 + (2 if size >= 24 else 1)):
            image.setPixel(x, y, ink["antenna"])
    for y in range(bulb):
        for x in range(middle - bulb // 2 - bulb % 2, middle + bulb // 2):
            image.setPixel(x, y, ink["beacon"])
    left, right = round(size * 0.2), size - round(size * 0.2)
    visor_top, visor_foot = top + round((size - top) * 0.28), top + round((size - top) * 0.74)
    for y in range(visor_top, visor_foot):
        for x in range(left, right):
            if not (size >= 20 and x in (left, right - 1) and y in (visor_top, visor_foot - 1)):  # round corners
                image.setPixel(x, y, ink["visor"])
    eye_w, eye_h = max(2, round(size * 0.1)), max(2, round((visor_foot - visor_top) * 0.55))
    gap = max(2, round(size * 0.12))
    eye_top = visor_top + (visor_foot - visor_top - eye_h) // 2
    for eye_left in (middle + (-gap) // 2 - eye_w, middle + gap // 2):
        for y in range(eye_top, eye_top + eye_h):
            for x in range(eye_left, eye_left + eye_w):
                image.setPixel(x, y, ink["eye"])
    return image


@functools.cache
def app_icon() -> QIcon:
    """Every size of Bit's head in one icon: the tray's and the windows' (needs the application made)."""
    made = QIcon()
    for size in SIZES:
        made.addPixmap(QPixmap.fromImage(head(size)))
    return made
