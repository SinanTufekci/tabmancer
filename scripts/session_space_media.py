"""docs/session-space.webp: Canvas Space (GraphSpace itself, offscreen) for some ten seconds: two teams of mixed CLIs
in their formations (Claude Code circles, Antigravity squares, Codex hexagons) and lone sessions beside them; a
message in a team, a letter from one team to another along their arc, a member's question and your answer, and a
letter that waits at its reader's dot until it is read. Demo names only. It is all played once before it is
filmed, so the film starts as it ends.

usage: uv run --with pillow python scripts/session_space_media.py [out.webp [preview.png]]"""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer.desktop import look, signs
from tabmancer.desktop.graphspace import YOU, GraphSpace, Member, pair
from tabmancer.desktop.spacemessages import Wire

WIDTH, HEIGHT = 960, 480
HEADER_H = 34
FPS = 20
DT = 1.0 / FPS
TOTAL_SECONDS = 9.6  # whole turns of everything that breathes, so the last picture goes over into the first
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
               "Canvas Space")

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


def demo_world() -> tuple[list[Member], dict[tuple[str, str], Wire]]:
    """Two mixed-CLI demo teams and two lone sessions (demo names only), and who talked with whom."""
    members = [
        Member("shop", "lead", lead=True, state="working", cli="claude", model="opus 5.6",
               session="s-shop-lead", context=0.61, activity="Review checkout"),
        Member("shop", "api", state="working", cli="claude", model="sonnet 5.6",
               session="s-shop-api", context=0.52, activity="Edit payments.py"),
        Member("shop", "ui", state="idle", cli="agy", model="Neon (High)", session="s-shop-ui", context=0.34),
        Member("shop", "qa", state="idle", cli="codex", model="gpt-5.4", session="s-shop-qa", context=0.38),
        Member("docs-site", "lead", lead=True, state="working", cli="claude", model="sonnet 5.6",
               session="s-docs-lead", context=0.58, activity="Plan guide"),
        Member("docs-site", "writer", state="working", cli="agy", model="Neon (High)",
               session="s-docs-writer", context=0.78, activity="Edit setup.md"),
        Member("docs-site", "examples", state="idle", cli="codex", model="gpt-5.4",
               session="s-docs-ex", context=0.29),
        Member("", "web-app", state="needs", cli="claude", model="opus 5.6",
               session="s-web", project="web-app", context=0.77),
        Member("", "api-server", state="working", cli="agy", model="Neon (High)",
               session="s-api", project="api-server", context=0.54, activity="Run pytest -q"),
    ]
    just, today = time.time() - 60, time.time() - 5 * 3600
    links = {pair(a, b): Wire(kind, count, at, a) for a, b, kind, count, at in (
        ("shop/lead", "shop/api", "lead", 14, just),
        ("shop/lead", "shop/ui", "lead", 6, today),
        ("shop/lead", "shop/qa", "lead", 3, today),
        ("shop/api", "shop/ui", "bus", 5, just),
        ("docs-site/lead", "docs-site/writer", "lead", 9, just),
        ("docs-site/writer", "docs-site/examples", "bus", 2, just),
        ("docs-site/lead", "docs-site/examples", "lead", 3, today),
        ("shop/api", "docs-site/lead", "cross", 4, just),
        (YOU, "shop/qa", "you", 2, just),
        ("/s-web", YOU, "you", 1, just),
    )}
    return members, links


# Where each lives: the teams side by side, so the picture is filled.
HOMES = {"team:shop": (-209, 0), "team:docs-site": (209, 0), "project:web-app": (0, 122),
         "project:api-server": (0, -146)}

# What happens, by the second: a message, a member's state (and its question), the mail that waits; the words over it.
EVENTS: list[tuple[float, str, tuple]] = [
    (0.3, "send", ("shop/lead", "shop/api")),
    (1.1, "send", ("shop/api", "shop/ui")),
    (2.1, "send", ("shop/api", "docs-site/lead")),
    (3.9, "state", ("shop/qa", "asks", "Auth method?")),
    (5.4, "send", (YOU, "shop/qa")),
    (6.4, "state", ("shop/qa", "working")),
    (6.7, "send", ("docs-site/writer", "docs-site/examples")),
    (7.6, "mail", ({"docs-site/examples": 1},)),
    (8.6, "mail", ({},)),
    (8.6, "state", ("docs-site/examples", "working")),
    (8.9, "state", ("shop/qa", "idle")),
    (9.2, "state", ("docs-site/examples", "idle")),
]
CAPTIONS = [(0.0, "In a team, a message flies along the link"), (2.0, "To another team, it is a letter along their arc"),
            (3.8, "A session asks you..."), (5.3, "...and your answer goes to it"),
            (6.6, "Not read yet: a small letter waits at the dot..."), (8.6, "...until its member reads it")]


def play(space: GraphSpace, clock: list[float], members: list[Member], links: dict[tuple[str, str], Wire]) -> Iterator[float]:
    """All of EVENTS once, a frame at a time: each frame's moment."""
    due = list(EVENTS)
    now = {m.key: m for m in members}

    def state(key: str, state: str, asks: str = "") -> None:
        now[key] = replace(now[key], state=state, asks=asks)
        space.set_members(list(now.values()), links, teams_known=2)

    for frame in range(TOTAL_FRAMES):
        at = frame * DT
        while due and due[0][0] <= at + 1e-9:
            _, kind, args = due.pop(0)
            {"send": space.send, "state": state, "mail": space.set_mail}[kind](*args)
        clock[0] += DT
        space.on_frame()
        space.frames.stop()
        space.breaths.stop()
        yield at


def main(out_path: str | Path, preview_path: str | Path | None = None) -> None:
    look.fonts_for_offscreen()
    _app = QApplication.instance() or QApplication(["session-space-media"])

    signs.TURN = 360 * 6 / TOTAL_SECONDS  # the working arc's own turn does not fit the film: a little slower here
    clock = [10.0]
    space = GraphSpace(now=lambda: clock[0])
    space.set_canvas_mode(True)
    space.set_motion("full")
    space.resize(WIDTH - 10, HEIGHT - HEADER_H - 12)
    space.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    space.show()  # a space out of sight starts no flight of yours
    members, links = demo_world()
    space.set_homes({key: {"x": x, "y": y, "order": [], "made": "", "seen": f"{date.today()}"}
                     for key, (x, y) in HOMES.items()})
    space.set_members(members, links, teams_known=2)
    space.settle()
    space.snap_still()
    space.cache = None

    for _ in play(space, clock, members, links):  # once unseen: the film starts as it ends
        pass
    frames = [grab_frame(space, next(words for since, words in reversed(CAPTIONS) if since <= at))
              for at in play(space, clock, members, links)]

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
        picks = [14, 58, 96, 116]  # a message, a letter between teams, a question, your answer on its way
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
