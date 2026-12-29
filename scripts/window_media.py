"""The README's and docs' pictures from the real Qt window, offscreen, over the made-up world of `tabmancer --demo`
(frame.made_up_world: its own home, folder removed afterwards): nothing of the machine's own is read, so no
real name, email, project or session can get into a picture. Each still is the whole window (new-dialog.png: the
dialog); with every scene asked for, demo.webp is the window scene after scene, what each key did written beneath.

usage: python scripts/window_media.py <out dir> [--scale 1.1] [--only picker,team,...] [--size 1500x900]
--size is the picture's, whatever the scale: at 1.1 all in it is a tenth larger. The ones in docs/ were made one at
a time: --only canvas --size 1660x920 --scale 1.1 (canvas-space.png), --only new --scale 1.25 (new-dialog.png),
--only picker,team-rows,live,board --size 1500x860 --scale 1.1, as one sees them who comes from Space, and team as it
comes: the List's own layout, with its panels.
Needs the desktop extra and pillow (uv run --with pillow --extra desktop python scripts/window_media.py out).
Windows' own fonts are found through QT_QPA_FONTDIR (look.fonts_for_offscreen); the clock is the real one
(the demo's times are relative to now), so the day names in the pictures change with the day.
It never touches a running dashboard: the window is built with start=False over the demo's own home, which
points TABMANCER_CONFIG_DIR and the rest at it and puts them back.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ARGS = argparse.ArgumentParser()
ARGS.add_argument("out", type=Path)
ARGS.add_argument("--scale", type=float, default=1.0, help="how much larger all is drawn, the picture staying --size")
ARGS.add_argument("--only", default="", help="comma list of scene names; default all")
ARGS.add_argument("--size", default="1500x900")
OPTS = ARGS.parse_args()
os.environ.setdefault("QT_SCALE_FACTOR", str(OPTS.scale))

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import clis, commands, picks, unirouter, usage, workspaces
from tabmancer.desktop import bitacts, bitpet, bitspeech, frame, look, main, unifiednew
from tabmancer.desktop.graphspace import YOU
from tabmancer.desktop.spacemessages import Spoken
from tabmancer.newforms import Project
from tabmancer.sessions import folder_key

look.fonts_for_offscreen()
APP = QApplication.instance() or QApplication(["tabmancer-media"])
OUT = OPTS.out
OUT.mkdir(parents=True, exist_ok=True)
WIDTH, HEIGHT = (int(part) for part in OPTS.size.split("x"))
ACCENT = (217, 119, 87)
FPS = 60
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


def steps(pet, frames: int, until=lambda: False) -> None:
    """Bit's life a frame at a time, by hand: no timer runs, so a picture finds it where it is wanted."""
    pet.pause()
    for _ in range(frames):
        pet.step()
        pet.pause()  # a step starts its timers again
        if until():
            break


def bit_on(shown, floor: str, along: float, move: str = "", beat: int = 0) -> None:
    """Bit on a floor (a panel's head, a bar), this many frames into a move (none: standing), and still there."""
    pet = shown.pet
    shown.rest_put_away = True
    pet.pause()
    pet.hush()  # no bubble over the words beside it
    pet.life.set_ledges(pet.ledges())
    if not pet.life.put_on(floor, along):
        raise SystemExit(f"no floor {floor}: {[ledge.name for ledge in pet.life.ledges]}")
    pet.life.rest()
    if move:
        pet.life.start(move, 10 ** 4 if move in LONG else bitacts.frames(move)[1])
    steps(pet, max(1, beat))
    settle(0.1)
    pet.pause()
    pet.hush()
    for bubble in shown.findChildren(bitspeech.Folding):
        bubble.hide()  # no half folded one either


def bit_flies(shown, start: tuple[str, float], spot: tuple[int, int], after: int, style: str = "") -> None:
    """Bit up on its jetpack from a floor, seen this many frames after it set off for spot (the middle of its box, in
    the window)."""
    pet = shown.pet
    bit_on(shown, *start)
    area = pet.stage.area()
    to = ((spot[0] - area.x() - bitpet.SPRITE_W / 2) / bitpet.OCTANT, (spot[1] - area.y() - bitpet.SPRITE_H / 2) / bitpet.OCTANT)
    if not pet.life.start_hover(*pet.room(), air_spot=to, hold_frames=200):
        raise SystemExit("no room to fly")
    pet.life.hover_trick = style
    steps(pet, after)
    pet.hush()
    settle(0.05)


@contextmanager
def by_hand(space):
    """The space's own clock stopped, and a way to let it go on for so long: what flies is where it is wanted."""
    real, at = space.now, [space.now()]
    space.now = lambda: at[0]

    def go(seconds: float) -> None:
        for _ in range(round(seconds * FPS)):
            at[0] += 1 / FPS
            space.on_frame()

    try:
        yield go
    finally:
        space.now = real


def still(name: str, picture: Image.Image) -> None:
    picture.save(OUT / f"{name}.png", optimize=True)
    print("wrote", OUT / f"{name}.png", picture.size)


