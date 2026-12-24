"""The README's pictures from the real Qt window, offscreen, over the made-up world of `tabmancer --demo`
(frame.made_up_world: its own home, folder removed afterwards): nothing of the machine's own is read, so no
real name, email, project or session can get into a picture. Framing B: each still is cropped to what it
shows; demo.webp is the whole window, scene after scene, with what each key did written beneath.

usage: python scripts/window_media.py <out dir> [--scale 1|2] [--only picker,team,...] [--size 1500x900]
Needs the desktop extra and pillow (uv run --with pillow --extra desktop python scripts/window_media.py out).
Windows' own fonts are found through QT_QPA_FONTDIR (look.fonts_for_offscreen); the clock is the real one
(the demo's times are relative to now), so the day names in the pictures change with the day.
It never touches a running dashboard: the window is built with start=False over the demo's own home, which
points TABMANCER_CONFIG_DIR and the rest at it and puts them back.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from dataclasses import replace
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ARGS = argparse.ArgumentParser()
ARGS.add_argument("out", type=Path)
ARGS.add_argument("--scale", type=int, default=2, help="device pixels to a pixel (2: sharp on a hi-dpi README)")
ARGS.add_argument("--only", default="", help="comma list of scene names; default all")
ARGS.add_argument("--size", default="1500x900")
OPTS = ARGS.parse_args()
os.environ.setdefault("QT_SCALE_FACTOR", str(OPTS.scale))

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPoint, QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import commands, usage
from tabmancer.desktop import frame, look, main
from tabmancer.desktop.graphspace import YOU

look.fonts_for_offscreen()
APP = QApplication.instance() or QApplication(["tabmancer-media"])
OUT = OPTS.out
OUT.mkdir(parents=True, exist_ok=True)
WIDTH, HEIGHT = (int(part) for part in OPTS.size.split("x"))
ACCENT = (217, 119, 87)
STRIP = 56  # under a frame of the moving picture: what the key did, in words
CAPTION = (ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 24) if sys.platform == "win32"
           else ImageFont.load_default())
FRAMES: list[tuple[Image.Image, str]] = []  # the moving picture's frames, in order


def settle(seconds: float = 0.6) -> None:
    """Events for a while: reads come back, the cards count up, a picture that moves has moved."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        APP.processEvents()
        time.sleep(0.02)


def read(shown) -> None:
    shown.poll()
    end = time.monotonic() + 30
    while shown.waiting and time.monotonic() < end:
        APP.processEvents()
        time.sleep(0.02)
    settle(1.2)


def key(shown, name: str) -> None:
    QTest.keySequence(shown, main.sequences(name)[0])
    settle(0.4)


def grab(widget: QWidget, rect: QRect | None = None) -> Image.Image:
    """The widget as it paints, optionally cropped to rect (in its own coordinates), as a PIL image."""
    picture = widget.grab(rect) if rect is not None else widget.grab()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    picture.toImage().save(buffer, "PNG")
    return Image.open(BytesIO(bytes(data))).convert("RGB")


def region(window: QWidget, *widgets: QWidget, pad: int = 10) -> QRect:
    """The window's rectangle around the widgets (framing B: a still shows what it is about)."""
    box = QRect()
    for widget in widgets:
        box = box.united(QRect(widget.mapTo(window, QPoint(0, 0)), widget.size()))
    return box.adjusted(-pad, -pad, pad, pad).intersected(window.rect())


def table_rows_bottom(shown) -> int:
    """Where the last row of the table ends, in the window's coordinates (the live view's rows end well above
    the panel's bottom: a picture of it is cropped there)."""
    table = shown.table
    bottom = 0
    for y in range(table.viewport().height() - 1, 0, -4):
        if table.indexAt(QPoint(24, y)).isValid():
            bottom = y
            break
    return table.viewport().mapTo(shown, QPoint(0, bottom)).y()


def bit_on(shown, floor: str, along: float) -> None:
    """Bit still on a head (its whole self in the crop), not mid-move."""
    pet = shown.pet
    pet.life.put_on(floor, along)
    pet.place()
    pet.draw()
    pet.pause()
    shown.rest_put_away = True
    pet.hush()  # no half bubble above the crop
    settle(0.2)


def still(name: str, picture: Image.Image) -> None:
    picture.save(OUT / f"{name}.png", optimize=True)
    print("wrote", OUT / f"{name}.png", picture.size)


def frame_of(picture: Image.Image, caption: str) -> None:
    FRAMES.append((picture, caption))


# --- the scenes: each gets the window, shoots what it is about, leaves the window as it found it ----------

