# How it works

[← tabmancer](../README.md)

## How it works

Claude Code stores each session as a JSONL transcript under
`~/.claude/projects/<project>/<session-id>.jsonl` (or under `CLAUDE_CONFIG_DIR`).
tabmancer reads the start and end of each recent transcript:

- The last conversation record tells how the session ended. For example, a tool call
  with no result means it was cut off mid-task.
- Claude Code writes a final bookkeeping record when it exits normally. If that record
  is missing, the process was killed.
- Sessions that are open right now come from `claude agents --json`. If the CLI is
  missing or too old, they come from Claude Code's live-session files in
  `~/.claude/sessions` instead.
- Open `agy` conversations: on Windows, the running `agy` processes, by the conversation
  id on their command line (nothing else of it is read), and the conversations agy's
  index marks loaded while an `agy` without one runs. A conversation counts as at work
  or waiting for your OK by the newest step in its own database; on macOS and Linux only
  that, within ten minutes of its last write.
- Shutdown times come from the System event log on Windows, from the journal (each
  earlier boot's last entry) or else wtmp on Linux, and from `last` on macOS. A session
  whose last write lands moments before a shutdown counts as open at that shutdown. Where
  none can be read, sessions that ended within the same minute or two count instead.
- A session whose process died without cleaning up counts too, within a day, if the machine
  went down after it: a shutdown that gave it no time, or a crash or a power cut (which
  Windows notes when it starts again). One killed while the machine ran on, from Task Manager
  say, shows as `killed` but is not ticked, so it does not carry on by itself.

Parsed results are cached by file size and modification time, so the list opens
instantly. The first run reads each recent transcript once.

The transcript format is internal to Claude Code and can change between releases.
tabmancer reads it defensively: a field of a type it does not expect is left out and shows up
empty, a transcript it cannot read at all is left out of the list (the dashboard says how many,
`tabmancer doctor` says why), and an error in the background is told in a notification and
written to `errors.log` in tabmancer's own folder instead of closing the dashboard.
`tabmancer doctor` also notices when too many fields come up empty.

## Status

It is built and used daily on Windows 11 with Windows Terminal. The tests run on Windows, Linux and
macOS at every change, the window's among them (without a screen).

On macOS and Linux it has not been used day to day yet. What is known:

- The dashboard's window is Qt (PySide6) and the terminal dashboard plain Textual: both run
  anywhere Python does. Started outside a terminal, the window opens its tabs in Terminal.app on
  macOS and in GNOME Terminal on Linux; neither has been tried by hand.
- In tmux on Debian (under WSL), the terminal dashboard (0.1) was installed with pipx and run
  for real: `Enter` opened the ticked sessions in tmux windows, each with the right
  `claude --resume`, and a cut-off session carried on with an auto-continue prompt full of
  quotes, `$(...)` and `%`, which arrived whole. `tabmancer --demo` ran there too, and the window
  on a virtual screen. Opening tabs in WezTerm, kitty,
  iTerm2, Terminal.app, GNOME Terminal and Konsole is covered by unit tests but has not been
  tried by hand.
- The shutdown times (the journal, wtmp) and focusing a session's pane in a real tmux server
  run for real in the Linux tests. Start at login writes its autostart entry in the tests
  too, but neither the entry nor the window it opens has been tried at an actual
  desktop login, nor have the desktop notifications (`notify-send`).
- The one-line install runs from start to end on a Mac and an Ubuntu machine of GitHub's at every change: it installs, starts
  tabmancer, puts it into the menu and takes it away again. Fedora and Arch have not been tried.
- Nobody has sat at a Mac with it yet: the LaunchAgent, `last`'s output there, the
  AppleScript that finds a tab in iTerm2 or Terminal, and the notifications through
  `osascript` are written to their documentation and unit-tested with the commands stubbed.
- Closing a session's tab (for a handover of an open session) is Windows Terminal only.

Reports are welcome.

The pictures are of the window (Qt, offscreen) over made-up sessions. Each script runs as
`uv run --with pillow --extra desktop python scripts/<name>.py`: `window_media` (with a folder) the window,
`session_space_media` the film of Space, `stats_media` the stats, `wrapped_cards` Wrapped and `banner_svg` the banner.
`window_shots`, `readme_media` and `promo` make films of the terminal dashboard, which these pages no longer show.
