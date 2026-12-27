"""docs/session-space.webp: Space (GraphSpace itself, offscreen) for some twenty seconds: two teams of mixed CLIs
(Claude Code round, Antigravity square, Codex six-sided) and lone sessions beside them; a message in a team, a question to
another team and its answer, a member's question to you answered in its card, one long asleep poked awake, and mail to
one at work that stands beside it as a block till it is read. Demo names only. It is all played once before it is filmed, so the film starts as
it ends.

usage: uv run --with pillow python scripts/session_space_media.py [out.webp [preview.png]]"""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from itertools import pairwise
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw
from PySide6.QtCore import QPoint, QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPolygonF, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import asking, facemarks, teams
from tabmancer.asking import Asking, Option, Question
from tabmancer.desktop import look, signs, spacebubble
from tabmancer.desktop.graphspace import YOU, GraphSpace, Member, pair
from tabmancer.desktop.pixelheads import Known
from tabmancer.desktop.spacebubble import AnswerCard
from tabmancer.desktop.spacemessages import Spoken, Unread, Wire

WIDTH, HEIGHT = 960, 480
HEADER_H = 34
FPS = 20
DT = 1.0 / FPS
TOTAL_SECONDS = 22.5  # whole turns of everything that breathes, so the last picture goes over into the first
TOTAL_FRAMES = round(TOTAL_SECONDS * FPS)


def grab_frame(space: GraphSpace, caption: str, pointer: QPointF | None = None) -> Image.Image:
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
               "Space")

    f_sub = QFont(look.font(9.0))
    p.setFont(f_sub)
    p.setPen(QColor(look.MUTED))
    p.drawText(QRect(230, 6, WIDTH - 250, HEADER_H), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight),
               caption)

    # Render live GraphSpace into the card body
    space.render(p, QPoint(5, HEADER_H + 6), QRegion(), QWidget.RenderFlag.DrawChildren)
    if pointer is not None:
        p.translate(QPointF(5, HEADER_H + 6) + pointer)
        p.setPen(QPen(QColor(look.GROUND), 1.2))
        p.setBrush(QColor("#ffffff"))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in ((0, 0), (0, 15), (3.6, 11.8), (6.2, 17.4), (8.6, 16.3),
                                                            (6.1, 10.9), (10.9, 10.6))]))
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
        Member("shop", "qa", state="idle", cli="claude", model="sonnet 5.6", session="s-shop-qa", context=0.38),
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
    for name in ("shop", "docs-site"):  # what each wears, by its name; kept nowhere
        facemarks.greet(teams.Team(name, "", "", members=[teams.Member(m.name, lead=m.lead) for m in members if m.team == name]), keep=False)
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


# Where each stands: no letter's way goes over a word, and the question's card has room by its head.
HOMES = {"shop/lead": (-280, -20), "shop/api": (-110, 60), "shop/ui": (-400, 80), "shop/qa": (-390, -130),
         "docs-site/lead": (140, -10), "docs-site/writer": (300, 70), "docs-site/examples": (400, 0),
         "/s-web": (170, 150), "/s-api": (-60, -140), YOU: (20, 150)}
ASKED = Asking("0" * 32, "s-shop-qa", 0.0, (Question("How should customers sign in?", "Auth method?", (
    Option("A code by mail (Recommended)", "No password to forget."), Option("A password", "What most shops do."))),))

# What happens, by the second: a message, a member's state (and its question), the mail that waits; the words over it.
EVENTS: list[tuple[float, str, tuple]] = [
    (0.2, "send", ("shop/lead", "shop/api", "plain", 0.5)),
    (2.2, "send", ("shop/api", "docs-site/lead", "question", 0.3)),
    (5.0, "send", ("docs-site/lead", "shop/api", "answer", 0.3)),
    (7.0, "state", ("shop/qa", "asks", "Auth method?")),
    (7.9, "open", ()),
    (9.3, "pick", ()),
    (9.7, "answered", ("shop/qa",)),
    (13.0, "poke", ("shop/ui",)),
    (17.7, "state", ("shop/ui", "working")),  # as the hand has poked it twice and its eyes open
    (18.0, "state", ("shop/qa", "idle")),
    (18.1, "state", ("docs-site/examples", "working")),
    (18.6, "mail", ("docs-site/writer", "docs-site/examples")),
    (20.6, "state", ("shop/ui", "idle")),
    (21.2, "read", ()),
    (22.0, "state", ("docs-site/examples", "idle")),
]
CAPTIONS = [(0.0, "In a team, a message runs along the link"), (2.2, "To another team, along their line: a question turns back and waits"),
            (4.9, "...and its answer comes back"), (6.9, "A session asks you..."), (7.9, "...a click on its bubble, and you answer right there"),
            (9.7, "Your answer goes to it, and it works on"), (13.0, "Your word to one long asleep wakes it"),
            (18.5, "Mail to one at work stands beside it..."), (21.1, "...until it is read")]
POINTER = [(7.2, None), (7.85, "bubble"), (8.1, "bubble"), (9.1, "option"), (9.7, "option")]  # where your pointer is


