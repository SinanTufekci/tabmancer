"""Fresh sessions in several folders at once: the n dialog and tabmancer new."""

from __future__ import annotations

from tabmancer import newforms


def test_fresh_launches_carry_the_first_message_and_the_cli():
    first, second = newforms.launches(["C:/a", "C:/b"], "codex", "plan the release")
    assert first.argv == ["codex", "plan the release"] and second.cwd == "C:/b"
    assert newforms.launches(["C:/a"], "claude", "")[0].argv == ["claude"]


def test_new_command_opens_tabs(tmp_path, monkeypatch):
    from tabmancer import cli

    opened = []
    monkeypatch.setattr(cli, "open_tabs", lambda launches: opened.extend(launches) or [])
    (tmp_path / "proj").mkdir()
    cli.main(["new", str(tmp_path / "proj"), "--prompt", "hello"])
    assert [launch.argv for launch in opened] == [["claude", "hello"]]


def test_each_line_of_the_message_is_a_session_of_its_own_in_every_folder():
    opened = newforms.launches(["C:/a", "C:/b"], "claude", "fix the login redirect\n\n  write the docs  ")
    assert [(launch.cwd, launch.prompt) for launch in opened] == [
        ("C:/a", "fix the login redirect"), ("C:/a", "write the docs"),
        ("C:/b", "fix the login redirect"), ("C:/b", "write the docs")]
    assert opened[0].title == "a: fix the login redirect"  # the tab says which is which
    assert newforms.launches(["C:/a"], "claude", "")[0].title == "a: new"


def test_new_command_takes_several_prompts_and_links_them(tmp_path, monkeypatch):
    from tabmancer import cli, teams

    opened = []
    monkeypatch.setattr(cli, "open_tabs", lambda launches: opened.extend(launches) or [])
    (tmp_path / "proj").mkdir()
    cli.main(["new", str(tmp_path / "proj"), "--prompt", "one", "--prompt", "two"])
    assert [launch.prompt for launch in opened] == ["one", "two"]
    cli.main(["new", str(tmp_path / "proj"), "--prompt", "api: one", "--prompt", "two", "--linked"])
    assert teams.load()["proj"].peers and len(opened) == 4


def test_a_slash_and_a_backslash_are_alike_in_the_filter():
    shop = newforms.Project(r"C:\Users\me\Desktop\web-app")
    assert newforms.matches("desktop/web", shop) and newforms.matches(r"Desktop\web", shop)
    assert newforms.matches("web desk", shop)  # every word, in any order
    assert not newforms.matches("desktop/api", shop) and not newforms.matches("web shop", shop)
