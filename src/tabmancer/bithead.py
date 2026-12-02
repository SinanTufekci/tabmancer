"""Bit's head, tabmancer's icon (Sinan's pick, 2026-11-30), as pixels and as an .ico file, with no Qt: the window
draws its icon from these pixels (desktop/icon.py) and the desktop shortcut shows the .ico (shortcuts), so the two
are one picture. Each size is drawn for itself, hard edges, never scaled: the white helmet with a dark rim (it holds
on a light background as on a dark one), the grey antenna with the orange beacon on top, the dark visor and its two
eyes, the helmet shaded at its foot. Past 64 pixels (Explorer's large icons) the rim, the antenna and the visor's
corners grow with the head; up to 64 they are a pixel or two, as the tray has them."""

from __future__ import annotations

import functools
import struct
import zlib
from pathlib import Path

from . import bitart
from .config import config_dir

APP_ID = "Tabmancer.Desktop"  # the taskbar's name for the app, as Windows' AppUserModelID wants it: Company.Product
RIM: bitart.Colour = (27, 31, 36)  # dark: the white head holds on a light tray
ANTENNA: bitart.Colour = (154, 163, 173)  # grey: seen on dark and light
PAINTS = {"helmet": bitart.HELMET, "shade": bitart.HELMET_SHADE, "rim": RIM, "visor": bitart.VISOR,
          "eye": bitart.EYE, "antenna": ANTENNA, "beacon": bitart.ACCENT}
SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
# The .ico's sizes: the desktop at 100 to 200 % (32 to 64), the taskbar and lists (16 to 40), Explorer's large
# and extra large icons (128, 256; 256 kept as PNG, as Windows wants it there).
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
ICO_NAME = "tabmancer.ico"


def pixels(size: int) -> dict[tuple[int, int], str]:
    """Bit's head drawn for this size: each painted pixel (x, y) by its paint's name (PAINTS); the rest clear."""
    drawn: dict[tuple[int, int], str] = {}
    bulb = max(2, round(size * 0.12))  # the beacon, square
    stalk = max(1, round(size * 0.06))
    top = bulb + stalk  # where the helmet starts
    cx, cy, rx, ry = size / 2, top + (size - top) / 2, size / 2, (size - top) / 2
    helmet = {(x, y) for y in range(top, size) for x in range(size)
              if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1.0}
    low = top + (size - top) * 0.78  # the shaded band at its foot
    thick = max(1, size // 48)  # the rim: a pixel up to 95, then thicker with the head
    for x, y in helmet:
        rim = any((x + dx * k, y + dy * k) not in helmet for dx, dy in SIDES for k in range(1, thick + 1))
        drawn[x, y] = "rim" if rim else "shade" if y >= low else "helmet"
    middle = size // 2
    wide = 1 if size < 24 else max(2, size // 32)  # the antenna: one pixel below 24, two up to 95, then wider
    for y in range(bulb, top):
        for x in range(middle - max(1, wide // 2), middle - max(1, wide // 2) + wide):
            drawn[x, y] = "antenna"
    for y in range(bulb):
        for x in range(middle - bulb // 2 - bulb % 2, middle + bulb // 2):
            drawn[x, y] = "beacon"
    left, right = round(size * 0.2), size - round(size * 0.2)
    visor_top, visor_foot = top + round((size - top) * 0.28), top + round((size - top) * 0.74)
    corner = 0 if size < 20 else max(1, size // 64)  # the visor's round corners: a pixel cut up to 127
    for y in range(visor_top, visor_foot):
        for x in range(left, right):
            dx, dy = min(x - left, right - 1 - x), min(y - visor_top, visor_foot - 1 - y)  # in from its sides
            if not (dx < corner and dy < corner and (corner - dx - 0.5) ** 2 + (corner - dy - 0.5) ** 2
                    > (corner - 0.5) ** 2):
                drawn[x, y] = "visor"
    eye_w, eye_h = max(2, round(size * 0.1)), max(2, round((visor_foot - visor_top) * 0.55))
    gap = max(2, round(size * 0.12))
    eye_top = visor_top + (visor_foot - visor_top - eye_h) // 2
    for eye_left in (middle + (-gap) // 2 - eye_w, middle + gap // 2):
        for y in range(eye_top, eye_top + eye_h):
            for x in range(eye_left, eye_left + eye_w):
                drawn[x, y] = "eye"
    return drawn


def rgba(size: int) -> list[bytes]:
    """The head's rows, top first, each pixel R G B A (clear: 0 0 0 0)."""
    drawn = pixels(size)
    clear = bytes(4)
    return [b"".join(bytes((*PAINTS[drawn[x, y]], 255)) if (x, y) in drawn else clear for x in range(size))
            for y in range(size)]


def png(size: int) -> bytes:
    """The head at this size as a PNG (8-bit RGBA, no filter)."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\0" + row for row in rgba(size))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def dib(size: int) -> bytes:
    """The head at this size as an icon's bitmap: a BITMAPINFOHEADER of twice its height, its pixels B G R A from
    the bottom row up, then the AND mask (a bit set where it is clear, each row padded to 32 bits)."""
    rows = rgba(size)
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
    """An .ico of the head at each size: bitmaps below 256, a PNG at 256 (Windows' own .ico files hold them so)."""
    images = [png(size) if size >= 256 else dib(size) for size in sizes]
    out = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    for size, image in zip(sizes, images, strict=True):
        side = 0 if size >= 256 else size  # 0 says 256
        out += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(image), offset)
        offset += len(image)
    return out + b"".join(images)


def ico_path() -> Path:
    return config_dir() / ICO_NAME


def write_ico() -> Path:
    """The .ico in tabmancer's config folder, where a shortcut points (written again only when it differs, so a
    shortcut's icon is not re-read for nothing)."""
    path = ico_path()
    made = ico()
    if not path.is_file() or path.read_bytes() != made:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(made)
    return path
