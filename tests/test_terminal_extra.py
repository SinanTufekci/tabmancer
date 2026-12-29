"""The terminal extra (Textual) beside the desktop one (Qt), since 0.2.0: bare `tabmancer`, --demo, live and team
watch open whichever is installed, the window first; --terminal (any form) is the terminal dashboard, or how to
add its extra and exit 1; with neither, both extras are named (an upgrade from 0.1.x lands there). How to add
one keeps the extras already there (a uv tool's requirement is replaced, not added to). Every cell of none /
terminal / desktop / both, with both stood in for: no window, no Textual app, no tab, no shortcut written."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from tabmancer import cli, config, desktop, doctor, extras, shortcuts, teams, updates

KINDS = {"none": (False, False), "terminal": (False, True), "desktop": (True, False), "both": (True, True)}


def window(monitor=False, name="", demo=False, view=""):
    return ("window", monitor, name, demo, view)


def terminal(live=False, watch=None):
    return ("terminal", live, watch)


DEMO = ("terminal demo",)


def extras_are(monkeypatch, kind: str) -> None:
    qt, textual = KINDS[kind]
    monkeypatch.setattr(desktop, "available", lambda: qt)
    monkeypatch.setattr(extras, "installed", lambda extra: qt if extra == extras.DESKTOP else textual)
    monkeypatch.setattr(updates, "upgrade_command", lambda: "uv tool upgrade tabmancer")  # one way to install


@pytest.fixture
def opened(monkeypatch) -> list[tuple]:
    """What opened: the window (cli.desktop_window) or the terminal dashboard (app.SessionPicker, demo.run)."""
    from tabmancer import claudeupdate, demo, sixel

    done: list[tuple] = []
    monkeypatch.setattr(cli, "desktop_window", lambda monitor, name, demo=False, days=14, include_all=False,
                        tabs_window="", view="": done.append(window(monitor, name, demo, view)) or 0)

    class Picker:
        def __init__(self, days, include_all=False, live=False, tabs_window="", watch=None):
            done.append(terminal(live, watch))

        def run(self):
            return None

    app = types.ModuleType("tabmancer.app")
    app.SessionPicker = Picker
    monkeypatch.setitem(sys.modules, "tabmancer.app", app)
    monkeypatch.setattr(sixel, "probe", lambda: None)
    monkeypatch.setattr(demo, "run", lambda days=14: done.append(DEMO))
    monkeypatch.setattr(claudeupdate, "leave_to_dashboard", lambda: None)
    teams.save({"shop": teams.new_team("shop", "C:/work/shop", "Add a checkout", teams.parse_members("api: endpoints"))})
    return done


def run(argv) -> int:
    return said_on_exit(argv)[0]


def said_on_exit(argv) -> tuple[int, str]:
    """The exit code, and the text sys.exit(text) was given: a real process prints it on stderr, exit 1."""
    try:
        cli.main(list(argv))
    except SystemExit as out:
        return (1, out.code) if isinstance(out.code, str) else (out.code or 0, "")
    return 0, ""


CELLS = {  # argv: what opens and the exit code, for none / terminal / desktop / both
    (): ((0, []), (0, [terminal()]), (0, [window()]), (0, [window()])),
    ("--terminal",): ((1, []), (0, [terminal()]), (1, []), (0, [terminal()])),
    ("--demo",): ((0, []), (0, [DEMO]), (0, [window(demo=True)]), (0, [window(demo=True)])),
    ("--terminal", "--demo"): ((1, []), (0, [DEMO]), (1, []), (0, [DEMO])),
    ("live",): ((1, []), (0, [terminal(live=True)]), (0, [window(view="live")]), (0, [window(view="live")])),
    ("--terminal", "live"): ((1, []), (0, [terminal(live=True)]), (1, []), (0, [terminal(live=True)])),
    ("team", "watch", "shop"): ((0, []), (0, [terminal(watch="shop")]), (0, [window(True, "shop")]),
                                (0, [window(True, "shop")])),
    ("--terminal", "team", "watch", "shop"): ((1, []), (0, [terminal(watch="shop")]), (1, []),
                                              (0, [terminal(watch="shop")])),
}


@pytest.mark.parametrize("kind", list(KINDS))
@pytest.mark.parametrize("argv", list(CELLS), ids=lambda argv: " ".join(argv) or "bare")
def test_whichever_is_installed_opens_the_window_first(monkeypatch, capsys, opened, argv, kind):
    extras_are(monkeypatch, kind)
    code, what = CELLS[argv][list(KINDS).index(kind)]
    exited, on_exit = said_on_exit(argv)
    assert exited == code and opened == what
    said = capsys.readouterr()
    if argv[:1] == ("--terminal",) and not KINDS[kind][1]:  # no Textual: how to add it, on stderr
        err = said.err + on_exit
        assert err.strip() == extras.terminal_missing() and "[terminal" not in said.out
        assert ("[desktop,terminal]" in err) == (kind == "desktop")  # Qt kept in what it names
    elif kind == "none":  # bare, --demo, live, team watch: both extras named
        assert "comes with one of tabmancer's extras since 0.2.0" in said.out
        assert all(extras.install(*wanted) in said.out
                   for wanted in ((extras.DESKTOP,), (extras.TERMINAL,), (extras.DESKTOP, extras.TERMINAL)))
    if argv[:1] in (("live",), ("team",)):
        moved = {"none": "", "terminal": "", "desktop": " is now ", "both": "--terminal"}[kind]
        assert (moved in said.err) if moved else " is now " not in said.err  # the line only beside a window


def test_with_neither_team_watch_says_who_is_in_the_team_then_the_extras(monkeypatch, capsys, opened):
    extras_are(monkeypatch, "none")
    assert run(["team", "watch", "shop"]) == 0 and opened == []
    out = capsys.readouterr().out
    assert out.index("shop-api") < out.index("comes with one of tabmancer's extras")


# --- how to add an extra ------------------------------------------------------------------------------------


@pytest.mark.parametrize(("how", "said"), [
    ("uv tool upgrade tabmancer", 'uv tool install "tabmancer[desktop,terminal]"'),
    ("pipx upgrade tabmancer", 'pipx install --force "tabmancer[desktop,terminal]"'),
    ("uvx tabmancer@latest", 'uvx --from "tabmancer[desktop,terminal]" tabmancer'),
    ('uvx --from "tabmancer[desktop]@latest" tabmancer', 'uvx --from "tabmancer[desktop,terminal]" tabmancer'),
    ("pip install --upgrade tabmancer", 'pip install "tabmancer[desktop,terminal]"'),
    (None, 'pip install -e ".[desktop,terminal]"'),  # a checkout of the source
])
def test_adding_the_terminal_extra_keeps_qt(monkeypatch, how, said):
    """A uv tool's requirement is replaced: `uv tool install "tabmancer[terminal]"` over a desktop install would
    take Qt away (seen with uv 0.10.6), so the desktop extra already there is named too."""
    monkeypatch.setattr(updates, "upgrade_command", lambda: how)
    monkeypatch.setattr(extras, "installed", lambda extra: extra == extras.DESKTOP)
    monkeypatch.setattr(extras.sys, "prefix", "C:/work/tabmancer/.venv")
    assert extras.install(extras.TERMINAL) == said


def test_an_editable_uv_tool_is_told_its_own_way(monkeypatch):
    monkeypatch.setattr(updates, "upgrade_command", lambda: None)
    monkeypatch.setattr(extras, "installed", lambda extra: False)
    monkeypatch.setattr(extras.sys, "prefix", r"C:\Users\me\AppData\Roaming\uv\tools\tabmancer")
    assert extras.install(extras.TERMINAL) == 'uv tool install -e ".[terminal]"'
    assert extras.install(extras.TERMINAL, extras.DESKTOP) == 'uv tool install -e ".[desktop,terminal]"'  # one order


UV_CFG = "home = C:\\uv\\python\nimplementation = CPython\nuv = 0.10.6\nversion_info = 3.12.11\nprompt = tabmancer\n"
VENV_CFG = "home = C:\\Python312\ninclude-system-site-packages = false\nversion = 3.12.11\nprompt = uv\n"
VIRTUALENV_CFG = "home = C:\\Python312\nimplementation = CPython\nvirtualenv = 20.29.0\nversion_info = 3.12.11\n"


@pytest.mark.parametrize(("cfg", "name", "said"), [
    (UV_CFG, ".venv", "uv sync --extra desktop --extra terminal"),  # uv sync's own: no pip in it
    (UV_CFG, "env", 'uv pip install -e ".[desktop,terminal]"'),  # uv venv elsewhere, uv pip install -e into it
    (VENV_CFG, ".venv", 'pip install -e ".[desktop,terminal]"'),  # python -m venv (a "uv" prompt is no uv line)
    (VIRTUALENV_CFG, ".venv", 'pip install -e ".[desktop,terminal]"'),
    (None, ".venv", 'pip install -e ".[desktop,terminal]"'),  # no pyvenv.cfg: not a venv at all
])
def test_a_checkout_is_told_the_way_its_environment_takes(monkeypatch, tmp_path, cfg, name, said):
    """A checkout's environment: uv made it (a `uv =` line in pyvenv.cfg) and seeded no pip, so uv sync, with an
    --extra for each extra kept (it takes away the ones not named); python -m venv and virtualenv have pip."""
    prefix = tmp_path / name
    prefix.mkdir()
    if cfg is not None:
        (prefix / "pyvenv.cfg").write_text(cfg, encoding="utf-8")
    monkeypatch.setattr(updates, "upgrade_command", lambda: None)
    monkeypatch.setattr(extras, "installed", lambda extra: extra == extras.DESKTOP)
    monkeypatch.setattr(extras.sys, "prefix", str(prefix))
    assert extras.install(extras.TERMINAL) == said
    assert extras.uv_made(str(prefix)) == (cfg is UV_CFG)


def test_uv_sync_names_only_what_is_wanted_and_there(monkeypatch, tmp_path):
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "pyvenv.cfg").write_text(UV_CFG, encoding="utf-8")
    monkeypatch.setattr(updates, "upgrade_command", lambda: None)
    monkeypatch.setattr(extras, "installed", lambda extra: False)
    monkeypatch.setattr(extras.sys, "prefix", str(tmp_path / ".venv"))
    assert extras.install(extras.TERMINAL) == "uv sync --extra terminal"
    assert extras.choices().splitlines()[-1].endswith("both:              uv sync --extra desktop --extra terminal")


def test_with_neither_the_choices_name_each_and_both(monkeypatch):
    monkeypatch.setattr(updates, "upgrade_command", lambda: "uv tool upgrade tabmancer")
    monkeypatch.setattr(extras, "installed", lambda extra: False)
    assert extras.choices("The demo").splitlines() == [
        "The demo comes with one of tabmancer's extras since 0.2.0 (an upgrade from 0.1.x leaves it out):",
        '  the window:        uv tool install "tabmancer[desktop]"',
        '  the terminal one:  uv tool install "tabmancer[terminal]"',
        '  both:              uv tool install "tabmancer[desktop,terminal]"']
    assert extras.terminal_missing() == ('The terminal dashboard is the terminal extra since 0.2.0: '
                                         'uv tool install "tabmancer[terminal]"')


def test_installed_finds_textual_without_importing_it(monkeypatch):
    asked = []
    monkeypatch.setattr(extras.importlib.util, "find_spec", lambda name: asked.append(name))
    assert extras.installed(extras.TERMINAL) is False and asked == ["textual"]

    def broken(name):
        raise ValueError("textual.__spec__ is None")

    monkeypatch.setattr(extras.importlib.util, "find_spec", broken)
    assert extras.installed(extras.TERMINAL) is False
    monkeypatch.setattr(desktop, "available", lambda: True)
    assert extras.installed(extras.DESKTOP) is True  # Qt as desktop.available finds it


# --- the rest that the terminal dashboard had a part in -------------------------------------------------------


@pytest.mark.parametrize("kind", list(KINDS))
def test_m_opens_is_the_terminal_dashboards_and_saves_nothing_without_it(monkeypatch, capsys, kind):
    extras_are(monkeypatch, kind)
    code = run(["desktop", "--m-opens", "desktop"])
    said = capsys.readouterr()
    if KINDS[kind][1]:
        assert code == 0 and config.read_json("config.json")["monitor"] == "desktop"
    else:
        assert code == 1 and config.read_json("config.json") is None
        assert extras.terminal_missing() in said.err


@pytest.mark.parametrize("kind", list(KINDS))
def test_startup_on_says_when_nothing_would_open(monkeypatch, capsys, tmp_path, kind):
    extras_are(monkeypatch, kind)
    monkeypatch.setattr(shortcuts, "startup_file", lambda: tmp_path / "tabmancer at login.lnk")
    monkeypatch.setattr(shortcuts, "login_argv", lambda: ["C:/bin/tabmancer-startup.exe"])
    monkeypatch.setattr(shortcuts, "enable_startup", lambda argv: tmp_path / "tabmancer at login.lnk")
    cli.manage_startup("on")
    out = capsys.readouterr().out
    assert out.startswith("On: ")
    assert ("Nothing opens at login" in out) == (kind == "none")


@pytest.mark.parametrize("kind", list(KINDS))
def test_cleanup_without_the_terminal_extra_lists(monkeypatch, capsys, kind):
    """No flag: the terminal extra's screen where Textual is (stood in for), else the list and where to pick."""
    from tabmancer import diskclean

    extras_are(monkeypatch, kind)
    screens = []
    if KINDS[kind][1]:
        cleanup = types.ModuleType("tabmancer.cleanup")
        cleanup.CleanupApp = type("CleanupApp", (), {"run": lambda self: screens.append("screen")})
        monkeypatch.setitem(sys.modules, "tabmancer.cleanup", cleanup)
    else:
        monkeypatch.setitem(sys.modules, "tabmancer.cleanup", None)  # as when Textual is not there to import
    monkeypatch.setattr(diskclean, "collect", list)
    assert run(["cleanup"]) == 0
    out = capsys.readouterr().out
    assert screens == (["screen"] if KINDS[kind][1] else [])
    if not KINDS[kind][1]:
        how = f"{cli.PROG} desktop" if KINDS[kind][0] else extras.install(extras.DESKTOP)
        assert out.splitlines()[-1] == cli.CLEAN_UP_BY_HAND.format(how=how)


