<p align="center">
  <img src="docs/banner.svg" alt="The robot Tabmancer flies in on its jetpack beside a small dashboard of Claude Code, Antigravity and Codex sessions (one waits for you, one works, a team is at work, one stopped at a usage limit, one is done), a team whose members send each other messages, and a chart of 14 days of tokens by project" width="100%">
</p>

<p align="center">
  <a href="https://github.com/SinanTufekci/tabmancer/actions/workflows/tests.yml"><img src="https://github.com/SinanTufekci/tabmancer/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <a href="https://pypi.org/project/tabmancer/"><img src="https://img.shields.io/pypi/v/tabmancer" alt="PyPI"></a>
  <img src="https://img.shields.io/pypi/pyversions/tabmancer" alt="Python 3.10+">
  <a href="LICENSE"><img src="https://img.shields.io/badge/code-Apache%202.0-blue" alt="Code under the Apache 2.0 licence"></a>
</p>

# tabmancer

**Many Claude Code sessions in many terminals: one screen for all of them, and none lost.**
tabmancer is a dashboard for your coding-agent sessions, in a desktop window of its own (or in
the terminal). See every session from every project, which ones are working, which one waits for
you and how full each one's context is, and go to the one you want with one key. Close them when you have
to, even halfway through a task: they come back where they left off, each in its own tab and
folder, and the ones cut off mid-reply carry on by themselves. Claude Code first, Codex and
Antigravity if you use them.

> I run Claude Code in several terminals at once, and keeping track of them got hard: which
> one is working, which one is waiting for me. And I often had to close them before Claude
> had finished. tabmancer is what I built for both: one screen to see and manage them all,
> and every session back where it left off, all of them at once. *Sinan Tüfekci*

<p align="center">
  <img src="docs/hello.webp" alt="Sessions as small faces that message each other: a bug somebody found walks to the lead on its legs, a finished job stands on the lead's head as a cup. Then one needs something: its note runs to the ring called you, you answer it in the inbox at the right, and the answer flies back" width="100%">
</p>

## Try it

