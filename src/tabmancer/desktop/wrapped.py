"""W in the window: tabmancer Wrapped (WrappedDialog), as the terminal's W screen has it: the card of the
slide shown, as large as fits in whole units, in the night sky it is drawn in. ← → go from slide to slide, 1 2 3
take the week, the month or all of the time kept, f turns it between the wide shape and the story one, n puts
project names on the tools & projects slides, s saves it as a PNG, g as a GIF with its numbers counting up, c copies it, p
shares it (X, Bluesky, Threads, Instagram, or the post's words alone). What it says and does is
wrappedwords.py's, one copy with the terminal's; the card is wrapped.py's (card.Canvas), shown here as an
image. Counting a period and drawing it moving run off the window's thread (stats.Worker)."""

from __future__ import annotations

import time
from pathlib import Path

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
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import card, share, wrapped, wrappedwords
from ..actions import Note
from ..bitart import Colour
from ..sessions import Session
from ..tokens import Report
from . import look, wrappedart
from .formparts import keys_html
from .handover import label
from .stats import Worker

NIGHT = "#0a0a0d"  # editorial obsidian stage ground
FRAME = look.LINE
PICKED = look.LIFTED  # active pill surface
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


def pills_html(words: list[str], picked: str, labels: dict[str, str] | None = None,
               links: dict[str, str] | None = None) -> str:
    """Words side by side, the one picked marked, as the terminal's pills: ' ● word ' on a ground of its own,
    '○ word' in grey. When links is given, each pill is clickable."""
    out = []
    for word in words:
        shown = (labels or {}).get(word, word)
        pill = (look.styled(f" ● {shown} ", f"bold {look.TEXT} on {PICKED}") if word == picked
                else look.styled(f"○ {shown}", wrappedwords.MUTED))
        if links and word in links:
            pill = f'<a href="{links[word]}" style="text-decoration:none;">{pill}</a>'
        out.append(pill)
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
        view_shape, view_slide = d.active_view()
        elapsed = max(0.0, time.monotonic() - self._started)
        progress = min(1.0, elapsed / wrappedart.ENTRANCE_SECONDS)
        return wrappedart.render_image(d.week, d.rgb, view_shape, view_slide, progress=progress, names=d.names,
                                       t=elapsed)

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
        view_shape, view_slide = d.active_view()
        base_w, base_h = wrappedart.WIDE_SIZE if view_shape == "wide" else wrappedart.STORY_SIZE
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
        clip.addRoundedRect(QRectF(ox, oy, draw_w, draw_h), look.RADIUS, look.RADIUS)
        painter.setClipPath(clip)
        painter.translate(ox, oy)
        painter.scale(scale, scale)
        wrappedart.paint_card(painter, d.week, d.rgb, view_shape, view_slide, progress=progress, names=d.names,
                              t=elapsed)
        painter.resetTransform()
        painter.setClipping(False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(look.qcolor(look.LINE))
        painter.drawRoundedRect(QRectF(ox + 0.5, oy + 0.5, draw_w - 1.0, draw_h - 1.0), look.RADIUS, look.RADIUS)
        painter.end()


SLIDE_TAB_LABELS = {
    "you": "You",
    "tokens": "Tokens",
    "time": "Time",
    "sessions": "Sessions",
    "tools": "Tools",
    "projects": "Projects",
    "highlights": "Milestones",
    "summary": "Summary",
}


class WrappedDialog(QDialog):
    """The week's card, to share, save or copy. Esc (or W) closes it. Window-modal, never waited on."""

    def __init__(self, parent: QWidget | None, report: Report, sessions: dict[str, Session], accent: str,
                 worker: Worker | None = None) -> None:
        super().__init__(parent)
        self.week = wrapped.week(report, dict(sessions))
        self.accent, self.rgb = accent, rgb(accent)
        self.shape = "wide"
        self.slide = wrapped.SLIDES[0]
        self.poster_preview = False
        self.period = 0 if self.week.whole else self.week.days
        self.names = False  # the top project's name on the tools/projects slides
        self.counting = False
        self._exporting = False
        self.worker = worker or Worker(self)
        self.setWindowTitle("tabmancer Wrapped")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.resize(1080, 800)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 12)
        box.setSpacing(8)
        top = QHBoxLayout()
        self.heading = label("")
        self.heading.setOpenExternalLinks(False)
        self.heading.linkActivated.connect(self._on_link)
        self.shapes = label("")
        self.shapes.setOpenExternalLinks(False)
        self.shapes.linkActivated.connect(self._on_link)
        top.addWidget(self.heading, 1)
        top.addWidget(self.shapes)
        box.addLayout(top)

        slide_bar = QHBoxLayout()
        slide_bar.setContentsMargins(0, 0, 0, 0)
        slide_bar.setSpacing(2)
        self.slide_btns: dict[str, QPushButton] = {}
        for s_key in wrapped.SLIDES:
            btn = self._pill_btn(SLIDE_TAB_LABELS.get(s_key, s_key.title()),
                                 lambda _=False, k=s_key: self._jump(k))
            btn.setProperty("slideTab", "true")
            self.slide_btns[s_key] = btn
            slide_bar.addWidget(btn)
        slide_bar.addStretch(1)
        self.preview_poster_btn = self._pill_btn("★ Poster Preview", self._toggle_poster_preview)
        self.preview_poster_btn.setProperty("slideTab", "true")
        self.preview_poster_btn.setToolTip("Live-preview the vertical 1080×1920 All-in-One Story Poster")
        slide_bar.addWidget(self.preview_poster_btn)
        tab_strip = QFrame()
        tab_strip.setObjectName("wrapped-tabs")
        tab_strip.setStyleSheet(f"QFrame#wrapped-tabs {{ background: transparent; border: none; border-bottom: 1px solid {look.LINE}; }}")
        tab_strip.setLayout(slide_bar)
        box.addWidget(tab_strip)

        self.view = CardView(self)
        box.addWidget(self.view, 1)
        bar_rule = QFrame()
        bar_rule.setFixedHeight(1)
        bar_rule.setStyleSheet(f"background:{look.SUBLINE}; border:none;")
        box.addWidget(bar_rule)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.prev_btn = self._pill_btn("← Prev", lambda: self._step(-1))
        self.slide_badge = label("")
        self.next_btn = self._pill_btn("Next →", lambda: self._step(1))
        self.names_btn = self._pill_btn("Names: Off (n)", self._toggle_names)
        self.save_btn = self._pill_btn("Save (s)", self.save_png)
        self.gif_btn = self._pill_btn("GIF (g)", self.save_moving)
        self.copy_btn = self._pill_btn("Copy (c)", self.copy)
        self.reel_btn = self._pill_btn("▶ Story Video (v)", self.save_story_reel, primary=True)
        self.poster_btn = self._pill_btn("★ Story Poster (a)", self.save_story_poster)
        self.share_btn = self._pill_btn("Share… (p)", self._open_share_menu)
        bar.addWidget(self.prev_btn)
        bar.addWidget(self.slide_badge)
        bar.addWidget(self.next_btn)
        bar.addStretch(1)
        for btn in (self.names_btn, self.save_btn, self.gif_btn, self.copy_btn,
                    self.reel_btn, self.poster_btn, self.share_btn):
            bar.addWidget(btn)
        box.addLayout(bar)
        self.about = label("", wrap=True)
        box.addWidget(self.about)
        self.note = label("", wrap=True)
        box.addWidget(self.note)
        key_pairs = (*wrappedwords.KEY_PAIRS, ("v", "story video"), ("a", "story poster"))
        box.addWidget(label(keys_html(key_pairs), wrap=True))
        self.setStyleSheet(
            f"QDialog {{ background:{look.GROUND}; border:1px solid {look.LINE}; }} "
            f"QLabel {{ color:{look.TEXT}; }} "
            f"QPushButton {{ background:{look.RAISED}; color:{look.TEXT}; border:1px solid {look.LINE}; "
            f"border-radius:{look.RADIUS_SMALL}px; padding:4px 10px; font-weight:600; }} "
            f"QPushButton:hover {{ background:{look.LIFTED}; border-color:{look.EDGE_STRONG}; color:{look.TEXT}; }} "
            f"QPushButton:disabled {{ color:{look.DIM}; border-color:{look.SUBLINE}; }} "
            f"QPushButton[slideTab='true'] {{ background:transparent; color:{look.MUTED}; "
            f"border:none; border-bottom:2px solid transparent; border-radius:0px; padding:6px 11px; font-size:12px; font-weight:500; }} "
            f"QPushButton[slideTab='true']:hover {{ background:{look.HOVER}; color:{look.TEXT}; "
            f"border-top-left-radius:{look.RADIUS_SMALL}px; border-top-right-radius:{look.RADIUS_SMALL}px; }} "
            f"QPushButton[activeTab='true'] {{ background:{look.RAISED}; color:{look.TEXT}; "
            f"border:none; border-bottom:2px solid {self.accent}; border-top-left-radius:{look.RADIUS_SMALL}px; "
            f"border-top-right-radius:{look.RADIUS_SMALL}px; font-weight:600; }} "
            f"QPushButton[primary='true'] {{ background:{self.accent}; color:{look.GROUND}; "
            f"border:1px solid {self.accent}; font-weight:600; }} "
            f"QPushButton[primary='true']:hover {{ background:{look.TEXT}; border-color:{look.TEXT}; color:{look.GROUND}; }}"
        )
        self.finished.connect(self.deleteLater)
        self.show_words()

    def _pill_btn(self, text: str, slot, *, primary: bool = False) -> QPushButton:
        btn = QPushButton(text, self)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if primary:
            btn.setProperty("primary", "true")
        btn.clicked.connect(slot)
        return btn

    def active_view(self) -> tuple[str, str]:
        """The (shape, slide) currently live-rendered in CardView."""
        return ("story", "summary") if self.poster_preview else (self.shape, self.slide)

    def _toggle_poster_preview(self) -> None:
        self.poster_preview = not self.poster_preview
        self.show_words()

    def _step(self, delta: int) -> None:
        self.poster_preview = False
        self.slide = wrappedwords.stepped(self.slide, delta)
        self.show_words()

    def _jump(self, slide: str) -> None:
        if slide in wrapped.SLIDES and (slide != self.slide or self.poster_preview):
            self.poster_preview = False
            self.slide = slide
            self.show_words()

    def _toggle_names(self) -> None:
        self.names = not self.names
        self.show_words()

    def _on_link(self, target: str) -> None:
        if target.startswith("period:"):
            self.recount(int(target.split(":", 1)[1]))
        elif target.startswith("shape:"):
            picked = target.split(":", 1)[1]
            if picked in wrappedwords.SHAPES and (picked != self.shape or self.poster_preview):
                self.poster_preview = False
                self.shape = picked
                self.show_words()

    def _open_share_menu(self) -> None:
        pos = self.share_btn.mapToGlobal(self.share_btn.rect().topLeft())
        self.share_menu().popup(pos)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.setFocus()

    def show_words(self) -> None:
        """The heading, the shapes and the line under the card as they are now; the card drawn again."""
        heading = "".join(look.styled(w, s) for w, s in wrappedwords.title_parts(self.week, self.accent))
        period_links = {word: f"period:{days}" for days, word in wrappedwords.PERIODS.items()}
        heading += pills_html(list(wrappedwords.PERIODS.values()), wrappedwords.PERIODS.get(self.period, "week"),
                              links=period_links)
        if self.counting:
            heading += look.styled(*wrappedwords.COUNTING)
        self.heading.setText(heading)
        shape_links = {key: f"shape:{key}" for key in wrappedwords.SHAPES}
        self.shapes.setText(pills_html(list(wrappedwords.SHAPES), self.shape, wrappedwords.SHAPES, links=shape_links)
                            + look.styled("   f", wrappedwords.MUTED))
        idx = wrapped.SLIDES.index(self.slide) + 1 if self.slide in wrapped.SLIDES else 1
        self.slide_badge.setText(look.styled(f" {idx} / {len(wrapped.SLIDES)} ", wrappedwords.MUTED))
        self.names_btn.setText("Names: On (n)" if self.names else "Names: Off (n)")
        for s_key, btn in self.slide_btns.items():
            btn.setProperty("activeTab", "true" if (s_key == self.slide and not self.poster_preview) else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.preview_poster_btn.setProperty("activeTab", "true" if self.poster_preview else "false")
        self.preview_poster_btn.style().unpolish(self.preview_poster_btn)
        self.preview_poster_btn.style().polish(self.preview_poster_btn)
        if self.poster_preview:
            self.about.setText(
                look.styled("●  Story Poster (1080×1920)   ", f"bold {self.accent}")
                + look.styled("Live vertical poster preview — click ★ Story Poster (a) to save & copy, "
                              "or pick a slide to return.", wrappedwords.MUTED)
            )
        else:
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
            self._step(1 if key == Qt.Key.Key_Right else -1)
        elif text and text in "123":
            self.recount(list(wrappedwords.PERIODS)[int(text) - 1])
        elif text == "f":
            self.poster_preview = False
            self.shape = wrappedwords.turned(self.shape)
            self.show_words()
        elif text == "n":
            self.names = not self.names
            self.show_words()
        elif text == "s":
            self.save_png()
        elif text == "g":
            self.save_moving()
        elif text == "c":
            self.copy()
        elif text == "v":
            self.save_story_reel()
        elif text == "a":
            self.save_story_poster()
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

    def _set_exporting(self, busy: bool) -> None:
        self._exporting = busy
        self.gif_btn.setEnabled(not busy)
        self.reel_btn.setEnabled(not busy)

    def save_moving(self) -> None:
        if self._exporting:
            return
        self._set_exporting(True)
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
            self.worker.run(_save, self._moving_done)
        else:
            self.worker.run(lambda: wrappedwords.saved_moving(week, self.rgb, shape, slide, names), self._moving_done)

    def _moving_done(self, note: Note) -> None:
        self._set_exporting(False)
        self.say(note)

    def save_png(self) -> None:
        self.say(wrappedwords.saved(self.canvas(), self.week, self.shape, self.slide))

    def copy(self) -> None:
        """The card on the clipboard as the window's own (QClipboard), on every system."""
        image = wrappedart.render_image(self.week, self.rgb, self.shape, self.slide, names=self.names)
        QGuiApplication.clipboard().setImage(image)
        self.say(wrappedwords.COPIED if not image.isNull() else wrappedwords.NOT_COPIED)

    def save_story_poster(self) -> None:
        """Save and copy a single 1080x1920 vertical All-in-One Story Poster combining every highlight."""
        canvas = wrappedart.draw_canvas(self.week, self.rgb, shape="story", slide="summary", names=self.names)
        try:
            path = card.save(canvas, wrapped.filename(self.week, "story", "poster"))
        except OSError as error:
            self.say(Note(f"The Story Poster was not saved: {error}", "error", 10))
            return
        QGuiApplication.clipboard().setImage(canvas.image)
        share.reveal(path)
        self.say(Note(f"Saved All-in-One Story Poster as {path.name} (copied & folder opened — ready for Stories!).",
                      seconds=12))

    def save_story_reel(self) -> None:
        """Stitch all slides into one vertical Instagram-ready Story Video (.mp4 or animated .gif)."""
        if self._exporting:
            return
        self._set_exporting(True)
        self.say(Note(f"Rendering all {len(wrapped.SLIDES)} slides into a vertical Story Video…", seconds=30))
        week, names = self.week, self.names
        images = wrappedart.render_reel_frames(week, self.rgb, "story", names, fps=15, per_slide_frames=22)

        def _export() -> tuple[Path | None, str, str]:
            try:
                path, fmt = wrappedart.export_story_reel(images, week, self.rgb, "story", fps=15)
                return path, fmt, ""
            except OSError as error:
                return None, "", str(error)

        self.worker.run(_export, self._story_reel_done)

    def _story_reel_done(self, result: tuple[Path | None, str, str]) -> None:
        self._set_exporting(False)
        path, fmt, err = result
        if err or path is None:
            self.say(Note(f"Story Video was not saved: {err}", "error", 10))
            return
        QGuiApplication.clipboard().setText(wrapped.words(self.week))
        share.reveal(path)
        self.say(Note(f"Saved {fmt} as {path.name} (caption copied & folder opened — ready for Stories / Reels!).",
                      seconds=12))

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
        reel_act = menu.addAction(
            f"&v   Story Video  all {len(wrapped.SLIDES)} slides stitched into one vertical video (MP4 / GIF)")
        reel_act.triggered.connect(lambda _=False: self.save_story_reel())
        poster_act = menu.addAction("&a   Story Poster one 1080×1920 All-in-One poster with every highlight")
        poster_act.triggered.connect(lambda _=False: self.save_story_poster())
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
