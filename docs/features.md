# What tabmancer does

[← tabmancer](../README.md)

![The dashboard: live counters, projects, recent sessions, how each one ended, and a preview with an AI summary](picker.png)

- **A dashboard in a window of its own, or in your terminal.** Canvas Space shows your sessions
  and teams on an interactive spatial canvas with lifecycle halo rings (spawn, leave, `needs you`,
  team join), inline Quick Reply, an Up Next queue grouped by canonical project name, and a
  left-rail Tokens panel with a 7-day summary strip and per-day hover breakdown. Switch to List
  view (`v`) for Kanban lanes (needs you, open now, to continue, done), a table, or live view;
  panels for your projects, your teams and the week's tokens float or dock where you leave them.
  First-time users (and `Help ▸ Quick Tour…`) get a 5-step interactive tour. The terminal
  dashboard (the `terminal` extra, kept as it is) has live counters over one list, a project
  sidebar with a 14-day token chart, and colour themes (`t` cycles them).
- **Your plan limits at a glance.** The top bar shows how full the current session and
  weekly limits are and when they reset. It reads Claude Code's own `/usage` every five
  minutes; that is a local command, not a model call. With Codex on, its limits show too.
  Beside them, the account each is signed in with and its plan (`you@example.com · Max 5x`),
  read from the CLIs' own files: after a `/login` with another account, the bar says so
  within seconds. `A` switches to another of your accounts (or configured `claude_accounts`
  profiles in `config.json`, with optional `color` and `allowed_folders` guardrails), showing
  per-account quota bars and supporting cross-account resume without signing out. When a project
  is outside a profile's `allowed_folders`, tabmancer warns before launching.
  An account is one email in one organisation (personal and a Team seat are two), and each
  keeps its own limits: `A` shows how the others stood when last read, and at a limit Bit
  says whether another account has room.
  Antigravity keeps its sign-in in the system's credential store, which tabmancer does not read.
- **Stats.** Where the tokens went, when you work (a map of the hours of the week), which
  tools and files, and how fast your plan limits fill, with a forecast of when they run
  out. Over 7 to 90 days, this week against the last, and an export to JSON and CSV.
  Counted from the session files on disk; no model call.
- **A report to share.** Claude writes up what got done and what is open in each
  project over the week, with the numbers, as Markdown you can paste anywhere.
- **Claude Code Wrapped.** Your week, month or all time across Claude Code, Codex and Antigravity
  as **8 animated slides**: collector persona (with Chronotype & RPG Class badges), tokens (with
  cache/input/output anatomy), 24-hour chronotype dial + weekday rhythm, parallel sessions orbit +
  depth, top 5 tool XP bars + models, top projects & file types (`n` reveals project names),
  unlocked milestones, and an all-in-one summary poster; wide for posts, tall for stories. Click
  slide tabs or use `←` `→`; `a` saves a 1080×1920 Story Poster, `v` exports an 8-slide Story Video
  (MP4 or GIF), and `p` shares to X, Bluesky, Threads or Instagram.
- **Find any conversation.** `/` finds a session by anything you or Claude said in it,
  and the preview shows where.
- **Where each project stands in git.** `±` on the Projects rail when a project's folder has
  changes not committed, `↑` when it has commits not pushed; the preview says how many.
- **Every project in one list.** Recent sessions across all your projects, newest first.
  Pick a project on the Projects rail to see only its sessions.
- **How each session ended.** Did Claude finish its reply, did you stop it, or was it
  cut off mid-task? Did the process close normally or die?
- **Remembers what was open.** Sessions that were still open at the last shutdown
  start out ticked.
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
  and a team (new or existing), along with the best CLI, model, effort and context cap, and why;
  nothing is sent automatically and every pick stays yours to edit.
- **A context cap.** Every reply reads the whole conversation again, so long sessions are where a
  plan's limit goes. The sessions tabmancer starts keep to 300k (Claude Code compacts the rest
  into a summary), or the cap you pick in `n`, the new-team form or a team's handover; it is given
  back on every resume, which Claude Code forgets. The list's context bars count against the cap.
- **Teams.** Several sessions on one project, each with its own focus, one of them the
  orchestrator, or none: peers on related topics, each in its tab. They message each other, and
  you watch it happen: the team is one card on the board, its members as chips, and the Team
  panel shows who talks to whom: the lead in the middle and the members around it, every
  message flying along its wire, and the conversation drawn as arrows between the members'
  lanes. A closed team comes back as
  a team: `s` on its row resumes every member as itself. `T` lists your teams and starts new ones;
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
- **All at once.** Every chosen session opens in its own tab in one go, in the same
  window. The dashboard stays open (its window, or its own tab in the terminal), so you can come
  back and open more.
- **Workspaces.** Save a set of project folders ("PCB work") and open them together
  later, from the picker or from their own desktop shortcut.
- **AI summary on demand.** A few sentences on what a session was about and where it
  stopped, written by Claude Code itself.
- **Live view.** See which open sessions are working and which are waiting for you. In the
  terminal dashboard a bell rings when one finishes.
- **Desktop notifications.** When a session stops working and waits for you, or stops
  at a usage limit, and you are not looking at the dashboard, a notification says so.
- **Disk cleanup.** See which sessions take the most space, and move old ones to the
  Recycle Bin.
- **Codex and Antigravity (experimental) too, if you use them.** Turn them on with `,` and their
  sessions join the list and open in tabs the same way. Only Claude Code is on at first.
  Antigravity support is experimental because `agy` lacks official lifecycle hooks: safe mode
  (default) reads official transcripts, models, quotas, status line, and process state; opt-in
  `"agy_experimental_telemetry": true` enables undocumented SQLite/protobuf probes (`last_action`,
  `step_type=17` quota resets, and `.db-shm` open-session detection). One-shot `agy` calls made from
  a Claude Code session show only with `--all`.
- **Hands off your setup.** No hooks and no background service. It writes under
  `~/.claude` only when you ask `tabmancer cleanup` to remove sessions. Its own files
  (workspaces, caches) live in `%APPDATA%\tabmancer`, or in `~/.config/tabmancer` on macOS
  and Linux.