def test_doctor_says_bit_lives_in_the_window_without_the_terminal_extra(monkeypatch):
    monkeypatch.setattr(extras, "installed", lambda extra: False)
    monkeypatch.setattr(doctor.sixel, "probe", lambda: pytest.fail("the terminal was asked"))
    level, said = doctor.bit_check()
    assert level == "ok" and said.startswith("Tabmancer lives in the window here")


WT = r"C:\Users\me\AppData\Local\Microsoft\WindowsApps\wt.EXE"
TERMINAL_SHORTCUT = (WT, ('-w tabmancer new-tab --title tabmancer pwsh -NoLogo -Command "& \'tabmancer.EXE\' '
                          '--terminal --tabs-window tabmancer"'))


@pytest.mark.parametrize("qt", [False, True])
def test_doctor_names_the_terminal_extra_for_an_old_terminal_shortcut(monkeypatch, tmp_path, qt):
    """0.1.x's `tabmancer shortcut` without Qt wrote a --terminal one; upgraded past 0.2.0 on uv, Textual is gone."""
    monkeypatch.setattr(desktop, "available", lambda: qt)
    monkeypatch.setattr(extras, "installed", lambda extra: qt if extra == extras.DESKTOP else False)
    monkeypatch.setattr(doctor.sys, "platform", "win32")
    monkeypatch.setattr(shortcuts, "read_shortcut", lambda path: TERMINAL_SHORTCUT)
    level, said = doctor.shortcut_check()
    assert level == "warn" and extras.install(extras.TERMINAL) in said
    assert "tabmancer shortcut writes it again" in said  # or the window, by writing it again


def test_textual_is_the_terminal_extra_alone():
    project = Path(cli.__file__).parents[2] / "pyproject.toml"
    if not project.is_file():
        pytest.skip("installed, not from its source")
    text = project.read_text(encoding="utf-8")
    head = text[:text.index("[project.optional-dependencies]")]
    core = head.split("dependencies = [", 1)[1].split("]", 1)[0]
    assert "textual" not in core and '"rich>=' in core  # since 0.2.0 the core has neither extra
    optional = text[text.index("[project.optional-dependencies]"):].split("\n[", 1)[0]
    assert 'terminal = ["textual>=8.2,<9"]' in optional and 'desktop = ["PySide6-Essentials>=6.8,!=6.12.0"]' in optional
    dev = text[text.index("[dependency-groups]"):].split("\n[", 1)[0]
    assert "pytest-asyncio" in dev  # the *_tui tests' async ones, where the terminal extra is
