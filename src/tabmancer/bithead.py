"""Bit's head, tabmancer's icon, as pixels and as an .ico file, with no Qt: the window draws its icon
from these pixels (desktop/icon.py) and the desktop shortcut shows the .ico (shortcuts), so the two
are one picture. Each size is drawn for itself, hard edges, never scaled: Bit's rounded squircle
helmet with side ear pods and a dark outer rim (it holds on a light background as on a dark one),
curved three-tone shading with a crown highlight, a metallic antenna stalk topped by a round
highlighted orange beacon, and a dark glass visor with diagonal glint and two rounded pill eyes."""

from __future__ import annotations

import ctypes
import functools
import math
import struct
import sys
import zlib
from pathlib import Path

from . import bitart
from .config import config_dir

APP_ID = "Tabmancer.Desktop"  # the taskbar's name for the app, as Windows' AppUserModelID wants it: Company.Product
RIM: bitart.Colour = (24, 28, 34)          # dark outer outline: holds on both light and dark trays/desktops
CROWN: bitart.Colour = (253, 254, 255)     # bright top helmet rim light
ANTENNA: bitart.Colour = (154, 163, 173)   # metallic grey antenna stalk (shaded side)
ANTENNA_HI: bitart.Colour = (192, 200, 212)  # metallic grey antenna stalk (lit side)
BEACON_HI: bitart.Colour = (244, 144, 100)   # lit upper beacon tone
BEACON_SHINE: bitart.Colour = (255, 234, 214)  # crisp beacon specular dot
BEACON_RIM: bitart.Colour = (176, 86, 56)      # rich warm lower beacon edge
GLINT: bitart.Colour = (46, 58, 74)        # diagonal glass reflection on visor
EYE: bitart.Colour = (220, 244, 255)       # friendly cyan-white rounded pill eyes
EYE_SHINE: bitart.Colour = (255, 255, 255)  # crisp eye catchlight dot
EAR_HI: bitart.Colour = (210, 217, 226)    # ear pod outer ring
EAR_SHADE: bitart.Colour = (180, 189, 201)  # ear pod recessed center

PAINTS: dict[str, bitart.Colour] = {
    "crown": CROWN,
    "helmet": bitart.HELMET,
    "mid": bitart.HELMET_MID,
    "shade": bitart.HELMET_SHADE,
    "ear": EAR_HI,
    "ear_shade": EAR_SHADE,
    "rim": RIM,
    "visor": bitart.VISOR,
    "visor_edge": bitart.VISOR_EDGE,
    "glint": GLINT,
    "eye": EYE,
    "eye_shine": EYE_SHINE,
    "antenna": ANTENNA,
    "antenna_hi": ANTENNA_HI,
    "beacon": bitart.ACCENT,
    "beacon_hi": BEACON_HI,
    "beacon_shine": BEACON_SHINE,
    "beacon_rim": BEACON_RIM,
}
SIDES = ((1, 0), (-1, 0), (0, 1), (0, -1))
# The .ico's sizes: the desktop at 100 to 200 % (32 to 64), the taskbar and lists (16 to 40), Explorer's large
# and extra large icons (128, 256; 256 kept as PNG, as Windows wants it there).
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
# Versioned filename busts Windows Explorer's persistent per-path iconcache_*.db when the art changes.
ICO_NAME = "tabmancer-v2.ico"


def _rrect(x: float, y: float, cx: float, cy: float, hx: float, hy: float, r: float) -> float:
    qx, qy = abs(x - cx) - hx + r, abs(y - cy) - hy + r
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r


def _circle(x: float, y: float, cx: float, cy: float, r: float) -> float:
    return math.hypot(x - cx, y - cy) - r


def _seg(x: float, y: float, ax: float, ay: float, bx: float, by: float, r: float) -> float:
    px, py, vx, vy = x - ax, y - ay, bx - ax, by - ay
    h = max(0.0, min(1.0, (px * vx + py * vy) / (vx * vx + vy * vy or 1.0)))
    return math.hypot(px - vx * h, py - vy * h) - r


