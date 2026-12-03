import re
from pathlib import Path

from tabmancer import launch as L
from tabmancer.launch import Launch, Mode, tmux_commands, windows_terminal_command


def launch(mode=Mode.RESUME, cwd=None, title="demo: fix bug"):
    return Launch(title=title, cwd=cwd or str(Path.home()), mode=mode, session_id="abc-123")


def test_modes_map_to_claude_flags():
    assert launch(Mode.RESUME).argv == ["claude", "--resume", "abc-123"]
    assert launch(Mode.FORK).argv == ["claude", "--resume", "abc-123", "--fork-session"]
    assert launch(Mode.NEW).argv == ["claude"]


def test_auto_continue_sends_the_prompt(monkeypatch):
    monkeypatch.delenv("TABMANCER_CONTINUE_PROMPT", raising=False)
    assert launch(Mode.AUTO).argv == ["claude", "--resume", "abc-123", L.DEFAULT_CONTINUE_PROMPT]
    monkeypatch.setenv("TABMANCER_CONTINUE_PROMPT", "kaldığın yerden devam et")
    assert launch(Mode.AUTO).argv[-1] == "kaldığın yerden devam et"


def test_default_mode_follows_how_the_session_ended():
    from tabmancer.sessions import Status

    assert L.default_mode(Status.CUT_OFF) is Mode.AUTO
    assert L.default_mode(Status.UNANSWERED) is Mode.AUTO
    assert L.default_mode(Status.ERROR) is Mode.AUTO
    assert L.default_mode(Status.STOPPED) is Mode.RESUME  # you stopped it on purpose
    assert L.default_mode(Status.DONE) is Mode.RESUME


def test_windows_terminal_quotes_the_prompt_for_powershell(monkeypatch):
    monkeypatch.setenv("TABMANCER_CONTINUE_PROMPT", "it's done; carry on")
    command = windows_terminal_command([launch(Mode.AUTO)], window="0")[-1]
    assert command == r"claude --resume abc-123 'it''s done\; carry on'"


def test_a_prompt_arrives_whole_quotes_and_percent_signs_too(monkeypatch):
    # Checked in a real tab, character for character: Windows Terminal wraps the command in
    # double quotes of its own and expands %NAME%; PowerShell ends '...' at curly quotes too.
    monkeypatch.setattr(L.shutil, "which", lambda name: "pwsh.exe" if name == "pwsh" else None)
    prompt = 'run "C:\\dir\\" and it’s 100% done'
    monkeypatch.setenv("TABMANCER_CONTINUE_PROMPT", prompt)
    command = windows_terminal_command([launch(Mode.AUTO)], window="0")[-1]
    assert command == r"""claude --resume abc-123 ('run \"C:\dir\\\" and it’’s 100'+[char]37+' done')"""


def test_windows_powershell_gets_single_quotes_for_double_ones(monkeypatch):
    # PowerShell 5.1 would pass the " on to claude unescaped, and the argument would fall apart.
    monkeypatch.setattr(L.shutil, "which", lambda name: None)
    monkeypatch.setenv("TABMANCER_CONTINUE_PROMPT", 'fix the "login" bug')
    args = windows_terminal_command([launch(Mode.AUTO)], window="0")
    assert "powershell.exe" in args and args[-1] == r"claude --resume abc-123 'fix the ''login'' bug'"


def test_tabs_do_not_inherit_claude_session_markers(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_CHILD_SESSION", "1")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_USE_BEDROCK", "1")  # a user setting: keep it
    env = L.clean_env()
    assert "CLAUDE_CODE_CHILD_SESSION" not in env and "CLAUDECODE" not in env
    assert env["CLAUDE_CODE_USE_BEDROCK"] == "1"


def test_missing_folder_falls_back_to_home():
    assert launch(cwd="/no/such/folder").directory == str(Path.home())


def test_windows_terminal_one_tab_per_session():
    args = windows_terminal_command([launch(), launch(Mode.FORK)], window="0")
    assert args[:3] == ["wt.exe", "-w", "0"]
    assert args.count("new-tab") == 2
    assert args.count(";") == 1
    assert args[-1] == "claude --resume abc-123 --fork-session"
    assert "-NoExit" in args


def test_windows_terminal_escapes_semicolons():
    args = windows_terminal_command([launch(title="a; b")], window="new")
    assert args[args.index("--title") + 1] == r"a\; b"
    assert ";" not in args


def test_tmux_window_per_session():
    (command,) = tmux_commands([launch(Mode.FORK)])
    assert command[:2] == ["tmux", "new-window"]
    assert command[-1] == "claude --resume abc-123 --fork-session"