def pointing(space: GraphSpace, card: AnswerCard, at: float) -> QPointF | None:
    """Your pointer now, gliding from one of POINTER to the next; None: not in the picture."""
    def spot(what: str | None) -> QPointF:
        if what == "bubble":
            return space.bubbles["shop/qa"].box.center()
        return QPointF(card.rows[0].mapTo(space, QPoint(120, 26))) if what and card.rows else QPointF(420, 330)

    for (since, a), (till, b) in pairwise(POINTER):
        if since <= at < till:
            share = (at - since) / (till - since)
            share = share * share * (3 - 2 * share)
            return spot(a) * (1 - share) + spot(b) * share
    return None


def play(space: GraphSpace, card: AnswerCard, clock: list[float], members: list[Member],
         links: dict[tuple[str, str], Wire]) -> Iterator[float]:
    """All of EVENTS once, a frame at a time: each frame's moment."""
    due = list(EVENTS)
    now = {m.key: m for m in members}

    def state(key: str, state: str, asks: str = "") -> None:
        now[key] = replace(now[key], state=state, asks=asks)
        space.set_members(list(now.values()), links, teams_known=2)

    def send(a: str, b: str, kind: str, weight: float) -> None:
        space.send(a, b, Spoken(a, b, kind, weight))

    def waits(unread: dict[str, list[Unread]]) -> None:
        space.set_mail({key: len(letters) for key, letters in unread.items()})
        space.scenes.know(Known(unread), clock[0])

    def mail(a: str, b: str) -> None:
        waits({b: [Unread((a, "", clock[0]), a, 0.3, clock[0])]})  # it waits before it is seen on its way, as in the app
        send(a, b, "plain", 0.3)

    def poke(key: str) -> None:
        space.send(YOU, key, Spoken(YOU, key, "own", own="wake"))

    def open_card() -> None:
        n = space.space.nodes["shop/qa"]
        head, r = space.to_screen(n.x, n.y).toPoint(), round(n.radius * space.cam.s)
        space.set_opened(n.session)
        card.drafts.clear()  # nothing picked yet, the second time round too
        card.show_for(ASKED, "shop", n.session, "qa · shop", space.colour_of(n), QRect(head - QPoint(r, r), QSize(2 * r, 2 * r)),
                      space.rect().adjusted(8, 8, -8, -8))
        card.opening.pause()

    def answered(key: str) -> None:
        words = card.words()
        card.state = "taken"
        card.leave()
        space.set_opened()
        state(key, "working")
        space.answer(key, "answer", words)

    for frame in range(TOTAL_FRAMES):
        at = frame * DT
        while due and due[0][0] <= at + 1e-9:
            _, kind, args = due.pop(0)
            {"send": send, "poke": poke, "state": state, "mail": mail, "read": lambda: waits({}),
             "open": open_card,
             "pick": lambda: card.rows[0].click(), "answered": answered}[kind](*args)
        if card.isVisible() and card.opening.currentTime() < spacebubble.OPENS:
            card.opening.setCurrentTime(card.opening.currentTime() + round(DT * 1000))
            card.place()
        clock[0] += DT
        space.on_frame()
        space.frames.stop()
        space.breaths.stop()
        yield at


def main(out_path: str | Path, preview_path: str | Path | None = None) -> None:
    look.fonts_for_offscreen()
    _app = QApplication.instance() or QApplication(["session-space-media"])

    assert TOTAL_SECONDS * signs.TURN % 360 == 0  # the working arc ends as it began
    clock = [10.0]
    space = GraphSpace(now=lambda: clock[0])
    space.set_canvas_mode(True)
    space.set_motion("full")
    space.resize(WIDTH - 10, HEIGHT - HEADER_H - 12)
    space.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    space.show()  # a space out of sight starts no flight of yours
    space.scenes.know(Known(), clock[0])
    flows, pick = space.flows, space.scenes.pick
    # What comes now and then is left out: each message goes in its kind's own way, the same each time the film is made.
    flows.pickers[:] = [lambda *said: way if (way := pick(*said)) is not None and way[0] in flows.telling else None]
    members, links = demo_world()
    # The question is a made-up one: nothing is written for it, nothing asks whether it still waits.
    spacebubble.DEAF, asking.answer, asking.state = 0.0, lambda *_: "", lambda _: "waiting"
    card = AnswerCard(look.accent(), space)
    space.set_homes({f"spot:{key}": {"x": x, "y": y, "order": [], "made": "", "seen": f"{date.today()}"}
                     for key, (x, y) in HOMES.items()})
    space.set_members(members, links, teams_known=2)
    space.settle()
    space.snap_still()
    space.cache = None

    for _ in play(space, card, clock, members, links):  # once unseen: the film starts as it ends
        pass
    frames = [grab_frame(space, next(words for since, words in reversed(CAPTIONS) if since <= at),
                         pointing(space, card, at))
              for at in play(space, card, clock, members, links)]

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        out,
        save_all=True,
        append_images=frames[1:],
        duration=round(1000 / FPS),
        loop=0,
        quality=56,  # 2.9 MB; at 78 it is 3.8, and only the faint dots of the ground look better
        method=4,
    )
    print(f"wrote {out} ({out.stat().st_size // 1024} KB, {len(frames)} frames, {TOTAL_SECONDS:.1f}s)")

    if preview_path is not None:
        picks = [30, 68, 190, 330]  # a message, a question between teams, one to you answered, one poked awake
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
