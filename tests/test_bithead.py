"""Bit's head without Qt (bithead.py): the pixels the window's icon and the desktop shortcut's .ico share, and the
.ico itself, read back here byte by byte as Windows reads it (the window's own icon is checked in
test_desktop_icon, which also reads this .ico with Qt's reader)."""

import os
import struct
import zlib

from tabmancer import bithead

PNG_SIGN = b"\x89PNG\r\n\x1a\n"


def entries(data: bytes) -> list[tuple[int, bytes]]:
    """The .ico's images: (its size, its bytes), as its directory lists them."""
    reserved, kind, count = struct.unpack_from("<HHH", data)
    assert (reserved, kind) == (0, 1)
    found, ends = [], 6 + 16 * count
    for index in range(count):
        wide, high, colours, zero, planes, bits, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * index)
        assert wide == high and (colours, zero, planes, bits) == (0, 0, 1, 32)
        assert offset == ends  # one after another, no gap, none overlapping
        ends = offset + length
        found.append((wide or 256, data[offset:offset + length]))
    assert ends == len(data)
    return found


def read_dib(image: bytes, size: int) -> list[bytes]:
    """An icon bitmap's rows, top first, R G B A; its AND mask checked against the colours' alpha."""
    header = struct.unpack_from("<IiiHHIIiiII", image)
    assert header[:6] == (40, size, size * 2, 1, 32, 0)
    colour = image[40:40 + 4 * size * size]
    stride = (size + 31) // 32 * 4
    mask = image[40 + 4 * size * size:]
    assert len(mask) == stride * size
    rows = []
    for up in range(size):  # bottom row first
        row = colour[4 * size * up:4 * size * (up + 1)]
        bits = mask[stride * up:stride * (up + 1)]
        for x in range(size):
            clear = row[4 * x + 3] == 0
            assert bool(bits[x // 8] & (0x80 >> (x % 8))) == clear, (size, x, up)
        rows.append(b"".join(bytes((row[i + 2], row[i + 1], row[i], row[i + 3])) for i in range(0, len(row), 4)))
    return rows[::-1]


def read_png(image: bytes) -> tuple[int, list[bytes]]:
    """A PNG's size and rows (R G B A), each chunk's CRC checked; only what png() writes is read."""
    assert image.startswith(PNG_SIGN)
    at, chunks = len(PNG_SIGN), {}
    while at < len(image):
        (length,) = struct.unpack_from(">I", image, at)
        kind, data = image[at + 4:at + 8], image[at + 8:at + 8 + length]
        assert struct.unpack_from(">I", image, at + 8 + length)[0] == zlib.crc32(kind + data)
        chunks[kind] = chunks.get(kind, b"") + data
        at += 12 + length
    wide, high, depth, colour, *_ = struct.unpack(">IIBBBBB", chunks[b"IHDR"])
    assert wide == high and (depth, colour) == (8, 6) and b"IEND" in chunks
    raw = zlib.decompress(chunks[b"IDAT"])
    rows = [raw[(4 * wide + 1) * y:(4 * wide + 1) * (y + 1)] for y in range(high)]
    assert all(row[0] == 0 for row in rows)  # no filter
    return wide, [row[1:] for row in rows]


def test_the_ico_holds_each_size_drawn_for_itself_bitmaps_and_a_png_at_256():
    found = entries(bithead.ico())
    assert [size for size, _ in found] == list(bithead.ICO_SIZES)
    assert {16, 32, 48, 256} <= set(bithead.ICO_SIZES)  # lists, the desktop, Explorer's largest
    for size, image in found:
        if size >= 256:
            assert read_png(image) == (size, bithead.rgba(size))
        else:
            assert read_dib(image, size) == bithead.rgba(size), size


def test_its_pixels_are_the_heads_paints_and_clear():
    paints = {bytes((*rgb, 255)) for rgb in bithead.PAINTS.values()} | {bytes(4)}
    core = {"helmet", "shade", "rim", "visor", "eye"}
    for size in bithead.ICO_SIZES:
        rows = bithead.rgba(size)
        assert len(rows) == size and all(len(row) == 4 * size for row in rows)
        assert {row[i:i + 4] for row in rows for i in range(0, len(row), 4)} <= paints, size
        used = set(bithead.pixels(size).values())
        assert core <= used, size
        assert used & {"beacon", "beacon_hi"}, size
        assert used & {"antenna", "antenna_hi"}, size
        if size >= 48:
            assert used == set(bithead.PAINTS), size  # every paint shows on medium and large sizes


def test_a_large_head_grows_its_rim_antenna_and_visor_corners():
    """Explorer's large icons: a one-pixel rim or antenna would be a hair there."""
    for size in (128, 256):
        paint = bithead.pixels(size)
        middle_row = round(size * 0.63)
        row = [paint.get((x, middle_row), "") for x in range(size)]
        first = next(x for x, name in enumerate(row) if name)
        rim_run = 0
        while first + rim_run < size and row[first + rim_run] == "rim":
            rim_run += 1
        assert rim_run >= max(3, size // 40), (size, rim_run)
        stalk_y = round(size * 0.27)
        wide = [x for x in range(size) if paint.get((x, stalk_y)) in ("antenna", "antenna_hi")]
        assert len(wide) >= size // 32 and abs((wide[0] + wide[-1] + 1) / 2 - size / 2) <= 1, size  # centred
        visor = [at for at, name in paint.items() if name in ("visor", "visor_edge", "glint", "eye", "eye_shine")]
        left, top = min(x for x, _ in visor), min(y for _, y in visor)
        assert paint.get((left, top)) not in ("visor", "visor_edge", "glint"), size
        assert paint.get((left + 1, top)) not in ("visor", "visor_edge", "glint"), size
        assert paint.get((left, top + 1)) not in ("visor", "visor_edge", "glint"), size  # rounder
    for size in (16, 24, 32):
        paint = bithead.pixels(size)
        row = [paint.get((x, round(size * 0.63)), "") for x in range(size)]
        first = next(x for x, name in enumerate(row) if name)
        assert row[first] == "rim" and row[first + 1] != "rim" or size == 16, size


def test_the_ico_is_written_in_the_config_folder_and_only_again_when_it_differs(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    notified = []
    monkeypatch.setattr(bithead, "_notify_shell", lambda: notified.append(1))
    path = bithead.write_ico()
    assert path == tmp_path / "config" / bithead.ICO_NAME and path.read_bytes() == bithead.ico()
    assert len(notified) == 1
    os.utime(path, ns=(10**9, 10**9))
    assert bithead.write_ico() == path and path.stat().st_mtime_ns == 10**9  # the same: left as it is
    assert len(notified) == 1
    path.write_bytes(b"an older head")
    bithead.write_ico()
    assert path.read_bytes() == bithead.ico()
    assert len(notified) == 2
