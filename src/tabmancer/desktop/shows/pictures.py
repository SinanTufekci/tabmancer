"""A show taken with you: its picture to share, wide or tall, and the whole of it as a film. An MP4 where ffmpeg is
installed (Qt's essential modules write no video), else a GIF of how it ends."""

from __future__ import annotations

import queue
import shutil
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QImage, QPainter, qRgb

from ... import card
from ...bitart import Colour
from ...wrapstory import MONTH, Story
from .. import look
from . import POST, STAGE, TALL, Show, made

WIDE, STORY = "wide", "tall"
FILM_FPS, GIF_FPS = 30, 20
HOLD, LAST = 1.1, 3.0  # seconds a scene stands in the film once it has said its word, and the end does
GIF_SCALE = 0.5
AT_ONCE = 0.004  # seconds of drawing between two of the window's own turns: a frame or so, and the show beside it stays smooth


def painter(image: QImage) -> QPainter:
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                     | QPainter.RenderHint.SmoothPixmapTransform)
    return p


def picture(show: Show, shape: str = WIDE) -> QImage:
    """The picture to share: 1600x900, or 1080x1920 for a story."""
    image = QImage(*(POST if shape == WIDE else TALL), QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.black)
    p = painter(image)
    (show.post if shape == WIDE else show.tall)(p)
    p.end()
    return image


def still(show: Show, at: float, now: float, scale: float = 1.0) -> QImage:
    """One frame of it."""
    image = QImage(round(STAGE[0] * scale), round(STAGE[1] * scale), QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.black)
    p = painter(image)
    p.scale(scale, scale)
    show.paint(p, at, now)
    p.end()
    return image


def png(image: QImage) -> bytes:
    held = QBuffer()
    held.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(held, "PNG")
    return bytes(held.data().data())


def without_a_window(story: Story, show: str, shape: str = WIDE) -> bytes:
    """The picture's PNG for the command line: Qt started only to draw it."""
    look.fonts_for_offscreen()
    app = QGuiApplication.instance() or QGuiApplication(["tabmancer"])
    look.english_days()
    data = png(picture(made(show)(story), shape))
    del app
    return data


def filename(story: Story, show: str, shape: str = WIDE, kind: str = "png") -> str:
    """tabmancer-wrapped-2026-12-24[-month]-game[-tall].png"""
    return (f"tabmancer-wrapped-{story.last.isoformat()}{'-month' if story.period == MONTH else ''}-{show}"
            f"{'-tall' if shape == STORY else ''}.{kind}")


def clocks(show: Show, fps: int, since: float = 0.0) -> Iterator[tuple[float, float]]:
    """(at, now) of every frame of the film: each scene played to its stop, then a moment to read it."""
    now, at = since, since
    for k, stop in enumerate(show.stops):
        if stop <= since:
            continue
        while at < stop:
            yield at, now
            at, now = at + 1 / fps, now + 1 / fps
        at = stop
        for _ in range(round((LAST if k == len(show.stops) - 1 else HOLD) * fps)):
            yield at, now
            now += 1 / fps


def indexed(image: QImage, table: list[Colour]) -> card.Canvas:
    """A frame in the film's own 256 colours, for card.gif."""
    small = image.convertToFormat(QImage.Format.Format_Indexed8, [qRgb(*colour) for colour in table],
                                  Qt.ImageConversionFlag.ThresholdDither)
    raw, stride, wide = bytes(small.constBits()), small.bytesPerLine(), small.width()
    out = card.Canvas(wide, small.height(), table[0])
    out.palette = list(table)
    out.index = {colour: k for k, colour in enumerate(table)}
    out.rows = [bytearray(raw[y * stride:y * stride + wide]) for y in range(small.height())]
    return out


def colours(images: list[QImage], most: int = 256) -> list[Colour]:
    """The colours these pictures have most of, one for each small box of like ones."""
    seen: dict[int, int] = {}
    for image in images:
        tiny = image.scaled(160, 90).convertToFormat(QImage.Format.Format_RGB888)
        raw, stride = bytes(tiny.constBits()), tiny.bytesPerLine()
        for y in range(tiny.height()):
            for x in range(y * stride, y * stride + tiny.width() * 3, 3):
                key = (raw[x] >> 3) << 10 | (raw[x + 1] >> 3) << 5 | raw[x + 2] >> 3
                seen[key] = seen.get(key, 0) + 1
    picked = sorted(seen, key=lambda key: -seen[key])[:most]
    return [tuple(min(255, ((key >> shift & 31) << 3) + 4) for shift in (10, 5, 0)) for key in picked] or [(0, 0, 0)]


