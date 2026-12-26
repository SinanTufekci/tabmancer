<p align="center">
  <img src="docs/banner.svg" alt="Bit, tabmancer's robot, flies in on its jetpack beside a small dashboard of Claude Code, Antigravity and Codex sessions (one waits for you, one works, a team is at work, one stopped at a usage limit, one is done), a team whose members send each other messages, and a chart of 14 days of tokens by project" width="100%">
</p>

<p align="center">
  <a href="https://github.com/SinanTufekci/tabmancer/actions/workflows/tests.yml"><img src="https://github.com/SinanTufekci/tabmancer/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <a href="https://pypi.org/project/tabmancer/"><img src="https://img.shields.io/pypi/v/tabmancer" alt="PyPI"></a>
  <img src="https://img.shields.io/pypi/pyversions/tabmancer" alt="Python 3.10+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue" alt="Apache 2.0 licence"></a>
</p>

# tabmancer

**Many Claude Code sessions in many terminals: one screen for all of them, and none lost.**
tabmancer is a dashboard for your coding-agent sessions, in a desktop window of its own (or in
the terminal). See every session from every project, which ones are working, which one waits for
you and how full each one's context is, and go to any of them in a key. Close them when you have
to, even halfway through a task: they come back where they left off, each in its own tab and
folder, and the ones cut off mid-reply carry on by themselves. Claude Code first, Codex and
Antigravity if you use them.

> I run Claude Code in several terminals at once, and keeping track of them got hard: which
> one is working, which one is waiting for me. And I often had to close them before Claude
> had finished. tabmancer is what I built for both: one screen to see and manage them all,
> and every session back where it left off, all of them at once. *Sinan Tüfekci*

<p align="center">
  <img src="docs/canvas-space.png" alt="The window on Space: each session a small face, a team as its lead with the members round it, a message on its way from the lead to a member, your own words as a white pixel heart over a session, lone sessions by project, plan limits of Claude and Antigravity in the bar above, and Bit waving on the bottom bar" width="100%">
</p>

## Try it

```sh
uvx --from "tabmancer[desktop]" tabmancer --demo    # made-up sessions: nothing of yours is read or changed
uvx --from "tabmancer[terminal]" tabmancer --demo   # the same, in the terminal
```

Every key works in the demo, but nothing opens and no model is asked. Then install it:

```sh
uv tool install "tabmancer[desktop]"            # the window (or: pipx install "tabmancer[desktop]")
uv tool install "tabmancer[terminal]"           # the dashboard in the terminal
uv tool install "tabmancer[desktop,terminal]"   # both
tabmancer                                       # the dashboard: the window, if it is installed
tabmancer --terminal                            # the one in the terminal, with both
```

The dashboard comes in an extra: `desktop` is the window (Qt), `terminal` the dashboard in the
terminal (Textual), kept as it is: it gets fixes, not new features. `tabmancer` opens the window
when it is installed, else the terminal one; with neither, the commands work and `tabmancer` says
how to add one.

**Coming from 0.1.x?** The terminal dashboard moved into its extra in 0.2.0, so
`uv tool upgrade tabmancer` leaves it out. `uv tool install "tabmancer[terminal]"` brings it
back, or `uv tool install "tabmancer[desktop,terminal]"` if you have the window too (naming
`terminal` alone would drop it); later upgrades keep the extras.

