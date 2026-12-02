# Teams

[← tabmancer](../README.md)

![A team at work: the orchestrator, three members and a message on its way](team.png)

A team is several sessions on one project, each with a focus of its own (the API, the
screens, the tests), and one of them the orchestrator that splits the goal into tasks and
hands them out; or, with no orchestrator, [peers](#peers-no-lead) on related topics side by side. Press `T` (in the window `T` twice, the Team panel first, or its New team button) and give the team a name, a project (while its box has the
cursor, the projects you have worked in are listed beside it as `n` lists them: type to find
one, `↑`/`↓` and Enter to pick it, or write a folder path), a goal and its members, one a line as `name: what they work
on`. The line-ups ready to use (feature team, bug hunt, write and review) are shown by
name, and `Ctrl+T` goes from one to the next. The lead's line is there too: leave it, or
change what it does. `@sonnet` (or any model Claude Code takes) at the end of a line runs
that member on that model, and `@low` to `@max` sets its effort: `lead @opus @xhigh`,
`api: endpoints @opus @high`, `tests: checks it @sonnet @medium`, say. A team spends your
limit once per member, so the routine areas are where a lighter model or effort pays. Under the form,
what will open is spelled out as you type (the tabs and their names), or what is still
missing. `Enter` and `Tab` go from box to box, and `Ctrl+S` starts the team. `Ctrl+L`
keeps the members in the box as a line-up of your own, under a name; it is then among the
line-ups `Ctrl+T` goes through, and `Ctrl+L` twice on it forgets it.

### Worktrees of their own

Members working at the same time in one checkout edit the same working tree: one's half-done
change breaks another's build, and a commit can take in someone else's files. `Ctrl+O` in the
form gives each member (every one but the lead) a git worktree of its own: it starts with
`claude --worktree <team>-<member>`, which makes `<project>/.claude/worktrees/<team>-<member>`
on the branch `worktree-<team>-<member>`, and works and commits there. Its role says so, and
says who brings the branches together: the lead, which stays in the project and merges a
member's branch when its part is done, or for peers you. The project has to be a git
repository's top folder. The members are still the team's in their worktrees: in the list, in
the Team panel, and resumed there with their name and role. Claude Code locks a worktree for its
session; once a branch is merged, `git worktree unlock` and `git worktree remove` it (tried with
Claude Code 2.1.317 in `-p` runs: the lock stayed after the session ended).

### Help with the roles

- **Their own files.** `[...]` at the end of a member's part names the folders or files that are
  its own: `api: the endpoints [src/api, docs/api.md] @sonnet`. Its role says they are its to
  edit and the others' are theirs, and every other member sees who owns what. Two sessions
  editing the same file at the same time is what a team most often trips on.
- **The usual kinds.** A member whose name starts with `review`, `test`, `doc` or `research` gets
  that kind's rules besides its area: a reviewer changes no code and sends what it finds to
  whoever made the change; tests tell a member about a bug in its part rather than fix it there;
  docs ask rather than guess; research changes no files and reports with its sources.
- **Improve the goal (`Ctrl+E`).** Claude rewrites the goal clearer (what is to be done, what
  must hold, when it is done, as far as you said it), keeping its lines; `Ctrl+Z` in the box puts
  yours back. Every member is given all of it, so a clear goal pays several times over.
- **Suggest (`Ctrl+R`).** With the goal and the folder written, Claude reads the goal, the
  project's files (from git, folder by folder; else its top level) and the start of its README,
  and suggests how many members the work needs and why (2 to 8 besides a lead, as few as can
  work at the same time: each one is a session on your plan), shown in a note. It writes the
  line-up into the box: each member with its part, its own files, a model and an effort, and a
  lead line only when the parts depend on each other so much that someone must hand out the work
  (else they are peers). Where the lead decides, the size goes into *At most* instead and the
  lead still picks the members. One `claude -p` call on your plan, with your default model at a
  medium effort, and no tools; it is yours to change after.
