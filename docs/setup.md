# Setup and commands

[← tabmancer](../README.md)

## Install

Requires Python 3.10+ and the Claude Code CLI (`claude`) on your PATH. Tabs open in
Windows Terminal, tmux, WezTerm, kitty, iTerm2, Terminal.app, GNOME Terminal or Konsole.
Elsewhere the window puts the commands to run on your clipboard, and the terminal dashboard,
`tabmancer new` and `open` print them.

```sh
uv tool install "tabmancer[desktop]"            # the window (or: pipx install "tabmancer[desktop]")
uv tool install "tabmancer[terminal]"           # the dashboard in the terminal
uv tool install "tabmancer[desktop,terminal]"   # both
tabmancer shortcut                              # Windows: a shortcut on the desktop; macOS, Linux: into the applications menu
tabmancer shortcut off                          # takes it away again
```

Or run `tabmancer` from any terminal: it opens the dashboard in a window of its own. The window
needs Qt, which the `desktop` extra brings. The dashboard in the terminal needs Textual, which the
`terminal` extra brings; it is kept as it is: it gets fixes, not new features. `tabmancer` opens
the window when it is installed, else the terminal one; with neither (`uv tool install
tabmancer`) tabmancer has its commands but no dashboard, and `tabmancer` says how to add one. For
the latest from GitHub:
`uv tool install "tabmancer[desktop] @ git+https://github.com/SinanTufekci/tabmancer"`.

### The Windows setup

