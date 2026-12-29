"""A sheet of the looks Bit could have (desktop/bitlooks), drawn with the window's own code, to choose from:

    python scripts/bit_looks.py sheet.png
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

from tabmancer import bithead
from tabmancer.bitart import Arm, Effect, Frame
from tabmancer.desktop import bitfine, bitlooks
from tabmancer.desktop.bitfine import EYES, Fine

RED = (240, 82, 79)
WIDE, LEFT = 400, 190
GROUND, CARD, INK, MUTED = "#0b0c0f", "#111216", "#e8eaee", "#8b909a"
TITLES = {"now": ("Bugünkü Bit", "karşılaştırmak için"), "A": ("A · Sekme kafa", "iki sekme, imleç gözler"),
          "B": ("B · Piksel gövde", "basamaklı köşeler, kopan iki kare"), "C": ("C · Küçük büyücü", "sekme kafa, pelerin, asa anten")}
MANCERS = {"C": ("C · Seçtiğin", "sekme kafa, pelerin, yıldız anten"), "N1": ("N1 · Hafif", "ruh yeşili ışıklar"),
           "N2": ("N2 · Orta", "alevli asa, dik yakalı pelerin"), "N3": ("N3 · Tam", "asa ve sekmelerin üstünde kukuleta")}
ROWS = (("Önden", 330), ("Yandan,\nyürürken", 235), ("Jetpack'le\nuçarken", 285), ("Mutlu, uykulu,\nkırmızı alarm", 205),
        ("Penceredeki\ngerçek boyu", 120), ("İkon 32 ve 16 px\n(yanında 4 katı)", 170))


def shut(name: str) -> tuple[bitfine.Eye, bitfine.Eye]:
    return EYES[name], EYES[name]


STAND = Frame(Fine(beacon=0.8), [])
WALK = Frame(Fine(turn=62, steps=(7, -7), pitch=(-10, 16), right_foot=2.5, lean=3, beacon=0.8, left=Arm(angle=-24), right=Arm(angle=28)), [])
FLY = Frame(Fine(turn=24, lean=12, lift=9, knees=0.8, beacon=0.9, lids=shut("happy"), left=Arm(angle=38), right=Arm(angle=52)), [])
GLAD = Frame(Fine(lids=shut("happy"), blush=True, beacon=0.9, left=Arm("raise", 8), right=Arm("raise", 8)), [])
DOZE = Frame(Fine(lids=shut("closed"), tilt=8, head_y=2, beacon=0.25, chest=0.3), [Effect("z", 94, 8, 1.0), Effect("z", 104, -4, 0.7)])
ALARM = Frame(Fine(lids=shut("wide"), beacon=1.0, beacon_colour=RED, chest=1.0, chest_colour=RED, right=Arm("raise", 14)), [])


def icon(size: int, look: str) -> dict[tuple[int, int], tuple[int, int, int]]:
    """The head laid out in whole pixels, as bithead.pixels does."""
    tint = getattr(bitlooks.LOOKS[look], "tint", None)
    paints = dict(bithead.PAINTS)
    for name in ("crown", "helmet", "mid", "shade") if tint else ():
        paints[name] = tuple(min(255, round(a * b / 240)) for a, b in zip(paints[name], tint, strict=True))
    if look == "now":
        return {at: paints[paint] for at, paint in bithead.pixels(size).items()}
    big, sheet = size == 32, bithead.Sheet(size)
    box = sheet.box
    if look == "B":
        plan = bithead.PLANS[size]
        for at, paint in bithead.pixels(size).items():
            sheet.dot(*at, paint)
        for x, y in [at for at in sheet.at if at[1] <= plan.beacon[3]]:
            del sheet.at[x, y]
        if big:
            box((12, 0, 19, 7), "rim")
            box((13, 1, 18, 6), "beacon")
            box((14, 2, 15, 3), "beacon_hi")
            box((15, 8, 16, 9), "antenna")
            for x, y in ((3, 9), (5, 9), (3, 11)):  # its corners in steps of two
                box((x, y, x + 1, y + 1), "rim")
            for y, off in ((9, 4), (10, 4), (11, 2), (12, 2)):
                for x in range(3 + off):
                    sheet.at.pop((x, y), None)
                    sheet.at.pop((31 - x, y), None)
                sheet.dot(3 + off, y, "rim")
                sheet.dot(28 - off, y, "rim")
            box((26, 8, 27, 9), "helmet")
            box((29, 5, 30, 6), "helmet")
        else:
            box((5, 0, 10, 4), "rim")
            box((6, 1, 9, 3), "beacon")
            sheet.dot(6, 1, "beacon_hi")
            sheet.dot(13, 3, "helmet")
            sheet.dot(15, 1, "helmet")
        return {at: paints[paint] for at, paint in sheet.at.items()}
    foot = size - 1
    if big:
        box((1, 18, 30, 25), "rim", (1,))
        box((2, 19, 29, 24), "shade")
        box((9, 6, 11, 9), "rim")
        box((15, 9, 24, 14), "rim", (1,))
        box((16, 10, 23, 14), "shade", (1,))
        box((3, 12, 28, foot), "rim", (2, 1))
        box((4, 8, 15, 14), "rim", (1,))
        box((5, 9, 14, 14), "helmet", (1,))
        box((4, 13, 27, foot - 1), "helmet", (1,))
        box((4, foot - 2, 27, foot - 1), "mid", ())
        box((6, 15, 25, foot - 3), "visor", (1,))
        box((10, 17, 12, foot - 5), "eye")
        box((19, 17, 21, foot - 5), "eye")
        lamp = ((7, 0, 13, 6), (2, 1), (8, 1, 12, 5), (1,), (9, 2, 10, 2))
    else:
        box((1, 6, 14, foot), "rim", (1,))
        box((8, 5, 12, 6), "rim")
        box((9, 6, 11, 6), "shade")
        box((1, 4, 8, 7), "rim", (1,))
        box((2, 5, 7, 7), "helmet")
        box((2, 7, 13, foot - 1), "helmet")
        box((3, 8, 12, foot - 2), "visor")
        box((5, 9, 6, foot - 3), "eye")
        box((9, 9, 10, foot - 3), "eye")
        lamp = ((2, 0, 7, 4), (1,), (3, 1, 6, 3), (), (3, 1, 3, 1))
    if look == "A":
        for at, paint in zip((lamp[0], lamp[2], lamp[4]), ("rim", "beacon", "beacon_hi"), strict=True):
            box(at, paint, lamp[1] if paint == "rim" else lamp[3] if paint == "beacon" else ())
    else:
        x, y, far = (10, 3, 3) if big else (4, 2, 2)
        for reach, paint in ((far + 1, "rim"), (far, "beacon")):
            for dx in range(-reach, reach + 1):
                for dy in range(-reach, reach + 1):
                    if abs(dx) + abs(dy) <= reach:
                        sheet.dot(x + dx, y + dy, paint)
        sheet.dot(x, y, "beacon_hi")
    return {at: paints[paint] for at, paint in sheet.at.items()}


def words(p: QPainter, box: QRectF, said: str, size: float, colour: str, bold: bool = False) -> None:
    font = QFont("Segoe UI")
    font.setPixelSize(round(size))
    font.setBold(bold)
    p.setFont(font)
    p.setPen(QColor(colour))
    p.drawText(box, int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), said)


def mancer_icon(size: int, look: str, alert: bool = False, tint: tuple[int, int, int] | None = bitlooks.LILAC) -> dict[tuple[int, int], tuple[int, int, int]]:
    """N1 to N3 in whole pixels."""
    spirit, cape = bitlooks.SPIRIT, bitlooks.CAPE
    paints = dict(bithead.PAINTS) | {"cape": cape, "lit": bitlooks.CAPE_LIT, "deep": (40, 33, 78), "bone": bitlooks.BONE, "spirit": spirit,
                                     "white": (240, 255, 248)}
    for name in ("crown", "helmet", "mid", "shade") if tint else ():
        paints[name] = tuple(min(255, round(a * b / 240)) for a, b in zip(paints[name], tint, strict=True))
    if bitlooks.EDGE.red() > 100:
        paints["rim"] = bitlooks.EDGE.getRgb()[:3]
    paints["star"], paints["star_hi"] = (bithead.PAINTS["alert"], bithead.PAINTS["alert_hi"]) if alert else (spirit, paints["white"])
    worked = look.startswith("K")
    if look in ("K2", "K3"):
        paints["eye"] = bitlooks._mix(paints["eye"], spirit, 0.45)
    paints["hem"] = bitlooks.CAPE_LIT
    made = bithead.Sheet(size)
    box = made.box
    big, staff, hood = size == 32, look != "N1", look == "N3"
    tab = look in ("N2b", "N2c")  # its staff's head
    last = (24 if tab else 25 if staff else 28) if big else (11 if staff else 14)  # the head's right side

    def star(x: int, y: int, far: int) -> None:
        for reach, paint in ((far + 1, "rim"), (far, "star")):
            for dx in range(-reach, reach + 1):
                for dy in range(-reach, reach + 1):
                    if abs(dx) + abs(dy) <= reach:
                        made.dot(x + dx, y + dy, paint)
        made.dot(x, y, "star_hi")

    if big:
        if hood:
            for y, (left, right) in enumerate(((8, 11), (7, 13), (5, 17), (4, 21), (3, 23), (2, 24)), 5):
                box((left - 1, y - 1, right + 1, y + 1), "rim")
            box((0, 11, 26, 31), "rim", (1,))
            for y, (left, right) in enumerate(((8, 11), (7, 13), (5, 17), (4, 21), (3, 23), (2, 24)), 5):
                box((left, y, right, y), "cape")
            box((1, 11, 25, 31), "cape")
            box((8, 5, 9, 6), "lit")
            box((1, 12, 1, 29), "lit")
            box((4, 10, 22, 31), "deep", (2, 1))
            box((6, 11, 12, 14), "helmet", (1,))
            box((15, 12, 20, 14), "shade", (1,))
            box((4, 14, 22, 30), "helmet", (1,))
            box((4, 29, 22, 30), "mid")
            box((5, 16, 21, 28), "visor", (1,))
            box((8, 18, 10, 25), "eye")
            box((16, 18, 18, 25), "eye")
            star(10, 3, 2)
        else:
            if staff:
                box((0, 24, 27, 31), "rim")
                box((0, 25, 26, 31), "cape")
            if worked:  # its collar up on either side
                box((0, 22, 1, 31), "cape")
                box((0, 21, 0, 23), "hem")
                box((25, 22, 26, 31), "cape")
                box((26, 21, 26, 23), "hem")
            low = 20 if worked else 25  # its ears
            box((0, low - 7, last + 2, low), "rim", (1,))
            box((1, low - 6, last + 1, low - 1), "shade")
            box((last - 12, 9, last - 3, 14), "rim", (1,))
            box((last - 11, 10, last - 4, 14), "shade", (1,))
            box((2, 12, last, 31), "rim", (2, 1))
            box((3, 8, last - 13, 14), "rim", (1,))
            box((4, 9, last - 14, 14), "helmet", (1,))
            box((3, 13, last - 1, 30), "helmet", (1,))
            box((3, 29, last - 1, 30), "mid")
            box((5, 15, last - 3, 28), "visor", (1,))
            box((8, 17, 10, 26), "eye")
            box((last - 8, 17, last - 6, 26), "eye")
            star(8, 3, 3)
        if tab:
            box((27, 11, 31, 31), "rim")
            box((25, 2, 31, 12), "rim")
            box((28, 12, 29, 31), "bone")
            box((26, 4, 31, 11), "bone")
            box((26, 3, 28, 3), "bone")
            box((27, 5, 30, 10), "visor")
            box((28, 6, 29, 9), "spirit")
        elif staff:
            box((27, 11, 31, 31), "rim")
            box((26, 3, 31, 12), "rim", (1,))
            box((29, 12, 30, 31), "bone")
            for x, y in ((29, 4), (28, 5), (29, 5), (27, 6), (28, 6), (29, 6), (30, 6), (27, 7), (28, 7), (29, 7), (30, 7), (27, 8), (28, 8),
                         (29, 8), (30, 8), (27, 9), (28, 9), (29, 9), (30, 9), (28, 10), (29, 10)):
                made.dot(x, y, "spirit")
            box((28, 8, 29, 9), "white")
    else:
        if hood:
            for y, (left, right) in enumerate(((3, 6), (2, 9), (1, 10)), 4):
                box((left - 1, y, right + 1, y), "rim")
                box((left, y, right, y), "cape")
            box((0, 7, 12, 15), "rim")
            box((1, 7, 11, 15), "cape")
            box((3, 7, 9, 14), "helmet", (1,))
            box((3, 8, 9, 13), "visor")
            box((4, 9, 5, 12), "eye")
            box((7, 9, 8, 12), "eye")
            star(4, 2, 2)
        else:  # its corners round and no tab: with one it is a folder
            if staff:
                box((0, 12, 12, 15), "cape")
                if worked:
                    box((0, 11, 0, 12), "hem")
                    box((12, 11, 12, 12), "hem")
            box((1, 5, last, 15), "rim", (2, 1))
            box((2, 6, last - 1, 14), "helmet", (1,))
            box((3, 8, last - 2, 13), "visor")
            box((4, 9, 5, 12), "eye")
            box((last - 4, 9, last - 3, 12), "eye")
            star(4, 2, 2)
        if tab:
            box((12, 6, 15, 15), "rim")
            box((11, 1, 15, 7), "rim")
            box((13, 7, 14, 15), "bone")
            box((12, 2, 15, 6), "bone")
            box((13, 3, 14, 5), "spirit")
        elif staff:
            box((12, 6, 15, 15), "rim")
            box((12, 1, 15, 6), "rim")
            box((14, 6, 14, 15), "bone")
            box((13, 3, 15, 5), "spirit")
            made.dot(14, 2, "spirit")
            made.dot(14, 4, "white")
    return {at: paints[paint] for at, paint in made.at.items()}


def sheet(path: str, titles: dict[str, tuple[str, str]]) -> None:
    rows = list(ROWS)
    if "N1" in titles:
        rows.insert(4, ("Asayı kaldırıp\noturum açarken", 250))
        rows[-1] = ("İkon 32 ve 16 px,\nkırmızı hâli\n(yanında 4 katı)", 170)
    image = QImage(LEFT + 4 * WIDE + 20, 90 + sum(high + 10 for _, high in rows) + 10, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(GROUND))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def bit(look: str, frame: Frame, x: float, y: float, k: float, **more) -> None:
        p.save()
        p.translate(x, y)
        if look in ("N2", "N3"):
            frame = Frame(bitlooks.holding(frame.pose), frame.effects)
        bitlooks.paint(p, look, frame, k, **more)
        p.restore()

    top = 90
    for said, high in rows:
        words(p, QRectF(20, top, LEFT - 30, high), said, 17, MUTED)
        for n in range(4):
            p.fillRect(LEFT + n * WIDE, top, WIDE - 10, high, QColor(CARD))
        top += high + 10
    for n, (look, (title, under)) in enumerate(titles.items()):
        left = LEFT + n * WIDE
        middle, top = left + (WIDE - 10) / 2, 90
        words(p, QRectF(left, 16, WIDE, 34), title, 25, INK, True)
        words(p, QRectF(left, 50, WIDE, 26), under, 16, MUTED)
        bit(look, STAND, middle, top + 306, 5.2)
        top += rows[0][1] + 10
        bit(look, WALK, middle, top + 212, 3.2, wind=0.35, wave=1.0)
        top += rows[1][1] + 10
        bit(look, FLY, middle, top + 205, 3.0, jet=(1.0, 3, 0), shadow=False, wind=1.0, wave=0.6)
        top += rows[2][1] + 10
        for i, mood in enumerate((GLAD, DOZE, ALARM)):
            bit(look, mood, left + 66 + i * 129, top + 170, 1.85)
        top += rows[3][1] + 10
        if "N1" in titles:
            pose = bitlooks.raising(1.0) if look in ("N2", "N3") else GLAD.pose if look == "C" else bitlooks.replace(GLAD.pose, lids=bitlooks.raising(1.0).lids, blush=False)
            bit(look, Frame(pose, []), middle, top + 226, 2.6, wind=0.7, wave=0.4)
            top += rows[4][1] + 10
        bit(look, STAND, left + 80, top + 85, 1.0)
        bit(look, WALK, left + 195, top + 85, 1.0, wind=0.35, wave=1.0)
        bit(look, FLY, left + 310, top + 75, 1.0, jet=(1.0, 3, 0), shadow=False, wind=1.0, wave=0.6)
        top += rows[-2][1] + 10
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for size, x, unit in ((32, 20, 1), (16, 68, 1), (32, 120, 4), (16, 274, 4), *(((32, 20, 1.0), (16, 68, 1.0)) if "N1" in titles else ())):
            alert = isinstance(unit, float)  # a second time, above: while someone needs you
            y, unit = top + (92 if alert else 148) - size * int(unit), int(unit)
            drawn = mancer_icon(size, look, alert) if look in ("N1", "N2", "N3") else {} if alert else icon(size, look)
            for (across, down), colour in drawn.items():
                p.fillRect(left + x + across * unit, y + down * unit, unit, unit, QColor(*colour))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.end()
    image.save(path)


RAISE = Frame(bitlooks.raising(1.0), [])
SUITS = {"R1": ("R1 · Leylak", "mor pelerin, yeşil ruh"), "R2": ("R2 · Bit'in beyazı", "koyu mor, yeşil ruh"),
         "R3": ("R3 · Fildişi", "koyu erik, yeşil ruh"), "R4": ("R4 · Grafit", "açık kenar, mor, yeşil ruh"),
         "R5": ("R5 · Beyaz", "petrol yeşili, mor ruh"), "R6": ("R6 · Önerim", "ay beyazı, gece mavisi, ruh etekli")}
DOSES = {"N2": ("a · Şimdiki N2", "karşılaştırmak için"), "N2b": ("b · Toparlanmış", "omuzdan pelerin, kıvrık yaka, sekme başlı asa"),
         "N2c": ("c · Eskimiş", "basamaklı etek, ruh yeşiline çalan gözler")}


def page(path: str, columns: list[tuple[str, str, str, bitlooks.Suit]], rows: tuple, wide: int, below: QImage | None = None,
         said_below: str = "") -> None:
    """Columns (title, what under it, look, suit) by rows (words, high, what to draw)."""
    under = below.height() + 60 if below else 0
    image = QImage(max(LEFT + len(columns) * wide + 10, below.width() + 40 if below else 0), 100 + sum(row[1] + 10 for row in rows) + under,
                   QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(GROUND))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    top = 90
    for said, high, _ in rows:
        words(p, QRectF(20, top, LEFT - 30, high), said, 17, MUTED)
        top += high + 10
    for n, (title, more, look, suit) in enumerate(columns):
        left, top = LEFT + n * wide, 90
        words(p, QRectF(left, 16, wide, 34), title, 23, INK, True)
        words(p, QRectF(left, 50, wide, 26), more, 15, MUTED)
        for _, high, drawn in rows:
            p.fillRect(left, top, wide - 10, high, QColor(CARD))
            if drawn == "icon":
                p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
                with bitlooks.painted(suit):
                    for size, x, unit, foot, alert in ((32, 14, 1, 150, False), (16, 54, 1, 150, False), (32, 14, 1, 80, True), (16, 54, 1, 80, True),
                                                       (32, 84, 4, 150, False), (16, 224, 3, 150, False)):
                        for (across, down), colour in mancer_icon(size, look, alert, suit.body).items():
                            p.fillRect(left + x + across * unit, top + foot - (size - down) * unit, unit, unit, QColor(*colour))
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
            else:
                for frame, x, foot, k, kind in drawn:
                    p.save()
                    p.translate(left + x * (wide - 10), top + foot)
                    bitlooks.paint(p, look, Frame(bitlooks.holding(frame.pose), frame.effects), k, suit=suit, **kind)
                    p.restore()
            top += high + 10
    if below:
        words(p, QRectF(20, image.height() - under - 4, 1400, 40), said_below or "Gerçek Space penceresinde, gerçek boyda (soldan sağa R1'den R6'ya)", 19, INK, True)
        p.drawImage(20, image.height() - under + 42, below)
    p.end()
    image.save(path)


BLOWN = {"wind": 0.35, "wave": 1.0}
FLOWN = {"jet": (1.0, 3, 0), "shadow": False, "wind": 1.0, "wave": 0.6}
STILL: dict = {}


def suits(path: str, below: QImage | None) -> None:
    rows = (("Önden", 280, ((STAND, 0.46, 262, 3.9, STILL),)), ("Yandan", 200, ((WALK, 0.46, 182, 2.7, BLOWN),)),
            ("Kırmızı alarm", 200, ((ALARM, 0.45, 185, 2.5, STILL),)), ("İkon 32 ve 16 px,\nüstte kırmızı hâli", 170, "icon"))
    page(path, [(*SUITS[name], "N2", bitlooks.SUITS[name]) for name in SUITS], rows, 286, below)


FRIGHTS = {"N2": ("Bugünkü a", "R6, karşılaştırmak için"), "K1": ("K1 · İşlenmiş", "asa, yaka, pelerinin içi"),
           "K2": ("K2 · Tatlı korkunç", "yırtık etek, diş, ruhlu gözler"), "K3": ("K3 · Hayaletli", "K2 ve kapanmış bir sekmenin ruhu")}


def in_space(path: str, whole: tuple[tuple[str, str, str], ...] = tuple((name, "N2", name) for name in SUITS)) -> QImage:
    """The suits in a picture of the window's Space (1760 x 900), each at its own size: flying, calling and standing."""
    image = QImage(path).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    for frame, x, y, step, kind in ((FLY, 600, 104, 96, FLOWN), (ALARM, 480, 500, 100, STILL), (STAND, 430, 700, 100, STILL)):
        for n, (name, look, suit) in enumerate(whole):
            p.save()
            p.translate(x + n * step, y)
            bitlooks.paint(p, look, Frame(bitlooks.holding(frame.pose), []), 1.0, suit=bitlooks.SUITS[suit], **kind)
            p.restore()
            if frame is not FLY:
                words(p, QRectF(x + n * step - 8, y + 6, 40, 16), name, 11, MUTED)
    p.end()
    return image.copy(270, 50, 1175, 800)


