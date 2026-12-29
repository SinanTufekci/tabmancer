"""The inbox's parts that do not depend on where it stands (desktop/inboxnotes.py): a note's row, the note opened with
its answer box, the list of them, what you do with them."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import inbox
from tabmancer.desktop import inboxnotes, look
from tabmancer.desktop.inboxnotes import Inbox, Notes, Order, Slip
from tabmancer.desktop.panelparts import Face
from tabmancer.inbox import Note

look.fonts_for_offscreen()
NOW = 1_800_000_000.0


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def note(name: str, minutes: float = 5, words: str = "I need the test card number for the sandbox shop.", **more) -> Note:
    return Note(f"note-{name}", NOW - 60 * minutes, f"s-{name}", name, "shop", "claude", "C:/dev/shop", words, **more)


def slip(one: Note, **more) -> Slip:
    return Slip(one, Face(name=one.who, tint="#4db6a8", key=f"shop/{one.who}"), one.who, **more)


@pytest.fixture
def shown(qapp):
    """The list as a window has it: 296 pixels wide, shown, the pointer elsewhere."""
    made = []

    def make(*notes: Note, **more) -> Notes:
        view = Notes(look.ACCENT, now=lambda: NOW)
        made.append(view)
        view.resize(296, 600)
        view.set([slip(one, **more) for one in notes])
        view.show()
        qapp.processEvents()
        return view

    yield make
    for view in made:
        view.close()
        view.deleteLater()


def order_of(view: Notes) -> list[str]:
    """Who stands where, top to bottom, as it is laid out; the opened one in capitals."""
    parts = [(row.y(), row.slip.note.who) for row in view.rows.values() if row.isVisible()]
    if view.whole.isVisible():
        parts.append((view.whole.y(), view.whole.slip.note.who.upper()))
    return [who for _y, who in sorted(parts)]


# --- counts and words --------------------------------------------------------------------------------------


def test_the_count_is_of_sessions_that_need_something_and_not_of_notes():
    notes = [note("api"), note("ui", kind="tells"), note("old", read=True), note("gone", away=True, read=True)]
    notes.append(Note("note-again", NOW, "s-api", "api", "shop", "claude", "", "And the key of the live shop."))
    assert inboxnotes.calling(notes) == {"s-api"}
    assert inboxnotes.unread(notes) == 3


def test_a_member_without_a_session_id_is_still_somebody():
    assert inboxnotes.owner(Note("note-1234", NOW, "", "api", "shop", "agy", "", "x")) == "shop/api"


def test_under_an_opened_note_stands_how_it_came():
    assert inboxnotes.where_from(slip(note("api")), NOW) == "shop · left while it works · 5m ago"
    assert inboxnotes.where_from(slip(note("api", 0, left=False)), NOW) == "shop · read from its last reply · just now"
    assert inboxnotes.where_from(slip(note("api", 200, more=7)), NOW).endswith("3h ago · and 7 more this hour")


# --- what you do with them ---------------------------------------------------------------------------------


def test_reading_putting_away_and_bringing_back_are_kept(qapp):
    kept = inbox.leave("I need the key.", session_id="s1", who="api")
    box, told = Inbox(), []
    box.changed.connect(lambda: told.append([(one.read, one.away) for one in box.notes]))
    box.look_again()
    box.look_again()  # nothing new: nothing said
    assert box.read(kept.id) and box.read(kept.id) and box.put_away(kept.id) and box.bring_back(kept.id)
    assert told == [[(False, False)], [(True, False)], [(True, True)], [(True, False)]]


def test_what_could_not_be_kept_is_said_and_the_note_stays(qapp, monkeypatch):
    kept = inbox.leave("I need the key.", session_id="s1", who="api")
    box, said = Inbox(), []
    box.failed.connect(said.append)
    box.look_again()
    monkeypatch.setattr(inbox, "put_away", lambda _ids: False)
    assert not box.put_away(kept.id)
    assert len(said) == 1 and "could not be put away" in said[0]
    assert not box.notes[0].away


def test_only_what_comes_after_the_first_look_is_new(qapp):
    inbox.leave("From before.", session_id="s1", who="api")
    box, came = Inbox(), []
    box.came.connect(lambda notes: came.append([one.words for one in notes]))
    box.look_again()
    box.look_again()
    assert came == []
    kept = inbox.leave("I need the key.", session_id="s2", who="ui")
    box.look_again()
    box.put_away(kept.id)
    box.bring_back(kept.id)
    box.look_again()
    assert came == [["I need the key."]]  # nor when it is brought back


def test_newer_words_of_a_shared_note_are_new(qapp):
    box, came = Inbox(), []
    box.came.connect(lambda notes: came.extend(one.words for one in notes))
    box.look_again()
    for k in range(inbox.AN_HOUR + 3):
        inbox.leave(f"Word {k}.", session_id="s1", who="api")
        box.look_again()
    assert came == [f"Word {k}." for k in range(inbox.AN_HOUR + 3)]


# --- the list ----------------------------------------------------------------------------------------------


def test_notes_that_come_while_it_is_held_wait_and_are_counted():
    order, a, b, c = Order(), note("a"), note("b"), note("c")
    assert order.take([b, a], False) == [b, a]
    assert order.take([c, b, a], True) == [b, a] and order.waiting == 1
    assert order.take([c, a], True) == [a]  # put away elsewhere: gone at once
    assert order.take([c, a], False) == [c, a] and order.waiting == 0


def test_a_new_note_does_not_move_the_one_under_the_pointer(shown, qapp):
    view, waits = shown(note("api"), note("ui", 9)), []
    view.waits.connect(waits.append)
    api = view.rows["note-api"]
    view.hold(True)
    was = api.y()
    view.set([slip(note("lead", 0)), slip(note("api")), slip(note("ui", 9))])
    qapp.processEvents()
    assert order_of(view) == ["api", "ui"] and api.y() == was and waits == [1]
    view.hold(False)
    qapp.processEvents()
    assert order_of(view) == ["lead", "api", "ui"] and view.rows["note-api"] is api and waits == [1, 0]


def test_a_click_opens_a_note_in_its_place_and_its_first_line_folds_it(shown, qapp):
    view, opened = shown(note("lead"), note("api", 6), note("ui", 9)), []
    view.opened.connect(opened.append)
    QTest.mouseClick(view.rows["note-api"], Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert order_of(view) == ["lead", "API", "ui"] and opened == ["note-api"]
    view.set([slip(note("lead")), slip(note("api", 6, read=True)), slip(note("ui", 9))])  # read again, as it is read now
    qapp.processEvents()
    assert order_of(view) == ["lead", "API", "ui"]
    QTest.mouseClick(view.whole.head, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert order_of(view) == ["lead", "api", "ui"] and opened == ["note-api"]


def test_a_draft_survives_new_notes_another_note_and_folding(shown, qapp):
    view = shown(note("lead"), note("api", 6))
    view.open("note-api")
    QTest.keyClicks(view.whole.box.line, "4242")
    view.set([slip(note("ui", 0)), slip(note("lead")), slip(note("api", 6))])
    assert view.whole.box.line.text() == "4242"
    view.open("note-lead")
    assert view.whole.box.line.text() == ""
    view.open("note-api")
    assert view.whole.box.line.text() == "4242"


def test_an_answer_goes_once_and_its_words_stay_until_it_has_gone(shown, qapp):
    view, sent = shown(note("api"), note("ui", 9)), []
    view.answered.connect(lambda one, words: sent.append((one, words)))
    view.open("note-api")
    box = view.whole.box
    QTest.keyClicks(box.line, "  ")
    QTest.keyClick(box.line, Qt.Key.Key_Return)
    assert sent == []  # nothing to send
    QTest.keyClicks(box.line, "4242")
    QTest.keyClick(box.line, Qt.Key.Key_Return)
    QTest.keyClick(box.line, Qt.Key.Key_Return)
    QTest.mouseClick(box.button, Qt.MouseButton.LeftButton)
    assert sent == [("note-api", "4242")] and box.button.text() == "Sending…"
    view.open("note-ui")
    assert not box.going  # another note's box
    view.open("note-api")
    assert box.going
    view.refused("note-api")
    assert box.line.text().strip() == "4242" and not box.going
    QTest.keyClick(box.line, Qt.Key.Key_Return)
    view.sent("note-api")
    assert len(sent) == 2 and box.line.text() == "" and not view.drafts


def test_enter_in_the_box_is_not_the_window_s(shown):
    view = shown(note("api"))
    view.open("note-api")
    enter = QKeyEvent(QEvent.Type.ShortcutOverride, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
    enter.ignore()
    QApplication.sendEvent(view.whole.box.line, enter)
    assert enter.isAccepted()


def test_the_buttons_say_what_is_wanted_with_which_note(shown):
    view, wanted = shown(note("api")), []
    for name in ("tab_wanted", "away_wanted", "back_wanted"):
        getattr(view, name).connect(lambda one, name=name: wanted.append((name, one)))
    view.open("note-api")
    whole = view.whole
    assert not whole.back.isVisible()
    whole.tab.click()
    whole.away.click()
    view.set([slip(note("api", away=True, read=True))])
    assert whole.back.isVisible() and not whole.away.isVisible() and not whole.box.isVisible()
    whole.back.click()
    assert wanted == [("tab_wanted", "note-api"), ("away_wanted", "note-api"), ("back_wanted", "note-api")]


def test_one_that_cannot_be_answered_says_why_and_has_no_box(shown):
    view = shown(note("api"), why_not="Its session is closed.", tab="Open it again")
    view.open("note-api")
    assert not view.whole.box.isVisible() and view.whole.why.shown == "Its session is closed."
    assert view.whole.tab.text() == view.whole.tab.words == "Open it again"
    view.set([slip(note("api"), tab="")])
    assert view.whole.box.isVisible() and not view.whole.tab.isVisible() and not view.whole.why.isVisible()


def test_words_are_only_words(shown, monkeypatch):
    """No tag of a note is read, in the row, in what it says on hover, or when it is open."""
    said = '<img src="http://example.com/x.png"> <b>bold</b> &amp; [red]x[/red]'
    view = shown(note("api", words=said))
    row, tips = view.rows["note-api"], []
    monkeypatch.setattr("tabmancer.desktop.panelparts.QToolTip.showText", lambda _at, words, *_: tips.append(words))
    from PySide6.QtGui import QHelpEvent
    row.event(QHelpEvent(QEvent.Type.ToolTip, QPoint(60, 30), row.mapToGlobal(QPoint(60, 30))))
    assert tips and "<img" not in tips[0] and "&lt;img" in tips[0]
    assert row.tip_at(QPointF(60, 30)) == said
    view.open("note-api")
    assert view.whole.said.toPlainText() == said


@pytest.mark.parametrize("words", ["x" * 1200, "C:/dev/" + "very-long-folder/" * 60, "\n".join(["line"] * 60), "Türkçe: İ ı ş ğ. " * 60])
def test_long_words_break_inside_it_and_scroll(shown, qapp, words):
    view = shown(note("api", words=words))
    view.open("note-api")
    qapp.processEvents()
    said = view.whole.said
    assert view.whole.width() == view.width() == 296
    assert said.height() <= said.most
    assert said.verticalScrollBar().maximum() > 0
    lines = said.document().firstBlock().layout()
    assert max(lines.lineAt(k).width() for k in range(lines.lineCount())) <= said.viewport().width()  # no letter under the bar
    assert view.tall(296) < 340 + view.needs.height()


def test_it_is_as_high_as_what_is_in_it(shown, qapp):
    view = shown(note("api"), note("ui", 9))
    closed = view.tall(296)
    head = view.needs.height() + 1  # NEEDS YOU over them
    assert closed == head + sum(row.heightForWidth(296) for row in view.rows.values()) + 1
    view.open("note-api")
    assert view.tall(296) > closed
    view.open("note-api")
    view.set_low(True)
    assert view.tall(296) == head + 2 * inboxnotes.NoteRow.LOW + 1
    view.set([])
    assert 0 < view.tall(296) < 40 and view.none.isVisible()


def test_read_again_with_nothing_new_makes_nothing_anew(shown, qapp):
    view = shown(note("api"), note("ui", 9))
    view.open("note-ui")
    qapp.processEvents()
    rows, painted = dict(view.rows), []
    for part in (*rows.values(), view.whole.head, view.whole.source):
        monkey = part.draw
        part.draw = lambda *a, was=monkey: (painted.append(1), was(*a))
    for _ in range(5):
        view.set([slip(note("api")), slip(note("ui", 9))])
    assert view.rows == rows and [view.col.itemAt(k).widget() for k in range(1, 4)] == [rows["note-api"], rows["note-ui"], view.whole]
    qapp.processEvents()
    assert painted == [] or len(painted) <= 3  # at most the one picture the relayout asks for