- **A team at work in the project.** The form says so (`▲ shop (3 open) at work in this
  project`), and `Ctrl+R` tells Claude of that team too (who leads it, its goal, each member's
  part and files), which first decides how the goal stands to it:
  - **Other work:** a team of its own, its members' parts and files apart from the team at work's.
  - **It adds to that team's work:** the box holds only the members to add. `Ctrl+S` adds them
    to that team, whose goal grows by yours (dated, under the old one): each opens in its tab
    and introduces itself to the lead, who is told what the goal adds and who joins for it.
  - **That team has it already:** a warning, and the box holds the goal as a prompt for its
    lead (or, among peers, the member it concerns most), yours to change. `Ctrl+S` sends it.

  Either way `Ctrl+N` (or `Ctrl+T`) makes a team of its own after all. The message to the lead is
  typed into its tab once it waits for you, as `c` types into one: never while it works or asks
  you something, where an Enter would answer. One in the background gets it on the clipboard; a
  closed one opens with it.
- **What a member is told (`Ctrl+G`).** On a member's line, shows its role word for word as it
  will start with it, and its first message.

`Ctrl+B` in the same form runs the members in the background instead (`claude --bg`): no tab
each, only the lead's, where you talk to the team. The members start first, the lead's tab
opens once they are up, and `B` lists them. `x` twice on the team stops them (`claude stop`;
their sessions stay), and `s` starts them in the background again.

Or let the lead decide: with the line-up **lead decides**, only the lead starts. It reads
the goal, looks at the project and picks the members the work needs, up to the limit you
set (4 unless you change it), fewer when the work is small: their names, their areas and,
when it matters, their models and efforts. It adds them with one command,
`tabmancer team add <team> "name: area @model @effort; name: area"`, the only command it may run
without asking you, and for its own team only (`--allowedTools=...,Bash(tabmancer team add <team>:*)`). Each member opens in
its own tab (or, with `Ctrl+B`, in the background) and introduces itself to the lead, and the
Team panel shows them join.

A member that has closed comes back with `tabmancer team start <team> [member ...]`, as `s` brings
it back in the dashboard: as itself (its name, its role), where it left off; one that never started
opens new; the lead last; in the background where the team runs its members there. With no member
named, every one that is not open starts; one that is open, in a tab or in the background, is left
be. Every lead may run it for its own team without asking (`--allowedTools=...,Bash(tabmancer team start <team>:*)`) and is
told of it in its role, so it can bring back a member it needs; `tabmancer team add` is for members
new to the team.

A new team is always a fresh one: a session is a team's member only if it began once the team was
made, so sessions left by an earlier team of the same name, in the same folder, stay sessions of
their own and are never brought back as the new team's members.

### Peers: no lead

Or no lead at all: **peers**. Take the lead line out of the members box (or pick the line-up
**two topics**) and the team has nobody in charge: each member owns a topic of its own, say
the API reference and the site's pages, two related pieces of work going on side by side.
Each opens in its own tab and starts on its part, you talk to each of them there, and they
tell each other with `SendMessage` what touches the other's work (a shared file, an
interface, the build), agreeing before they change it. Peers always run in tabs, never in the
background. In the Table their tree has no lead line, each member's wire counts what the
others sent it and what it sent them, and an idle peer waits for you (an idle member of a
team with a lead waits for the lead). In the Team panel's picture nobody stands in the
middle, which says `peers`. A note about a change made from the dashboard (`g`, `d`) is for
every open peer: it goes on the clipboard, to paste into each tab. `Ctrl+L` keeps a line-up of
peers as one.