class Filming(QObject):
    """The film drawn a few frames at a time between the window's own turns, and written on a thread of its own.
    done: where it is and what it is, or the words of what went wrong."""

    went = Signal(float)  # 0 to 1
    done = Signal(object, str)  # Path or None; "film" or "moving picture", or why there is none

    def __init__(self, show: Show, story: Story, name: str, parent: QObject | None = None, folder: Path | None = None) -> None:
        super().__init__(parent)
        self.show_, self.story, self.name, self.folder = show, story, name, folder
        self.ffmpeg = shutil.which("ffmpeg")
        self.fps = FILM_FPS if self.ffmpeg else GIF_FPS
        # A GIF of all of it would be tens of megabytes and minutes of work: only how it ends.
        since = 0.0 if self.ffmpeg or len(show.stops) < 2 else show.stops[-2]
        self.frames = list(clocks(show, self.fps, since))
        self.at = 0
        self.ready: queue.Queue[QImage | None] = queue.Queue(maxsize=12)
        self.over = threading.Event()  # nothing more is wanted
        self.finished_: tuple[Path | None, str] | None = None
        self.thread_ = threading.Thread(target=self.write, daemon=True, name="tabmancer-film")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.draw)

    def start(self) -> None:
        self.thread_.start()
        self.timer.start(0)

    def stop(self) -> None:
        """Given up, as when the window closes: what was written of it goes."""
        self.timer.stop()
        self.over.set()

    def draw(self) -> None:
        if self.finished_ is not None:
            self.timer.stop()
            self.done.emit(*self.finished_)
            return
        until = time.perf_counter() + AT_ONCE
        while self.at <= len(self.frames) and not self.ready.full() and time.perf_counter() < until:
            if self.at == len(self.frames):
                self.ready.put(None)
                self.timer.setInterval(50)  # only waited for now
            else:
                self.ready.put(still(self.show_, *self.frames[self.at], 1.0 if self.ffmpeg else GIF_SCALE))
            self.at += 1
        self.went.emit(min(1.0, self.at / max(1, len(self.frames))))

    def come(self) -> Iterator[QImage]:
        while not self.over.is_set():
            try:
                image = self.ready.get(timeout=0.2)
            except queue.Empty:
                continue
            if image is None:
                return
            yield image

    def write(self) -> None:
        try:
            self.finished_ = self.mp4() if self.ffmpeg else self.gif()
        except Exception as error:  # noqa: BLE001 - whatever it is, the window waits for word of it
            self.over.set()
            while not self.ready.empty():  # the window's side may wait for room
                self.ready.get_nowait()
            self.finished_ = (None, str(error))

    def gif(self) -> tuple[Path | None, str]:
        images = list(self.come())
        if self.over.is_set() or not images:
            return None, "stopped"
        table = colours(images[::max(1, len(images) // 8)])
        data = card.gif([indexed(image, table) for image in images], [round(100 / self.fps)] * len(images))
        return card.save_data(data, filename(self.story, self.name, kind="gif"), self.folder), "moving picture"

    def mp4(self) -> tuple[Path | None, str]:
        folder = self.folder or card.downloads()
        folder.mkdir(parents=True, exist_ok=True)
        whole = folder / filename(self.story, self.name, kind="mp4")
        out = whole.with_name(f"{whole.stem}.part.mp4")  # one made before stays till this one is there
        run = subprocess.Popen(
            [str(self.ffmpeg), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0", "-s", f"{STAGE[0]}x{STAGE[1]}",
             "-r", str(self.fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast", "-crf", "18",
             "-movflags", "+faststart", str(out)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        assert run.stdin is not None
        try:
            for image in self.come():
                run.stdin.write(bytes(image.constBits()))
            run.stdin.close()
            run.wait(120)
        except (OSError, subprocess.SubprocessError):
            run.kill()
            run.wait()
            out.unlink(missing_ok=True)
            raise
        if self.over.is_set() or run.returncode or not out.is_file():
            out.unlink(missing_ok=True)
            return None, "stopped" if self.over.is_set() else "ffmpeg could not write it"
        try:
            out.replace(whole)
        except PermissionError:  # the one before is open in a player
            whole = whole.with_name(f"{whole.stem}-{time.strftime('%H%M%S')}.mp4")
            out.replace(whole)
        return whole, "film"
