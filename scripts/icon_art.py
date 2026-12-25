"""Draws the large heads of tabmancer's icon (src/tabmancer/icons), from 48 px on, as the window draws Bit (bitfine), and,
with a path, a sheet of every size beside it to look at. Run it again when Bit's look changes:

    python scripts/icon_art.py [sheet.png]
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QTransform

from tabmancer import bitart, bithead
from tabmancer.desktop import bitfine, icon

TALL, WIDE = 1.36, 252 / 82  # its head is higher here than on its body; how large a pixel of bitart is, on 256
RIM = QColor(*bithead.PAINTS["rim"])
LAMPS = {False: ("#a9502f", "#e07a56", "#f59a72", "#ffeadc"), True: ("#a3282a", "#f0524f", "#ff8f86", "#ffe1dc")}


def antenna(p: QPainter, alert: bool) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    for x, wide, colour in ((0, 6.0, RIM), (0, 3.2, QColor("#8f99a6")), (-0.7, 1.1, QColor("#cfd6de"))):
        bitfine._line(p, bitfine._path((x, 1), (x, -9)), wide, colour)
    deep, base, light, spark = LAMPS[alert]
    for r, colour, x, y in ((8.6, RIM, 0, 0), (7.3, deep, 0, 0), (6.5, base, -0.35, -0.55), (4.4, light, -1.1, -1.5),
                            (1.5, spark, -2.3, -2.7)):
        bitfine._disc(p, x, -15 + y, r, QColor(colour))


def head(size: int, alert: bool) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 256, size / 256)
    p.translate(128, 162)
    p.scale(WIDE, WIDE)
    p.save()
    p.translate(0, -20 * TALL)
    antenna(p, alert)
    p.restore()
    lamp = (240, 82, 79) if alert else bitart.ACCENT
    drawing = bitfine.Drawing(bitfine.fine(bitart.Pose(beacon=1.0, beacon_colour=lamp, eyes="wide" if alert else "open")))
    drawing.head = QTransform()
    drawing.antenna = lambda _p: None  # it is there already, larger
    p.scale(1, TALL)
    p.translate(-55, -40)
    drawing.top = p.transform()
    bitfine._line(p, bitfine._helmet(35.0)[0], 3.6, RIM)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(RIM, 3.4))
    for x in (19.5, 90.5):
        p.drawEllipse(QPointF(x, 41), 4.7, 4.7)
    drawing.head_and_face(p)
    p.end()
    return image


def rows(image: QImage) -> list[bytes]:
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    data, size = bytes(image.constBits()), image.width()
    return [data[4 * size * y:4 * size * (y + 1)] for y in range(size)]


def sheet(path: str) -> None:
    sizes, counts = (*icon.SIZES, 256), (0, 1, 4, 12)
    out = QImage(sum(sizes) + 14 * len(sizes) + 20, 2 * len(counts) * 270, QImage.Format.Format_ARGB32)
    p = QPainter(out)
    for k, ground in enumerate(("#1d1f26", "#e8ecf4")):
        p.fillRect(0, k * len(counts) * 270, out.width(), len(counts) * 270, QColor(ground))
        for n, count in enumerate(counts):
            x = 16
            for size in sizes:
                p.drawImage(x, (k * len(counts) + n) * 270 + 262 - size, icon.head(size, count))
                x += size + 14
    p.end()
    out.save(path)


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841  (held while it draws)
    bithead.ART.mkdir(exist_ok=True)
    for size in bithead.LARGE:
        for alert in (False, True):
            path = bithead.ART / f"bit{'-needs' if alert else ''}-{size}.png"
            path.write_bytes(bithead.packed_png(rows(head(size, alert))))
            print(path.name, path.stat().st_size)
    if len(sys.argv) > 1:
        sheet(sys.argv[1])


if __name__ == "__main__":
    main()