def frights(path: str, below: QImage | None) -> None:
    lifted = {"wind": 0.7, "wave": 0.4}
    rows = (("Önden", 330, ((STAND, 0.5, 310, 5.0, STILL),)), ("Yandan", 235, ((WALK, 0.5, 215, 3.3, BLOWN),)),
            ("Uçarken", 260, ((FLY, 0.5, 190, 3.0, FLOWN),)), ("Asa havada", 270, ((RAISE, 0.48, 250, 2.9, lifted),)),
            ("Uykulu", 190, ((DOZE, 0.5, 172, 2.6, STILL),)), ("Kırmızı alarm", 210, ((ALARM, 0.48, 192, 2.6, STILL),)),
            ("Gerçek boy", 110, ((STAND, 0.14, 88, 1.0, STILL), (WALK, 0.38, 88, 1.0, BLOWN), (FLY, 0.63, 76, 1.0, FLOWN), (RAISE, 0.87, 88, 1.0, lifted))),
            ("İkon 32 ve 16 px,\nüstte kırmızı hâli", 170, "icon"))
    page(path, [(*FRIGHTS[name], name, bitlooks.SUITS["R6" if name == "N2" else "R6+"]) for name in FRIGHTS], rows, 430, below,
         "Gerçek Space penceresinde, gerçek boyda: en solda eski R6, sonra K1, K2, K3")