![A team heading OPEN NOW as one row: each member a name with a sign of what it is doing, and its preview with each member's wire and the messages along it](team-rows.png)

While any of its members is open, the team is one card on the board, its members as chips, and
in the Table it is one row in OPEN NOW, placed where its most urgent member goes (in the
terminal dashboard it heads OPEN NOW): the team's name, then each member's name after a
sign of what it is doing (red `●`
when it waits for you, `!` when it needs you, Claude's turning star while it works, a grey
`●` when it is idle, waiting for its lead, amber `◐` when it stopped at a usage limit, `▲`
when it was cut off), what the open ones are doing in all (`● 1  ✶ 2`, with the same signs;
in the window the most urgent one's status comes first on its pill, the others counted beside it),
and the tokens it has used. When the
names do not fit, the quietest are counted (`+2`, red if one of them waits for you too), so
whoever waits for you stays named. `j` goes to the next member waiting for you and shows its
team's members. In the window a member idle while a teammate works says `waiting for team`
(grey, quiet: it does not wait for you, and counts as resting); once nobody works the lead says
`waiting for you` again and the others `idle`, and a member whose last word went to you, or that
waits at a permission prompt, says what it did before. A session in no team still waits for you.
With the team or one of its members picked, the team's picture tops the
Preview panel, as wide as it (its words grow with it; a panel narrower than its least size
scrolls sideways): who talks to whom, as the Team panel draws it (below), a message flying
along its wires as it is sent, and the member picked ringed.

`Enter` on the team brings its tab in the Team panel. In the Table, `e` unfolds the team: its
members hang under its row as a tree, the lead first, each with the latest message to or from
it. `E` does it for every
team in the list at once, and again folds them all. A
member's row is an ordinary session row (`Enter`, `h`, `p` and the rest work as on any
other), and its preview says how many messages it got and sent. On the team's row, `s`
starts every member that is not open, `a` adds members (each opens and introduces itself to
the lead) and `x` twice closes the members' tabs.

### The team's monitor (`M`)

`M` on a team's card, one of its members' or in the Team panel opens the team's monitor: the
team in a window of its own, made for a second screen, where it opens when there is one; `M`
again brings it to the front rather than open a second. `tabmancer team watch [team]` or
`tabmancer desktop --monitor [team]` opens it too (with no name: the one team with members open,
else the list of teams to pick from). It needs Qt, from the `desktop` extra:
`uv tool install "tabmancer[desktop]"` (or `pipx install "tabmancer[desktop]"`); with only the
`terminal` extra, `tabmancer team watch` opens the terminal dashboard's monitor
([below](#in-the-terminal-dashboard)).

The monitor only shows the team and does what you ask of it. Everything the dashboard does by
itself stays the dashboard's, however many monitors are open: continuing sessions at a limit,
desktop notifications, updates, Wrapped, the readings behind the stats. It shows the plan limits
the dashboard read last (up to 15 minutes old) rather than ask Claude Code a second time.

It is the dashboard's black with its colours: a card for each member (what it does, its state,
model, how full its context is, its tokens and git, its newest message), the conversation as
lanes, the messages newest first, and the team's tokens an hour today beside the plan limits
and agy's chain (Neon, then Hydrogen) as rings. Each of those is a panel you can drag, dock
elsewhere, float or close; View puts them back, and the window keeps where you left them. The
menus name every key of the monitor, and the key bar stays under the window.

It reads the team every two seconds. `← →`, `j` and `Esc` pick members, `Enter` brings the picked
member's tab to the front (and opens a closed one), `T` watches another team, `D` brings the
dashboard to the front (or opens it), `Ctrl+K` finds a command or a member by name, `?` lists the
keys and `q` closes the window. The keys that change the team (`s`, `a`, `d`, `g`, `h`, `H`, `x`,
`p`) act through a dashboard window: the one `M` was pressed in, or, opened on its own, one that
is never shown. What runs by itself (continuing when a limit lifts, desktop notes) stays with the
dashboard that acts. `tabmancer desktop --monitor --demo` shows it over the made-up team of
`tabmancer --demo`.

A team's monitor opens once: `M` again, or the command again, brings the open one to the front.
If the window `M` started does not show, what it said on its way out is in `desktop.log` in
tabmancer's folder.

#### In the terminal dashboard

The terminal dashboard (the `terminal` extra) has a team view of its own: `Enter` on a team's
row opens it, and `T` lists the teams anywhere, to open one or start a new one. Its cards stand
on a tree of wires (side by side on one wire for peers), each with what the member is doing,
how many messages it has not read, how full its context is, its model and its tokens; each wire
counts the messages that went down it and back up (`3▼ 2▲`), and the conversation is drawn as
a sequence diagram. `←` `→` pick a member: its card, its lane and its arrows stay lit and the
rest go quiet.

`M` there opens the terminal monitor: the team view in a terminal window of its own. In Windows
Terminal it opens maximized on the first screen that is not the main one (with one screen,
maximized there). Elsewhere it opens in a tmux window, or says what to run:
`tabmancer --terminal team watch <team>` (`tabmancer team watch` without the window). Over the
team view it shows the plan limits beside the team's name (and agy's quota, for a team with agy
members), a line naming whoever needs you, and the picked member in two lines under the cards;
from 180 columns every member stands in a table beside the conversation instead. Its keys are the
team view's, and `j`, `p`, `T`, `D` (the dashboard to the front: the window, if it is installed),
`?`, `Esc` and `q` as in the desktop monitor (`q` twice while a handover asked for there is on
its way, or one is being written). A tab it opens joins the dashboard's window, not its own.
`tabmancer desktop --m-opens desktop` makes `M` there open the desktop monitor instead (and
`--m-opens terminal` back); it is deprecated.

A team whose members are all closed, after a restart say, stays a team: its row sits among
the closed sessions where it last worked, with a box to tick the whole team. `s` on it
starts the team: each member resumed as itself, the lead last, so the others are up when it
starts handing out work. A member opened any other way (ticked and opened, `p`, `c`, a
workspace) also comes back with its name, its role and the setting that lets the team's
messages in; a plain `claude --resume` would leave all three out. Members added to a closed
team wait to start with it.

Claude's cache keeps a conversation for an hour after its last reply; after that, the next
message writes all of it again. So when a team's members have been closed for longer (the next
morning, say) and their conversations are big (150k or more), the first `s` says how much going
on writes again, and how much less a handover (`h` twice) would: the lead writes the handover
and the members start fresh. `s` again starts the team as it was. While a team is at work, its
roles ask each session that waits with nothing to do to keep its cache: a background
`sleep 3300` that wakes it after 55 minutes, three times in a row at most, which costs a
twentieth of writing the conversation again. They also ask it never to wait for a background
command with `sleep` or a loop that checks its output: Claude Code says when one finishes.