It needs Python 3.10+ and Claude Code's `claude` on your PATH. Upgrade it with
`uv tool upgrade tabmancer` (or `pipx upgrade tabmancer`): the dashboard says when a newer
version is out ([updating](docs/setup.md#updating)). `?` lists every key and `Enter` runs the
one you pick; in the window `Ctrl+K` runs any of them by a few words. The window's key bar shows
the common ones and the Preview panel's buttons what they do on the session you picked (in the
terminal dashboard, the footer, on the row you are on).
On Windows, `tabmancer shortcut` (or the window's Settings > Desktop shortcut) adds a desktop
shortcut with Bit's head on it, and `tabmancer startup on` opens the dashboard at login when
sessions were left open. A shortcut made by an earlier version opens the terminal dashboard, which
needs the `terminal` extra now: `tabmancer shortcut` writes it again, for the window when it is
installed (`tabmancer doctor` says when).

## What it does

- **Space: your sessions and teams as a picture, plus Table, Board and Live views.** The window opens
  into Space. Each session is a small face whose eyes say what it is at, each team its lead with the
  members round it, in a colour you can choose. A face wears what its member does in the team (a helmet builds, goggles test, a
  beret designs), and the one in the captain's hat leads. Drag anyone anywhere, or a whole team by its name: they stay where you put them. A link is wider
  the more two said to each other and brighter the more recently, and
  teams that talk to each other are joined by a line. Under a face stands what its session is doing, over
  it how full its context is (amber at 75%, magenta at 85%), and a red ring with a `!` says that it needs your OK. Messages fly
  from one to the other, between teams too. Pick sessions with the arrow keys, several with `Shift`, and
  write to all of them at once; drag one onto another to tie them or make them a team, pin one in place,
  or light up one project from the rail; `Ctrl+Z` undoes a link, a pin or a move. Round it stand your
  projects with the faces of their open sessions, the week's tokens in a colour for each project, who is up
  next, and the one you picked: what it wants of you, what you can do with it, and a box to write to it; and
  zoom, Fit and a minimap. `v` switches between **Space** and **List**
  (Table, Board or Live): in the Table a session is its face and a team one block of faces, with a second
  line for what each wants, asks or runs, and a simple question's answers as buttons in its row. First-time users (and `Help ▸ Quick Tour…`) get a tour of five short cards.
- **Shows what each one is doing.** Every open session, whichever terminal it is in: working,
  waiting for you or needing you, the model and effort it runs on, and how full its context is —
  with unified 8-cell quota bars for Claude Code, Codex and Antigravity side by side in the top
  bar. `j` goes to the next session that needs you, and `Enter` on an open one goes to its tab.
- **Brings your sessions back — across accounts too.** Closed before they were done, by you, a
  reboot or a crash, they say how they ended (cut off, unanswered, at a usage limit, done) and wait
  under TO CONTINUE. `Enter` opens them again where they left off, each in its own tab and folder
  (teams in their own Windows Terminal window, lone sessions in their project's), and the ones cut
  off mid-task are told to carry on. After a reboot the ones that were open start out ticked: one
  `Enter` brings them all back. Configure multiple Claude Code profiles under `claude_accounts` in
  `config.json` (or manage them in `A`) for per-account quota bars, cross-account resume, and
  `allowed_folders` guardrails. Resume, fork or start fresh, per session.
- **Gets past a usage limit.** Sessions stopped at a limit say when it lifts (including Antigravity
  quota resets detected from session errors); `c` continues them all then, or right away once you
  have switched to another account.
- **One dialog for new sessions and mixed-CLI teams.** Press `n` (Session mode) or `T` / **New
  team** (Team mode): describe what you want done, pick models and effort levels (including
  dynamically discovered Antigravity models and efforts), `Ctrl+E` improves the prompt, and `Ctrl+R`
  asks a single cross-CLI router (reading the project, active teams, enabled CLIs and live quotas)
  whether a single session or a team fits best — mixing Claude Code, Antigravity and Codex in the
  same team when appropriate.

![The New team dialog: a goal, the router's answer, and a line-up of Claude Code, Antigravity and Codex members](docs/new-dialog.png)

- **Runs teams with a live graph and living message animations.** Several sessions on one project
  with an orchestrator, or as peers on related topics side by side, talking through tabmancer's
  team bus: a message in a team is a comet along the link, one to another team a letter that takes on
  that team's colour on the way, your own prompts (quick replies too) white pixels that
  stand over the session as a heart, a tick or a smile and drop in, and mail nobody has read yet waits as a small letter at its member. A session that asks you
  something has a speech bubble with its question, and one that tabmancer opened takes your answer right there. Also available as one folded row in **List** view (or
  `tabmancer --terminal team watch` in the terminal).

![Space at work: teams of Claude Code, Antigravity and Codex sessions, messages inside a team, a letter from one team to another, and a session's question answered in a card beside it](docs/session-space.webp)

![The List workspace: a team on one row, its picture with a message on its way, and in the Preview who needs you, what for, and its members](docs/team.png)

- **Live: the last hour, and what you missed.** Each open session has a lane: its face at "now", behind it what it
  did, a red line where it waits for your OK, a white one where it asks you something, green where it is your turn, and the messages from lane
  to lane. When you come back after a while, Bit says who needs you and who is done.

![Live: a lane for each open session with what it did in the last hour, and its face at now](docs/live.png)

- **The Board, and Bit, your desktop companion.** On the Board each team is a band across **Waiting for you** and
  **Open now**, and a member walks over when it needs you; **To continue** and **Done** stand beside them. Meanwhile Bit walks your panels and HUDs, follows your cursor,
  reacts to head petting, swings like a 2D spring pendulum when grabbed, bounces off walls and
  catches itself with its twin-nozzle jetpack when flung, hovers mid-air, performs aerobatics, and
  opens a right-click command menu.

![The Board: who needs you, what is open, what waits to go on, and Bit flying across it](docs/board.png)

- **Hands crowded sessions over.** `h` moves the work to a fresh session, with a full handover
  as its first message. A whole team too: its lead writes the handover and the line-up for the
  rest of the work, you change what you like, and the team starts again, fresh.
- **Goes easy on your plan's limit.** Every reply reads the whole conversation again, so a long
  session is where most of a limit goes. The sessions tabmancer starts keep to a context cap
  (300k unless you pick another), and `Ctrl+R` in `n` suggests the cheapest CLI, model, effort and
  cap that will do the work well. [The context cap](docs/handover.md#the-context-cap).
- **Counts across every CLI, by team.** Who worked when, and on what, as a timeline and as a picture that
  plays; tokens, time at work, tools and files, plan limits with a forecast
  (Claude Code, Codex and Antigravity together), and a written report of the week to share — kept
  past the day transcripts are deleted.

![The stats' timeline: a lane for each team, a day opening in place into its hours](docs/stats-timeline.webp)

- **Wraps your week up.** [tabmancer Wrapped](#tabmancer-wrapped): on Fridays your week as a little film, a different
  one each week, to post on X, Bluesky, Threads or your Instagram story.
- **Finds.** `/` finds a session by anything you or the agent said in it.
- **Codex and Antigravity (experimental) too**, alongside Claude Code: what each session is doing,
  its model and how full its context is. Antigravity support is marked experimental because
  tabmancer reads the files `agy` keeps for itself, which an update of `agy` can change.

[Everything it does](docs/features.md), and the details: [using it](docs/using.md) (what each
status means, every key, writing to a session, background sessions, workspaces) ·
[teams](docs/teams.md) · [handing over](docs/handover.md) · [stats and reports](docs/stats.md) ·
[setup and commands](docs/setup.md) · [how it works](docs/how-it-works.md)

<a id="claude-code-wrapped"></a>

## tabmancer Wrapped

<p align="center">
  <img src="docs/wrapped-moving.gif" alt="A moment of each of the four: the week as a sky, as a game Bit runs through, as posters, as a collector's card" width="68%">
</p>
<p align="center">
  <img src="docs/wrapped-slides.png" alt="The last picture of each, of a made-up week: The Comeback Kid, 62.4M tokens, 14 sessions, 4 of them at work at once" width="78%">
  <img src="docs/wrapped-story.png" alt="The same week as a tall picture for a story: the collector's card" width="20%">
</p>

On Friday your week is a little film, and `W` plays it. There are **four of them and they take turns**: a flight through
your week's sky, a game Bit runs through, posters in letters as large as the page, and a collector's card for your
album. You click it on at your own pace. It tells who the week made you (the Conductor, the Night Owl, the Comeback Kid and
nine more), how many sessions worked and how many at once, what they said to each other and to you, and who came back
after a restart. `2` makes it your last four weeks. `S` saves the picture, `V` the film, and `P` takes it to X, Bluesky,
Threads or Instagram. Nothing is posted until you post it, and the names of your teams and projects stay out unless
`N` puts them in.

```sh
tabmancer wrapped --show             # the picture without opening the window; --story the tall one
tabmancer wrapped --show --share x   # or bluesky, threads, instagram
```

## Keys

| Key | Action |
|---|---|
| `Enter` | open the ticked sessions, or the highlighted one, each in its own tab |
| `Space` | tick a session |
| `m` | how it opens: resume → auto-continue → fork → new |
| `p` | write a prompt to a session (an open one: go to its tab) |
| `j` | the next open session that needs you, else the next one waiting for you |
| `v` | from Space to the List, or back (`[` folds the projects and the tokens away, or brings them back) |
| `/` | find by project, title, or anything said in a session |
| `n` | unified New session / New team dialog: pick projects, improve prompt (`Ctrl+E`), or let the cross-CLI router (`Ctrl+R`) choose Session or Team, CLI and models |
| `T` | the teams: in the window Space (in Classic Panels the Teams panel), and `T` again starts a new one; in the terminal dashboard their list |
| `h` | hand a session over to a fresh one; on a team, the whole team (twice) |
| `c` | continue the sessions stopped at a usage limit |
| `u` | stats; `5` all time, `p` one project |
| `W` | Wrapped: your finished week as a film; click it on, `2` the last four weeks, `T` another of the four, `S` saves, `P` shares |
| `?` | every key, explained; `Enter` runs the one picked (in the window `Ctrl+K` finds one by a few words) |

In the window the menus name every key too, and `Ctrl+K` finds and runs any of them by a few
words. [All the keys](docs/using.md#keys).

## Where it runs

Built and used every day on Windows 11 with Windows Terminal: tabs, going to a session's tab,
start at login, desktop notifications and a desktop shortcut. The window's tabs open in a
Windows Terminal window of their own: a team's members in their team's, any other session in its
project's (`--tabs-window` puts them all in one). On Linux, tabs open in tmux (tried for real, with the terminal
dashboard), WezTerm, kitty, GNOME Terminal and Konsole; on macOS in iTerm2 and Terminal.app,
which have not been tried on a real Mac yet. The window, started outside a terminal, opens its
tabs in Terminal.app on macOS and in GNOME Terminal on Linux, not tried yet either. Where no
terminal opens tabs, the window puts the commands to run on your clipboard and the terminal
dashboard prints them.
[What has been tried where](docs/how-it-works.md#status).
Reports are welcome.

Claude Code's formats are its own and can change between releases: after an update,
`tabmancer doctor` checks that everything tabmancer relies on still works.

## Privacy

tabmancer runs on your machine and talks to no server of its own. It reads the transcripts
the agents already keep (`~/.claude`, `~/.codex`, `~/.gemini`) and asks the `claude` CLI
which sessions are open and how full your plan limits are (`/usage`, a local command). It
reads which account you are signed in with (its email and plan) from `~/.claude.json` and
Codex's `auth.json`, to show it in the top bar, and remembers the Claude accounts it has seen, in
its own folder (`accounts.json`: each one's email, plan, account and organisation ids, and the
organisation's name and type), to offer them when you switch (`A`). Each line of its limit history
names the account it was read on, so `A` can say how another account stood. All of it stays on
your machine and is never sent; the stats export calls the accounts "account 1", "account 2". It
keeps, with each account, the browser profile each
one's sign-in page opens in: for that it reads your browsers' list of profiles (each one's name
and the Google account it syncs with), never their cookies or passwords; and the ids of the sessions it
opened again, to count them on your week's card (`W`). It keeps a summary of each day's work
(`history.json`: tokens, time at work, sessions, tools, project folders, teams and their members) so the stats reach back
past the day Claude Code deletes a transcript, and reads Claude Code's own `stats-cache.json` for
the days before. Once a day it asks PyPI which version of
tabmancer is the latest, to tell you of a newer one (`tabmancer updates off` stops it), and, only
if you turn it on (`tabmancer claude-updates on`), runs `claude update` once a day before your
sessions open. A model
is called only when you ask for one, through your own CLI
and plan: an AI summary (`s`), a handover (`h`; a team's lead writes its team's, `h` twice on
the team), a report (`r` in the stats), the unified router (`Ctrl+R` in `n` or `T`, which sends
the prompt/goal, the project's file names and its README's start, active teams in that project,
and enabled CLIs/quotas to pick a single session or team line-up), and `Ctrl+E` there, which sends
the prompt or goal (with the folders' names) to Sonnet to have it rewritten clearer. It types into
an open session only when you have it continue the ones stopped at a usage limit (`c`), or send
a team at work's lead the message `Ctrl+R` wrote for it (`Ctrl+S`).
Sharing your week's picture (`P` on it) opens the platform's own page for a new post in your
browser, with the words written in: you post it, or not.
Nothing is sent anywhere else, and there is no telemetry.

## Trademarks

tabmancer is an independent project, not made by, affiliated with or endorsed by
Anthropic, OpenAI or Google. Claude Code, Codex and Antigravity are their owners'
trademarks; they are named here only to say what tabmancer works with.

## License

The code is licensed under the [Apache License 2.0](LICENSE): keep the [NOTICE](NOTICE) with it and credit "tabmancer by Sinan Tüfekci". Bit, the robot, is licensed under [CC BY 4.0](LICENSE-BIT): wherever you use it, credit "Bit by Sinan Tüfekci". Not affiliated with Anthropic.
