# The program code here is under the Apache License 2.0 (LICENSE). The drawing data of the robot in it (its shapes,
# colours and proportions) is not: all rights reserved, see LICENSE-ROBOT.
"""Bit's head, tabmancer's icon (Sinan's pick, 2026-12-26), as pixels and as an .ico file, with no Qt: the window draws
its icon from these pixels (desktop/icon.py) and the desktop shortcut shows the .ico (shortcuts), so the two are one
picture. Up to 40 px each size is laid out by hand in whole pixels: the white head, a window with its tab up, with a dark rim (it
holds on a light background as on a dark one), a large visor with two cursors for eyes, the star over its tab and its
cape's collar at both sides; its staff has no room there. From 48 px on it is Tabmancer as the window draws it, kept as
pictures in icons/ (scripts/icon_art.py makes them). While someone needs you its star is red and its eyes are wide; sign()
is the red mark with how many."""

from __future__ import annotations

import ctypes
import functools
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

from . import bitart
from .config import config_dir

APP_ID = "Tabmancer.Desktop"  # the taskbar's name for the app, as Windows' AppUserModelID wants it: Company.Product
PAINTS: dict[str, bitart.Colour] = {
    "rim": (24, 28, 34), "crown": (255, 255, 255), "helmet": bitart.HELMET, "mid": (211, 217, 224), "shade": (173, 182, 193),
    "visor": (11, 15, 20), "glint": (44, 56, 70), "eye": (188, 247, 232), "beacon": (150, 250, 205),
    "beacon_hi": (240, 255, 248), "cape": (86, 90, 164), "hem": (134, 232, 196), "alert": (240, 82, 79), "alert_hi": (255, 138, 128), "sign": (217, 58, 55),
    "number": (255, 255, 255)}
SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
# The .ico's sizes: the desktop at 100 to 200 % (32 to 64), the taskbar and lists (16 to 40, also at 125 and 150 %),
# Explorer's large and extra large icons (128, 256; 256 kept as PNG, as Windows wants it there).
ICO_SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 64, 128, 256)
# Versioned filename busts Windows Explorer's persistent per-path iconcache_*.db when the art changes.
ICO_NAME = "tabmancer-v4.ico"
ART = Path(__file__).with_name("icons")
LARGE = (48, 64, 128, 256)

Box = tuple[int, int, int, int]  # its first and its last column and row: left, top, right, foot
Cut = tuple[int, ...]  # how many pixels its corners leave out, row by row from its edge


@dataclass(frozen=True)
class Plan:
    """Where everything is at one size."""

    helmet: Box
    round: Cut
    visor: Box
    visor_round: Cut
    eyes: tuple[int, int, int, int, int]  # the left one's column, the right one's, their row, how wide, how high
    tab: tuple[int, int, int]  # the open tab's first column, its top row, its last column
    behind: tuple[int, int, int]  # the one behind it
    star: tuple[int, int, int]  # its middle, and how far it reaches


PLANS = {
    16: Plan((1, 6, 14, 15), (1,), (3, 8, 12, 13), (), (5, 9, 9, 2, 4), (1, 4, 8), (9, 5, 12), (4, 2, 2)),
    20: Plan((1, 8, 18, 19), (1,), (3, 10, 16, 17), (1,), (6, 12, 11, 2, 6), (1, 5, 10), (11, 6, 15), (5, 2, 2)),
    24: Plan((2, 9, 21, 23), (2, 1), (4, 12, 19, 21), (1,), (7, 14, 13, 3, 8), (2, 6, 12), (14, 7, 19), (7, 3, 2)),
    30: Plan((3, 11, 26, 29), (2, 1), (5, 14, 24, 27), (1,), (9, 17, 16, 4, 9), (3, 7, 14), (16, 8, 23), (9, 3, 3)),
    32: Plan((3, 12, 28, 31), (2, 1), (6, 15, 25, 28), (1,), (9, 19, 17, 4, 9), (3, 8, 15), (18, 9, 25), (9, 3, 3)),
    36: Plan((3, 13, 32, 35), (3, 1, 1), (6, 17, 29, 32), (1,), (10, 21, 19, 5, 11), (3, 9, 17), (20, 10, 28), (10, 4, 3)),
    40: Plan((3, 15, 36, 39), (3, 1, 1), (7, 19, 32, 35), (2, 1), (12, 23, 21, 5, 12), (3, 10, 19), (22, 11, 31), (11, 4, 4)),
}