def doses(path: str) -> None:
    rows = (("Önden", 330, ((STAND, 0.48, 310, 5.0, STILL),)), ("Yandan", 235, ((WALK, 0.48, 215, 3.3, BLOWN),)),
            ("Uçarken", 260, ((FLY, 0.47, 190, 3.0, FLOWN),)), ("Asayı kaldırırken", 270, ((RAISE, 0.47, 250, 2.9, {"wind": 0.7, "wave": 0.4}),)),
            ("Gerçek boy", 110, ((STAND, 0.14, 88, 1.0, STILL), (WALK, 0.38, 88, 1.0, BLOWN), (FLY, 0.62, 76, 1.0, FLOWN),
                                 (RAISE, 0.86, 88, 1.0, {"wind": 0.7, "wave": 0.4}))),
            ("İkon 32 ve 16 px,\nüstte kırmızı hâli", 170, "icon"))
    page(path, [(*DOSES[name], name, bitlooks.SUITS["R2"]) for name in DOSES], rows, 440)


if __name__ == "__main__":
    app = QGuiApplication.instance() or QGuiApplication([])
    if "renk" in sys.argv[1]:
        suits(sys.argv[1], in_space(sys.argv[2]) if len(sys.argv) > 2 else None)
    elif "korku" in sys.argv[1]:
        four = (("eski", "N2", "R6"), ("K1", "K1", "R6+"), ("K2", "K2", "R6+"), ("K3", "K3", "R6+"))
        frights(sys.argv[1], in_space(sys.argv[2], four) if len(sys.argv) > 2 else None)
    elif "ayrinti" in sys.argv[1]:
        doses(sys.argv[1])
    else:
        sheet(sys.argv[1], MANCERS if "mancer" in sys.argv[1] else TITLES)
