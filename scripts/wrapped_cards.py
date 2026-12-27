"""The README's tabmancer Wrapped pictures, of a made-up week (desktop/shows/demo.py): docs/wrapped-slides.png (the last
picture of each show, on one sheet), docs/wrapped-story.png (the card's tall one, for stories) and docs/wrapped-moving.gif
(a few moments of each show). Nothing of yours is read.

usage: uv run --with pillow python scripts/wrapped_cards.py
"""

from __future__ import annotations

import io
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import look, shows
from tabmancer.desktop.shows import demo, pictures
from tabmancer.wrapstory import SHOWS

DOCS = Path(__file__).resolve().parent.parent / "docs"
GAP = 16  # between the pictures on the sheet; nothing is there, so it goes with a light page and a dark one
ACROSS, WIDE = 4, 720  # in a row of the sheet, and pixels each; a last row that is not full stands in the middle
FPS, SECONDS = 12, 2.6  # of the moving picture, for each show
COLOURS = 160  # of each show in it, the same ones from its first frame to its last: nothing flickers, and it stays small
# What of a show moves in it: the scene (0: the first), and from which second of it on. A show not named: its second scene.
MOMENT = {"sky": (1, 0.0), "game": (3, 0.6), "posters": (1, 0.9), "card": (1, 0.3), "paper": (1, 0.5), "cassette": (1, 0.9), "match": (2, 2.3)}


def of(image) -> Image.Image:
    return Image.open(io.BytesIO(pictures.png(image))).convert("RGB")


def sheet(all_: dict[str, shows.Show]) -> Image.Image:
    size = WIDE, WIDE * 9 // 16
    those = [of(pictures.picture(show)).resize(size, Image.Resampling.LANCZOS) for show in all_.values()]
    rows = [those[k:k + ACROSS] for k in range(0, len(those), ACROSS)]
    most = max(map(len, rows))
    out = Image.new("RGBA", (most * (size[0] + GAP) - GAP, len(rows) * (size[1] + GAP) - GAP))
    for y, row in enumerate(rows):
        left = (most - len(row)) * (size[0] + GAP) // 2
        for x, one in enumerate(row):
            out.paste(one, (left + x * (size[0] + GAP), y * (size[1] + GAP)))
    return out


def moving(show: shows.Show, scene: int, after: float) -> list[Image.Image]:
    """A moment of a show, its frames in colours of their own."""
    scene = min(scene, len(show.stops) - 1)
    at = (show.stops[scene - 1] if scene else 0.0) + after
    frames = [of(pictures.still(show, min(at + n / FPS, show.stops[scene]), at + n / FPS, 0.5)) for n in range(round(FPS * SECONDS))]
    some = frames[::6]
    wide, tall = frames[0].size
    strip = Image.new("RGB", (wide, tall * len(some)))
    for k, frame in enumerate(some):
        strip.paste(frame, (0, k * tall))
    colours = strip.quantize(COLOURS, dither=Image.Dither.NONE)
    return [frame.quantize(palette=colours, dither=Image.Dither.NONE) for frame in frames]


def main() -> None:
    look.fonts_for_offscreen()
    app = QApplication.instance() or QApplication(["wrapped-cards"])
    _ = app
    week = demo.STORIES["week"]()
    all_ = {key: shows.made(key)(week) for key in SHOWS}
    sheet(all_).save(DOCS / "wrapped-slides.png", optimize=True)
    of(pictures.picture(all_["card"], pictures.STORY)).save(DOCS / "wrapped-story.png", optimize=True)
    frames = [frame for key, show in all_.items() for frame in moving(show, *MOMENT.get(key, (1, 0.0)))]
    frames[0].save(DOCS / "wrapped-moving.gif", save_all=True, append_images=frames[1:], duration=round(1000 / FPS), loop=0, optimize=True)
    for name in ("wrapped-slides.png", "wrapped-story.png", "wrapped-moving.gif"):
        print(f"docs/{name}: {(DOCS / name).stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
