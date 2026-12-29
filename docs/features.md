# What tabmancer does

[← tabmancer](../README.md)

![The Table: your projects and the week's tokens, open sessions with a team among them, and earlier ones with how each ended](picker.png)

- **A dashboard in a window of its own, or in your terminal.** Canvas Space shows your sessions
  and teams as faces that stay where you put them, and round it your projects, the week's tokens
  by project, who is up next, and the one you picked with a box to write to it. `v` goes to the
  Table, the Board or Live behind it;
  panels for your projects, your teams and the week's tokens float or dock where you leave them.
  First-time users (and `Help ▸ Quick Tour…`) get five short cards, each with a small moving picture of what it tells. The terminal
  dashboard (the `terminal` extra, kept as it is) has live counters over one list, a project
  sidebar with a 14-day token chart, and colour themes (`t` cycles them).
- **Messages you can watch.** In Space each one runs from sender to listener as a body of small squares, in the way of its kind:
  a question, an answer, work that is done. What it lays on its way crumbles within seconds. Who talked with whom, how much and
  when shows while you point at a session or a team's name; a line tells the last message, and a click on it opens them all.
- **Everything in order at once.** `Arrange the space` shows eight small maps of your own space to pick from; nobody is pinned
  by it, and Ctrl+Z brings back what was. A slider sets how much room the teams have between them.
- **What happened while you were away.** Back after four hours or more, a summary opens once: who waits for you, answered right
  there, what was finished, with its commits, and what is stuck, over a strip of the hours. After one hour Tabmancer, the robot, says it in a line.
  No model is asked for it ([how](using.md#while-you-were-away)).
- **Your OK without going to the tab.** A command that waits for it can be allowed or refused from the Table and from Space. Off
  until you switch it on, with its risk told first; one request at a time ([how](using.md#allowing-or-refusing-from-the-table-and-space)).
- **An inbox for what they need of you.** A session that lacks a key, a choice or a file leaves you a short note and works on,
  apart from what is only to know; a question it ends its turn with stands on its face. You see the note come to you in Space, answer it there, and the answer
  goes to its tab or over its team's bus ([how](using.md#the-inbox)).
- **A Table that tells you what each one is at.** A session is its face, a team one block with its members' faces side
  by side. Under a title stands what is worth a second line: what a session wants your OK for, the question it asks,
  the last sentence of one that waits for you, the command of one at work. A simple question has its answers there as
  buttons. Rows move only when something happens, and what you read stays where it is.
- **Faces that say who does what.** The lead has a captain's hat, a member a helmet, goggles, a pencil or what else its
  work asks for, and puts it on as the work begins.
- **A colour for each team, yours if you like.** Twelve to choose from, seen in the whole window before you take one.
- **A Board with a band for each team.** Who wants you on the left, with what and for how long, who is at work on the right.
- **One colour, one meaning.** Red needs you, white asks you, green is your turn, blue is at work, amber is to be
  continued: the same in Space, the Table, the Board, Live and the panels.
- **It tells you from the taskbar.** While someone needs you, Tabmancer's head on the taskbar and in the tray turns its beacon red
  and wears a small red sign that says how many.
- **Your plan limits at a glance.** The top bar shows how full the current session and
  weekly limits are and when they reset. It reads Claude Code's own `/usage` every five
  minutes; that is a local command, not a model call. With Codex on, its limits show too.
  Beside them, the account each is signed in with and its plan (`you@example.com · Max 5x`),
  read from the CLIs' own files: after a `/login` with another account, the bar says so
  within seconds. `A` switches to another of your accounts, or keeps two side by side: the second
  in a Claude Code folder of its own, its sessions in the same list, its limits beside yours, and a
  closed session can go on with the other one. An account can be kept for some folders only:
  tabmancer warns before a session from anywhere else opens on it.
  An account is one email in one organisation (personal and a Team seat are two), and each
  keeps its own limits: `A` shows how the others stood when last read, and at a limit Tabmancer
  says whether another account has room.
  Antigravity keeps its sign-in in the system's credential store, which tabmancer does not read.
- **Stats.** Which team and member worked when and what it used, where the tokens went, when you work (a map of the hours of the week), which
  tools and files, and how fast your plan limits fill, with a forecast of when they run
  out. Over 7 to 90 days, this week against the last, and an export to JSON and CSV.
  Counted from the session files on disk; no model call.
- **A report to share.** Claude writes up what got done and what is open in each
  project over the week, with the numbers, as Markdown you can paste anywhere.
- **tabmancer Wrapped.** On the day of the week you choose, your finished week as a little film you click through, and every fourth
  week your month too. Seven films take turns: a flight through its sky, a game Tabmancer runs through, posters, a collector's card,
  a newspaper, a cassette and a match. A title for the week,
  the picture to save (wide or tall), the film, and `P` to share it on X, Bluesky, Threads or Instagram. Names of teams
  and projects only when you turn them on.
- **Find any conversation.** `/` finds a session by anything you or Claude said in it,
  and the preview shows where.
- **Where each project stands in git.** `±` on the Projects rail when a project's folder has
  changes not committed, `↑` when it has commits not pushed; the preview says how many.
- **Every project in one list.** Recent sessions across all your projects, newest first.
  Pick a project on the Projects rail to see only its sessions.
- **How each session ended.** Did Claude finish its reply, did you stop it, or was it
  cut off mid-task? Did the process close normally or die?
- **Remembers what was open.** Sessions that were still open at the last shutdown
  start out ticked: `Enter` opens them, all other keys are for the row you are on.
- **A short preview.** First and last prompt, Claude's last reply, files edited, git
  branch, lines changed, in a panel of its own, with a button for each thing you can do with
  the session; for a team, its picture. In the terminal dashboard it stands under the list, or
  beside it (`V`).
- **No more typing "continue".** A session that was cut off mid-task reopens and is
  told to carry on right away. Sessions stopped at a usage limit show when it lifts;
  `c` continues them then, or right away once you have signed in with another account.
  When that account is in another organisation, `c`, `h` and `s` say the conversation goes
  there, and what its tools read in it; a handover sends only a digest.
- **Resume, fork or start fresh.** Choose per session.
- **Fresh sessions in several projects at once.** `n` lists the projects you worked in
  lately: tick a few, add a first message if you like, pick a model and an effort across Claude Code,
  Codex and Antigravity (Antigravity models and efforts are discovered dynamically from `agy`), and
  each opens a clean session in its own tab. A line for each topic opens a session for each, and
  `Ctrl+L` links them as a team of peers.
- **A unified router for the first message (`Ctrl+R`).** Given a prompt, a single cross-CLI router
  weighs the project, active teams, enabled CLIs and live quotas to choose between a single session
  and a team (new or existing), along with the best CLI, model, effort and context cap, and why.
  In the window the other way stands under it, a click away, and one key takes the plan back;
  nothing is sent automatically and every pick stays yours to edit.
- **A context cap.** Every reply reads the whole conversation again, so long sessions are where a
  plan's limit goes. The sessions tabmancer starts keep to 300k (Claude Code compacts the rest
  into a summary), or the cap you pick in `n`, the new-team form or a team's handover; it is given
  back on every resume, which Claude Code forgets. The list's context bars count against the cap.
- **Teams.** Several sessions on one project, each with its own focus, one of them the
  orchestrator, or none: peers on related topics, each in its tab. They message each other, and
  you watch it happen: in Space the lead stands with the members round it and every message runs
  from one to the other; on the Board the team is one band. A closed team comes back as
  a team: `Enter` twice, or `s` on its row, resumes every member as itself. `T` lists your teams and starts new ones;
  in its form `Ctrl+R` has Claude suggest the line-up for the goal and how many it needs, and,
  with a team at work in the project, whether the goal is that team's (members added to it, or
  the goal sent to its lead) or a team's of its own.
- **Crowded sessions, handed over.** How full every context is, a word when one passes
  the point where a handover pays, a word when a big one's cache has gone (an hour idle) and its
  next message writes all of it again, and `h` to move the work to a fresh session with a full
  handover, when you say so. A whole team too: `h` twice on it, its lead writes the handover and
  the line-up for the rest, and the team starts again as a new generation of itself.
- **The model and effort of each session.** A column in the list, as Claude Code writes them on
  each reply.
- **Brought back before your eyes.** Closed sessions opened from here come back in Space with a little ceremony:
  Tabmancer, the robot, brings its staff down and their faces come together out of small squares. Nothing waits for it
  ([how](using.md#brought-back-in-space)).
- **All at once.** Every chosen session opens in its own tab in one go, in the same
  window. The dashboard stays open (its window, or its own tab in the terminal), so you can come
  back and open more.
- **Workspaces.** Save a set of project folders ("PCB work") and open them together
  later, from the picker or from their own desktop shortcut.
- **AI summary on demand.** A few sentences on what a session was about and where it
  stopped, written by Claude Code itself.
- **Live view.** What each open session did in the last hour, side by side: who worked on what, who told whom, who has
  been waiting for you and for how long, and what happened while you were away. In the
  terminal dashboard a bell rings when one finishes.
- **Desktop notifications.** When a session stops working and waits for you, or stops
  at a usage limit, and you are not looking at the dashboard, a notification says so.
- **Disk cleanup.** See which sessions take the most space, and move old ones to the
  Recycle Bin.
- **Codex and Antigravity (experimental) too, if you use them.** Turn them on with `,` and their
  sessions join the list and open in tabs the same way, with their model, how full their context is
  and what they are doing now. Only Claude Code is on at first; Tabmancer says once when another one is
  installed but off. One-shot `agy` calls made from a Claude Code session show only with `--all`.
- **Hands off your setup.** Your own Claude Code settings are not touched and there is no background service. The sessions
  tabmancer starts get a settings file of their own, with a few hooks: to tell what a session asks, to
  let you answer it from here, and to wake a team member when a message comes ([teams](teams.md)). It writes under
  `~/.claude` only when you ask `tabmancer cleanup` to remove sessions. Its own files
  (workspaces, caches) live in `%APPDATA%\tabmancer`, or in `~/.config/tabmancer` on macOS
  and Linux.