[tabmancer-setup.exe](https://github.com/SinanTufekci/tabmancer/releases/latest/download/tabmancer-setup.exe) (11 MB) is
for who has no Python or would rather not type. It carries [uv](https://docs.astral.sh/uv/), which fetches the rest, about
130 MB, from PyPI and from uv's own Python builds: tabmancer with both dashboards, a Python and Qt.

- All of it goes into `%LOCALAPPDATA%\Programs\tabmancer`, for you alone, with no administrator. A uv or a Python you
  have is not touched.
- It adds `tabmancer` to the Start menu and to the end of your PATH, so the command works in a new terminal.
- It is not signed yet: Windows may say "unknown publisher". More info, then Run anyway. Its SHA-256 is in the release's
  notes on GitHub, and it is built there from this repository (`packaging/windows`).
- Windows' Settings > Apps takes it away again. Your sessions, teams and tabmancer's settings (`%APPDATA%\tabmancer`)
  stay; what tabmancer added to Codex or Antigravity goes, unless another tabmancer is there to use it.
- Installed with uv or pipx already? You do not need it, but you can move over. It asks: take the old one's place (your
  settings, teams and sessions stay, shortcuts and hooks follow, and the old one goes last, once the new one starts), or go
  beside it. One installed from its source is never taken away.
- `tabmancer-setup.exe /S` installs without a window, beside an old one; `/S /MOVE` takes its place.

### One line on macOS and Linux

```sh
curl -LsSf https://github.com/SinanTufekci/tabmancer/releases/latest/download/install.sh | sh
```

It needs no administrator and asks nothing. The script is
[packaging/unix/install.sh](../packaging/unix/install.sh), short enough to read first. In this order it

- takes the [uv](https://docs.astral.sh/uv/) you have, or fetches one with uv's own installer, checked against a SHA-256
  written in the script;
- has uv install tabmancer with both dashboards, about 130 MB, on a Python 3.13 (uv brings one where there is none);
- puts tabmancer into your menu, on macOS into `Applications` in your home folder, and its command on your PATH.

Run again, it brings the newest version. A tabmancer from pipx or from a folder of its source is left as it is.

### Libraries the window needs on Linux

On a Linux with few packages the window can lack some of the system's libraries. The script then names them and the line
that brings them; it never uses `sudo` itself. On Debian and Ubuntu it is this one:

```sh
sudo apt-get install libegl1 libgl1 libopengl0 libfontconfig1 libdbus-1-3 libxkbcommon0 libxkbcommon-x11-0 \
  libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-shape0 libxcb-xkb1
```

Until they are there, `tabmancer --terminal` opens the dashboard in the terminal.

### Taking it away

To take tabmancer away: `curl -LsSf https://github.com/SinanTufekci/tabmancer/releases/latest/download/install.sh | sh -s -- --remove`. Your sessions, teams and tabmancer's settings stay, and so does uv.

## Updating

In the window, press **Update** on the card that says a newer version is out, or click the note on your desktop. The new
version is got ready aside and started there once, then put in place, and the window comes back by itself. Your terminals
stay open. With a form open, words half typed or a handover on its way, it waits for that first. If anything goes wrong
before it is put in place, the version you have is as it was.

Installed with the Windows setup? Press **Update**, or start the newest `tabmancer-setup.exe`: the command below does not
reach that one. From a terminal:

```sh
uv tool upgrade tabmancer    # or: pipx upgrade tabmancer
```

From 0.1.x, `uv tool upgrade tabmancer` leaves the terminal dashboard out: it moved into the
`terminal` extra in 0.2.0. `uv tool install "tabmancer[terminal]"` brings it back, or
`uv tool install "tabmancer[desktop,terminal]"` with the window (uv keeps only the extras the
last install names); later upgrades keep them. A shortcut made by 0.1.x opens the terminal dashboard, which needs that extra
now: `tabmancer shortcut` writes it again, for the window when it is installed (`tabmancer doctor` says when).

`uvx --from "tabmancer[desktop]@latest" tabmancer` runs the newest without installing it (the
window; `[terminal]` for the terminal one). Once a day the dashboard asks PyPI which version is
the latest (that question only, nothing of yours goes with it), and when a newer one is out it
says so: beside its name in the top bar, on a card with an Update button, and in a note on your desktop
while the window is not in front. An install the window cannot upgrade itself (uvx, a uv venv) is told
the command instead, and so is the dashboard in the terminal. `tabmancer doctor` says it too.

```sh
tabmancer updates        # this version, and whether a newer one is out
tabmancer updates off    # never ask PyPI (on again with: on); TABMANCER_UPDATE_CHECK=0 does it too
```

### Claude Code up to date before your sessions open

Claude Code updates itself in the background, but an update it downloads takes effect the next
time it starts: the sessions you open in the morning start on yesterday's version. Turn this on
and tabmancer runs `claude update` first, once a day: the dashboard as it opens (the sessions you
ask for meanwhile, with Enter, `n`, a team or a prompt, open once it is done, on the new version),
and `tabmancer new`, `open` and `team` before they start anything. With a new version it checks at
once that Claude Code still takes every flag tabmancer runs it with, and says so if not. An update
that fails (no network, say) is said, and the sessions open on the version there is.

```sh
tabmancer claude-updates on     # off by default; off again with: off
tabmancer claude-updates now    # run it now, whether it is due or not
tabmancer claude-updates        # on or off, and when it last ran
```

What changed in each version: [CHANGELOG](../CHANGELOG.md), and the
[releases](https://github.com/SinanTufekci/tabmancer/releases) on GitHub (Watch → Custom →
Releases tells you of each one).

## Other commands

```sh
tabmancer list           # print recent sessions; * marks the ones open at the last shutdown
tabmancer list --json    # the same as JSON
tabmancer stats          # tokens, working hours, tools and limits (--json, --csv)
tabmancer report         # a report of the week, written by Claude (--save)
tabmancer wrapped        # your week as a picture to share, in Downloads (--show: the window's; --out, --story, --share x); off: none, and no word of it
tabmancer --days 30      # look further back (default 14)
tabmancer --all          # include claude -p, desktop app and IDE sessions
tabmancer --terminal     # the terminal dashboard (with --demo, live or team watch too)
tabmancer doctor         # check that everything tabmancer relies on still works
tabmancer updates        # whether a newer tabmancer is out (off: never ask PyPI)
tabmancer claude-updates # claude update once a day before sessions open (on, off, now)
tabmancer --demo         # the dashboard over made-up sessions: nothing of yours is touched
tabmancer --terminal team watch [team]  # a team's monitor in the terminal dashboard
```

### The window and the terminal dashboard

`tabmancer` (or `tabmancer desktop`) opens the dashboard in a window of its own: the top bar, the
sessions in Space or as a Table, a Board or Live (`v` turns from Space to the one of them behind it, `l` brings
Live), the teams, and panels you can move, float and close, kept as you left them. Its
menus name every key. It opens once: `tabmancer` again brings it to the front, and `tabmancer live`
brings it on its Live view. Closing it puts it in the tray; `q`, `Esc` or Quit in the tray's menu
quits. Typed in a terminal, it starts on its own and the prompt comes back: closing that terminal
leaves the window open (`--wait` keeps it with the terminal, as before 0.2.0; a start that fails at
once is told in the terminal). Its tabs go into Windows Terminal windows of their own, made by the
first tab and found by the next: a team's members into the team's window (`tabmancer-team-<team>`),
any other session into its project's (`tabmancer-project-<folder>`); `--tabs-window` puts every tab
in the one window it names instead.

The dashboard in the terminal, as it was before the window, comes with the `terminal` extra. It
is kept as it is: it gets fixes, not new features
([how it differs from the window](using.md#the-terminal-dashboard)). With it alone, `tabmancer`,
`tabmancer --demo`, `tabmancer live` and `tabmancer team watch [team]` open the dashboard, its
demo, its Live view and its team monitor in the terminal. With the window there too, `--terminal`
opens the terminal ones: `tabmancer --terminal`, `tabmancer --terminal live`, and
`tabmancer --terminal team watch [team]`. In the desktop window, teams live directly in Canvas
Space and the Team panel ([teams](teams.md)).

Run `tabmancer doctor` after a Claude Code update if something looks off. It checks the
CLI (its version against the one tabmancer was last checked with, and that every flag and
command tabmancer runs it with is still there), how open sessions are detected, the
terminal, the shutdown records, and whether recent transcripts still read as expected.

## Start at login

```sh
tabmancer startup on       # also: off, status
```

At login a windowless check runs. If sessions were left open at the last shutdown, the
dashboard's window opens with them ticked (with only the `terminal` extra, the terminal
dashboard, in a terminal window of its own); if none were, nothing appears. With neither extra
nothing opens, and `tabmancer startup on` says so. On Windows this is a shortcut
in your Startup folder, on macOS a LaunchAgent (`~/Library/LaunchAgents/com.tabmancer.startup.plist`)
and on Linux an autostart entry (`~/.config/autostart/tabmancer.desktop`). The terminal
dashboard opens in Terminal on macOS, and on Linux in the first terminal found
(x-terminal-emulator, GNOME Terminal, Konsole, kitty, WezTerm, ...).

## Desktop notifications

While the dashboard is open, a session that stops working and waits for you (or stops at
a usage limit, once for each limit) is also told by a desktop notification, unless you are looking at the
dashboard. Several at once come as one notification.

On Windows a Windows toast shows it (it says it comes from Windows PowerShell, whose app id
it borrows so that nothing has to be installed); macOS uses `osascript` and Linux
`notify-send`. You are looking when the window, or one of its dialogs, is the active window and
it is not minimised or in the tray. For the terminal
dashboard it is asked of Windows itself: the window in front is Windows Terminal with the
dashboard's tab selected; on macOS and Linux, the terminal reports that the dashboard is focused.

```sh
tabmancer notifications          # on or off
tabmancer notifications off      # and on again with: on
tabmancer notifications test     # show one now
```

## Free disk space

In the window, Settings ▸ Free disk space… lists every session on disk, biggest first. A
session's size counts its transcript, its folder of subagent transcripts, and its file snapshots
for rewind. Tick sessions with `Space`, or press `o` to tick everything older than a week (`a`
ticks all or none). `Enter` asks, and `Enter` again (or `y`) moves them to the Recycle Bin (Trash on macOS
and Linux), so a mistake can be undone; `Esc` (or `n`) takes the question back. Sessions that are open right now cannot be ticked.

```sh
tabmancer cleanup                    # the same list in the terminal (the terminal extra); else printed
tabmancer cleanup --older 30         # what would move: the closed sessions idle over 30 days
tabmancer cleanup --older 30 --yes   # move them to the Recycle Bin (--json: as JSON)
```

With the `terminal` extra, `tabmancer cleanup` is that list in the terminal: `Space`, `o` and
`Enter` work there too. Without it, the list is printed, and you pick in the window.

Claude Code already deletes sessions older than `cleanupPeriodDays` (30 by default) on
its own. This is for the big ones in between.

## Codex and Antigravity

tabmancer is built around Claude Code, and lists only its sessions until you say
otherwise. If you also use OpenAI's Codex CLI or Google's Antigravity CLI (`agy`), press
`,` and turn them on, or run:

```sh
tabmancer clis                    # which are on, and where each one is installed
tabmancer clis enable codex agy   # or: disable
```

Their sessions then join the list, the Projects rail and the counters, with the CLI's
name in the Process column. They open in tabs like Claude Code's, with that CLI's own
commands: `codex resume <id>` or `agy --conversation <id>`, and a fresh `codex` or `agy`
for **new**. Each CLI keeps its sessions in its own format, so what tabmancer can show
differs:

| | Claude Code | Codex | Antigravity |
|---|---|---|---|
| How it ended, last prompt and reply | ✓ | ✓ | titles, folders & transcripts |
| Resume, auto-continue, new | ✓ | ✓ | ✓ |
| Fork | ✓ | ✓ | |
| Open right now | ✓ | ✓ (see below) | ✓ |
| Background sessions | ✓ | | |
| What it is doing now (`Edit panel.py`) | ✓ | ✓ | ✓ |
| Model, and how full its context is | ✓ | ✓ | ✓ |
| Typing into its tab from tabmancer (Windows) | ✓ | | ✓ (see below) |
| Tokens, time at work, tools in the stats | ✓ | ✓ | ✓ |
| AI summary | ✓ | ✓ | ✓ |

Codex and Antigravity keep no list of what is open, so tabmancer works it out from their own files
and processes, every two seconds, as for Claude Code.

- **Codex.** A session is open while a running Codex has its session file open, which it has for as
  long as the session runs (seen with Codex 0.166 on Windows, for a team's member). This is asked of
  Windows; on Linux and macOS a session is open while its id is on a Codex command line, or while it
  is at work, up to 90 seconds after its last write.
  Codex writes nothing down when it stops to ask for your OK. tabmancer says *needs your OK* when a
  call is not back some seconds after it had to be: at once for an edit or a team message, by the
  time Codex gave it for a command. So it says it 5 to 15 seconds late (more for a command that was
  given longer), and it can stay for some seconds after you answered. For another tool, which may run
  for any time, it goes on saying *working*. `tabmancer codex-hooks install` lets Codex say it
  itself, at once and for every tool (see [Codex members](teams.md#codex-members)).
- **Antigravity.** A conversation is open while a running `agy` has it loaded. `agy` can leave that
  mark behind when it is killed; on Windows, tabmancer then asks which process has the conversation
  open, and shows it as closed when none has. One you go back to with `/resume` in an `agy` that is
  already open can take up to five minutes to show, or until its next message.
- **Going to a tab, closing it or typing into it.** With several `agy` open, tabmancer acts by process
  only when it is certain which one has the conversation. When it is not (two have it, or one has two
  open), it types nothing and says so.
- **Context.** For Antigravity the percentage is of a 1M window, which tabmancer takes every Gemini
  model to have. For Codex it is of the window Codex writes in its session file, and is left out when
  there is none.

Codex sessions started by `codex exec` are left out like `claude -p` ones; `--all` brings them in, and
with them the one-shot `agy` runs a Claude Code session makes through an MCP tool (`antigravity_ask`
and the like).

### Antigravity as the main CLI *(experimental)*

Antigravity CLI (`agy`) support is **experimental**: tabmancer reads the files `agy` keeps for itself,
and those can change with an update of `agy`.

tabmancer also runs without a Claude account, on Antigravity alone (with a Google AI plan,
say). Press `m` in the `,` dialog, or run:

```sh
tabmancer clis main agy      # or: tabmancer clis main claude, the default
```

With agy as the main CLI, **new** starts agy, and a team member with no `@cli` tag runs on
agy (a member tagged with a Claude model, `@sonnet` say, still runs on Claude Code).
Available Antigravity models and their effort variants are discovered dynamically from `agy`, so
`n` and `T` offer what your plan supports. tabmancer's own background calls go to agy too: the
router, AI summaries, improving a first message, the team line-up, transcript handovers and the
report. They run on the agy model chain (Neon, then Hydrogen, or `agy_models` in `config.json`),
never on a Claude model, from a folder of their own that is left out of the list. Each takes some
10 seconds and about 1% of the 5-hour Gemini quota.

**Experimental live telemetry (off by default):** two probes of `agy`'s internals: the reset time of a
single model's quota, read from the error a stopped conversation keeps, and a scan of the `.db-shm`
files for open conversations. What a session is doing now no longer needs it. Turn it on in the `,`
dialog, or with `"agy_experimental_telemetry": true` in `config.json`.

tabmancer's own calls go to agy as well when Claude Code is not installed or not signed in, whatever the
main CLI. For a Claude Code session, the router still picks among Claude's models,
whichever CLI answers it. Renaming a session and Claude's plan limits stay Claude Code's
own. Codex cannot be the main CLI: it has no background run tabmancer can use.

With Codex on, its plan limits show beside Claude's: in the top bar, in the Plan limits
tab and its forecast. Codex has no command to ask, so they come from what its latest turn
wrote into its session files.

## Tabmancer, the robot

A little robot of our own lives in the window: a helmet with a dark visor, two eyes and a
beacon on a springy antenna, a body with a light on its chest, two arms and two legs, drawn in
real pixels. It moves a pixel at a time, squashes before a hop and stretches in the air, its
eyes change with what it does, and it handles things: a laptop, a mug, a clipboard, a box, a
wrench. It walks along the panels' title strips and the window's bottom, hopping from one to
the next (drag it anywhere and it falls to the floor below), with its line in its own panel, and
while the window is minimised or in the tray it flies to the taskbar and holds on to its edge by the
clock ([Tabmancer in the window](using.md#tabmancer-in-the-window)).

What Tabmancer does follows what the sessions do:

- While sessions work, it works too: at its laptop, thinking it over, reading, fixing things or
  carrying a box across.
- While a session needs you, it runs over that card's lane and calls you there.
- When a session is done, it carries the card's picture to the lane the card went to, puts it
  down and cheers.
- When nothing happens, it strolls, sits, stretches and looks about; in the end it yawns, nods
  off and sleeps. News or a click wakes it.

A click makes it hop; a few quick clicks make it dizzy. Its line says what a key did, and which
dashboard acts when two are open.

Press `b` to change how Tabmancer lives: lively, calm (fewer moves, no hops or spins) or away (no robot;
its line stays), then back; it is remembered. Views ▸ Reduce motion calms it too, or holds it
still, its pose changing with the news alone.

### Tabmancer in the terminal dashboard

In the terminal dashboard Tabmancer walks along the top edge of the preview, below the list. It takes
up four rows and has no box of its own: around it is the list's background.

Where the terminal draws Sixel images (Windows Terminal from 1.22, foot, WezTerm, iTerm2,
Konsole and others that say so), and in kitty and Ghostty with their own graphics protocol,
Tabmancer is drawn in real pixels: 110x78 in Windows Terminal,
in the same eleven cells by four rows, to the size of the cells elsewhere. It moves a pixel
at a time, squashes before a hop and stretches in the air, its eyes change with what it does
(happy, wide, hearts, stars, dizzy rings...), and it handles things: a laptop, a mug, a
clipboard, a box, a wrench. Its pictures are sent right after the dashboard's own updates, so
it never covers a dialog. Made bigger or smaller with the font, it is drawn again to the new
cells. `tabmancer` asks the terminal when it starts; `TABMANCER_SIXEL=0` keeps Tabmancer in block
characters, `=1` asks for pixels where the terminal does not say it draws them. xterm draws
them when started as a VT340: `xterm -ti vt340`.

Elsewhere Tabmancer is pixel art in block characters. In Windows Terminal each cell holds 2x4
pixels (Unicode block octants), so Tabmancer is 22x15 pixels in a space eleven cells wide (the
outer cells are for its arms, raised). It is drawn to the cell grid, so no cell has to show
more than the two colours a terminal cell can, in any pose, and it moves up or down only a
whole cell at a time: a hop lifts it one cell. Other terminals get half blocks, which every
font has. Set `TABMANCER_MASCOT_BLOCKS` to `octants` or `half` to choose. Both drawings
follow the same life; in blocks, a move shows as the nearest pose these have. Frames that
have not changed are not redrawn.

What Tabmancer does follows what the sessions do:

- While sessions work, it works too: it types on its laptop, thinks it over (a gear turns
  above its head, and sometimes a light bulb comes on), reads, fixes things, carries a box
  across or hurries about; its chest light pulses quickly.
- While a session needs you (a question to answer), it stays put and calls you, a
  different way each time: waving, pointing up at the list, or jumping with both arms up,
  with its eyes wide and its beacon blinking red, for as long as it lasts.
- When nothing happens, it wanders, skips, looks around, taps its foot, stretches, drinks
  a coffee, whistles or sits swinging its feet; in the end it yawns, nods off and sleeps
  with drifting Z's. News, a click or the pointer startles it awake.

It talks in a bubble beside it:

- It greets you, saying how many sessions were open at the last shutdown.
- It cheers with confetti when a session finishes ("web-app is done!"), or dances, or spins.
- It throws red sparks when one needs you.
- It worries, with a drop of sweat, when a usage limit passes 85 %, then 95 %, or a context fills
  up. A limit that is full it tells once, however many sessions stop at it.
- It hurries off when the sessions it called back are at work again, hops twice when a
  usage limit lifts, carries a box across when a session is handed over, and taps its foot
  while background sessions sit idle.
- Click it for a tip about the keys; click it again and again and it gets dizzy.

There `b` changes how Tabmancer is drawn: in real pixels (where the terminal draws them), calm (the
same, standing about more, with no hops, spins or confetti), in block characters, or not at
all, then back; it is remembered. `tabmancer doctor` says how it is drawn in the terminal it
runs in, and why.