It needs Claude Code's `claude` on your PATH. No account, no server of its own, no telemetry: what tabmancer knows of you stays
on your machine ([what it reads and keeps](#privacy)).

**Look first, with made-up sessions.** With [uv](https://docs.astral.sh/uv/) one line shows it, and nothing of yours is read or
changed (the first time it fetches the window, so give it a moment):

```sh
uvx --from "tabmancer[desktop]" tabmancer --demo
```

Every key works in the demo, but nothing opens and no model is asked. No uv? Install tabmancer below, then `tabmancer --demo` in a new terminal.

**Windows:** get [tabmancer-setup.exe](https://github.com/SinanTufekci/tabmancer/releases/latest/download/tabmancer-setup.exe)
and open it: no terminal, no Python and no administrator needed. It is not signed yet, so Windows may say
"unknown publisher": More info, then Run anyway ([what it does](docs/setup.md#the-windows-setup)).

**macOS and Linux:** one line in a terminal brings everything, a Python included, and puts tabmancer into your menu
([what it does](docs/setup.md#one-line-on-macos-and-linux)):

```sh
curl -LsSf https://github.com/SinanTufekci/tabmancer/releases/latest/download/install.sh | sh
```

tabmancer is built and used every day on Windows. On macOS and Linux its install and its tests run at every change, but nobody
I know of has used it there day to day yet: [tell me what breaks](https://github.com/SinanTufekci/tabmancer/issues).

**With uv or pipx,** on any system with Python 3.10+:

```sh
uv tool install "tabmancer[desktop]"     # or: pipx install "tabmancer[desktop]"
tabmancer                                # opens the window
```

When a newer version is out the window says so, and **Update** does the rest. `?` lists every key and `Enter` runs the one you
pick; `Ctrl+K` runs any of them by a few words. There is a dashboard for the terminal too, in an extra of its own
([that, shortcuts, start at login, coming from 0.1.x](docs/setup.md)).

## What it does

### See who does what

**Space** is where the window opens: every session is a small face, every team its lead with the members round it. No team
needed: with two or three sessions you see who works, who waits for you and what was cut off.

<p align="center">
  <img src="docs/canvas-space.png" alt="The window on Space: each session a small face, a team as its lead with the members round it, a message running from the lead to a member as a body of small squares, your own words leaving the ring round you in cream, lone sessions by project, plan limits of Claude and Antigravity in the bar above, and Tabmancer waving on the bottom bar" width="100%">
</p>

- The eyes say what it is at: working, reading, waiting for you, asleep. A red ring with a `!` needs your OK, a speech
  bubble asks you something.
- A member wears what it does: a helmet builds, goggles test, a beret designs. The one in the captain's hat leads.
- Under a face stands what its session is doing, over it how full its context is. The bar above shows your plan limits for
  Claude Code, Codex and Antigravity.
- Messages run from one to the other as small squares, between teams too, each kind in its own way; what you write is cream.
  They leave no lines behind: point at a session or a team's name to see who it talked with, how much and when.
- One that needs something of you leaves a note in the **Inbox** at the right and works on. It comes to you like any message, and
  you answer it right there ([how](docs/using.md#the-inbox)). A team's notes are one row: **Ask me** has its lead ask you all that
  is open in one go, **You decide** lets it go on by its own advice.
- Drag anyone, or a whole team by its name: they stay where you put them. Round it stand your projects, the week's
  tokens, who is up next, and the session you picked with a box to write to it.

![Space at work: teams of Claude Code, Antigravity and Codex sessions, a message inside a team, a question from one team to another and its answer, a session's question answered in a card beside it, and one long asleep poked awake](docs/session-space.webp)

Beside Space there are three more views, a click each in the bar above (`v` goes to the last one and back):

- **Table.** A team is one block of faces, and a second line says what each one wants, asks or runs. A simple question has
  its answers there as buttons. A command that waits for your OK has them too, there and in Space, once you switch it on in
  `Settings > Allow or refuse from here` ([how](docs/using.md#allowing-or-refusing-from-the-table-and-space)).
- **Board.** A band for each team across *Waiting for you* and *Open now*: a member walks over when it needs you.
- **Live.** What each open session did in the last hour, who told whom, and what you missed while you were away.

![The Board: who needs you, what is open, what waits to go on, and Tabmancer flying across it](docs/board.png)

![Live: a lane for each open session with what it did in the last hour, and its face at now](docs/live.png)

Back after hours away, a summary says who waits for you, what was finished and what is stuck; `y` opens it any time
([how](docs/using.md#while-you-were-away)).

`j` goes to the next session that needs you, and `Enter` on an open one to its tab (in Windows Terminal, tmux, iTerm2 and
Terminal.app; sessions in other terminals show too, but there you go to the tab yourself). `/` finds a session by anything you
or the agent said in it.

### Nothing gets lost

- **Sessions come back.** Closed before they were done, by you, a reboot or a crash, they say how they ended and wait
  under *To continue*. `Enter` opens them where they left off, each in its own tab and folder, and the ones cut off
  mid-task are told to carry on. `Enter` twice brings a closed team back whole. After a reboot the ones that were open are ticked already: one `Enter` brings them all back.
  In Space you see it: the robot brings its staff down and their faces come together again.
- **Past a usage limit.** Sessions stopped at a limit say when it lifts. `c` continues them all then, or right away
  once you have switched to another account (`A`).
- **Two accounts side by side**, if you have them: each with its own limits in the bar, a new session opens in the one you
  pick, and a closed one can go on with the other.

### Start one, or a whole team

`n` starts a session, `T` a team: say what you want done and pick who does it. `Ctrl+R` suggests a session or a line-up,
with the CLI, model and effort for each, and the other way it could be done; `Ctrl+E` writes your prompt clearer and asks what
it leaves open. A team can mix Claude Code, Antigravity and
Codex: its members message each other over tabmancer's own bus, with a lead or as peers.

![The New team dialog: a goal, the router's answer, and a line-up of Claude Code, Antigravity and Codex members](docs/new-dialog.png)

![The Table: a team unfolded, each member with its latest message, what it is at and how full its context is](docs/team-rows.png)

### Easy on your plan

- **A context cap.** Every reply reads the whole conversation again, so long sessions are where most of a limit goes. The
  sessions tabmancer starts keep to 300k, or the [cap](docs/handover.md#the-context-cap) you pick.
- **Handovers.** `h` moves a crowded session's work to a fresh one, with a full handover as its first message. A whole
  team too.
- **Stats** (`u`) over Claude Code, Codex and Antigravity together: who worked when and on what, tokens, tools, files,
  plan limits with a forecast, and a written report of the week. They are kept past the day transcripts are deleted.

![The stats' timeline: a lane for each team, a day opening in place into its hours](docs/stats-timeline.webp)

### And Tabmancer, the robot

Tabmancer, the robot, lives in the window: a small necromancer with a tab for a head, two cursors for eyes, a cape and a
staff. It walks your panels, follows your cursor, likes to be petted, and catches itself with its jetpack when you throw it.
It tells you who needs you, from the taskbar too while the window is away.

**Codex and Antigravity** are off until you turn them on with `,`. Antigravity is marked experimental: tabmancer reads the
files `agy` keeps for itself, which an update of `agy` can change.

[Everything it does](docs/features.md), and the details: [using it](docs/using.md) (what each
status means, every key, writing to a session, background sessions, workspaces) ·
[teams](docs/teams.md) · [handing over](docs/handover.md) · [stats and reports](docs/stats.md) ·
[setup and commands](docs/setup.md) · [how it works](docs/how-it-works.md)

<a id="claude-code-wrapped"></a>

## tabmancer Wrapped

<p align="center">
  <img src="docs/wrapped-moving.gif" alt="A moment of each of the seven films: a flight through the week's sky where every star is one thing done, Tabmancer crosses a bridge built of messages, a poster of 62.4M tokens, the collector's card is turned over, the newspaper's photo of the four who came back, two sessions sing out of a cassette player, and a goal in the match against last week" width="70%">
  <img src="docs/wrapped-story.png" alt="A made-up week as a tall picture for a story: the collector's card of the Comeback Kid" width="22%">
</p>
<p align="center">
  <img src="docs/wrapped-slides.png" alt="The picture each of the seven leaves you, of the same made-up week: the Comeback Kid, 62.4M tokens, 14 sessions, 214 messages between them, as a sky, a game, posters, a card, a front page, a mixtape and a match won 62.4M to 41M" width="100%">
</p>

On the day you choose, your week is a little film, and `W` plays it. There are **seven of them and they take turns**: a flight through
your week's sky, a game Tabmancer runs through, posters in letters as large as the page, a collector's card for your
album, the front page of a newspaper, a mixtape, and a match against the week before. You click it on at your own pace. It tells who the week made you (the Conductor, the Night Owl, the Comeback Kid and
nine more), how many sessions worked and how many at once, what they said to each other and to you, and who came back
after a restart. With every fourth week your month comes too. `S` saves the picture, `V` the film, and `P` takes it to X, Bluesky,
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
| `v` | from Space to the Table, Board or Live behind it, or back (`[` folds the projects and the tokens away, or brings them back) |
| `/` | find by project, title, or anything said in a session |
| `n` | unified New session / New team dialog: pick projects, improve prompt (`Ctrl+E`), or let the cross-CLI router (`Ctrl+R`) choose Session or Team, CLI and models |
| `T` | the teams: in the window Space (in Classic Panels the Teams panel), and `T` again starts a new one; in the terminal dashboard their list |
| `h` | hand a session over to a fresh one; on a team, the whole team (twice) |
| `c` | continue the sessions stopped at a usage limit |
| `u` | stats; `5` all time, `p` one project |
| `W` | Wrapped: your finished week as a film; click it on, `S` saves, `P` shares |
| `?` | every key, explained; `Enter` runs the one picked (in the window `Ctrl+K` finds one by a few words) |

In the window the menus name every key too, and `Ctrl+K` finds and runs any of them by a few
words. [All the keys](docs/using.md#keys).

## Where it runs

Built and used every day on Windows 11 with Windows Terminal: tabs, going to a session's tab,
start at login, desktop notifications and a desktop shortcut. The window's tabs open in a
Windows Terminal window of their own: a team's members in their team's, any other session in its
project's (`--tabs-window` puts them all in one). On Linux, tabs open in tmux (tried for real, with the terminal
dashboard), WezTerm, kitty, GNOME Terminal and Konsole; on macOS in iTerm2 and Terminal.app.
Of these only tmux has been tried by hand. The tests, the window's among them, run on Windows, Linux
and macOS at every change. The window, started outside a terminal, opens its
tabs in Terminal.app on macOS and in GNOME Terminal on Linux, not tried yet either. Where no
terminal opens tabs, the window puts the commands to run on your clipboard and the terminal
dashboard prints them.
[What has been tried where](docs/how-it-works.md#status).
Reports are welcome.

Claude Code's formats are its own and can change between releases: after an update,
`tabmancer doctor` checks that everything tabmancer relies on still works.

## Privacy

**No account, no server of its own, no telemetry.** tabmancer reads the files your agents already keep, and what it knows of you
stays on your machine; a model reads something only when you ask for it, through your own CLI and plan. Once a day it asks PyPI
which version is the latest (`tabmancer updates off` stops that). By itself it sends nothing else.

In detail:

- **What it reads.** The transcripts (`~/.claude`, `~/.codex`, `~/.gemini`), and from the `claude` CLI which sessions are open and
  how full your plan limits are (`/usage`, a local command). Which account you are signed in with (its email and plan), from
  `~/.claude.json` and Codex's `auth.json`, to show it in the top bar. Claude Code's own `stats-cache.json`, for the days before
  its own summary begins. To open an account's sign-in page in the right browser profile it reads your browsers' list of profiles (each one's
  name and the Google account it syncs with), never their cookies or passwords.
- **What it keeps, in its own folder.** The Claude accounts it has seen (`accounts.json`: each one's email, plan, account and
  organisation ids, the organisation's name and type, and the browser profile you picked), to offer them when you switch (`A`).
  Its limit history, each line with the account it was read on, so `A` can say how another account stood. The ids of the sessions
  it opened again, to count them on your week's card (`W`). A summary of each day's work (`history.json`: tokens, time at work,
  sessions, tools, project folders, teams and their members), so the stats reach back past the day Claude Code deletes a
  transcript. The inbox's notes (`inbox`), gone 14 days after you put them away; they are read from the sessions' replies on
  your machine, by rules, not by a model. When its window was in front and touched (not what you pressed), and which session
  waited since when (`hours.json`), and when it last told you what happened while you were away (`away.json`): times only, no words. The stats export calls the accounts "account 1", "account 2".
- **What it keeps of your transcripts, in the same folder,** so as not to read them whole each time: the list's rows (`index.json`:
  folder, title, first and last prompt, what it asks you, files edited), what you and the sessions said, without what the tools put
  out, for the filter to look in (`search.json`), what the members of your teams said to each other and you to them (`said.json`),
  each reply's tokens with the names of its tools and edited files (`tokens.json`), and how much was said, in numbers (`talk.json`).
  Each drops what it has of a transcript that is gone the next time it is written.
- **What you made with it is kept there too.** Summaries (`summaries.json`) and reports (`reports.json`, with the last 60 a newer
  one replaced), your teams with their goals and jobs (`teams.json`, `roles`: until you delete the team), your workspaces' folders.
  What a session asks you as it asks (`asked`, `asking`, `codex-asks`) is cleared once it is two days old and
  another one is written. What went wrong is in `errors.log`, which
  may name your folders. A team with members of other CLIs writes its messages to a folder of its own, `tabmancer-bus` in your
  user's temp or cache folder, until you delete the team.
- **When a model is called.** An AI summary (`s`), a handover (`h`; a team's lead writes its team's, `h` twice on the team), a
  report (`r` in the stats), the router (`Ctrl+R` in `n` or `T`, which sends the prompt or goal, the project's file names and its
  README's start, the active teams in that project, and the enabled CLIs and quotas), and `Ctrl+E` there, which sends Sonnet (or
  Antigravity, when that is your main CLI) the prompt or goal, the project's file names and its README's start, to have it rewritten clearer (the terminal dashboard sends
  the folder's name or path instead of the files).
- **What it types into an open session.** Only what you send: your own words from the box in Space, your answer to a note in the
  inbox, the continue prompt for the ones stopped at a usage limit (`c`), the message `Ctrl+R` wrote for a team's lead (`Ctrl+S`),
  and, when you press **Wake**, one line that tells a member of its unread mail. Your answer to a question or a permission is not
  typed: a hook in the settings file tabmancer gives the sessions it opens takes it from a file on your machine.
- **Only if you want it.** `tabmancer claude-updates on` runs `claude update` once a day before your sessions open. Sharing your
  week's picture (`P` on it) opens the platform's own page for a new post in your browser, with the words written in: you post
  it, or not.

## Trademarks

tabmancer is an independent project, not made by, affiliated with or endorsed by
Anthropic, OpenAI or Google. Claude Code, Codex and Antigravity are their owners'
trademarks; they are named here only to say what tabmancer works with.

## License

The code is licensed under the [Apache License 2.0](LICENSE): keep the [NOTICE](NOTICE) with it and credit "tabmancer by Sinan Tüfekci". Tabmancer, the robot, is not under it: all rights reserved, and [LICENSE-ROBOT](LICENSE-ROBOT) says what you may do without asking. Its first look, with a helmet (called Bit until 0.8.0), stays under [CC BY 4.0](LICENSE-BIT). Not affiliated with Anthropic.
