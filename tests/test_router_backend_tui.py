"""The terminal dashboard's part of test_router_backend.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from tabmancer import clis


async def test_m_in_the_cli_dialog_picks_the_main_cli_and_enter_saves_it():
    from textual.app import App

    from tabmancer.clisettings import CliSettings

    got = []

    class Host(App):
        def on_mount(self) -> None:
            self.push_screen(CliSettings(), got.append)

    app = Host()
    async with app.run_test(size=(110, 40)) as pilot:
        await pilot.pause()
        dialog = app.screen
        assert isinstance(dialog, CliSettings) and "Main CLI: Claude Code" in str(dialog.main_words())
        await pilot.press("m")
        words = str(dialog.main_words())
        assert "Main CLI: Antigravity" in words and "Gemini quota" in words and "never Claude" in words
        assert clis.main_cli() == "claude"  # nothing saved before Enter
        await pilot.press("enter")
        await pilot.pause()
    assert [saved.after for saved in got] == [["claude", "agy"]]  # agy as main is turned on too (clis.Saved)
    assert clis.main_cli() == "agy"


async def test_esc_in_the_cli_dialog_keeps_the_main_cli():
    from textual.app import App

    from tabmancer.clisettings import CliSettings

    class Host(App):
        def on_mount(self) -> None:
            self.push_screen(CliSettings())

    app = Host()
    async with app.run_test(size=(110, 40)) as pilot:
        await pilot.pause()
        await pilot.press("m", "escape")
        await pilot.pause()
    assert clis.main_cli() == "claude" and clis.enabled() == ["claude"]
