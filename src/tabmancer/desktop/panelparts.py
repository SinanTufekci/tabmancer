"""What the side panels are made of: the faces of Space at a panel's size, a team's members a line each, who wants
something of you, words cut to so many lines, facts two beside each other, a button with its key at its right end.

Drawn, each in one paint of what is shown; nothing in here moves by itself. What is cut says itself whole on
hover, and a fact is copied whole with a right click."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QIcon, QPainter, QPen, QTextLayout, QTextOption
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QPushButton, QSizePolicy, QToolTip, QWidget

from . import faces, look, signs

GREY = "#a3a3ad"  # a face no one gave a colour
ENTER = "⏎"  # Enter's key on a button
PICTURE = 14.0  # a button's picture, its height in pixels
LEFT, RIGHT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
CUT = Qt.TextElideMode.ElideRight


@dataclass(frozen=True)
class Face:
    """One as Space shows it."""

    name: str = ""
    cli: str = "claude"
    state: str = "idle"  # faces.STATES' words, idle for none
    live: bool = True
    lead: bool = False
    tint: str = GREY
    mark: str = ""  # why it stopped (graphspace.Member.mark)
    activity: str = ""  # what it does now, in a few words
    key: str = ""  # whose it is: "team/member", or a lone session's id (facemarks)


def draw_face(p: QPainter, face: Face, at: QPointF, r: float, *, ring: bool = True, badge: bool = True,
              lead: bool | None = None) -> None:
    """A face at rest: ring, its state's round it; badge, the sign of one that needs you or stopped."""
    small = r < 14
    if not face.live:
        faces.closed(p, at, r, face.cli, face.tint, 255.0, seen=max(r, 8.0), key=face.key)
    else:
        if ring:
            size, signed = 0.8 if small else 1.0, badge and face.state in ("needs", "stopped")
            faces.ring(p, at, faces.ring_at(r, face.cli, size), face.state, size=size, cli=face.cli,
                       lead=face.lead if lead is None else lead, sign=signed)
        faces.head(p, at, r, face.cli, face.tint, face.state, lead=face.lead if lead is None else lead,
                   seen=max(r, 8.0), key=face.key)
        faces.eyes(p, at, r, face.state, seen=max(r, 8.0), key=face.key)
    if badge and face.state in ("needs", "stopped"):
        faces.badge(p, at, r, face.state, face.mark, size=0.75 if small else 1.1, cli=face.cli)


def lines_of(words: str, font, width: float, most: int) -> tuple[list[str], bool]:
    """Words in lines of that width, most of them at most: (the lines, whether that cut any)."""
    words = " ".join(words.split())
    if not words or width < 8:
        return [], False
    laid = QTextLayout(words, font)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    laid.setTextOption(option)
    laid.beginLayout()
    starts = []
    while len(starts) <= most:
        line = laid.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        starts.append((line.textStart(), line.textLength()))
    laid.endLayout()
    out = [words[at:at + long].strip() for at, long in starts]
    if len(out) <= most:
        return out, False
    rest = words[starts[most - 1][0]:]
    return [*out[:most - 1], QFontMetricsF(font).elidedText(rest, CUT, width)], True