Every member is an ordinary Claude Code session in its own tab, so it can be closed,
resumed and handed over like any other. Each starts with:

- a name (`--name shop-api`), which is how the others address it;
- its model and effort (`--model sonnet --effort medium`), if the line-up gave it them;
- its role, added to the system prompt (`--append-system-prompt`): its focus, the other
  members, who the orchestrator is and how to wait without spending;
- a setting that lets messages from the other sessions in (`--settings`, a small file of
  tabmancer's own: your settings are not touched).

They talk with Claude Code's own messaging between sessions: a member calls `SendMessage`
with another member's name, and the message arrives there as a new turn, even if that
session was idle. tabmancer never carries a message; it reads them back from the
transcripts to draw the Team panel:

- the team as a picture: the orchestrator in the middle and the members evenly round it, in the
  order whose wires cross least, each one glowing while it works, pulsing red while it needs
  you, quiet at rest and dim once closed; a wire for each pair that has talked, thicker the
  more it carried, a wire between two members bowing round the outside; each member's name,
  what it is doing and its model on a dark backing beside it, where they meet no other
  member's (fewer lines in a big team: hover a member for the rest);
- every new message flying along its wire from sender to receiver as a comet, the receiver
  rippling when it lands, and the latest message on one line at the picture's foot (its words
  are there, not over the picture);
- under it, the conversation as lanes: a lane for each member (yours on the left), and for
  each message an arrow from the sender's lane to the receiver's, with what it said over it.
  A message still on its way is a dashed arrow, and a new day is named.

### Mixing Claude Code and Antigravity (`@agy`)

Any member line (the lead, a worker, or a peer) can run on Antigravity (`agy`) instead of Claude Code by adding `@agy`, optionally with an Antigravity model:

```text
lead: plans the work, hands it out and checks it @opus @xhigh
api: server endpoints [src/api] @sonnet @medium
ui: screens and styles [src/ui] @agy
review: checks changes @agy @gemini-4-hydrogen-high
```

Without a model, tabmancer picks one by the quota `agy` reports: `gemini-4-neon-high` while its quota lasts, then `gemini-4-hydrogen-high`. When both are out of quota, no model is picked for you: the session or member does not open, and tabmancer says when the first is back, so you can name a model yourself or wait. A model you name is used as named. Claude and GPT models never run through `agy`: such a tag on an `@agy` member is replaced by the chain's pick. Effort tags don't apply to `agy` members, since an Antigravity model id carries its effort.

To use another chain, list the model ids in order in tabmancer's `config.json`:

```json
{"agy_models": ["gemini-4-neon-high", "gemini-4-hydrogen-high"]}
```

`agy models` lists the ids your plan has. Claude and GPT ids in that list are left out.

A pure Claude Code team keeps using Claude Code's own `SendMessage`/`ListAgents` cross-session messaging. When a team includes at least one `@agy` member, every member on that team shares tabmancer's local cross-CLI message bus instead:

- `tabmancer team send <team> <member> "<message>" --from <me>` sends a message across CLIs (Claude ↔ Antigravity or Antigravity ↔ Antigravity);
- `tabmancer team listen <team> <me>` runs as a background command (`run_in_background` in Claude Code, `WaitMsBeforeAsync` in `agy`) and exits the instant a message arrives, automatically waking the idle session with no polling;
- `tabmancer team who <team>` shows every member's CLI and whether it is open, listening or closed.

