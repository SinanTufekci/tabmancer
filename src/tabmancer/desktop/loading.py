"""The card over the empty Sessions panel while the window's first reading goes (Sinan's pick A, 2026-12-02): Bit
beside it, a line filling as the transcripts are read ('31 of 78 transcripts'), and the steps (your sessions, then
teams), the one under way bright. It goes once the first reading is in (about two seconds on a usual start: the
tokens and the plan limits come after it, in their own places). A reading that fails turns it amber and says why,
with Try again; tabmancer tries again by itself at the next poll too, so it never waits on for nothing. It is still
(no motion), so Reduce motion has nothing to hold; with Bit away (b) the card has no Bit either."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QPushButton, QWidget

from .. import bitart
from ..store import SESSIONS_STEP, TEAMS_STEP
from . import bitpet, look

TITLE = "Reading your sessions…"
FAILED = "Could not read your sessions"
FAILED_SUB = "The reading stopped; nothing was changed. tabmancer tries again by itself too."
TRY_AGAIN = "Try again"
STEPS = ((SESSIONS_STEP, "your sessions"), (TEAMS_STEP, "teams"))
SESSIONS_SHARE = 0.85  # of the line, the transcripts' part; the teams the rest
SIZE = (640, 166)
BIT_SCALE = 2
GAP = 22


def transcripts_words(done: int, of: int) -> str:
    if not of:
        return "No transcripts in these days yet"
    return f"{done} of {of} transcripts"


class LoadingCard(QWidget):
    """The card, centred over the widget it is given (the Sessions panel's card), till done()."""

    retry = Signal()  # Try again, after a reading failed

    def __init__(self, over: QWidget, accent: str, with_bit: bool = True) -> None:
        super().__init__(over)
        self.setObjectName("loadingcard")
        self.accent = accent
        self.with_bit = with_bit
        self.step, self.done_files, self.of = SESSIONS_STEP, 0, 0
        self.error = ""
        self.bit = bitpet.sprite(bitart.Frame(bitart.Pose(prop="gear", look=(0.0, 0.3), beacon=0.9)))
        self.again = QPushButton(TRY_AGAIN, self)
        self.again.setObjectName("tryagain")
        self.again.setFont(look.ui_font(9))
        self.again.setCursor(Qt.CursorShape.PointingHandCursor)
        self.again.setStyleSheet(f"QPushButton#tryagain {{ color:{accent}; background:transparent;"
                                 f" border:1px solid {accent}; border-radius:{look.RADIUS_SMALL}px;"
                                 f" padding:4px 14px; }} QPushButton#tryagain:hover {{ background:{look.HOVER}; }}")
        self.again.clicked.connect(self.retry)
        self.again.hide()
        self.resize(*SIZE)
        over.installEventFilter(self)
        self.place()
        self.raise_()
        self.show()

    # --- what it says ---------------------------------------------------------------------------

    def told(self, step: str, done: int, of: int) -> None:
        """A step of the reading (DashboardStore.progress, by the relay): the transcripts read so far, or the teams."""
        if step == SESSIONS_STEP:
            self.done_files, self.of = done, of
        self.step, self.error = step, ""
        self.again.hide()
        self.update()

    def failed(self, error: str) -> None:
        """The reading failed: why, and Try again (the window shows Bit on its floors meanwhile)."""
        self.error = error
        self.with_bit = False  # Bit is on its floors from now on (the window's): never two of it
        self.again.show()
        self.place_button()
        self.update()

    def share(self) -> float:
        """How much of the line is full: the transcripts read, then the teams."""
        if self.step == TEAMS_STEP:
            return SESSIONS_SHARE + (1 - SESSIONS_SHARE) / 2
        return SESSIONS_SHARE * (self.done_files / self.of if self.of else 0.0)

    def sub_words(self) -> str:
        if self.error:
            return FAILED_SUB
        if self.step == TEAMS_STEP:
            return f"{transcripts_words(self.of, self.of)} read · now your teams"
        return transcripts_words(self.done_files, self.of) + " · later starts read only what changed"

    # --- where it is ----------------------------------------------------------------------------

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.parent() and event.type() == QEvent.Type.Resize:
            self.place()
        return False

    def place(self) -> None:
        """Centred in the panel, a little above its middle; narrower in a narrow panel."""
        over = self.parentWidget()
        wide = min(SIZE[0], max(320, over.width() - 32))
        self.resize(wide, SIZE[1])
        self.move((over.width() - wide) // 2, max(8, (over.height() - SIZE[1]) // 2 - 60))
        self.place_button()

    def text_left(self) -> int:
        return GAP + (self.bit.width() * BIT_SCALE + GAP if self.with_bit and not self.error else 0)

    def place_button(self) -> None:
        self.again.adjustSize()
        self.again.move(self.text_left(), 112)

    # --- drawn ----------------------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(look.LINE), 1))
        p.setBrush(QColor(look.PANEL))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS, look.RADIUS)
        if self.with_bit and not self.error:
            side = self.bit.size() * BIT_SCALE
            p.drawPixmap(QRect(GAP, (self.height() - side.height()) // 2, side.width(), side.height()), self.bit)
        left = self.text_left()
        right = self.width() - 26
        p.setFont(look.ui_font(13, bold=True))
        p.setPen(QColor(look.AMBER if self.error else look.TEXT))
        p.drawText(left, 46, FAILED if self.error else TITLE)
        p.setFont(look.ui_font(9.5))
        p.setPen(QColor(look.MUTED))
        p.drawText(QRect(left, 56, right - left, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   p.fontMetrics().elidedText(self.sub_words(), Qt.TextElideMode.ElideRight, right - left))
        if self.error:
            p.setPen(QColor(look.TEXT))
            p.drawText(QRect(left, 80, right - left, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(self.error, Qt.TextElideMode.ElideRight, right - left))
            p.end()
            return
        line = QRectF(left, 92, right - left, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(look.LINE))
        p.drawRoundedRect(line, 3, 3)
        if self.share() > 0:
            p.setBrush(QColor(self.accent))
            p.drawRoundedRect(QRectF(line.x(), line.y(), line.width() * self.share(), line.height()), 3, 3)
        x, now = left, [name for name, _ in STEPS].index(self.step)
        for index, (_, words) in enumerate(STEPS):
            said = ("✓ " if index < now else "● " if index == now else "○ ") + words
            p.setPen(QColor(look.GREEN if index < now else look.TEXT if index == now else look.DIM))
            p.drawText(x, 130, said)
            x += p.fontMetrics().horizontalAdvance(said) + 18
        p.end()