def scene_canvas(shown) -> None:
    """Full-window 0.3.0 Infinite Canvas Space hero over the demo world (with unified Claude + Antigravity bars)."""
    shown.apply_workspace("canvas", save=False)
    shown.canvas_scope_changed(True)  # All nodes: live bioluminescent constellation + closed history
    # Add a synthetic demo Antigravity quota bar alongside Claude's so the top bar shows the unified 8-cell format
    now = datetime.now()
    agy_limits = [
        usage.Limit("Antigravity 5h", 18, now + timedelta(hours=3, minutes=40), "3h40m"),
        usage.Limit("Antigravity week", 26, now + timedelta(days=5), "5d"),
    ]
    if shown.snap is not None:
        shown.take(
            shown.store,
            replace(shown.snap, agy_bar={"limits": agy_limits, "parts": [], "all_out": None, "said": ""}),
            False,
            "",
        )
    space = shown.teams.space
    space.set_motion("full")
    space.settle()
    space.fit()
    space.snap_still()
    # Keep Bit standing cleanly on the bottom action bar without covering nodes
    settle(0.15)
    shown.rest_put_away = True
    shown.pet.hush()
    if shown.pet.stage is not None:
        shown.pet.life.set_ledges(shown.pet.ledges())
        shown.pet.life.put_on("canvas-bottom-hud", 0.50)
        shown.pet.place()
        shown.pet.draw()
        shown.pet.pause()
    # Fire one T8-B team comet river and one M3-B user stardust shot (toward the rightmost live lone node)
    lead_key = next((k for k, n in space.space.nodes.items() if n.team and n.lead), "")
    member_key = next((k for k, n in space.space.nodes.items() if n.team and not n.lead), "")
    live_lones = [k for k, n in space.space.nodes.items() if not n.team and k != YOU and n.live]
    lone_key = max(live_lones, key=lambda k: space.space.nodes[k].x) if live_lones else ""
    if lead_key and member_key:
        space.send(lead_key, member_key)
    if lone_key:
        space.send(YOU, lone_key)
    settle(0.45)
    still("canvas-space", grab(shown))


def scene_picker(shown) -> None:
    """The table with a session picked, and its Preview (README: the dashboard with an AI summary)."""
    shown.apply_workspace("classic", save=False)
    shown.view_actions["table"].trigger()
    settle()
    first = next(k for k in shown.table.keys if not k.startswith(main.rowwords.TEAM_ROW))
    shown.table.show_key(first)
    settle()
    frame_of(grab(shown), "a session cut off by a reboot  ·  Enter calls it back")
    still("picker", grab(shown, region(shown, shown.docks["Sessions"], shown.docks["Preview"], pad=4)))


def scene_team_rows(shown) -> None:
    """A team on one row of the table, unfolded to its members."""
    team = shown.snap.view.teams[0].name
    shown.run_command(commands.Command("team", team, target=team))
    key(shown, "e")
    bit_on(shown, "dock-sessions", 0.55)
    frame_of(grab(shown), "a team on one row  ·  e unfolds its members")
    still("team-rows", grab(shown, region(shown, shown.docks["Sessions"], pad=4)))


def scene_team(shown) -> None:
    """The List workspace whole: a team on its row, in the Teams panel and in the Preview."""
    shown.apply_workspace("classic", save=False)
    shown.view_actions["table"].trigger()
    settle()
    team = shown.snap.view.teams[0].name
    shown.run_command(commands.Command("team", team, target=team))
    settle(1.5)
    bit_on(shown, "dock-sessions", 0.42)
    frame_of(grab(shown), "a team  ·  its row, its picture, and who said what to whom")
    still("team", grab(shown))


def scene_live(shown) -> None:
    key(shown, "l")
    bit_on(shown, "dock-sessions", 0.55)
    frame_of(grab(shown), "l  ·  the live view: what each one is doing")
    shot = region(shown, shown.docks["Sessions"], pad=4)
    shot.setBottom(min(shot.bottom(), table_rows_bottom(shown) + 40))  # as far down as its last row
    still("live", grab(shown, shot))
    key(shown, "l")


def scene_stats(shown) -> None:
    """The stats dialog's tabs (u): overview, tokens, work, limits, report."""
    key(shown, "u")
    dialog = next((d for d in shown.findChildren(QWidget) if type(d).__name__ == "StatsDialog"), None)
    if dialog is None:
        print("no stats dialog (the report is not counted yet)")
        return
    settle(3.0)
    for index, name in enumerate(("stats-overview", "stats-tokens", "stats-work", "stats-limits", "stats-report")):
        dialog.tabs.setCurrentIndex(index)
        settle(0.8)
        still(name, grab(dialog))
        if index == 0:
            frame_of(grab(dialog), "u  ·  the stats: what the work cost, and when")
    dialog.close()
    settle(0.3)


SCENES = {"canvas": scene_canvas, "picker": scene_picker, "team-rows": scene_team_rows,
          "team": scene_team, "live": scene_live, "stats": scene_stats}


def movie() -> None:
    """demo.webp: the frames in turn, the whole window with what each key did written beneath."""
    if not FRAMES:
        return
    width = max(image.width for image, _ in FRAMES)
    height = max(image.height for image, _ in FRAMES)
    out = []
    for image, caption in FRAMES:
        sheet = Image.new("RGB", (width, height + STRIP), (20, 20, 23))
        sheet.paste(image, (0, 0))
        ImageDraw.Draw(sheet).text((24, height + 12), caption, fill=ACCENT, font=CAPTION)
        out.append(sheet)
    out[0].save(OUT / "demo.webp", save_all=True, append_images=out[1:], duration=1700, loop=0, quality=80)
    print("wrote", OUT / "demo.webp", len(out), "frames")


def run() -> int:
    wanted = [name for name in OPTS.only.split(",") if name] or list(SCENES)
    with frame.made_up_world(True):  # the demo's own home; nothing of this machine's is read
        shown = main.MainWindow(start=False, demo=True, brand="◆ tabmancer", workspace="classic")
        shown.resize(WIDTH, HEIGHT)
        shown.show()
        QTest.qWaitForWindowActive(shown, 3000)
        read(shown)
        try:
            for name in wanted:
                SCENES[name](shown)
        finally:
            shown.settle()
            shown.close()
            shown.deleteLater()
            APP.processEvents()
    movie()
    return 0


if __name__ == "__main__":
    sys.exit(run())