def frame_of(picture: Image.Image, caption: str) -> None:
    FRAMES.append((picture, caption))


# --- the scenes: each gets the window, shoots what it is about, leaves the window as it found it ----------

# Seconds: how much sooner yours sets out than the team's, and of the team's till its body is out and between the two
# heads, in Space and in the Teams panel.
YOURS, IN_SPACE, IN_TEAMS = 0.35, 1.31, 1.0
LONG = frozenset(("work", "sit"))  # moves that go on by themselves till something ends them
# Where the canvas's heads stand, in the space's own units from its middle: the same picture every time, no word
# over another, and what is sent goes over open ground.
STANDS = {
    "shop/lead": (-170, -20), "shop/api": (-300, -95), "shop/ui": (-295, 65), "shop/tests": (-45, -95), YOU: (75, 20),
    "cli-tool": (215, 45), "api-server": (110, 140), "nightly": (-75, 105),
    "web-app": (-200, -215), "data": (-60, -210), "docs": (110, -165), "ml": (-420, -15), "wiki": (-10, 215),
    "pcb-router": (300, 150), "mobile": (-270, 180),
}


def in_canvas(shown, view: str = "") -> None:
    """The window as it opens, three small bars above, all sessions and both CLIs' limits in it; on one of the views
    behind Space, if named."""
    shown.apply_workspace("canvas", save=False)
    shown.canvas_scope_changed(True)  # all of them: the closed ones too
    now = datetime.now()
    limits = [usage.Limit("Antigravity 5h", 18, now + timedelta(hours=3, minutes=40), "3h40m"),
              usage.Limit("Antigravity week", 26, now + timedelta(days=5), "5d")]
    if shown.snap is not None:
        shown.take(shown.store, replace(shown.snap, agy_bar={"limits": limits, "parts": [], "all_out": None, "said": ""}), False, "")
    if view:
        shown.view_actions[view].trigger()
        settle(1.0)


def scene_canvas(shown) -> None:
    """Space over the whole window, a message in a team and one of yours on their way, Claude's and Antigravity's
    limits in the bar."""
    in_canvas(shown)
    now = datetime.now()
    space = shown.teams.space
    space.set_motion("full")
    spots = {}
    for node, found in space.space.nodes.items():
        said = f"{found.team}/{node.rsplit('/', 1)[-1]}" if found.team else node.rsplit("/", 1)[-1]
        if said not in STANDS:
            print("no place for", node, "in STANDS")
            continue
        x, y = STANDS[said]
        spots[f"spot:{node}"] = {"x": x, "y": y, "order": [], "made": "", "seen": f"{now:%Y-%m-%d}"}
    space.set_homes(spots)
    space.settle()
    space.fit()
    space.snap_still()
    nodes = space.space.nodes
    lead = next(k for k, n in nodes.items() if n.team and n.lead)
    api = next(k for k in nodes if k.endswith("/api"))
    mine = next(k for k in nodes if k.endswith("cli-tool"))
    settle(0.3)  # the bars stand where they belong now
    bit_on(shown, "canvas-bottom-hud", 0.72, "wave", 24)
    space.flows.pickers.clear()  # each in its kind's own way
    with by_hand(space) as go:
        space.send(YOU, mine, Spoken(YOU, mine, "own", 0.5))
        go(YOURS)
        space.send(lead, api, Spoken(lead, api, "plain", 0.5))
        go(IN_SPACE)
        still("canvas-space", grab(shown))


def pick_team(shown) -> None:
    team = shown.snap.view.teams[0].name
    shown.run_command(commands.Command("team", team, target=team))
    settle(1.5)


def as_table(shown, wide: tuple[int, int, int] = (200, 930, 370), teams: int = 380) -> None:
    """The List workspace on its table: the panels as wide as given (Projects, Sessions, Teams), and the Teams panel
    this high, the rest the Preview's."""
    shown.apply_workspace("classic", save=False)
    shown.view_actions["table"].trigger()
    shown.resizeDocks([shown.docks[name] for name in ("Projects", "Sessions", "Teams")], list(wide), Qt.Orientation.Horizontal)
    shown.resizeDocks([shown.docks["Teams"], shown.docks["Preview"]], [teams, 760 - teams], Qt.Orientation.Vertical)
    settle()


def scene_picker(shown) -> None:
    """The table with a session picked that a reboot cut off."""
    in_canvas(shown, "table")
    shown.table.show_key(next(k for k in shown.table.keys if k.endswith("pcb-router")))
    settle(1.0)
    bit_on(shown, "canvas-bottom-hud", 0.72, "coffee", 40)
    frame_of(grab(shown), "a session cut off by a reboot  ·  Enter calls it back")
    still("picker", grab(shown))