class Sheet:
    """Whole pixels, by their paint's name."""

    def __init__(self, size: int) -> None:
        self.size = size
        self.at: dict[tuple[int, int], str] = {}

    def dot(self, x: int, y: int, paint: str) -> None:
        if 0 <= x < self.size and 0 <= y < self.size:
            self.at[x, y] = paint

    def box(self, box: Box, paint: str, cut: Cut = ()) -> None:
        left, top, right, foot = box
        for y in range(top, foot + 1):
            deep = min(y - top, foot - y)
            off = cut[deep] if deep < len(cut) else 0
            for x in range(left + off, right - off + 1):
                self.dot(x, y, paint)


def inside(box: Box, by: int = 1) -> Box:
    return box[0] + by, box[1] + by, box[2] - by, box[3] - by


@functools.cache
def pixels(size: int, alert: bool = False) -> dict[tuple[int, int], str]:
    """Bit's head laid out for this size (PLANS): each painted pixel (x, y) by its paint's name (PAINTS); the rest
    clear. alert: someone needs you."""
    plan, sheet = PLANS[size], Sheet(size)
    left, top, right, foot = plan.helmet
    glass, large = plan.visor, size >= 24
    lamp, lit, hem = ("alert", "alert_hi", "alert") if alert else ("beacon", "beacon_hi", "hem")
    collar = (glass[1] + glass[3]) // 2 + 1  # up to here on either side of the head, its edge lit
    for x, out in ((0, 1), (size - 1, -1)):
        wide = left - 1 if large else 0
        for step in range(wide + 1):
            sheet.box((x + out * step, collar + step - large, x + out * step, foot - (step == 0)), "rim" if large else "cape")
            sheet.box((x + out * step, collar + step, x + out * step, foot - 1), "cape")
            sheet.box((x + out * step, collar + step, x + out * step, collar + step + (size >= 30)), hem)
    first, over, last = plan.behind
    sheet.box((first, over, last, top + 1), "rim", (1,))
    sheet.box((first + 1, over + 1, last - 1, top + 1), "shade")
    sheet.box(plan.helmet, "rim", plan.round)
    first, over, last = plan.tab
    corner = (2, 1) if large else (1,)
    sheet.box((first, over, last, top + 6), "rim", corner)
    sheet.box(inside(plan.helmet), "helmet", (plan.round[0] - 1, *plan.round[2:]))
    sheet.box((first + 1, over + 1, last - 1, top + 3), "helmet", corner[1:])
    high = foot - top
    for x, y in [at for at, paint in sheet.at.items() if paint == "helmet"]:
        if y > foot - 1 - max(1, round(high * 0.08)):
            sheet.dot(x, y, "shade")
        elif y > foot - 1 - max(2, round(high * 0.14)) or x > right - 1 - max(1, round(size / 28)):
            sheet.dot(x, y, "mid")
        elif sheet.at.get((x, y - 1), "rim") == "rim" and y < glass[1]:
            sheet.dot(x, y, "crown")
    if large:
        sheet.box(inside(glass, -1), "shade", plan.visor_round)
    sheet.box(glass, "visor", plan.visor_round)
    if large:  # the shine across it
        long = max(3, size // 7)
        for step in range(long):
            for wide in range(1 + (size >= 30)):
                x, y = glass[0] + len(plan.visor_round) + long - 1 - step + wide, glass[1] + 1 + step
                if sheet.at.get((x, y)) == "visor":
                    sheet.dot(x, y, "glint")
    draw_eyes(sheet, plan.eyes, alert)
    x, y, far = plan.star
    for reach, paint in ((far + 1, "rim"), (far, lamp), (far // 2, lit)):
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                if abs(dx) + abs(dy) <= reach and (reach < 3 or not large or min(abs(dx), abs(dy)) < 2):
                    sheet.dot(x + dx, y + dy, paint)
    return sheet.at


def draw_eyes(sheet: Sheet, eyes: tuple[int, int, int, int, int], alert: bool) -> None:
    size = sheet.size
    one, other, y, wide, high = eyes
    if alert:  # wide open, and to the left of the sign
        high, y = high + (1 if size < 30 else 2), y - 1
        aside = 2 if 20 <= size < 30 else 1
        one, other = one - aside, other - (aside if size < 30 else 0)
        wide += size >= 30
    for x in (one, other):
        sheet.box((x, y, x + wide - 1, y + high - 1), "eye")
        if alert and size >= 30:
            sheet.box((x + wide // 2 - (wide % 2 == 0), y + high // 2 - 1, x + wide // 2, y + high // 2), "visor")


DIGITS = {"1": " # ##  #  # ###", "2": "##   # # #  ###", "3": "##   # #   ### ", "4": "# ## ####  #  #", "5": "####  ##   ### ",
          "6": " ###  #### ####", "7": "###  # #  #  # ", "8": "#### ##### ####", "9": "#### ####  ### ", "+": "    # ### #    "}  # each three wide and five high, row after row


def number(count: int) -> str:
    return str(count) if count < 10 else "9+"


def label(sheet: Sheet, words: str, x: int, y: int, unit: int) -> None:
    """The red sign with its number, from its left upper corner on, each of its squares unit pixels large."""
    wide, high = 4 * len(words) + 3, 9
    for column in range(wide):
        for row in range(high):
            if (column in (0, wide - 1)) and (row in (0, high - 1)):
                continue
            letter, across = divmod(column - 2, 4)
            on = (0 <= letter < len(words) and across < 3 and 0 <= row - 2 < 5
                  and DIGITS[words[letter]][3 * (row - 2) + across] == "#")
            left, top = x + column * unit, y + row * unit
            sheet.box((left, top, left + unit - 1, top + unit - 1), "number" if on else "sign")


@functools.cache
def sign(size: int, count: int) -> dict[tuple[int, int], str]:
    """The red sign over a head of this size: how many need you, at its lower right corner, a dark line round it. Under
    20 px there is no room for a number: a red corner."""
    sheet, last = Sheet(size), size - 1
    if size < 20:
        for box, paint in (((last - 6, last - 5, last, last), "rim"), ((last - 5, last - 6, last, last), "rim"),
                           ((last - 5, last - 4, last, last - 1), "alert"), ((last - 4, last - 5, last - 1, last), "alert"),
                           ((last - 4, last - 4, last - 3, last - 4), "alert_hi")):
            sheet.box(box, paint)
        return sheet.at
    unit, words = max(1, round(size / 26)), number(count)
    x, y = size - (4 * len(words) + 3) * unit, size - 9 * unit
    sheet.box((x - unit, y, last, last), "rim")
    sheet.box((x, y - unit, last, last), "rim")
    label(sheet, words, x, y, unit)
    return sheet.at


@functools.cache
def badge(size: int, count: int) -> dict[tuple[int, int], str]:
    """The sign alone, at the lower right corner: what the taskbar lays over the button's icon."""
    sheet, words = Sheet(size), number(count)
    unit = max(1, round(size * 1.5 / 26))  # as over a head: the taskbar's icon is half as large again as its overlay
    wide, high = (4 * len(words) + 3) * unit, 9 * unit
    label(sheet, words, size - wide, size - high, unit)
    return sheet.at


@functools.cache
def art(size: int, alert: bool = False) -> tuple[bytes, ...]:
    """A large head's rows as icons/ has them."""
    data = (ART / f"bit{'-needs' if alert else ''}-{size}.png").read_bytes()
    at, packed = 8, b""
    while at < len(data):
        (long,) = struct.unpack_from(">I", data, at)
        if data[at + 4:at + 8] == b"IDAT":
            packed += data[at + 8:at + 8 + long]
        at += 12 + long
    raw, row = zlib.decompress(packed), 4 * size + 1  # each row after a 0: no filter (packed_png)
    return tuple(raw[row * y + 1:row * (y + 1)] for y in range(size))


def rgba(size: int, count: int = 0, signed: bool = True) -> list[bytes]:
    """The head's rows, top first, each pixel R G B A (clear: 0 0 0 0). count: how many need you, on the sign (signed)."""
    over = sign(size, count) if count and signed else {}
    if size in PLANS:
        drawn = pixels(size, count > 0) | over
        clear = bytes(4)
        return [b"".join(bytes((*PAINTS[drawn[x, y]], 255)) if (x, y) in drawn else clear for x in range(size))
                for y in range(size)]
    rows = [bytearray(row) for row in art(size, count > 0)]
    for (x, y), paint in over.items():
        rows[y][4 * x:4 * x + 4] = bytes((*PAINTS[paint], 255))
    return [bytes(row) for row in rows]


def packed_png(rows: list[bytes]) -> bytes:
    """Rows of R G B A as a PNG (8 bits each, no filter)."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\0" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", len(rows[0]) // 4, len(rows), 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def png(size: int) -> bytes:
    """The head at this size as a PNG."""
    return packed_png(rgba(size))


def dib(rows: list[bytes]) -> bytes:
    """Rows of R G B A as an icon's bitmap: a BITMAPINFOHEADER of twice its height, its pixels B G R A from
    the bottom row up, then the AND mask (a bit set where it is clear, each row padded to 32 bits)."""
    size = len(rows)
    colour = b"".join(bytes((row[i + 2], row[i + 1], row[i], row[i + 3])) for row in reversed(rows)
                      for i in range(0, len(row), 4))
    stride = (size + 31) // 32 * 4
    mask = bytearray()
    for row in reversed(rows):
        bits = bytearray(stride)
        for x in range(size):
            if row[4 * x + 3] == 0:
                bits[x // 8] |= 0x80 >> (x % 8)
        mask += bits
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(colour) + len(mask), 0, 0, 0, 0)
    return header + colour + bytes(mask)


@functools.cache
def ico(sizes: tuple[int, ...] = ICO_SIZES) -> bytes:
    """An .ico of the head at each size."""
    return packed_ico([rgba(size) for size in sizes])


def packed_ico(pictures: list[list[bytes]]) -> bytes:
    """Square pictures, each as rows of R G B A, in one .ico: bitmaps below 256, a PNG at 256 (Windows' own .ico files hold
    them so)."""
    images = [packed_png(rows) if len(rows) >= 256 else dib(rows) for rows in pictures]
    out = struct.pack("<HHH", 0, 1, len(pictures))
    offset = 6 + 16 * len(pictures)
    for rows, image in zip(pictures, images, strict=True):
        size = len(rows)
        side = 0 if size >= 256 else size  # 0 says 256
        out += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(image), offset)
        offset += len(image)
    return out + b"".join(images)


def ico_path() -> Path:
    return config_dir() / ICO_NAME


def _notify_shell() -> None:
    """Tell Windows Explorer that icon files changed so cached desktop/taskbar shortcut icons refresh."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)  # SHCNE_ASSOCCHANGED, SHCNF_IDLIST
    except (AttributeError, OSError):
        pass
    try:
        import subprocess
        subprocess.Popen(["ie4uinit.exe", "-show"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        pass


def write_ico() -> Path:
    """The .ico in tabmancer's config folder, where a shortcut points (written again only when it differs, so a
    shortcut's icon is not re-read for nothing). On Windows, notifies Explorer when the file changes."""
    path = ico_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if _written(path):
        _notify_shell()
    return path


def _written(path: Path) -> bool:
    if path.is_file() and path.read_bytes() == ico():
        return False
    path.write_bytes(ico())
    return True


def refresh_icos() -> None:
    """The .ico files a shortcut of ours may point at, one of an older name too, have the head as it is now."""
    news = [path for path in config_dir().glob("tabmancer*.ico") if _written(path)]
    if news:
        _notify_shell()