def test_posix_tabs_keep_a_shell_open_after_claude():
    for builder in (L.wezterm_commands, L.kitty_commands, L.gnome_terminal_commands, L.konsole_commands):
        (command,) = builder([launch()])
        assert command[-3:-1] == ["sh", "-c"]
        assert command[-1].startswith("claude --resume abc-123; exec ")


def test_applescript_quotes_paths_and_titles():
    tricky = launch(title='say "hi"')
    tricky.cwd = str(Path.home())
    script = L.iterm_script([tricky])
    assert 'write text "cd ' in script and "claude --resume abc-123" in script
    assert script.count("create tab") == 1
    assert L._applescript_string('a "b" \\c') == '"a \\"b\\" \\\\c"'
    assert L.apple_terminal_script([launch(), launch()]).count("do script") == 2


def test_terminal_detection(monkeypatch, real_launch):
    monkeypatch.setattr(L.sys, "platform", "linux")
    monkeypatch.setattr(L.shutil, "which", lambda name: f"/usr/bin/{name}")
    for var in ("TMUX", "WEZTERM_PANE", "KITTY_WINDOW_ID", "TERM_PROGRAM", "GNOME_TERMINAL_SCREEN",
                "GNOME_TERMINAL_SERVICE", "KONSOLE_VERSION"):
        monkeypatch.delenv(var, raising=False)
    assert L.terminal_kind() == "none"
    monkeypatch.setenv("KITTY_WINDOW_ID", "1")
    assert L.terminal_kind() == "kitty"
    monkeypatch.setenv("TMUX", "/tmp/tmux")
    assert L.terminal_kind() == "tmux"  # inside tmux, tmux wins


def test_failed_launches_come_back_as_shell_lines(monkeypatch):
    monkeypatch.setattr(L, "terminal_kind", lambda: "kitty")

    class Result:
        returncode = 1

    monkeypatch.setattr(L.subprocess, "run", lambda *a, **k: Result())
    (line,) = L.open_tabs([launch()])
    assert line.endswith("&& claude --resume abc-123")


def test_many_long_tabs_go_in_several_command_lines_each_short_enough():
    import subprocess

    long = [Launch(title=f"t{i}", cwd=str(Path.home()), mode=Mode.NEW, session_id="", prompt="x" * 6000)
            for i in range(8)]
    commands = L.windows_terminal_commands(long, "new")
    assert len(commands) > 1 and all(len(subprocess.list2cmdline(c)) <= L.WT_MOST for c in commands)
    assert sum(c.count("new-tab") for c in commands) == 8  # every tab, once, in order
    window = commands[0][2]
    assert window.startswith("tabmancer-") and all(c[2] == window for c in commands)  # all in one window
    assert L.windows_terminal_commands([launch()], "new") == [windows_terminal_command([launch()], "new")]
    assert [c[2] for c in L.windows_terminal_commands(long, "0")] == ["0"] * len(commands)


# --- the desktop window's tabs: one named Windows Terminal window, a terminal found off Windows ---------------

def windows_terminal_started(monkeypatch) -> list[list[str]]:
    """Windows Terminal there, never started: each command it would run, kept here."""
    started: list[list[str]] = []

    class Started:
        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(L, "terminal_kind", lambda: "windows-terminal")
    monkeypatch.setattr(L.claudeupdate, "before_opening", lambda: None)
    monkeypatch.setattr(L.subprocess, "Popen", lambda command, **kwargs: started.append(command) or Started())
    monkeypatch.delenv("WT_SESSION", raising=False)  # started from a shortcut, the tray or at login
    return started


def tabs_of(command: list[str]) -> list[str]:
    """The titles of the tabs one wt command line opens, in its order."""
    return [command[i + 2] for i, arg in enumerate(command) if arg == "new-tab"]


def test_the_desktop_windows_tabs_go_into_their_projects_window_not_a_new_one_each(monkeypatch):
    started = windows_terminal_started(monkeypatch)
    shop = "C:/work/shop"
    assert L.open_tabs([launch(cwd=shop)]) == [] and started[-1][1:3] == ["-w", "new"]  # outside the window: as ever
    with L.gui_tabs("tabmancer"):
        L.open_tabs([launch(cwd=shop)])
        L.open_tabs([launch(cwd=shop), launch(cwd=shop + "/", title="demo: two")])
        assert [command[1:3] for command in started[1:]] == [["-w", "tabmancer-project-shop"]] * 2  # its project's
        assert tabs_of(started[-1]) == ["demo: fix bug", "demo: two"]  # one command line for the window
        L.open_tabs([Launch("Sign in", "", Mode.NEW, "")])
        assert started[-1][1:3] == ["-w", "tabmancer"]  # no folder: the window's own named one
        L.open_tabs([launch(cwd=shop)], "0")  # a caller that says where: there
        assert started[-1][1:3] == ["-w", "0"]
    L.open_tabs([launch(cwd=shop)])
    assert started[-1][1:3] == ["-w", "new"]  # put back once the window is gone