def scene_team(shown) -> None:
    """A team at work: its row, its picture with a message on its way, and who said what to whom."""
    as_table(shown, teams=290)
    pick_team(shown)
    bit_on(shown, "dock-sessions", 0.62, "work", 60)
    space = shown.teams.space
    nodes = space.space.nodes
    with by_hand(space) as go:
        space.flows.pickers.clear()
        lead, api = (next(k for k in nodes if k.endswith(name)) for name in ("/lead", "/api"))
        space.send(lead, api, Spoken(lead, api, "plain", 0.5))
        go(IN_TEAMS)
        frame_of(grab(shown), "a team  ·  its row, its picture, and who said what to whom")
        still("team", grab(shown))


def scene_team_rows(shown) -> None:
    """The same team unfolded: its members under its row, each with its latest message."""
    in_canvas(shown, "table")
    pick_team(shown)
    key(shown, "e")
    settle(0.8)
    bit_on(shown, "window", 0.9, "think", 40)  # clear of the last rows
    frame_of(grab(shown), "a team on one row  ·  e unfolds its members")
    still("team-rows", grab(shown))
    key(shown, "e")


def scene_live(shown) -> None:
    """The live view: what each open session is doing now."""
    in_canvas(shown, "live")
    settle(1.2)  # Bit stands in the line of what you missed
    frame_of(grab(shown), "l  ·  the live view: what each one is doing")
    still("live", grab(shown))
    shown.view_actions["table"].trigger()


def scene_board(shown) -> None:
    """The Board, and Bit on its way across it."""
    in_canvas(shown, "board")
    pick_team(shown)
    bit_flies(shown, ("canvas-bottom-hud", 0.3), (round(shown.width() * 0.42), round(shown.height() * 0.72)), 140, "figure8")  # under the bands
    frame_of(grab(shown), "the Board  ·  who needs you, who works, what waits to go on")
    still("board", grab(shown))
    shown.view_actions["table"].trigger()


def scene_new(shown) -> None:
    """The new-team dialog with the router's answer in it: a team of three CLIs for one goal."""
    home = Path(tempfile.mkdtemp(prefix="tabmancer-new-"))
    now = datetime.now()
    found = []
    for name, count, ago, others in (("web-app", 12, 0.3, {"agy"}), ("api-server", 8, 3, {"codex"}), ("docs-site", 4, 26, set()),
                                     ("pcb-router", 5, 50, set()), ("data-pipeline", 3, 75, set()), ("mobile-app", 6, 120, {"agy"})):
        (home / name).mkdir()
        found.append(Project(str(home / name), count, now - timedelta(hours=ago), others))
    clis.set_enabled(["claude", "agy", "codex"])
    asked = unifiednew.UnifiedNewDialog(shown, found, {folder_key(found[0].cwd)}, set(), shown._working_teams(), shown.asker,
                                        shown.accent, initial_mode=unifiednew.TEAM_MODE)
    asked.open()
    asked.resize(1200, 760)
    asked.prompt.setPlainText("Add Stripe checkout end to end:\n- payment intents, webhooks and the pages\n- a security review")
    is_folder, workspaces.is_folder = workspaces.is_folder, lambda _path: True
    asked._routed_prompt, asked._routed_where = asked.prompt.toPlainText(), asked.where()
    asked.routed(asked._route_seq, asked._routed_prompt, unirouter.Plan(
        kind=unirouter.NEW_TEAM, why="API, UI and review each have their own folders; three CLIs share the cost",
        team_name="checkout", count=3, lead=True,
        lines=("lead: hands out the work and checks it together @opus @high\napi: payment intents and webhooks [src/api] @sonnet @medium\n"
               "ui: checkout pages and their states [src/ui] @agy\nreview: reads the changes for security holes @codex"),
        other=unirouter.Plan(why="one hand from the payment to the page", pick=picks.Pick("opus", "high"))), "")
    settle(0.8)
    asked.moves.settle()
    asked.hush()
    asked.crew.cards[1].setFocus()
    asked.projects.path = "C:\\dev\\web-app"  # not where this machine keeps its temporary folders
    asked._plan_where = None  # the plan is for this one
    still("new-dialog", grab(asked))
    asked.close()
    workspaces.is_folder = is_folder
    settle(0.2)
    shutil.rmtree(home, ignore_errors=True)


def scene_stats(shown) -> None:
    """The stats (u), for the moving picture; its own pictures are stats_media.py's, over a longer made-up period."""
    key(shown, "u")
    dialog = next((d for d in shown.findChildren(QWidget) if type(d).__name__ == "StatsDialog"), None)
    if dialog is None:
        print("no stats dialog (the report is not counted yet)")
        return
    settle(3.0)
    frame_of(grab(dialog), "u  ·  the stats: what the work cost, whose it was, and when")
    dialog.close()
    settle(0.3)


SCENES = {"canvas": scene_canvas, "picker": scene_picker, "team": scene_team, "team-rows": scene_team_rows,
          "live": scene_live, "board": scene_board, "new": scene_new, "stats": scene_stats}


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
        shown.resize(round(WIDTH / OPTS.scale), round(HEIGHT / OPTS.scale))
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
    if not OPTS.only:
        movie()
    return 0


if __name__ == "__main__":
    sys.exit(run())
