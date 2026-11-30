"""The terminal dashboard's part of test_cleanup.py: it needs the terminal extra (skipped without it)."""

import sys

import pytest
import test_cleanup
from conftest import wait_until
from test_cleanup import cleanup_cli

from tabmancer import cleanup, cli, desktop, diskclean, sessions
from tabmancer.palette import DEFAULT_THEME

home = test_cleanup.home  # test_cleanup.py's fixture
moves = test_cleanup.moves  # test_cleanup.py's fixture


async def test_cleanup_app_select_confirm_and_delete(home, monkeypatch):
    _, add = home
    add("old", days_old=20, history_bytes=100)
    add("new")
    trashed = []
    monkeypatch.setattr(diskclean, "_trash_one", lambda path: trashed.append(path.name))
    app = cleanup.CleanupApp()
    async with app.run_test() as pilot:
        await wait_until(pilot, lambda: app.items)
        assert app.theme == DEFAULT_THEME  # the dashboard's black theme, not Textual's default
        await pilot.press("o")  # older than 7 days
        assert app.selected == {"old"}
        await pilot.press("enter", "n")  # asked, then declined
        assert trashed == []
        await pilot.press("enter", "y")
        assert sorted(trashed) == ["old", "old.jsonl"]
        assert set(app.items) == {"new"} and app.selected == set()


async def test_a_problem_shows_as_plain_words_not_markup(home, monkeypatch):
    """An OS error's words reach a note as they are: a '[/b]' in one is shown, not parsed as markup."""
    _, add = home
    add("old", days_old=20)

    def refuse(path):
        raise OSError("denied [/b] [red]x")

    monkeypatch.setattr(diskclean, "_trash_one", refuse)
    app = cleanup.CleanupApp()
    async with app.run_test() as pilot:
        await wait_until(pilot, lambda: app.items)
        await pilot.press("o", "enter", "y")
        await pilot.pause()
        said = [note.message for note in app._notifications]
        assert any("denied [/b] [red]x" in message for message in said), said
        assert all(not note.markup for note in app._notifications)


def test_moving_to_the_recycle_bin_is_diskclean_alone():
    """A stand-in set on cleanup for trash or _trash_one would not reach the Recycle Bin: they are
    not there, so setting one fails."""
    assert not any(hasattr(cleanup, name) for name in ("trash", "_trash_one", "live_sessions"))
    assert cleanup.collect is diskclean.collect and cleanup.Item is diskclean.Item
    with pytest.raises(AttributeError):
        pytest.MonkeyPatch().setattr(cleanup, "_trash_one", lambda path: None)


def test_cleanup_with_no_flag_opens_the_screen(home, moves, monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(cleanup.CleanupApp, "run", lambda self: ran.append(self))
    code, out, _ = cleanup_cli(capsys)
    assert code == 0 and len(ran) == 1 and not out and not moves


@pytest.fixture
def no_screen(monkeypatch):
    """A core install: no Textual, so the clean-up screen (tabmancer.cleanup) does not import. Each of Textual's
    modules refused, not the package alone: one already imported would be found by its own name. And were the
    screen started after all, it fails here rather than wait for keys."""
    for name in [name for name in sys.modules if name.split(".")[0] == "textual"]:
        monkeypatch.setitem(sys.modules, name, None)
    monkeypatch.setitem(sys.modules, "textual", None)
    monkeypatch.delitem(sys.modules, "tabmancer.cleanup", raising=False)
    monkeypatch.setattr(cleanup.CleanupApp, "run", lambda self: pytest.fail("the screen ran without Textual"))


@pytest.mark.parametrize("qt", [False, True])
def test_cleanup_with_no_screen_lists_and_says_where_to_pick_by_hand(home, moves, no_screen, monkeypatch, capsys,
                                                                     qt):
    """No screen to pick in: the list, moving nothing, and the desktop window's way (installed or not)."""
    _, add = home
    add("old", prompt="the old cart", days_old=20)
    monkeypatch.setattr(desktop, "available", lambda: qt)
    code, out, _ = cleanup_cli(capsys)
    lines = out.splitlines()
    assert code == 0 and not moves
    assert lines[0].startswith("1 sessions use ") and "the old cart" in lines[1]
    from tabmancer import extras

    how = f"{cli.PROG} desktop" if qt else extras.install(extras.DESKTOP)
    assert lines[-1] == cli.CLEAN_UP_BY_HAND.format(how=how)
    assert "Settings ▸ Free disk space…" in lines[-1]


def test_cleanup_with_no_screen_moves_only_the_closed_ones_older_picks(home, moves, no_screen, monkeypatch, capsys):
    _, add = home
    add("old", days_old=20)
    add("old-open", days_old=20)
    add("new")
    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: [
        {"sessionId": "old-open", "kind": "interactive"}])
    code, out, _ = cleanup_cli(capsys, "--older", "7", "--yes")
    assert code == 0 and moves == ["old.jsonl"] and out.startswith("Moved 1 sessions (")
    code, out, err = cleanup_cli(capsys, "--yes")  # never everything: --yes moves what --older picks alone
    assert code == 2 and moves == ["old.jsonl"] and "--older" in err