def test_a_teams_members_open_in_their_teams_window_one_command_line_a_window_in_their_order(monkeypatch):
    """Enter on ticked rows of two projects and a team: one wt command line a window, the windows in the order
    their first tab comes, each tab in its window in its order, so the team's lead (last of its team) opens
    after its members; a member in a worktree folder still goes with its team."""
    started = windows_terminal_started(monkeypatch)
    team = L.team_window("Shop!")
    launches = [launch(cwd="C:/work/shop", title="shop: one"),
                Launch("Shop: api", "C:/work/shop/.claude/worktrees/shop-api", Mode.RESUME, "a", window=team),
                launch(cwd="D:/blog", title="blog: post"),
                launch(cwd="C:/work/shop", title="shop: two"),
                Launch("Shop: lead", "C:/work/shop", Mode.NEW, "", window=team)]
    with L.gui_tabs("tabmancer"):
        assert L.open_tabs(launches) == []
    assert [(command[2], tabs_of(command)) for command in started] == [
        ("tabmancer-project-shop", ["shop: one", "shop: two"]),
        ("tabmancer-team-shop", ["Shop: api", "Shop: lead"]),
        ("tabmancer-project-blog", ["blog: post"])]
    assert [window for window, _ in L.by_window(launches, "x")] == [command[2] for command in started]


def test_a_window_too_long_for_one_command_line_keeps_its_name_in_each(monkeypatch):
    started = windows_terminal_started(monkeypatch)
    monkeypatch.setattr(L, "WT_MOST", 600)
    many = [launch(cwd="C:/work/shop", title=f"shop: {n}") for n in range(6)]
    with L.gui_tabs("tabmancer"):
        L.open_tabs([*many, launch(cwd="D:/blog", title="blog: post")])
    assert len(started) > 2 and {command[2] for command in started[:-1]} == {"tabmancer-project-shop"}
    assert started[-1][2] == "tabmancer-project-blog"
    assert [title for command in started for title in tabs_of(command)] == [*(f"shop: {n}" for n in range(6)),
                                                                           "blog: post"]


def test_started_inside_windows_terminal_the_windows_tabs_still_go_to_their_own_windows(monkeypatch):
    """`tabmancer` typed in a Windows Terminal tab: a project's tabs still go to its window; one with no folder
    joins the window used last ("0"), as the command's own would. --tabs-window puts every tab, a team's too,
    in the one it names, there or not."""
    started = windows_terminal_started(monkeypatch)
    monkeypatch.setenv("WT_SESSION", "a-tab")
    member = Launch("shop: api", "C:/work/shop", Mode.NEW, "", window=L.team_window("shop"))
    with L.gui_tabs("tabmancer"):
        L.open_tabs([launch(cwd="C:/work/shop")])
        assert started[-1][1:3] == ["-w", "tabmancer-project-shop"]
        L.open_tabs([Launch("Sign in", "", Mode.NEW, "")])
        assert started[-1][1:3] == ["-w", "0"]
    with L.gui_tabs("mine", chosen=True):
        L.open_tabs([launch(cwd="C:/work/shop"), member])
        assert len(started) == 3 and started[-1][1:3] == ["-w", "mine"] and len(tabs_of(started[-1])) == 2
    monkeypatch.delenv("WT_SESSION")
    with L.gui_tabs("mine", chosen=True):
        L.open_tabs([member])
        assert started[-1][1:3] == ["-w", "mine"]
    assert (L._gui, L._gui_window, L._gui_chosen) == (False, None, False)


