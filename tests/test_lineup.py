"""A line-up's text changed a member at a time (lineup.py): the rest of the text stays as it was written."""

import pytest

from tabmancer import clis, lineup, teams

TEXT = """lead: hands out the work @opus @high
# what each one does
- api: the endpoints; and their docs [src/api] @sonnet @medium
ui: screens @agy; tests @haiku
---
api: again
review: reads it @codex @high"""


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))


def piece(text, name):
    return next(p for p in lineup.pieces(text) if p.member and p.member.name == name)


def edit(text, who, **what):
    return lineup.changed(text, piece(text, who), **what).apply(text)


@pytest.mark.parametrize("text", [TEXT, "", "\n\n", "api; ui; docs", "1. api: a\n2) ui: b", *teams.TEMPLATES.values(),
                                  *teams.PEER_TEMPLATES.values()])
def test_the_cards_are_the_members_the_form_reads(text):
    assert [p.member for p in lineup.pieces(text) if p.member] == teams.parse_members(text, lead_ok=True)
    assert [p.member for p in lineup.pieces(text, lead_ok=False) if p.member] == teams.parse_members(text)


def test_what_no_card_shows_is_said():
    notes = {TEXT[p.start:p.end]: p.note for p in lineup.pieces(TEXT) if p.note}
    assert notes == {"---": "names nobody", "api: again": "api is there already",
                     "review: reads it @codex @high": "@high does not count"}
    assert lineup.pieces("a: x @opus @sonnet @low")[0].note == "@opus does not count"
    assert lineup.pieces("lead: x\na: y", lead_ok=False)[0].note == "the team has its lead"


def test_a_change_touches_its_member_alone():
    was = "- api: the endpoints; and their docs [src/api] @sonnet @medium"
    for what, line in (
        ({"model": "opus"}, "- api: the endpoints; and their docs [src/api] @opus @medium"),
        ({"model": ""}, "- api: the endpoints; and their docs [src/api] @medium"),
        ({"effort": "max"}, "- api: the endpoints; and their docs [src/api] @sonnet @max"),
        ({"cli": "agy", "model": "", "effort": ""}, "- api: the endpoints; and their docs [src/api] @agy"),
        ({"owns": "src/server [new]"}, "- api: the endpoints; and their docs [src/server new] @sonnet @medium"),
        ({"owns": ""}, "- api: the endpoints; and their docs @sonnet @medium"),
        ({"area": " two\n words "}, "- api: two words [src/api] @sonnet @medium"),
        ({"area": ""}, "- api [src/api] @sonnet @medium"),
        ({"name": "Sunucu İşi"}, "- sunucu-isi: the endpoints; and their docs [src/api] @sonnet @medium"),
    ):
        assert edit(TEXT, "api", **what) == TEXT.replace(was, line)


def test_a_member_beside_another_on_a_line():
    assert "ui: screens @agy; tests: checks it all @haiku\n" in edit(TEXT, "tests", area="checks it all")
    assert "\nui: screens @agy\n" in lineup.without(TEXT, piece(TEXT, "tests")).apply(TEXT)
    assert "\n tests @haiku\n" in lineup.without(TEXT, piece(TEXT, "ui")).apply(TEXT)


def test_an_area_cannot_start_another_member():
    text = edit("api: a\nui: b", "api", area="pages; docs: the guide")
    assert [m.name for m in teams.parse_members(text)] == ["api", "ui"]
    assert text == "api: pages, docs: the guide\nui: b"


def test_a_cli_is_named_where_it_must_be():
    api = teams.Member("api", cli="agy")
    assert lineup.on_cli(api, "claude") == {"cli": ""} and lineup.on_cli(api, "codex") == {"cli": "codex"}
    assert lineup.on_cli(api, "agy") == {}
    clis.set_main("agy")
    assert lineup.on_cli(api, "claude") == {"cli": "claude"}
    text = edit("api: a @agy", "api", cli="claude")
    assert teams.parse_members(text)[0].cli == "claude"


def test_names():
    api = piece(TEXT, "api")
    assert lineup.problem(TEXT, api, "Server") == "" == lineup.problem(TEXT, api, "api")
    assert "already" in lineup.problem(TEXT, api, "UI")
    assert lineup.problem(TEXT, api, "?!") and lineup.problem(TEXT, api, "lead")


def test_one_more_and_one_less():
    text = "api: a\n\n"
    for name in ("member", "member-2"):
        put, called = lineup.added(text)
        text = put.apply(text)
        assert called == name
    assert text == "api: a\nmember\nmember-2"
    assert lineup.without(text, piece(text, "member")).apply(text) == "api: a\nmember-2"
    assert lineup.without(text, piece(text, "member-2")).apply(text) == "api: a\nmember"
    assert lineup.added("")[0].apply("") == "member"


def test_a_folder_with_a_semicolon_starts_no_member_and_takes_no_words_away():
    text = "api: endpoints"
    new = lineup.changed(text, piece(text, "api"), owns="src; web: pages").apply(text)
    (one,) = teams.parse_members(new)
    assert (one.name, one.focus, one.owns) == ("api", "endpoints", "src, web: pages")


@pytest.mark.parametrize("words", ["mails what goes wrong to @admin", "asks before it @high", "tidies up what is [old]",
                                   "writes to @codex", "@admin"])
def test_what_a_member_does_is_words_also_where_it_ends_as_a_model_or_a_folder_does(words):
    for text in ("api: endpoints [src] @sonnet; ui: pages", "api: endpoints\nui: pages"):
        (before, other) = teams.parse_members(text)
        new = edit(text, "api", area=words)
        one, two = teams.parse_members(new)
        assert one.focus == f"{words}." and two == other
        assert (one.owns, one.model, one.effort, one.cli) == (before.owns, before.model, before.effort, before.cli)
        assert edit(new, "api", area=one.focus) == new  # and no second full stop