class CutLabel(QLabel):
    """Words in so many lines at most; cut, they say themselves whole on hover. text() is all of them."""

    def __init__(self, font, colour: str = look.TEXT, most: int = 1) -> None:
        super().__init__()
        self.setFont(font)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.words, self.most, self.tip, self.is_cut = "", most, "", False
        self.colour = ""
        self.set_colour(colour)

    def set_colour(self, colour: str) -> None:
        if colour != self.colour:
            self.colour = colour
            self.setStyleSheet(f"color: {colour}; background: transparent;")

    def say(self, words: str, colour: str = "", *, most: int = 0, tip: str = "") -> None:
        """tip: said on hover, under the words themselves where they are cut."""
        if colour:
            self.set_colour(colour)
        most = most or self.most
        if (words, most, tip) != (self.words, self.most, self.tip):
            self.words, self.most, self.tip = words, most, tip
            self.fit()
            self.updateGeometry()
        self.setVisible(bool(words))

    def fit(self) -> None:
        shown, self.is_cut = lines_of(self.words, self.font(), self.width(), self.most)
        QLabel.setText(self, "\n".join(shown))
        self.setToolTip("<p>" + "<br>".join(escape(part) for part in (self.words if self.is_cut else "", self.tip) if part) + "</p>"
                        if self.is_cut or self.tip else "")

    def text(self) -> str:
        return self.words

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        count = max(1, len(lines_of(self.words, self.font(), width, self.most)[0]))
        metrics = self.fontMetrics()
        return metrics.height() + (count - 1) * metrics.lineSpacing()

    def sizeHint(self) -> QSize:
        width = self.width() if self.width() > 60 else 320
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:
        return QSize(20, self.fontMetrics().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.fit()
            self.updateGeometry()


class Painted(QWidget):
    """As tall as what it draws is at its width; tips: what each of its places says on hover."""

    def __init__(self) -> None:
        super().__init__()
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.shown: object = None

    def tall(self, width: int) -> float:
        raise NotImplementedError

    def draw(self, p: QPainter, width: int) -> None:
        raise NotImplementedError

    def tip_at(self, at: QPointF) -> str:
        return ""

    def told(self, what: object) -> bool:
        """Something else than it shows now."""
        if what == self.shown:
            return False
        self.shown = what
        self.updateGeometry()
        self.update()
        return True

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return int(self.tall(width) + 0.999)

    def sizeHint(self) -> QSize:
        width = self.width() if self.width() > 60 else 320
        return QSize(width, self.heightForWidth(width))

    def minimumSizeHint(self) -> QSize:
        return QSize(20, 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.updateGeometry()

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            tip = self.tip_at(QPointF(event.pos()))
            if tip:
                QToolTip.showText(event.globalPos(), "<p>" + escape(tip).replace("\n", "<br>") + "</p>", self)
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.draw(p, self.width())
        p.end()


def write(p: QPainter, words: str, font, colour: str, x: float, y: float, w: float, align=LEFT) -> float:
    """One line, cut to its room; where it ends."""
    metrics = QFontMetricsF(font)
    words = metrics.elidedText(words, CUT, max(0.0, w))
    p.setFont(font)
    p.setPen(QColor(colour))
    p.drawText(QRectF(x, y, w + 2, metrics.height()), int(align), words)
    return x + metrics.horizontalAdvance(words)


class Run(Painted):
    """Parts beside each other in their colours, in one line; cut, whole on hover. text(): as HTML."""

    def __init__(self, size: float = 9.0) -> None:
        super().__init__()
        self.font_of, self.parts, self.more = look.ui_font(size), [], ""

    def say(self, parts: list[tuple[str, str]], tip: str = "") -> None:
        self.parts, self.more = [part for part in parts if part[0]], tip
        self.told((self.parts, tip))
        self.setVisible(bool(self.parts))

    def text(self) -> str:
        return "".join(look.span(words, colour) for words, colour in self.parts)

    def words(self) -> str:
        return "".join(words for words, _ in self.parts)

    def tall(self, width: int) -> float:
        return QFontMetricsF(self.font_of).height()

    def draw(self, p: QPainter, width: int) -> None:
        x = 0.0
        for words, colour in self.parts:
            if x >= width - 6:
                break
            x = write(p, words, self.font_of, colour, x, 0, width - x)

    def tip_at(self, at: QPointF) -> str:
        cut = QFontMetricsF(self.font_of).horizontalAdvance(self.words()) > self.width()
        return "\n".join(part for part in (self.words() if cut else "", self.more) if part)


class FaceBox(QWidget):
    """Whose panel it is: one face, or a team's, its lead's large and the others' smaller beside it."""

    R, SMALL, MOST = 19.0, 11.8, 5

    def __init__(self) -> None:
        super().__init__()
        self.faces: list[Face] = []
        self.rings = True
        self.set([])

    def set(self, crew: list[Face], rings: bool = True) -> None:
        """rings: the state's ring and sign, in Space's colours; beside the table its words say it, in the table's."""
        crew = sorted(crew, key=lambda face: not face.lead)[:self.MOST]
        self.setVisible(bool(crew))
        if (crew, rings) == (self.faces, self.rings) and self.minimumWidth():
            return
        self.faces, self.rings = crew, rings
        beside = self.R * 0.55 + (len(crew) - 1) * self.SMALL * 1.7 + self.SMALL if len(crew) > 1 else self.R + 5
        self.setFixedSize(int(self.R + 5 + beside + 1), int(2 * self.R + 5 + self.head_room()))
        self.setToolTip("" if len(crew) < 2 else ", ".join(face.name for face in crew))
        self.update()

    def head_room(self) -> int:
        """Over the first face: a lead's antenna, or its ring."""
        return 11 if self.faces and self.faces[0].lead and self.faces[0].live else 5

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x, y = self.R + 5, self.R + self.head_room()
        for k, face in reversed(list(enumerate(self.faces))):
            r = self.R if k == 0 else self.SMALL
            at = QPointF(x, y) if k == 0 else QPointF(x + self.R * 0.55 + k * self.SMALL * 1.7, y + self.R - self.SMALL)
            if len(self.faces) > 1:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(look.CARD))
                p.drawEllipse(at, r + 2.5, r + 2.5)
            alone = len(self.faces) == 1
            draw_face(p, face, at, r, ring=alone and self.rings, badge=alone and self.rings)
        p.end()


class Full(QWidget):
    """How full its context is: a thin bar all across, in the face's colour, warmer as it fills."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(3)
        self.share, self.tint = 0.0, GREY

    def set(self, share: float | None, tint: str) -> None:
        self.setVisible(share is not None)
        if share is not None and (share, tint) != (self.share, self.tint):
            self.share, self.tint = share, tint
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        faces.bar(p, QRectF(0, 0, self.width(), self.height()), self.share, self.tint, 255.0)
        p.end()


@dataclass(frozen=True)
class CrewLine:
    """A team's member in its team's panel."""

    face: Face
    ink: str  # its name's
    state: str
    colour: str  # its state's
    facts: str  # at the right end, cut to its room
    whole: str  # all that is said of it, a line each: on hover
    wants: str = ""  # what it wants of you, in its own words ('' for nothing)


class Crew(Painted):
    """A team's members, a line each; whole on hover."""

    ROW = 29

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[CrewLine] = []
        self.rings = True

    def set(self, lines: list[CrewLine], rings: bool) -> None:
        self.lines, self.rings = lines, rings
        self.told((lines, rings))
        self.setVisible(bool(lines))

    def tall(self, width: int) -> float:
        return self.ROW * len(self.lines)

    def draw(self, p: QPainter, width: int) -> None:
        name, small, quiet = look.ui_font(9.2, True), look.ui_font(8.8), look.ui_font(8.2)
        mid = (self.ROW - QFontMetricsF(name).height()) / 2
        for k, line in enumerate(self.lines):
            top = k * self.ROW
            draw_face(p, line.face, QPointF(13, top + self.ROW / 2 + 1), 8.5, ring=self.rings, badge=self.rings, lead=False)
            x = write(p, line.face.name, name, line.ink, 32, top + mid, max(40.0, width * 0.34))
            x = write(p, line.state, small, line.colour, x + 8, top + mid + 0.5, max(0.0, width * 0.68 - x - 8))
            write(p, line.facts, quiet, look.DIM, x + 12, top + mid + 1, max(0.0, width - x - 14), RIGHT)

    def tip_at(self, at: QPointF) -> str:
        k = int(at.y() // self.ROW)
        return self.lines[k].whole if 0 <= k < len(self.lines) else ""


class Askers(Painted):
    """Who of a team wants something of you, and what, two at most: the others are in its list under it."""

    MOST, WORDS, R = 2, 3, 11.0

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[CrewLine] = []
        self.rings, self.most = True, self.WORDS

    def set(self, lines: list[CrewLine], rings: bool, most: int = WORDS) -> None:
        self.lines, self.rings, self.most = lines[:self.MOST], rings, most
        self.told((self.lines, rings, most))
        self.setVisible(bool(self.lines))

    def boxes(self, width: int) -> list[tuple[float, float, CrewLine, list[str]]]:
        font, y, out = look.ui_font(9.2), 0.0, []
        for line in self.lines:
            said, _ = lines_of(line.wants, font, width - 38, self.most)
            tall = max(32.0, 20 + len(said) * QFontMetricsF(font).lineSpacing())
            out.append((y, tall, line, said))
            y += tall + 8
        return out

    def tall(self, width: int) -> float:
        boxes = self.boxes(width)
        return boxes[-1][0] + boxes[-1][1] if boxes else 0

    def draw(self, p: QPainter, width: int) -> None:
        bold, plain = look.ui_font(9.6, True), look.ui_font(9.2)
        for y, _tall, line, said in self.boxes(width):
            draw_face(p, line.face, QPointF(16, y + 17), self.R, ring=self.rings, badge=self.rings, lead=False)
            x = write(p, line.face.name, bold, look.TEXT, 38, y, (width - 38) * 0.5)
            write(p, line.state, bold, line.colour, x + 8, y, width - x - 8)
            for k, words in enumerate(said):
                write(p, words, plain, look.TEXT, 38, y + 20 + k * QFontMetricsF(plain).lineSpacing(), width - 38)

    def tip_at(self, at: QPointF) -> str:
        return next((f"{line.face.name}: {line.wants or line.state}" for y, tall, line, _ in self.boxes(self.width())
                     if y <= at.y() < y + tall), "")


@dataclass(frozen=True)
class Fact:
    name: str
    words: str
    colour: str = look.TEXT


class Facts(Painted):
    """Facts two beside each other, each under its small name; one too long for half has a line of its own. Copied
    whole with a right click."""

    TALL, GAP, ONE = 37, 16, 18

    def __init__(self) -> None:
        super().__init__()
        self.facts: list[Fact] = []

    def set(self, facts: list[Fact]) -> None:
        self.facts = facts
        self.told(tuple(facts))

    def boxes(self, width: int) -> list[tuple[Fact, QRectF]]:
        metrics, half = QFontMetricsF(look.ui_font(8.8)), (width - self.GAP) / 2
        out, y, waiting = [], 0.0, None  # waiting: the free half of a line
        for fact in self.facts:
            if not fact.name:  # goes on from the one above: a line, no name over it
                out.append((fact, QRectF(0, y, width, self.ONE)))
                y, waiting = y + self.ONE, None
            elif metrics.horizontalAdvance(fact.words) <= half or width < 200:
                if waiting is None or width < 200:
                    out.append((fact, QRectF(0, y, half if width >= 200 else width, self.TALL)))
                    waiting, y = y, y + self.TALL
                else:
                    out.append((fact, QRectF(half + self.GAP, waiting, half, self.TALL)))
                    waiting = None
            else:
                out.append((fact, QRectF(0, y, width, self.TALL)))
                y += self.TALL
        return out

    def tall(self, width: int) -> float:
        return max((box.bottom() for _, box in self.boxes(width)), default=0.0)

    def draw(self, p: QPainter, width: int) -> None:
        small, font = look.ui_font(7.8), look.ui_font(8.8)
        for fact, box in self.boxes(width):
            if fact.name:
                write(p, fact.name, small, look.DIM, box.x(), box.y(), box.width())
            write(p, fact.words, font, fact.colour, box.x(), box.y() + (14 if fact.name else 0), box.width())

    def fact_at(self, at: QPointF) -> Fact | None:
        return next((fact for fact, box in self.boxes(self.width()) if box.contains(at)), None)

    def tip_at(self, at: QPointF) -> str:
        """The whole of one that is cut."""
        metrics = QFontMetricsF(look.ui_font(8.8))
        return next((fact.words for fact, box in self.boxes(self.width())
                     if box.contains(at) and metrics.horizontalAdvance(fact.words) > box.width()), "")

    def menu_at(self, at: QPointF) -> QMenu:
        menu = QMenu(self)
        fact = self.fact_at(at)
        if fact is not None:
            menu.addAction(f"Copy {fact.name.lower()}" if fact.name else "Copy this line",
                           lambda: QApplication.clipboard().setText(fact.words))
        menu.addAction("Copy all details", lambda: QApplication.clipboard().setText(self.plain()))
        return menu

    def contextMenuEvent(self, event) -> None:
        menu = self.menu_at(QPointF(event.pos()))
        menu.exec(event.globalPos())
        menu.deleteLater()

    def plain(self) -> str:
        return "\n".join(f"{fact.name}  {fact.words}".strip() for fact in self.facts)


class Fold(QPushButton):
    """A part's small heading that opens and closes it, its mark at the right end."""

    def __init__(self, words: str) -> None:
        super().__init__(words)
        self.opened = True
        self.setFlat(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedHeight(20)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def set_open(self, opened: bool) -> None:
        if opened != self.opened:
            self.opened = opened
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        ink = look.TEXT if self.underMouse() else look.MUTED
        write(p, self.text(), look.font(7.6, True), ink, 0, 3, self.width() - 20)
        signs.draw(p, "▾" if self.opened else "▸", self.width() - 7, 10, 11, ink)
        p.end()

    def enterEvent(self, event) -> None:
        self.update()

    def leaveEvent(self, event) -> None:
        self.update()


class Act(QPushButton):
    """An act of the panel: its picture, its words, its key at the right end. text() is the words, then the key. The one
    Enter does is a shade lighter; quiet: words only, for what should not be done by the way (Delete team); slim: a
    lower one with no ground, for what is only sometimes there."""

    TALL, SLIM = 30, 24

    def __init__(self, words: str, key: str = "", *, primary: bool = False, quiet: bool = False, slim: bool = False) -> None:
        super().__init__(f"{words}  {key}" if key else words)
        self.words, self.key, self.quiet, self.slim = words, key, quiet, slim
        self.setProperty("key", key)
        self.setProperty("primary", primary)
        self.setFont(look.ui_font(8.4 if quiet or slim else 8.6, primary))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def said_key(self) -> str:
        return ENTER if self.key == "Enter" else self.key

    def lead_in(self) -> int:
        """Before the words: the picture's room, where there is one."""
        return 0 if self.quiet else 9 if self.icon().isNull() else 28

    def sizeHint(self) -> QSize:
        words = QFontMetricsF(self.font()).horizontalAdvance(self.words)
        key = QFontMetricsF(look.font(8)).horizontalAdvance(self.said_key())
        return QSize(int(self.lead_in() + words + 5 + key + (0 if self.quiet else 7) + 1), 18 if self.quiet else self.SLIM if self.slim else self.TALL)

    def minimumSizeHint(self) -> QSize:
        return QSize(30, self.sizeHint().height())

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        primary, able, over = bool(self.property("primary")), self.isEnabled(), self.underMouse()
        ink = look.TEXT
        if self.quiet:
            ink = look.RED if over and able else look.MUTED
        else:
            ground = (look.HOVER if not able or self.isDown() else look.LIFTED if primary or over
                      else look.CARD if self.slim else look.RAISED)
            edge = look.SUBLINE if not able else look.EDGE_STRONG if primary or over else look.LINE
            p.setPen(QPen(QColor(edge), 1.0))
            p.setBrush(QColor(ground))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS_SMALL, look.RADIUS_SMALL)
            if not self.icon().isNull():
                size = self.iconSize()
                wide, tall = size.width() * PICTURE / size.height(), PICTURE
                picture = self.icon().pixmap(size * 2, QIcon.Mode.Normal if able else QIcon.Mode.Disabled)
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.drawPixmap(QRectF(8, (self.height() - tall) / 2, wide, tall), picture, QRectF(picture.rect()))
        if not able:
            ink = look.DIM
        key_font, metrics = look.font(8), QFontMetricsF(self.font())
        key = QFontMetricsF(key_font).horizontalAdvance(self.said_key())
        end = self.width() - (0 if self.quiet else 7) - key
        write(p, self.said_key(), key_font, look.DIM, end, (self.height() - QFontMetricsF(key_font).height()) / 2, key + 1)
        write(p, self.words, self.font(), ink, self.lead_in(), (self.height() - metrics.height()) / 2, end - 4 - self.lead_in())
        p.end()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.update()
