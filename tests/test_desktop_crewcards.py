"""The New team window's cards (desktop/crewcards.py): the line-up's text read into them and changed by them, with the
keys and with the pointer."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QVBoxLayout, QWidget

from tabmancer import agy, clis, picks, teams
from tabmancer.desktop import crewcards, look

look.fonts_for_offscreen()
K = Qt.Key
TEXT = "lead: hands out the work @opus @high\napi: the endpoints [src/api] @sonnet\nui: the screens @agy"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def crew(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    clis.set_enabled(["claude", "agy", "codex"])
    window = QWidget()
    window.resize(860, 320)
    box = QVBoxLayout(window)
    text = QPlainTextEdit(TEXT, window)
    text.hide()
    made = crewcards.Crew(text, look.accent(), "#d48fc0")
    made.heard = []
    made.said.connect(made.heard.append)
    box.addWidget(made)
    window.show()
    window.activateWindow()
    qapp.processEvents()
    yield made
    window.close()
    window.deleteLater()


def words(crew):
    return crew.text.toPlainText()


def member(crew, name):
    return next(m for m in teams.parse_members(words(crew), lead_ok=True) if m.name == name)


def card(crew, name):
    return next(c for c in crew.cards if c.member.name == name)


def click(widget, key):
    widget.grab()  # painted: its places are known
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, pos=widget.spots[key].center().toPoint())


def keys(*pressed):
    for key in pressed:
        QTest.keyClick(QApplication.focusWidget(), key)


def test_the_cards_are_the_text(crew):
    assert [c.member for c in crew.cards] == teams.parse_members(TEXT, lead_ok=True)
    crew.text.setPlainText("ui: a\nlead: b\nui: c\n--")
    assert [c.member.name for c in crew.cards] == ["lead", "ui"]
    assert "2 lines without a card" in crew.aside() and "ui is there already" in crew.aside()
    assert words(crew) == "ui: a\nlead: b\nui: c\n--"
    crew.set_lead_ok(False)
    assert [c.member.name for c in crew.cards] == ["ui"]


def test_a_click_picks(crew):
    api = card(crew, "api")
    click(api, "cli=codex")
    assert member(crew, "api").cli == "codex" and not member(crew, "api").model
    click(api, "cli=claude")
    assert member(crew, "api").model == "sonnet"  # as it was on Claude Code
    click(api, "effort=xhigh")
    assert member(crew, "api").effort == "xhigh"
    click(api, "effort=xhigh")
    assert member(crew, "api").effort == ""
    assert words(crew) == TEXT


def test_the_models_in_a_list(crew):
    api = card(crew, "api")
    click(api, "model")
    listed = crew.listed
    assert listed is not None and listed.rows[listed.at][0] == "sonnet" and api.open == "model"
    keys(K.Key_Down, K.Key_Return)
    assert member(crew, "api").model == "haiku" and crew.listed is None and api.hasFocus()
    click(api, "model")
    keys(K.Key_Escape)
    assert crew.listed is None and api.hasFocus() and member(crew, "api").model == "haiku"
    click(api, "model")
    click(crew.listed, "opus")
    assert member(crew, "api").model == "opus"


def test_a_model_by_its_full_name(crew):
    api = card(crew, "api")
    for typed, model in (("claude-opus-5-6", "claude-opus-5-6"), ("two words", "claude-opus-5-6"), ("high", "claude-opus-5-6")):
        click(api, "model")
        click(crew.listed, crewcards.OTHER)
        crew.writing.setText(typed)
        keys(K.Key_Return)
        assert member(crew, "api").model == model
    assert len(crew.heard) == 2
    assert any(value == "claude-opus-5-6" for value, _, _ in crewcards.model_rows(api.member))


def test_antigravity_has_its_own_models(crew):
    rows = crewcards.model_rows(card(crew, "ui").member)
    assert rows[0][0] == "" and not any(agy.barred(value) for value, _, _ in rows if value)
    assert not any(value in picks.MODELS for value, _, _ in rows)


def test_the_keys_alone(crew):
    crew.cards[0].setFocus()
    keys(K.Key_Right)
    api = card(crew, "api")
    assert api.hasFocus() and not api.inside
    keys(K.Key_Return, K.Key_Down, K.Key_Down, K.Key_Right)  # in: its area, its CLI, its model, the one after
    assert api.inside == "model" and member(crew, "api").model == "haiku"
    keys(K.Key_Down, K.Key_Right, K.Key_Right)
    assert member(crew, "api").effort == "medium"
    keys(K.Key_Down, K.Key_Return)
    crew.writing.setText("src/server")
    keys(K.Key_Return)
    assert member(crew, "api").owns == "src/server" and api.hasFocus()
    keys(K.Key_Escape, K.Key_Right)
    ui = card(crew, "ui")
    assert ui.hasFocus() and "effort" not in ui.places()
    keys(K.Key_Right)
    assert crew.add_card.hasFocus()


def test_writing_on_a_card(crew):
    api = card(crew, "api")
    click(api, "area")
    assert crew.writing.toPlainText() == "the endpoints"
    crew.writing.setPlainText("the endpoints; docs: too")
    keys(K.Key_Return)
    assert member(crew, "api").focus == "the endpoints, docs: too" and len(crew.cards) == 3
    click(api, "area")
    crew.writing.setPlainText("nothing")
    keys(K.Key_Escape)
    assert member(crew, "api").focus == "the endpoints, docs: too"
    click(api, "name")
    crew.writing.setText("ui")
    keys(K.Key_Return)
    assert "already" in crew.heard[-1] and api.member.name == "api"
    click(api, "name")
    crew.writing.setText("Server")
    card(crew, "ui").setFocus()  # elsewhere: what was typed counts
    assert api.member.name == "server"


def test_one_more_one_less_and_back(crew):
    crew.cards[1].setFocus()
    keys(K.Key_Plus)
    crew.writing.setText("docs")
    keys(K.Key_Tab)
    crew.writing.setPlainText("the guide")
    keys(K.Key_Return)
    assert member(crew, "docs").focus == "the guide" and card(crew, "docs").hasFocus()
    keys(K.Key_Escape, K.Key_Delete)
    assert words(crew) == TEXT and card(crew, "ui").hasFocus() and "docs is out" in crew.heard[-1]
    QTest.keyClick(QApplication.focusWidget(), K.Key_Z, Qt.KeyboardModifier.ControlModifier)
    assert member(crew, "docs").focus == "the guide"


def test_from_five_on_they_are_small(crew):
    crew.text.setPlainText("\n".join([TEXT, *(f"m{i}: part {i}" for i in range(10))]))
    assert len(crew.cards) == 13 and not crew.cards[0].large
    spots = [c.geometry() for c in crew.cards]
    assert not any(a.intersects(b) for i, a in enumerate(spots) for b in spots[i + 1:])
    crew.cards[1].setFocus()
    keys(K.Key_Down)
    assert crew.cards[5].hasFocus()
    keys(K.Key_Down, K.Key_Down, K.Key_Down)
    assert crew.add_card.hasFocus()  # and it is in sight
    at = crew.add_card.mapTo(crew.viewport(), QPoint(0, 0))
    assert 0 <= at.y() and at.y() + crew.add_card.height() <= crew.viewport().height()
    api = card(crew, "api")
    click(api, "cli")
    click(crew.listed, "agy")
    assert member(crew, "api").cli == "agy"
    click(api, "last")
    crew.writing.setText("")
    keys(K.Key_Return)
    assert member(crew, "api").owns == ""


def test_the_lead_picks_them(crew):
    heard = []
    crew.most_changed.connect(heard.append)
    crew.text.setPlainText("lead: plans")
    crew.set_deciding(True, 4)
    crew.cards[0].setFocus()
    keys(K.Key_Right, K.Key_Right, K.Key_7)
    click(crew.later, "less")
    assert heard == [5, 7, 6]
    crew.set_deciding(False, 6)
    assert crew.later.isHidden()


def test_what_a_screen_reader_says(crew):
    api = card(crew, "api")
    assert api.accessibleName() == "api, Claude Code, sonnet, the endpoints"
    api.go("model")
    assert api.accessibleName().startswith("Model: sonnet")


def test_a_narrow_card_drops_the_bars_and_lists_the_efforts(crew):
    crew.resize(690, 260)
    crew.text.setPlainText("lead: plans\napi: endpoints\ndocs: words\ntests: checks")
    api = card(crew, "api")
    api.grab()
    assert api.large and "effort" in api.spots and "effort=high" not in api.spots
    click(api, "effort")
    click(crew.listed, "high")
    assert member(crew, "api").effort == "high"
    crew.resize(1100, 260)
    api = card(crew, "api")
    api.grab()
    assert "effort=high" in api.spots


def test_what_is_typed_on_a_card_is_never_given_to_another_member(crew):
    crew.opened(card(crew, "api"), "area")
    crew.writing.setPlainText("typed for api")
    crew.text.setPlainText("lead: leads\nweb: the site\ndocs: the pages")  # Route's answer, say
    assert crew.writing is None and "typed" not in crew.text.toPlainText()


def test_an_open_list_goes_with_its_member(crew):
    crew.opened(card(crew, "api"), "model")
    listed = crew.listed
    crew.text.setPlainText("lead: leads\nweb: the site")
    assert crew.listed is None and listed.isHidden()
    crew.opened(crew.cards[-1], "model")
    crew.text.setPlainText("lead: leads")  # its card is gone, too
    QApplication.processEvents()
    assert crew.listed is None and crew.text.toPlainText() == "lead: leads"
