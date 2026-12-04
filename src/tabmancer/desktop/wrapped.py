"""W in the window: Claude Code Wrapped (WrappedDialog), as the terminal's W screen has it: the card of the
slide shown, as large as fits in whole units, in the night sky it is drawn in. ← → go from slide to slide, 1 2 3
take the week, the month or all of the time kept, f turns it between the wide shape and the story one, n puts
the top project's name on it, s saves it as a PNG, g as a GIF with its numbers counting up, c copies it, p
shares it (X, Bluesky, Threads, Instagram, or the post's words alone). What it says and does is
wrappedwords.py's, one copy with the terminal's; the card is wrapped.py's (card.Canvas), shown here as an
image. Counting a period and drawing it moving run off the window's thread (stats.Worker)."""

from __future__ import annotations

import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import (
    QGuiApplication,
    QHideEvent,
    QImage,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import QDialog, QHBoxLayout, QMenu, QSizePolicy, QVBoxLayout, QWidget

from .. import card, wrapped, wrappedwords
from ..actions import Note
from ..bitart import Colour
from ..sessions import Session
from ..tokens import Report
from . import look, wrappedart
from .formparts import keys_html
from .handover import label
from .stats import Worker

NIGHT = "#0a0b0f"  # obsidian ground matching Option A Wrapped cards
FRAME = "#2b2e3a"
PICKED = "#232634"  # active pill surface
NOTE_COLOURS = {"information": look.TEXT, "warning": look.AMBER, "error": look.RED}
_ORIG_MOVING = wrapped.moving


def rgb(colour: str) -> Colour:
    found = look.qcolor(colour)
    return found.red(), found.green(), found.blue()


def image_of(canvas: card.Canvas) -> QImage:
    """A card (rows of palette indices) as an image: the rows as they are, the palette as its colour table."""
    if isinstance(canvas, wrappedart.RenderedCanvas):
        return canvas.image.copy()
    data = b"".join(bytes(row) for row in canvas.rows)
    image = QImage(data, canvas.width, canvas.height, canvas.width, QImage.Format.Format_Indexed8)
    image.setColorTable([0xFF000000 | (r << 16) | (g << 8) | b for r, g, b in canvas.palette])
    return image.copy()  # its own pixels: data goes when this returns


def pills_html(words: list[str], picked: str, labels: dict[str, str] | None = None) -> str:
    """Words side by side, the one picked marked, as the terminal's pills: ' ● word ' on a ground of its own,
    '○ word' in grey."""
    out = []
    for word in words:
        shown = (labels or {}).get(word, word)
        out.append(look.styled(f" ● {shown} ", f"bold {look.TEXT} on {PICKED}") if word == picked
                   else look.styled(f"○ {shown}", wrappedwords.MUTED))
    return look.styled("  ").join(out)


class CardView(QWidget):
    """Live animated Wrapped stage: 0.85s Spotify-style entrance reveal on every slide change followed by
    continuous 30 FPS living Bit dance, twinkling sparkles, and drifting kinetic ribbons."""

    def __init__(self, dialog: WrappedDialog) -> None:
        super().__init__()
        self.dialog = dialog
        self._started = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(33)  # ~30 FPS smooth animation while visible
        self._timer.timeout.connect(self.update)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(420, 260)

    def unit(self) -> int:
        wide, high = wrapped.SHAPES[self.dialog.shape]
        return max(1, min(self.width() // wide, self.height() // high, wrapped.UNIT))

    def restart_motion(self) -> None:
        self._started = time.monotonic()
        self.update()

    def picture(self) -> QImage:
        d = self.dialog
        elapsed = max(0.0, time.monotonic() - self._started)
        progress = min(1.0, elapsed / wrappedart.ENTRANCE_SECONDS)
        return wrappedart.render_image(d.week, d.rgb, d.shape, d.slide, progress=progress, names=d.names, t=elapsed)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._started = time.monotonic()
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event: QHideEvent) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        d = self.dialog
        base_w, base_h = wrappedart.WIDE_SIZE if d.shape == "wide" else wrappedart.STORY_SIZE
        elapsed = max(0.0, time.monotonic() - self._started)
        progress = min(1.0, elapsed / wrappedart.ENTRANCE_SECONDS)

        painter = QPainter(self)
        painter.fillRect(self.rect(), look.qcolor(NIGHT))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        scale = min(self.width() / base_w, self.height() / base_h)
        draw_w, draw_h = base_w * scale, base_h * scale
        ox, oy = (self.width() - draw_w) / 2.0, (self.height() - draw_h) / 2.0

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(ox, oy, draw_w, draw_h), 12.0, 12.0)
        painter.setClipPath(clip)
        painter.translate(ox, oy)
        painter.scale(scale, scale)
        wrappedart.paint_card(painter, d.week, d.rgb, d.shape, d.slide, progress=progress, names=d.names, t=elapsed)
        painter.end()


class WrappedDialog(QDialog):
    """The week's card, to share, save or copy. Esc (or W) closes it. Window-modal, never waited on."""

    def __init__(self, parent: QWidget | None, report: Report, sessions: dict[str, Session], accent: str,
                 worker: Worker | None = None) -> None:
        super().__init__(parent)
        self.week = wrapped.week(report, dict(sessions))
        self.accent, self.rgb = accent, rgb(accent)
        self.shape = "wide"
        self.slide = wrapped.SLIDES[0]
        self.period = 0 if self.week.whole else self.week.days
        self.names = False  # the top project's name on the tools slide
        self.counting = False
        self.worker = worker or Worker(self)
        self.setWindowTitle("tabmancer: Claude Code Wrapped")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(1000, 720)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 12)
        box.setSpacing(8)
        top = QHBoxLayout()
        self.heading = label("")
        self.shapes = label("")
        top.addWidget(self.heading, 1)
        top.addWidget(self.shapes)
        box.addLayout(top)
        self.view = CardView(self)
        box.addWidget(self.view, 1)
        self.about = label("", wrap=True)
        box.addWidget(self.about)
        self.note = label("", wrap=True)
        box.addWidget(self.note)
        box.addWidget(label(keys_html(wrappedwords.KEY_PAIRS)))
        self.setStyleSheet(f"QDialog {{ background:{NIGHT}; border:1px solid {FRAME}; }} QLabel {{ color:{look.TEXT}; }}")
        self.finished.connect(self.deleteLater)
        self.show_words()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.setFocus()

    def show_words(self) -> None:
        """The heading, the shapes and the line under the card as they are now; the card drawn again."""
        heading = "".join(look.styled(w, s) for w, s in wrappedwords.title_parts(self.week, self.accent))
        heading += pills_html(list(wrappedwords.PERIODS.values()), wrappedwords.PERIODS.get(self.period, "week"))
        if self.counting:
            heading += look.styled(*wrappedwords.COUNTING)
        self.heading.setText(heading)
        self.shapes.setText(pills_html(list(wrappedwords.SHAPES), self.shape, wrappedwords.SHAPES)
                            + look.styled("   f", wrappedwords.MUTED))
        self.about.setText("".join(look.styled(w, s) for w, s in
                                   wrappedwords.about_parts(self.slide, self.names, self.accent)))
        self.view.restart_motion()

    def say(self, note: Note, title: str = "") -> None:
        words = f"{title}: {note.words}" if title else note.words
        self.note.setText(look.span(words, NOTE_COLOURS.get(note.severity, look.TEXT)))

    def canvas(self, shape: str | None = None) -> card.Canvas:
        """The card as saved: crisp native 24-bit Option A render."""
        return wrappedart.draw_canvas(self.week, self.rgb, shape=shape or self.shape, slide=self.slide,
                                      names=self.names)

    # --- the keys -----------------------------------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key, text = event.key(), event.text()
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.slide = wrappedwords.stepped(self.slide, 1 if key == Qt.Key.Key_Right else -1)
            self.show_words()
        elif text and text in "123":
            self.recount(list(wrappedwords.PERIODS)[int(text) - 1])
        elif text == "f":
            self.shape = wrappedwords.turned(self.shape)
            self.show_words()
        elif text == "n":
            self.names = not self.names
            self.show_words()
        elif text == "s":
            self.say(wrappedwords.saved(self.canvas(), self.week, self.shape, self.slide))
        elif text == "g":
            self.save_moving()
        elif text == "c":
            self.copy()
        elif text == "p":
            self.share_menu().popup(self.view.mapToGlobal(self.view.rect().center()))
        elif text in ("W", "q"):
            self.reject()
        else:
            super().keyPressEvent(event)  # Esc: closed

    def recount(self, days: int) -> None:
        if days == self.period or self.counting:
            return
        self.counting = True
        self.show_words()
        self.worker.run(lambda: wrappedwords.recount(days), lambda week: self.recounted(days, week))

    def recounted(self, days: int, week: wrapped.Week) -> None:
        self.period, self.week, self.counting = days, week, False
        self.show_words()

    def save_moving(self) -> None:
        self.say(wrappedwords.DRAWING)
        week, shape, slide, names = self.week, self.shape, self.slide, self.names
        if wrapped.moving is _ORIG_MOVING:
            # Render QImage frames on the GUI thread (QFont/DirectWrite safe); encode GIF off-thread.
            images = wrappedart.render_frames(week, self.rgb, shape, slide, names)

            def _save() -> Note:
                try:
                    data = wrappedart.encode_moving(images, self.rgb, slide)
                    path = card.save_data(data, wrapped.filename(week, shape, slide, "gif"))
                except OSError as error:
                    return Note(f"The moving card was not saved: {error}", "error", 10)
                return Note(f"Saved as {path}: a GIF, for a post that takes one (X does).", seconds=10)
            self.worker.run(_save, self.say)
        else:
            self.worker.run(lambda: wrappedwords.saved_moving(week, self.rgb, shape, slide, names), self.say)

    def copy(self) -> None:
        """The card on the clipboard as the window's own (QClipboard), on every system."""
        image = wrappedart.render_image(self.week, self.rgb, self.shape, self.slide, names=self.names)
        QGuiApplication.clipboard().setImage(image)
        self.say(wrappedwords.COPIED if not image.isNull() else wrappedwords.NOT_COPIED)

    def share_menu(self) -> QMenu:
        """Where to take the card: a place (its key picks it), or the post's words alone; what the post says
        under them."""
        menu = QMenu(self)
        menu.setStyleSheet(f"QMenu {{ background:{look.SURFACE}; color:{look.TEXT}; border:1px solid {FRAME}; }}"
                           f"QMenu::item {{ padding:5px 22px 5px 14px; }}"
                           f"QMenu::item:selected {{ background:{look.PANEL}; color:{self.accent}; }}"
                           f"QMenu::item:disabled {{ color:{wrappedwords.MUTED}; }}")
        title = menu.addAction(f"{wrappedwords.SHARE_TITLE[0]}: {wrappedwords.SHARE_TITLE[1]}")
        title.setEnabled(False)
        menu.addSeparator()
        for key, name, how in wrappedwords.share_choices():
            action = menu.addAction(f"&{key}   {name:<11} {how}")
            action.setData(key)
            action.triggered.connect(lambda _=False, key=key: self.share(key))
        menu.addSeparator()
        said = menu.addAction(f"The post says: {wrapped.words(self.week)}")
        said.setEnabled(False)
        menu.aboutToHide.connect(menu.deleteLater)
        return menu

    def share(self, key: str) -> None:
        if key == wrappedwords.WORDS:
            QGuiApplication.clipboard().setText(wrapped.words(self.week))
            self.say(wrappedwords.WORDS_COPIED)
            return
        done = wrappedwords.shared(key, self.week, self.rgb, self.slide, self.names)
        if done is not None:
            self.say(done[1], title=done[0])