def test_window_names_are_safe_for_wt_and_say_the_team_or_project():
    """Letters, digits and dashes only: wt splits on ';' and a space would end the name; accents off, Turkish's
    dotless i an i; a name with nothing readable left gets a hash, so two such are two windows."""
    assert L.team_window("Shop!") == "tabmancer-team-shop"
    assert L.team_window("api; ui team") == "tabmancer-team-api-ui-team"
    assert L.team_window("Çalışma Ekibi") == "tabmancer-team-calisma-ekibi"
    assert L.project_window("C:/Users/you/Desktop/Yeni Proje") == "tabmancer-project-yeni-proje"
    assert L.project_window("D:\\") == "tabmancer-project-" + L._window_slug("D:\\") and L.project_window("") == ""
    odd, other = L.team_window(";;;"), L.team_window("数据")
    assert odd != other and all(name[len(L.TEAM_WINDOW):].isalnum() for name in (odd, other))
    assert L.team_window("x" * 99) == L.TEAM_WINDOW + "x" * L.WINDOW_NAME_CHARS  # capped
    assert L.team_window("a" * 47 + " " + "b" * 9) == L.TEAM_WINDOW + "a" * 47  # cut at a dash: none left over
    for name in ("api; ui team", "Çalışma Ekibi", ";;;", "a b;c", "-x-", "x" * 99):
        made = L.team_window(name)
        assert re.fullmatch(r"tabmancer-team-[a-z0-9]+(-[a-z0-9]+)*", made), made
        assert L._wt_escape(made) == made  # nothing for wt to split on
    assert L.window_of(Launch("t", "C:/work/shop", Mode.NEW, "", window="tabmancer-team-x")) == "tabmancer-team-x"
    assert L.window_of(Launch("t", "C:/work/shop", Mode.NEW, "")) == "tabmancer-project-shop"


def test_off_windows_the_desktop_window_finds_a_terminal_where_a_shell_had_its_variables(monkeypatch, real_launch):
    """A GUI app has none of the terminals' variables: macOS's Terminal opens its tabs, on Linux GNOME Terminal
    with a display; else none (the commands given back). A terminal the window was started in still wins."""
    monkeypatch.setattr(L.shutil, "which", lambda name: f"/usr/bin/{name}")
    for var in ("TMUX", "WEZTERM_PANE", "KITTY_WINDOW_ID", "TERM_PROGRAM", "GNOME_TERMINAL_SCREEN",
                "GNOME_TERMINAL_SERVICE", "KONSOLE_VERSION", "DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(L.sys, "platform", "darwin")
    assert L.terminal_kind() == "none"  # a shell's command (tabmancer list…): as ever
    with L.gui_tabs("tabmancer"):
        assert L.terminal_kind() == "apple-terminal"
        monkeypatch.setattr(L.sys, "platform", "linux")
        assert L.terminal_kind() == "none"  # no display to show a terminal on
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        assert L.terminal_kind() == "gnome-terminal"
        monkeypatch.setattr(L.shutil, "which", lambda name: None if name == "gnome-terminal" else f"/usr/bin/{name}")
        assert L.terminal_kind() == "none"
        monkeypatch.setenv("TMUX", "/tmp/tmux")
        assert L.terminal_kind() == "tmux"


def test_tabmancer_desktop_runs_the_window_with_its_tabs_window(monkeypatch):
    """--tabs-window as the terminal dashboard takes it (the shortcut's), else the terminal dashboard's own window,
    for as long as the window runs: never after."""
    import sys
    import types

    import pytest

    from tabmancer import cli, desktop

    monkeypatch.setattr(desktop, "available", lambda: True)
    monkeypatch.delenv("WT_SESSION", raising=False)  # started from a shortcut, the tray or at login
    named = []
    window = types.ModuleType("tabmancer.desktop.main")
    window.run = lambda demo=False, days=14, include_all=False: named.append((L._gui, L._gui_window)) or 0
    monkeypatch.setitem(sys.modules, "tabmancer.desktop.main", window)
    for argv in (["desktop"], ["--tabs-window", "mine", "desktop"]):
        with pytest.raises(SystemExit) as out:
            cli.main(argv)
        assert out.value.code == 0
    assert named == [(True, "tabmancer"), (True, "mine")]
    assert (L._gui, L._gui_window) == (False, None)
    with pytest.raises(SystemExit) as out:  # bare tabmancer is the window, by the same path
        cli.main(["--tabs-window", "mine"])
    assert out.value.code == 0 and named[-1] == (True, "mine")
    monkeypatch.setenv("WT_SESSION", "a-tab")  # typed in a Windows Terminal tab: its window, unless one is named
    for argv in (["desktop"], ["--tabs-window", "mine", "desktop"]):
        with pytest.raises(SystemExit) as out:
            cli.main(argv)
        assert out.value.code == 0
    assert named[-2:] == [(True, None), (True, "mine")]
    watching = types.ModuleType("tabmancer.desktop.monitor")  # --monitor: the team's window, with the same window
    watching.run = lambda team, demo=False, tabs_window="": named.append((team, demo, tabs_window)) or 0
    monkeypatch.setitem(sys.modules, "tabmancer.desktop.monitor", watching)
    for argv in (["desktop", "--monitor", "--demo"], ["--tabs-window", "mine", "desktop", "--monitor", "--demo"]):
        with pytest.raises(SystemExit) as out:
            cli.main(argv)
        assert out.value.code == 0
    assert named[-2:] == [("", True, ""), ("", True, "mine")]
