"""The Windows setup's pictures (scripts/setup_art.py), as its installer takes them: their sizes, 24 bits and no alpha, and an
.ico of every size with the arrow on it."""

import importlib.util
import struct
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from tabmancer import bithead

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "setup_art.py"


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    spec = importlib.util.spec_from_file_location("setup_art", SCRIPT)
    art = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(art)
    folder = tmp_path_factory.mktemp("art") / "new"
    art.main(str(folder))
    return art, folder


@pytest.mark.parametrize(("name", "size"), [("side.bmp", (328, 628)), ("head.bmp", (300, 114))])
def test_a_picture_is_a_plain_24_bit_bmp_with_something_on_it(made, name, size):
    data = (made[1] / name).read_bytes()
    start, _, wide, high, _, bits, packed = struct.unpack_from("<IIiiHHI", data, 10)
    assert data[:2] == b"BM" and (wide, high) == size and (bits, packed) == (24, 0)
    assert data[start:start + 3] == bytes((0x0B, 0x09, 0x09))  # its corner: the window's ground, B G R
    assert len(set(zip(*[iter(data[start:])] * 3))) > 50


def test_the_icon_has_every_size_and_only_the_sign_is_new(made):
    art, folder = made
    data = (folder / "setup.ico").read_bytes()
    assert struct.unpack_from("<HHH", data) == (0, 1, len(bithead.ICO_SIZES))
    assert [data[6 + 16 * k] or 256 for k in range(len(bithead.ICO_SIZES))] == list(bithead.ICO_SIZES)
    for size in bithead.ICO_SIZES:
        sign, plain, signed = art.arrow(size), bithead.rgba(size), art.icon(size)
        assert all(0 <= x < size and 0 <= y < size for x, y in sign), size
        changed = {(x, y) for y in range(size) for x in range(size) if plain[y][4 * x:4 * x + 4] != signed[y][4 * x:4 * x + 4]}
        assert changed and changed <= set(sign), size