def _sample(u: float, v: float, size: int) -> str:
    """Paint name at normalized coords u, v in [0, 1] for Bit's on-model head, or '' where clear."""
    rim_w = max(0.032, 1.15 / size)

    # 1. Round highlighted orange beacon
    db = _circle(u, v, 0.5, 0.125, 0.092)
    if db <= rim_w * 0.75:
        if db > 0:
            return "rim"
        if _circle(u, v, 0.465, 0.095, 0.028) <= 0:
            return "beacon_shine"
        if db > -0.022 and v > 0.11:
            return "beacon_rim"
        return "beacon_hi" if v < 0.125 else "beacon"

    # 2. Metallic antenna stalk (keep at least 1 crisp metallic pixel wide on tiny tray icons)
    stalk_r = max(0.026, 0.55 / size)
    ds = _seg(u, v, 0.5, 0.195, 0.5, 0.32, stalk_r)
    if ds <= rim_w * 0.65:
        if ds > 0:
            return "rim"
        return "antenna_hi" if u < 0.5 else "antenna"

    # 3. Rounded squircle helmet + side ear pods
    dh = _rrect(u, v, 0.5, 0.625, 0.375, 0.295, 0.145)
    de_l = _circle(u, v, 0.11, 0.63, 0.072)
    de_r = _circle(u, v, 0.89, 0.63, 0.072)
    du = min(dh, de_l, de_r)
    if du <= rim_w:
        if du > 0:
            return "rim"

        # Curved dark glass visor
        dv = _rrect(u, v, 0.5, 0.635, 0.265, 0.175, 0.098)
        if dv <= 0:
            eye_l = _rrect(u, v, 0.395, 0.635, 0.055, 0.078, 0.036)
            eye_r = _rrect(u, v, 0.605, 0.635, 0.055, 0.078, 0.036)
            if min(eye_l, eye_r) <= 0:
                if size >= 32 and (
                    _circle(u, v, 0.38, 0.595, 0.018) <= 0 or _circle(u, v, 0.59, 0.595, 0.018) <= 0
                ):
                    return "eye_shine"
                return "eye"
            if size >= 24:
                glint = (u - 0.28) + (v - 0.48) * 0.9
                if 0.0 <= glint <= 0.055 and v < 0.59:
                    return "glint"
                if dv > -0.022 and v < 0.62:
                    return "visor_edge"
            return "visor"

        # Ear pods
        if dh > 0:
            ear_c = de_l if u < 0.5 else de_r
            return "ear_shade" if ear_c < -0.028 else "ear"

        # Helmet 3-tone curved shading + bright top crown highlight
        if dh > -0.026 and v < 0.47:
            return "crown"
        curve = (v - 0.33) / 0.59 + ((u - 0.5) ** 2) * 0.45
        if curve > 0.74:
            return "shade"
        if curve > 0.48:
            return "mid"
        return "helmet"

    return ""


@functools.cache
def pixels(size: int) -> dict[tuple[int, int], str]:
    """Bit's head drawn for this size: each painted pixel (x, y) by its paint's name (PAINTS); the rest clear."""
    drawn: dict[tuple[int, int], str] = {}
    for y in range(size):
        v = (y + 0.5) / size
        for x in range(size):
            paint = _sample((x + 0.5) / size, v, size)
            if paint:
                drawn[x, y] = paint

    # Guarantee no light helmet/ear pixel ever touches clear background even on tiny tray sizes (16/20 px).
    shell = ("crown", "helmet", "mid", "shade", "ear", "ear_shade")
    to_rim = [
        (x, y) for (x, y), name in drawn.items()
        if name in shell and any((x + dx, y + dy) not in drawn for dx, dy in SIDES)
    ]
    for at in to_rim:
        drawn[at] = "rim"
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
    made = ico()
    if not path.is_file() or path.read_bytes() != made:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(made)
        _notify_shell()
    return path
