"""Draws the large heads of tabmancer's icon (src/tabmancer/icons), from 48 px on, as the window draws Bit (bitfine), and,
with a path, a sheet of every size beside it to look at. Run it again when Bit's look changes:

    python scripts/icon_art.py [sheet.png]
"""

import os
import sys
from dataclasses import replace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QTransform

from tabmancer import bitart, bithead
from tabmancer.desktop import bitfine, icon

TALL, WIDE = 1.42, 252 / 94  # its head is higher here than on its body; how large a pixel of bitart is, on 256
FOOT = 62.4  # the picture ends at its head's foot, the cape going on out of it
RIM = QColor(*bithead.PAINTS["rim"])


def head(size: int, alert: bool) -> QImage:
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(size / 256, size / 256)
    p.translate(128, 255)
    p.scale(WIDE, WIDE * TALL)
    p.translate(-55, -FOOT)
    drawing = bitfine.Drawing(replace(bitfine.fine(bitart.Pose(beacon=1.0, beacon_colour=bitart.RED if alert else bitart.ACCENT,
                                                               eyes="wide" if alert else "open")), staff=0.0))
    drawing.head = drawing.body = QTransform()
    drawing.top = p.transform()
    p.setClipRect(QRectF(0, -20, 110, 20 + FOOT))
    collar = bitfine._collar(1.0, 0.0)[0].translated(55, 0)
    tab = bitfine._tab(bitfine.NEXT_HALF, 55 + bitfine.NEXT)[0]
    star = bitfine._star(7.4, 3.5).translated(*drawing.tip())
    ears = QPainterPath()
    for x in (17, 93):
        ears.addEllipse(QPointF(x, 41), 4.2, 5.0)
    for shape in (collar, ears, bitfine._helmet(35.0)[0], tab, star):
        bitfine._line(p, shape, 4.4, RIM)
    p.save()
    drawing.cape(p)
    p.restore()
    drawing.antenna(p)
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
