"""docs/session-space.webp: animated capture of the live 0.3.0 Canvas Space (GraphSpace)
showing mixed-CLI teams (Claude Code circles, Antigravity rounded squares, Codex hexagons) alongside
lone sessions over the spatial dot grid: N5 bioluminescent auras, non-red horizontal context bars,
distinct straight lead spokes vs outward-curved dashed peer arcs, T8-B micro-comet particle rivers,
M3-B luminous stardust user-sent messages with curling nebula mist, live tool activity traces, and
smooth camera focus-in/out across teams in a seamless loop.

usage: uv run --with pillow python scripts/session_space_media.py [out.webp]"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer.desktop import look
from tabmancer.desktop.graphspace import YOU, GraphSpace, Member, pair

WIDTH, HEIGHT = 960, 480
HEADER_H = 34
FPS = 20
DT = 1.0 / FPS
TOTAL_SECONDS = 10.0
TOTAL_FRAMES = round(TOTAL_SECONDS * FPS)


def grab_frame(space: GraphSpace, caption: str) -> Image.Image:
    """Render the live GraphSpace widget inside a crisp Look 2 panel frame with a live stage header."""
    img = QImage(WIDTH, HEIGHT, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(look.GROUND))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    # Outer Look 2 card border
    card_rect = QRect(4, 4, WIDTH - 8, HEIGHT - 8)
    p.setPen(QPen(QColor(255, 255, 255, 22), 1.0))
    p.setBrush(QColor(look.CARD))
    p.drawRoundedRect(card_rect, 8, 8)

    # Panel title strip
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#19191d"))
    p.drawRoundedRect(QRect(5, 5, WIDTH - 10, HEADER_H), 7, 7)
    p.fillRect(QRect(5, HEADER_H - 4, WIDTH - 10, 9), QColor("#19191d"))
    p.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
    p.drawLine(5, HEADER_H + 5, WIDTH - 5, HEADER_H + 5)

    # Title + status caption
    f_title = QFont(look.ui_font(9.5, bold=True))
    p.setFont(f_title)
    p.setPen(QColor(look.TEXT))
    p.drawText(QRect(18, 6, 240, HEADER_H), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
               "CANVAS SPACE · LIVE GRAPH")

    f_sub = QFont(look.font(9.0))
    p.setFont(f_sub)
    p.setPen(QColor(look.MUTED))
    p.drawText(QRect(230, 6, WIDTH - 250, HEADER_H), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight),
               caption)

    # Render live GraphSpace into the card body
    space.render(p, QPoint(5, HEADER_H + 6), QRegion(), QWidget.RenderFlag.DrawChildren)
    p.end()

    rgba = img.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = bytes(rgba.constBits())
    return Image.frombuffer("RGBA", (WIDTH, HEIGHT), raw, "raw", "RGBA", rgba.bytesPerLine(), 1).convert("RGB")


def demo_world() -> tuple[list[Member], dict[tuple[str, str], tuple[str, int]]]:
    """Two mixed-CLI demo teams + three lone sessions (demo names only)."""
    members = [
        # Team 1: shop (Claude Code + Antigravity + Codex)
        Member("shop", "lead", lead=True, state="working", cli="claude", model="opus 5.5",
               session="s-shop-lead", context=0.81, activity="Review checkout API"),
        Member("shop", "api", state="working", cli="claude", model="sonnet 5.5",
               session="s-shop-api", context=0.52, activity="Edit src/payments.py"),
        Member("shop", "ui", state="idle", cli="agy", model="Neon (High)",
               session="s-shop-ui", context=0.64),
        Member("shop", "qa", state="needs", cli="codex", model="gpt-5.4",
               session="s-shop-qa", context=0.38),
        # Team 2: docs-site (Claude Code + Antigravity + Codex)
        Member("docs-site", "lead", lead=True, state="working", cli="claude", model="sonnet 5.5",
               session="s-docs-lead", context=0.58, activity="Plan guide"),
        Member("docs-site", "writer", state="working", cli="agy", model="Neon (High)",
               session="s-docs-writer", context=0.88, activity="Edit docs/setup.md"),
        Member("docs-site", "examples", state="idle", cli="codex", model="gpt-5.4-mini",
               session="s-docs-ex", context=0.29),
        # Lone open sessions
        Member("", "web-app", state="needs", cli="claude", model="opus 5.5",
               session="s-web", project="web-app", context=0.77),
        Member("", "api-server", state="working", cli="agy", model="Neon (High)",
               session="s-api", project="api-server", context=0.54, activity="Run pytest -q"),
        Member("", "pcb-router", state="idle", cli="codex", model="gpt-5.4",
               session="s-pcb", project="pcb-router", context=0.22),
    ]
    links = {
        pair("shop/lead", "shop/api"): ("lead", 6),
        pair("shop/lead", "shop/ui"): ("lead", 4),
        pair("shop/lead", "shop/qa"): ("lead", 3),
        pair("shop/api", "shop/ui"): ("bus", 5),
        pair("shop/api", "shop/qa"): ("bus", 2),
        pair("shop/lead", YOU): ("you", 3),
        pair("docs-site/lead", "docs-site/writer"): ("lead", 4),
        pair("docs-site/lead", "docs-site/examples"): ("lead", 3),
        pair("docs-site/writer", "docs-site/examples"): ("bus", 2),
        pair("docs-site/lead", YOU): ("you", 2),
        pair("/s-web", YOU): ("you", 1),
        pair("/s-api", YOU): ("you", 1),
        pair("/s-pcb", YOU): ("you", 1),
    }
    return members, links


def main(out_path: str | Path, preview_path: str | Path | None = None) -> None:
    look.fonts_for_offscreen()
    _app = QApplication.instance() or QApplication(["session-space-media"])

    clock_t = [10.0]
    space = GraphSpace(now=lambda: clock_t[0])
    space.set_canvas_mode(True)
    space.set_motion("full")
    space.resize(WIDTH - 10, HEIGHT - HEADER_H - 12)
    space.frames.stop()
    space.breaths.stop()

    members, links = demo_world()
    space.set_members(members, links, teams_known=2)
    space.settle()
    space.snap_still()
    space.cache = None

    # Scheduled events keyed by frame index (0 .. TOTAL_FRAMES - 1)
    events: dict[int, list[tuple[str, ...]]] = {
        # Overview: M3-B user prompt shot + T8-B particle rivers across both teams
        4: [("send", YOU, "shop/lead"), ("send", "docs-site/lead", "docs-site/writer")],
        18: [("send", "shop/lead", "shop/api"), ("send", "shop/api", "shop/ui")],
        34: [("send", YOU, "/s-api"), ("send", "docs-site/writer", "docs-site/examples")],
        # Zoom onto shop team
        54: [("focus", "shop")],
        64: [("send", "shop/lead", "shop/api")],
        76: [("state", "shop/ui", "working"), ("send", "shop/api", "shop/ui")],
        90: [("state", "shop/qa", "working"), ("send", "shop/api", "shop/qa")],
        106: [("send", "shop/ui", "shop/lead"), ("send", "shop/qa", "shop/lead")],
        # Glide to docs-site team
        124: [("focus", "docs-site")],
        132: [("state", "docs-site/examples", "working"), ("send", "docs-site/lead", "docs-site/writer")],
        144: [("send", "docs-site/writer", "docs-site/examples")],
        154: [("send", "docs-site/examples", "docs-site/lead")],
        # Ease back out to full Canvas Space for a seamless loop
        164: [("fit",)],
        174: [("state", "shop/qa", "needs"), ("state", "shop/ui", "idle"), ("state", "docs-site/examples", "idle")],
        180: [("send", YOU, "/s-web"), ("send", "shop/lead", "shop/qa")],
    }

    frames: list[Image.Image] = []
    for fi in range(TOTAL_FRAMES):
        for ev in events.get(fi, ()):
            kind = ev[0]
            if kind == "send":
                space.send(ev[1], ev[2])
            elif kind == "focus":
                space.focus(ev[1])
            elif kind == "fit":
                space.fit()
            elif kind == "state":
                space.set_state(ev[1], ev[2])

        clock_t[0] += DT
        space.on_frame()
        space.frames.stop()
        space.breaths.stop()

        if space.focused == "shop":
            cap = "focused: shop  ·  lead spokes · dashed peer bus · comet rivers"
        elif space.focused == "docs-site":
            cap = "focused: docs-site  ·  Claude · Antigravity · Codex"
        else:
            cap = "bioluminescent nodes · context bars · stardust user prompts"
        frames.append(grab_frame(space, cap))

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        out,
        save_all=True,
        append_images=frames[1:],
        duration=round(1000 / FPS),
        loop=0,
        quality=78,
        method=4,
    )
    print(f"wrote {out} ({out.stat().st_size // 1024} KB, {len(frames)} frames, {TOTAL_SECONDS:.1f}s)")

    if preview_path is not None:
        picks = [14, 78, 138, 184]
        tw, th = WIDTH // 2, HEIGHT // 2
        sheet = Image.new("RGB", (tw * 2, th * 2), (10, 11, 14))
        draw = ImageDraw.Draw(sheet)
        for idx, fi in enumerate(picks):
            thumb = frames[fi].resize((tw, th), Image.Resampling.LANCZOS)
            ox, oy = (idx % 2) * tw, (idx // 2) * th
            sheet.paste(thumb, (ox, oy))
            draw.rectangle((ox, oy, ox + tw - 1, oy + th - 1), outline=(60, 65, 76))
        sheet.save(preview_path)
        print(f"saved preview {preview_path}")


if __name__ == "__main__":
    dst = sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "docs" / "session-space.webp"
    prev = sys.argv[2] if len(sys.argv) > 2 else None
    main(dst, prev)
