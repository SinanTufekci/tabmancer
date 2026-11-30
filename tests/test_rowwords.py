"""rowwords: the dashboard's list as words with no UI behind them. On the demo, every row the terminal
list draws (folded and unfolded teams, the live view, a narrow screen, pinned and hidden sessions)
looks the same drawn from rowwords; and fit() cuts words as rich's Text.truncate does."""

from datetime import datetime

from rich.console import Console
from rich.text import Text

from tabmancer import rowwords
from tabmancer.palette import BLUE, mix
from tabmancer.sessions import Exit, Session, Status

SCREEN = Console(color_system="truecolor", force_terminal=True, width=400, legacy_windows=False)


def drawn(text: Text) -> list[tuple[str, str]]:
    """What a Text puts on the screen: its words, run by run, each run's whole style (its own style
    under its spans', as a table cell draws it: render() alone leaves it out where there are no spans)."""
    whole = Text()
    whole.append_text(text)
    runs: list[tuple[str, str]] = []
    for segment in whole.render(SCREEN):
        if not segment.text:
            continue
        style = str(segment.style) if segment.style else "none"
        if runs and runs[-1][1] == style:
            runs[-1] = (runs[-1][0] + segment.text, style)
        else:
            runs.append((segment.text, style))
    return runs


def test_fit_cuts_as_a_text_is_truncated():
    cases = [
        [("TEAM ", "bold #888888"), ("a-very-long-team-name", "bold #ff8800")],
        [("├ ", "#888888"), ("worker", "")],
        [("plain words that go on", "")],
        [("★ ", "#ff8800"), ("日本語のタイトルはとても長い", "dim")],  # wide characters: two cells each
        [("→ ", "bold"), ("lead", "#00ff00"), (": ", ""), ("Heads-up, the build is red again", "#cccccc")],
        [("", "bold"), ("ab", "red"), ("", ""), ("cdefgh", "blue")],
        [("short", "red")],
    ]
    for parts in cases:
        for width in range(2, 30):
            cut = Text.assemble(*parts)
            cut.truncate(width, overflow="ellipsis")
            mine = Text.assemble(*rowwords.fit(parts, width))
            assert drawn(mine) == drawn(cut), (parts, width)
            assert mine.cell_len <= width


def test_which_rows_light_after_a_change_and_how_the_light_fades():
    def one(sid: str, live: str = "idle", exit: Exit = Exit.RUNNING, status: Status = Status.RUNNING, **more) -> Session:
        return Session(session_id=sid, path=None, cwd="C:/work/shop", status=status, exit=exit, live_state=live,
                       last_active=datetime(2026, 11, 25, 9), **more)

    before = {s.session_id: s for s in (one("same"), one("busy"), one("ended"), one("renamed"))}
    fresh = [one("same"), one("busy", "busy"), one("ended", "", Exit.CLEAN, Status.DONE),
             one("renamed", title="A new name"), one("new", "busy")]
    assert rowwords.changed(before, fresh) == {"busy", "ended"}  # not a new title, not one new to the list
    accent = "#d97757"
    first = rowwords.flash_background(accent, rowwords.FLASH_SECONDS)
    assert first == f"on {mix('#000000', accent, rowwords.FLASH)}"
    half = rowwords.flash_background(accent, rowwords.FLASH_SECONDS / 2)
    assert half == f"on {mix('#000000', accent, rowwords.FLASH / 2)}"
    assert rowwords.flash_background(accent, 9.0) == first  # never brighter than as it lights
    assert rowwords.flash_background(accent, 0.1, fade=False) == first  # less motion: held, then out
    assert rowwords.flash_background(accent, 0.0) == rowwords.flash_background(accent, -1.0, fade=False) == ""
    badge = [("cut off", "bold #e5a33a on #32240d")]
    assert rowwords.lit(badge, first) == [("cut off", f"bold #e5a33a {first}")]  # in place of the badge's
    assert rowwords.lit([("✶ ", "bold #d97757"), ("Working", f"bold {BLUE}")], first) == [
        ("✶ ", f"bold #d97757 {first}"), ("Working", f"bold {BLUE} {first}")]
    assert rowwords.lit(badge, "") == badge
