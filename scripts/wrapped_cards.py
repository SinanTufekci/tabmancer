"""The README's Claude Code Wrapped pictures, from the demo's made-up week: docs/wrapped.png (the
wide card that sums it up), docs/wrapped-story.png (the same as a story), docs/wrapped-slides.png
(every slide, wide, on one sheet) and docs/wrapped-moving.gif (the tokens slide counting up, as g
saves it). Rendered with the Option A desktop Hi-Res renderer (desktop/wrappedart.py). Nothing of
yours is read: the demo writes its own home in a temp folder, and four of its sessions are noted as
brought back, as the dashboard notes them.

usage: uv run --with pillow python scripts/wrapped_cards.py
"""

from __future__ import annotations

import io
import os
import shutil
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtWidgets import QApplication

from tabmancer import demo, history, wrapped
from tabmancer.desktop import look, wrappedart
from tabmancer.sessions import find_sessions

DOCS = Path(__file__).resolve().parent.parent / "docs"
ACCENT = (217, 119, 87)  # the default theme's orange
SHEET_BG = (10, 11, 15)  # Option A obsidian ground
GAP = 18  # between the slides on the sheet


def sheet(week: wrapped.Week) -> Image.Image:
    """All Wrapped slides, wide, four a row, crisp 24-bit RGB PNG (no 256-colour gradient banding)."""
    slides = [
        Image.open(io.BytesIO(wrappedart.png_bytes(
            wrappedart.render_image(week, ACCENT, "wide", slide, scale=2.0 / 3.0)
        ))).convert("RGB")
        for slide in wrapped.SLIDES
    ]
    cols = 4 if len(slides) > 6 else 3
    rows = (len(slides) + cols - 1) // cols
    w, h = slides[0].size
    out = Image.new("RGB", (cols * w + (cols - 1) * GAP, rows * h + (rows - 1) * GAP), SHEET_BG)
    for k, slide in enumerate(slides):
        out.paste(slide, ((k % cols) * (w + GAP), (k // cols) * (h + GAP)))
    return out


def main() -> None:
    look.fonts_for_offscreen()
    app = QApplication.instance() or QApplication(["wrapped-cards"])
    _ = app
    home = Path(tempfile.mkdtemp(prefix="tabmancer-cards-"))
    try:
        demo.prepare(home)
        listed = find_sessions(14, include_all=True, quick=True)
        wrapped.note_opened([(s.session_id, "auto" if n % 2 else "resume") for n, s in enumerate(listed[:4])])
        week = wrapped.week(history.collect(14), {s.session_id: s for s in listed})
        for shape, name in (("wide", "wrapped.png"), ("story", "wrapped-story.png")):
            (DOCS / name).write_bytes(wrappedart.draw_canvas(week, ACCENT, shape=shape).png())
            print(f"docs/{name}")
        sheet(week).save(DOCS / "wrapped-slides.png", optimize=True)
        print("docs/wrapped-slides.png")
        (DOCS / "wrapped-moving.gif").write_bytes(wrappedart.moving(week, ACCENT, "wide", "tokens"))
        print("docs/wrapped-moving.gif")
        print(wrapped.words(week))
    finally:
        shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    main()
