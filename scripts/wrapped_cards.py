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
GROUND = (9, 10, 13)
GAP = 16  # between the pictures on the sheet
FPS, SECONDS = 12, 3.2  # of the moving picture, for each show
MOMENT = {"sky": 1, "game": 4, "posters": 1, "card": 1, "cassette": 1}  # the scene of each show that moves in it


def of(image) -> Image.Image:
    return Image.open(io.BytesIO(pictures.png(image))).convert("RGB")


def sheet(all_: dict[str, shows.Show]) -> Image.Image:
    four = [of(pictures.picture(show)).resize((960, 540), Image.Resampling.LANCZOS) for show in all_.values()]
    out = Image.new("RGB", (960 * 2 + GAP, 540 * 2 + GAP), GROUND)
    for k, one in enumerate(four):
        out.paste(one, (k % 2 * (960 + GAP), k // 2 * (540 + GAP)))
    return out


def moving(all_: dict[str, shows.Show]) -> list[Image.Image]:
    frames = []
    for key, show in all_.items():
        k = min(MOMENT[key], len(show.stops) - 1)
        at = show.stops[k - 1] if k else 0.0
        for n in range(round(FPS * SECONDS)):
            frames.append(of(pictures.still(show, min(at + n / FPS, show.stops[k]), at + n / FPS, 0.5)))
    return frames


def main() -> None:
    look.fonts_for_offscreen()
    app = QApplication.instance() or QApplication(["wrapped-cards"])
    _ = app
    week = demo.STORIES["week"]()
    all_ = {key: shows.made(key)(week) for key in SHOWS}
    sheet(all_).save(DOCS / "wrapped-slides.png", optimize=True)
    of(pictures.picture(all_["card"], pictures.STORY)).save(DOCS / "wrapped-story.png", optimize=True)
    frames = [frame.quantize(128, dither=Image.Dither.NONE) for frame in moving(all_)]
    frames[0].save(DOCS / "wrapped-moving.gif", save_all=True, append_images=frames[1:], duration=round(1000 / FPS), loop=0, optimize=True)
    for name in ("wrapped-slides.png", "wrapped-story.png", "wrapped-moving.gif"):
        print(f"docs/{name}: {(DOCS / name).stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
