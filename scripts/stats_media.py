"""The docs' pictures of the stats (u): docs/stats-timeline.webp (the first page, days opening, a team opened),
docs/stats-teams.webp (the Teams tab played, then a team stepped up to) and stills of the other pages. The dialog itself,
offscreen, over the made-up two weeks of tests/statsworld.py inside the demo's own home (frame.made_up_world): nothing
of the machine's own is read, so no real name, project or session can get into a picture.

usage: uv run --with pillow --extra desktop python scripts/stats_media.py [out dir, docs/ when not given]"""

from __future__ import annotations

import os
import sys
import time
from datetime import date
from io import BytesIO
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "1.25")
HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "tests"))

import statsworld
from PIL import Image, ImageDraw
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF
from PySide6.QtWidgets import QApplication, QToolTip, QWidget

from tabmancer import facemarks, history, sessions, statsmodel, teams
from tabmancer.desktop import frame, look, stats

look.fonts_for_offscreen()
APP = QApplication.instance() or QApplication(["tabmancer-media"])
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "docs"
WIDTH, HEIGHT = 1160, 780
FRAME_MS = 90


def settle(seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        APP.processEvents()
        time.sleep(0.01)


def grab(widget: QWidget) -> Image.Image:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    widget.grab().toImage().save(buffer, "PNG")
    return Image.open(BytesIO(bytes(data))).convert("RGB")


class Film:
    """Frames with their times; the pointer drawn where it is."""

    def __init__(self, dialog: stats.StatsDialog) -> None:
        self.dialog, self.at = dialog, None
        self.frames: list[Image.Image] = []
        self.times: list[int] = []

    def shot(self, ms: int = FRAME_MS) -> None:
        picture = grab(self.dialog)
        if self.at is not None:
            scale = picture.width / self.dialog.width()
            x, y = self.at.x() * scale, self.at.y() * scale
            points = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]
            ImageDraw.Draw(picture).polygon([(x + a * scale, y + b * scale) for a, b in points], fill="#ffffff", outline="#000000")
        if self.frames and picture.tobytes() == self.frames[-1].tobytes():
            self.times[-1] += ms
            return
        self.frames.append(picture)
        self.times.append(ms)

    def go(self, page: QWidget, to: QPointF, steps: int = 7) -> None:
        """The pointer moved to a point of the page, asking what is under it on the way."""
        end = QPointF(page.mapTo(self.dialog, to.toPoint()))
        start = self.at or end + QPointF(120, 60)
        for step in range(1, steps + 1):
            far = step / steps
            far = far * far * (3 - 2 * far)
            self.at = start + (end - start) * far
            self.shot(40)

    def save(self, name: str, quality: int) -> None:
        out = OUT / f"{name}.webp"
        self.frames[0].save(out, save_all=True, append_images=self.frames[1:], duration=self.times, loop=0, quality=quality, method=6)
        print(out, out.stat().st_size // 1024, "KB", len(self.frames), "frames", sum(self.times) / 1000, "s")


def timeline(dialog: stats.StatsDialog) -> None:
    page, film = dialog.timeline, Film(dialog)
    page.set_motion("full")
    page._timer.setInterval(100_000)  # stepped here, a frame at a time
    film.shot(1400)

    def middle(kind: str, what) -> QPointF:
        page.grab()
        return next(s for s in page.spots if s.kind == kind and s.what == what).box.center()

    def opened(day: int) -> None:
        film.go(page, QPointF(middle("day", day).x(), 100))
        page.open_day(day, kept=True)
        while page.share != {day: 1.0}:
            page._step()
            page._step()
            film.shot(40)
        film.shot(1100)

    opened(8)
    opened(5)
    row = next(r for r in page.rows if r.kind == "team" and r.name == "search")
    film.go(page, middle("row", row.id))
    page.act("row", row.id)
    film.shot(1100)
    opened(11)
    hour = max((s for s in page.spots if s.kind == "hour"), key=lambda s: s.box.height()).what
    film.go(page, middle("hour", hour))
    page.act("hour", hour)
    film.shot(2200)
    film.save("stats-timeline", 88)


def played(dialog: stats.StatsDialog) -> None:
    """The Teams tab from the first day to today, on a clock of its own, then a team stepped up to."""
    page, film, now = dialog.space, Film(dialog), [0.0]
    page.now = lambda: now[0]
    page.set_motion("full")

    def run(seconds: float, until) -> None:
        for _ in range(int(seconds * 1000 / FRAME_MS)):
            now[0] += FRAME_MS / 1000
            page.on_frame()
            film.shot()
            if until():
                break

    film.shot(900)  # the whole of it first: a page that does not move shows this
    page.play()
    run(20, page.at_end)
    film.shot(1200)
    group = next(g for g in page.story.groups if g.name == "shop")
    page.pick(group.key)
    run(1.2, lambda: False)
    film.shot(2400)
    film.save("stats-teams", 74)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    QToolTip.showText = staticmethod(lambda *args: None)
    _, listed, saved = statsworld.world(last=date.today())
    with frame.made_up_world(True):
        kept = history.collect, statsmodel.find_sessions, sessions.find_sessions, teams.load
        history.collect = lambda days=None: statsworld.world(days=days or 90, last=date.today())[0]
        statsmodel.find_sessions = sessions.find_sessions = lambda *_args, **_more: list(listed.values())
        teams.load = lambda: saved
        for team in saved.values() if isinstance(saved, dict) else saved:
            facemarks.greet(team, keep=False)
        try:
            dialog = stats.StatsDialog(None, history.collect(14), listed, look.accent())
            dialog.resize(WIDTH, HEIGHT)
            dialog.show()
            while dialog.counting:
                settle(0.1)
            timeline(dialog)
            pages = [key for key, _ in stats.PAGES]
            dialog.tabs.setCurrentIndex(pages.index("teams"))
            settle(0.3)
            played(dialog)
            dialog.write_report()
            while dialog.writing:
                settle(0.1)
            dialog.note.setText("")
            for key in ("tokens", "work", "limits", "report"):
                dialog.tabs.setCurrentIndex(pages.index(key))
                settle(0.2)
                grab(dialog).save(OUT / f"stats-{key}.png", optimize=True)
            dialog.reject()
        finally:
            history.collect, statsmodel.find_sessions, sessions.find_sessions, teams.load = kept
            APP.processEvents()


if __name__ == "__main__":
    main()