Each `@agy` member opens in its own tab with `agy --mode auto --add-dir <bus>`, tracks live open/idle/working state, reads its `transcript.jsonl` for models and tokens, supports `Ctrl+O` git worktrees, resumes with `agy --conversation <id>`, and supports team handovers (`h`).

`agy` runs its shell commands in a sandbox that cannot reach the installed tabmancer, so an `@agy` member doesn't run `tabmancer team …`. When it starts, tabmancer copies the bus into the team's bus folder (the one `--add-dir` opens), and the member's role names the command that runs it: `<python> -I <bus>/<team>/teambus_cli.py listen|send|who …`. It takes the same arguments and prints the same lines as `tabmancer team`.

#### The bus as MCP tools (`tabmancer mcp`)

`tabmancer mcp` serves the bus as an MCP server over stdio, with these tools:

| Tool | What it does |
| --- | --- |
| `team_send` | message a member, or `all` |
| `team_inbox` | what is waiting, without blocking; `ack: true` marks it read |
| `team_wait` | block until a message arrives, or a timeout (300 s by default, at most 55 minutes) |
| `team_who` | the members, and who is running or listening |
| `team_status` | each member's CLI, model, listener, unread messages and (for `agy`) quota; the latest messages |
| `team_request` | the lead only: `add` members (when the team is the lead's to make) or `start` closed ones |

Who calls is never a tool argument. It comes from `--team`/`--member`, or else from the `TABMANCER_TEAM`/`TABMANCER_MEMBER` environment that tabmancer starts every member of a bus team with. A server with neither answers every call with "not a tabmancer team session". This identity keeps members apart, not people: any program of yours that sets those variables speaks as that member. The bus folder is yours alone. On Windows it is in your temp folder. On Linux and macOS it is `<temp>/tabmancer-bus-<uid>`, kept `0700`, or `~/.cache/tabmancer-bus` when that one is someone else's. `TABMANCER_BUS_DIR` puts it elsewhere.

`team_request` runs `tabmancer team add|start` for the caller's own team and logs who asked in the bus folder's `requests.jsonl`. A lead adds a Codex member only to a team that already has one.

Delivery is at least once. A message is marked read only once it has gone out (a tool's answer, the hook's output, `codex queue` taking it), so a member that stops at that moment may see it again. A message is never marked read without being sent. A listen that cannot write the bus folder (agy's terminal sandbox) prints its messages and says `[acks off]`: they stay unread, so every listen of that member, two at once or one after another, shows them again until the member marks them read with `team_inbox` (`ack: true`) or runs the listen outside the sandbox.

Claude Code members of a bus team get the server without any setup: their command line gets `--mcp-config` with a file of their own in the bus folder, and the tools are allowed without asking, except `team_request`: what a lead starts or adds is asked of you each time. They still wait with the background `tabmancer team listen`: `team_wait` would hold their turn open.

#### The Antigravity plugin

`agy` doesn't load a workspace's MCP servers or hooks, only those of a plugin it has installed. That changes `agy` for every session, so tabmancer never does it by itself: `tabmancer doctor` offers it, and you install it yourself:

```text
tabmancer agy-plugin install    # agy plugin validate, agy plugin install, and the tools in agy's allow list
tabmancer agy-plugin status     # installed, older than this tabmancer, or not installed; tools agy will ask for
tabmancer agy-plugin remove     # agy plugin uninstall, the allow entries it added, the files the install left
```

`agy` asks before every MCP tool call. A hook can't turn that off; only `agy`'s own allow list can. So the install adds the five team tools, `mcp(tabmancer_tabmancer/team_send)`, `team_inbox`, `team_wait`, `team_who` and `team_status`, to `permissions.allow` in `~/.gemini/antigravity-cli/settings.json`. It never adds `team_request`, so a lead's start or add is still asked of you. The install adds only the entries that are missing and leaves everything else in the file as it was. If the file can't be read as JSON, it installs nothing and says why. The entries hold for every `agy` session, which does no harm: these tools only touch tabmancer's team bus, and outside a team they say so and do nothing. `remove` takes away the entries the install added. Entries you allowed yourself in a tab stay. `tabmancer doctor` and `agy-plugin status` name any team tool `agy` will still ask for.

The plugin has two parts, and both leave `agy` sessions outside a tabmancer team alone:

- **The tools above**, as an MCP server that takes the member from the environment `agy` passes on. The member's role tells it so. Waiting stays with the background listen.
- **A Stop hook**, run when each turn ends:
  - If the turn failed on quota (`RESOURCE_EXHAUSTED … Resets in 4h7m`), it notes the model as out until then, so the next pick skips it.
  - If messages arrived for the member during the turn, it sends the member round once more with them, marking them read only once they are out. It does this at most 3 times in a row, so a message that keeps being ignored cannot loop.
  - It skips messages the member's own listen already printed. Inside `agy`'s sandbox the listen can't mark them read (`[acks off]`), so without this the member would get them twice. The hook looks for the listen's line (`[12:41:59 from lead]`) in the member's `agy` transcript and marks those messages read instead. If it finds no transcript, it hands everything over and adds that some may have come already.
  - The hook never waits.
  - Seen at work with `agy` 1.5.15 (2026-11-23): a message sent in the middle of a turn was handed over when the turn ended, and the member answered it.

#### Codex members (not tested)

This part has not been tried against a real Codex session yet. The command line, the delivery with `codex queue` and the way the member's thread is found follow Codex's `--help`, not a session that ran. A member tagged `@codex` runs Codex (`rev: reviews diffs @codex`), and needs a Codex subscription of its own. tabmancer never adds a Codex member by itself, and a lead can add one only to a team that already has one. The router does not pick models for it: Codex runs its default model unless the member names one of its OpenAI models as a tag. A Claude or Gemini model on a Codex member is left out.

A Codex member gets the bus as MCP tools for its session alone, with `-c` overrides on its command line, so nothing is written to Codex's own config. The tool timeout is raised too: Codex's default is shorter than a `team_wait`.

```bash
codex -c "mcp_servers.tabmancer.command='tabmancer'" \
      -c "mcp_servers.tabmancer.args=['mcp', '--team', 'shop', '--member', 'rev']" \
      -c "mcp_servers.tabmancer.tool_timeout_sec=3600"
```

Codex has no background command that wakes an idle session. Instead, the member's `tabmancer team run` wrapper watches the bus and puts each message into the member's thread with `codex queue --thread <id> --message <text> --resume`. The thread is the Codex session whose first prompt carries the member's `[tabmancer:<team>-<member>]` tag. A batch too long for one command line goes as a note to read the messages with `team_inbox`. A message counts as read only once `codex queue` has taken it. What happened last (`delivery: queued`, `codex queue failed ...`) shows after the member in `tabmancer team who` and in the `team_who` and `team_status` tools, while its wrapper runs.

A Codex member's role names only the tools, never a `tabmancer team` command: those may not reach the bus or tabmancer from Codex's sandbox. A Codex member sends with `team_send`. A Codex lead also brings closed members back, and adds members when the team is its to make, with `team_request`. Codex may ask you to approve that call in the lead's tab.

To use the tools in a Codex session you started yourself, `codex mcp add tabmancer -- tabmancer mcp --team shop --member qa` keeps the server for every session instead. Set `tool_timeout_sec` under `[mcp_servers.tabmancer]` in Codex's config then.

`T` brings the Team panel to the front, and `Enter` on a team's card brings it at that team's tab
(a click on the tab does too). `T` again with the panel in front, or New team right of its tabs,
starts a new team. A click on a member picks it: its lane and its arrows stay lit and the rest
go quiet; a click again lights everyone. With the panel in front, `s` starts every member that is
not open, and `a` adds members, who introduce themselves to the orchestrator. `d` twice takes
the picked member off the team (never the
lead); its sessions stay, as ordinary ones. `g` changes the team's goal; members started
from then on get it in their role. An open lead started with the old line-up or goal, so
either way a note for it goes to the clipboard and you to its tab, to paste it. `h` twice
hands the whole team over to a new generation of itself (its lead writes the handover and the
line-up for the rest; see [a whole team](handover.md#a-whole-team)), and `H` the picked member
alone. A team's members start under the context cap: the new-team form's **Context** row, in its
**Runs** card (300k unless you change it). Its **Advisor** row gives the lead alone an advisor
(`--advisor opus` or `fable`, for its session only): the lead asks it at the turns that matter,
and the members work on without one. `x` twice
closes the whole team: every open member's tab, Claude exiting as on `/exit`, so `s` starts
them again later. Under the goal, the tokens the team has used, and each member's.
