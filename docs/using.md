# Using tabmancer

[← tabmancer](../README.md)

## What the status means

| Status | Meaning |
|---|---|
| ● running | open in another terminal right now (cannot be ticked) |
| ◆ background | a background session (`claude --bg`); opening it attaches to it |
| ✓ done | Claude had finished its reply; the session was waiting for you |
| ‖ stopped | you pressed Esc while Claude was replying |
| ▲ cut off | closed while Claude was still working: a tool call or reply was in flight |
| ○ unanswered | your last message never got a reply |
| × error | the last reply was an API error |
| ◐ limit · 16:00 | stopped at a usage limit, which lifts at 16:00 (then: `limit lifted`) |
| ◐ signed in again | stopped at a usage limit, then signed in with another account in it: it can go on now |
| × connection lost | the connection to the API dropped, so the reply never came |

A session stopped at a usage limit says when the limit lifts, whether it is still open or
not, and does not count as waiting for you. `c` lists them, each with how full its context is,
and asks what to do with the ticked ones (all to begin with; `Tab` to the list, `Space` ticks):

- **Continue them now.** For when you have signed in with another account (`/login`), or the
  limit has lifted.
- **Hand them over.** Each starts afresh with a handover Claude writes from its transcript.
  On another account this is the cheap way on: a session that goes on writes its whole
  context into the new account's cache with its first reply (hundreds of thousands of tokens
  for a big one, a large part of a 5-hour limit); a handover is a few thousand.
- **Continue them when the limit lifts.** The dashboard has to be open at that time; the plan
  is kept if you restart it. `c` again can call it off.

What opens by itself (a session whose limit lifted, the fresh session of a handover that waited
for its session to finish) opens in the dashboard's own window, not in the window you used last,
and another window you are in keeps the keys. The window puts the tabs it opens in Windows
Terminal windows of their own: a team's members in their team's window, any other session in its
project's, whether it was started from its shortcut, the tray, at login or typed in a Windows
Terminal tab. One window a team keeps a team's tabs together, its lead's last; a window you closed
is made again by the next tab that goes there. `--tabs-window` puts every tab in the one window it
names instead. A sign-in tab goes to the window named `tabmancer`. Enter, `x` and `h` find a
session's tab in any of these windows. The terminal dashboard (frozen) puts its tabs where it did:
in the window used last when typed in a Windows Terminal tab, else in its named one. The terminal
dashboard knows its window by name when tabmancer started it (a shortcut from before the window,
`D` in the terminal monitor).
Started by hand, it does not know it, and never brings its own tab to the front for this (what you
type meanwhile would reach the dashboard): such a tab goes to the window used last, as any other,
unless a terminal team monitor is open (that may be the window used last): then to a window of its own
named `tabmancer`, where the next ones join it.

With two dashboards open at once, one of them does what happens by itself: it continues sessions
when their limit lifts, sends the desktop notes, runs `claude update`, looks for a newer tabmancer
and keeps the limits for the stats. The other says so when it starts, shows the same, and does
what you ask of it; `c` there continues sessions now but leaves "when the limit lifts" to the
first. When the first closes, the other takes over within seconds. A handover waiting for its
session to finish, asked for in both, is handed over once.

### Another account

`A` (or a click on the plan limits in the top bar, in the classic window on the account) lists the Claude accounts you have used, with their
plans. There are two ways to use more than one.

**Switch account: one at a time.** Pick an account and press `Enter`: Claude Code's own sign-in opens
in a new tab (`claude auth login --email`), and your sessions go on with that account. The sign-in page
takes whichever claude.ai account the browser is signed in to (the email is only filled in), so `A` says
where the page opens, and `←`/`→` or a click picks another place:

- **A browser profile** (Chrome, Edge, Brave, Chromium) that is signed in to that account:
  one click on Authorize finishes it. An account opens in the profile that syncs with the
  same Google account until you pick another.
- **A private window**, where you sign in afresh: always the account you meant, nothing to
  set up.
- **Your default browser**, as links open (and as before).

The pick is kept for each account (and for "Another account"). Claude Code opens its page
with the program in `BROWSER`, so the sign-in tab gets a small launcher of tabmancer's that
opens it there. tabmancer reads only your browsers' list of profiles, each one's name and
the Google account it syncs with, and never touches a sign-in itself: it keeps the emails it
has seen Claude Code signed in with and where each one's page opens. Once the switch lands,
every session goes on with the new account, and the sessions a usage limit stopped on the
other one say `◐ signed in again`: `c` continues them now, and those waiting for their limit
go on at once.

Sign in with another account in a session stopped at a limit (`/login` in it) and it says
`◐ signed in again`: `c` continues it now, and if it was waiting for its limit to lift it goes
on right away.

**Two accounts at once.** Only if you want two working side by side, say one for work and one of your
own. The second one gets a Claude Code folder of its own (Claude Code calls it `CLAUDE_CONFIG_DIR`):

1. In `A`, `+` adds it: a name, a folder such as `~/.claude-work` (it need not be there yet) and a colour.
2. `Tab` to it and press `S`: Claude Code's sign-in opens for that folder. Your usual account stays as it is.
3. Pick it in **New**, in the row `Account`, for a new session there; or start one in a terminal with the line `A`
   shows under it. A team opens in your usual account.

Its sessions stand in the same list with their name and colour, its limits beside yours, and each session
goes on with its own account. **Resume on account…**, in a closed session's menu, continues it on the
other one (its conversation is copied there). `Enter` or `E` edits the one you are on, and `R` twice takes
it out of the list; its folder stays, and `Ctrl+Z` brings it back.

With folders under **Only for**, tabmancer warns you before a session from anywhere else opens on that
account. It is all kept in `config.json`; your usual folder needs no entry, and may have one for a name
and a colour:

```json
{
  "claude_accounts": [
    {"name": "Personal", "dir": "~/.claude", "color": "#d97757"},
    {"name": "Work", "dir": "~/.claude-work", "color": "#58a6ff", "allowed_folders": ["~/work"]}
  ]
}
```

An account is a Claude account in one organisation: the same email in your personal plan and
in a Team is two accounts, listed with the organisation's name. Limits are per account, and
each reading is kept with the account it was read on. Beside each account `A` says how its limits
stood when last read (`session 100% · opens 16:00 · week 40% · read 2h ago`, in red while one is
full), and `c` lists the same for the other accounts. At a limit, Tabmancer, the robot, and the
desktop note say whether another account has room (`… has room (session 12%, 45m ago): A to
switch`) or all are full, and which opens first. Nothing switches by itself.

A session's conversation belongs to the organisation it ran on. Go on with it signed in to
another one (personal and a Team, or two Teams; two seats in one Team are the same
organisation) and its conversation goes there. `c` says so above its choices and offers the
handover first; `h` and `s` say it in a line. Each names what the session's tool calls read
(mail, files, calendar, browser content, another connector's), and none of them stops you.
Continuing sends the whole conversation, tool output included. A handover or a summary sends
a digest: your prompts, its last replies and its commits, not what its tools read.

The Claude in Chrome extension is signed in to one claude.ai account. After a switch, a
session's Chrome tools may fail until the extension is signed in with the new account too.

Either way a closed session opens in a new tab, and an open one gets the prompt in its own
tab, as if you had typed it there: on Windows it goes into that tab's console, and no window
comes to the front. Only the process Claude Code lists for that session gets it, and its tab
is never closed. Where the prompt cannot be typed in (not on Windows, say), Tabmancer says which
sessions to continue by hand. When the top bar's last reading shows room on your plan,
continuing now is offered first. Auto-continue tells Claude what stopped the session (a
shutdown, a usage limit or a dropped connection), unless you set a prompt of your own.

The list keeps the open sessions under **OPEN NOW** and the rest under **EARLIER**. OPEN NOW
goes by what each session needs: those that need you or your OK first, then those waiting for
you, then those at work (or running a command in the background), then the rest (at a usage
limit, idle); between equals by project, then title. A team is one block, its row with its
members under it, placed where its most urgent member goes; inside it the lead comes first. The
row you picked stays picked when it moves, and what you read stays where it is when another one
comes or goes. In the window a row has a second line where there is something to say: what a session
that needs your OK wants to do, the question one asks, the last sentence of one that waits for you, the
command or file of one at work. A question with one choice of up to three has its answers there as
buttons: a click gives it (any other question opens with `Enter`, or in Space). EARLIER lists the newest first. (The terminal
dashboard keeps the teams first and the open sessions by project, so its rows stay put.) For an
open session the **Context** column shows how full its context is. For a closed one (under
EARLIER, where the column says `process`) it shows how its process ended: it is
empty when the Claude process closed normally (exit, a closed window or an OS shutdown;
the preview says `clean`) and says `killed` when it died without cleaning up (a crash,
power loss, killed from Task Manager). **Open as** is shown only when a session would not
simply be resumed.

Each colour means one thing in the whole window, in Space, the Table, the Board, Live and the panels: red needs you
(it wants your OK), white asks you a question, green is your turn (its reply is done and it waits for you), blue is
at work, amber is work to continue (cut off, unanswered, at a limit), grey is done. The picked card or row takes the accent colour. Under the projects, a legend says what their marks
mean. (The terminal dashboard has your turn in red too, and calls that lane NEED YOU.)

On the **Board** a team is one band across **Waiting for you** and **Open now**: on the left its members that want you, each with
what it wants and for how long, on the right the others by their faces. A lone session is a band on the side it belongs
to. Who has waited longest stands first, one that needs your OK before one that asks and that before one whose turn is over;
a simple question has its answers there as buttons. **To continue** stands beside them, and **Done** is a shelf of small faces at the
edge: a click opens it. Under each heading stands what it counts; a click on a number narrows the Board to it, and again shows all. The top bar says what the list is
narrowed to, the bar below how many sessions are ticked.

## Keys

The menus name every key, in the groups `?` shows them in, and the key bar under the window
shows the common ones. The Preview panel has a button for each key that works on the card you
picked, in its words there: on a team's `s` reads "Start rest" and `x` "Close team", and with
sessions ticked `Enter` reads "Open 2". `?` lists every key with what it does, and runs the one
you pick with `Enter`; `Ctrl+K` finds one by a few words. A right-click on a face, a card or a row lists
what you can do with it, with its face at the top; a line that can do nothing now is grey and says why. The terminal dashboard has the same keys, with a footer instead
([below](#the-terminal-dashboard)).

| Key | Action |
|---|---|
| `?` | every key, explained; type to find one, `Enter` runs the one picked |
| `Ctrl+K` | in the window: find a command, a view, a team, a project or a session by its name, and run it |
| `v` | in the window: from Space to the Table, Board or Live behind it, or back |
| `[` | in the window: fold the projects and the tokens away, or bring them back |
| `↑` `↓`, `Home`, `End` | the row or card above or below, the first, the last; `←` `→` on the Board: from the bands to To continue and Done |
| `Space`, click `[ ]` | tick / untick a session; on a closed team's row, all its members |
| `Enter` | open the ticked sessions (or the picked one if none are ticked); on a team at work, its tab in the Team panel; on a closed team, in Space too, `Enter` twice opens all of it (the first says how many, and what it costs where their cache is gone; another key, a click or a few seconds take it back). The ones ticked by themselves after a restart are there for `Enter` and `w` alone: until you tick one yourself, every other key is for the row you are on |
| `j` | go to the next open session that needs you (a question, a permission), the one that has waited longest first, again for the one after; when none does, the ones waiting for you |
| `m` | cycle how it opens: resume → auto-continue → fork → new |
| `a` | tick / untick everything visible (not in Space, which shows no ticks); on a team's row, add members |
| `/` | find by project, title, or anything said in a session (`Esc` clears) |
| `1` `2` `3`, click a lane's heading | only what OPEN NOW, WAITING FOR YOU or TO CONTINUE counts; again (or `Esc`) shows all |
| `w` | save the ticked sessions' folders as a workspace |
| `o` | open a workspace (`d` twice deletes one) |
| `s` | AI summary of the highlighted session; on a team's row, start every member not open |
| `l` | switch to the live view and back; there `+` and `-` show less or more time |
| `e`, click `▸` | in the Table, a team's members under its row (again to fold) |
| `E` | every team's members under its row, or every team back to one row; each press goes the other way |
| `p` | write a prompt to the highlighted session |
| `n` | start fresh sessions in several projects at once |
| `T` | teams: several sessions on one project with an orchestrator, talking to each other: Space (in Classic Panels the Teams panel) to the front, and `T` again there a new team |
| `g` | on a team, or one of its members: change the team's goal |
| `d` | on a member of a team: take it off the team (twice) |
| `H` | on a member of a team: hand that one over alone |
| `Del` | in the window: the saved teams, to delete one |
| `M` | in the terminal dashboard: open the team's monitor in a terminal window of its own ([Teams](teams.md#in-the-terminal-dashboard)) |
| `h` | hand a session over to a fresh one; an open one is closed |
| `c` | the sessions stopped at a usage limit: continue them now (signed in with another account) or when the limit lifts |
| `r` | rename the highlighted session (see below) |
| `x` | hide the ticked sessions, or the picked one (on the Projects rail: the whole project); nothing is deleted. On an open team's row, twice: close its members' tabs |
| `X` | show the hidden ones too (`x` on one brings it back) |
| `f` | pin the ticked sessions, or the highlighted one, above the rest; again unpins |
| `u` | stats: a timeline of your teams, the teams as a picture that plays, tokens, when you work, tools and files, plan limits, a written report; `5` all time, `p` one project, `b` by team or by project |
| `W` | Wrapped: your finished week as a film, a different one each week; click it on, `S` saves, `P` shares ([stats](stats.md#tabmancer-wrapped)) |
| `y` | in the window: [while you were away](#while-you-were-away): who waits for you, what was finished, what is stuck |
| `B` | background sessions: attach, stop, remove, clean up |
| `A` | your Claude accounts, their plans and limits: sign in with another ([above](#another-account)) |
| `,` | which CLIs to list: Claude Code, Codex, Antigravity |
| `t` | in the terminal dashboard: next colour theme (remembered) |
| `b` | Tabmancer lively, calm, or away; in the terminal dashboard also in block characters (remembered) |
| `V` | in the terminal dashboard: the preview beside the list or under it (remembered); the window's panels drag, split and float instead |
| `Tab` | move between the Projects rail and the sessions |
| `q`, `Esc` | quit (`Esc` first clears the filter, then a lane's) |

**resume** runs `claude --resume <id>`. **auto-continue** resumes and immediately tells
Claude to carry on with the interrupted work, so you do not have to type "continue" in
every tab. It is the default for sessions that were cut off, left unanswered or ended
on an error. **fork** runs `claude --resume <id> --fork-session`, a new session that
starts from a copy of the history. **new** runs a fresh `claude` in that session's folder.
A session that is open right now, in another tab or in the background, is never resumed a
second time: just before it opens anything, tabmancer asks again which sessions are open,
since the list can be a moment behind. And if one it opened has not come up after a while
(Claude Code would not resume it, its folder gone say), the dashboard names it; its tab says why.
To move a session's work to a fresh one, press `h` (see
[Crowded sessions and handing over](handover.md#crowded-sessions-and-handing-over)).

To change what auto-continue says: `tabmancer continue-prompt "Pick up where you left off"`.

`r` renames a Claude Code session the way `/rename` does inside it, so the new name shows
in Claude Code's own `/resume` list too. A closed session runs `/rename` once without a tab
(`claude -p --resume`), which asks no model. An open one has to do it itself, or its next
turn would write the old name back: `/rename` goes to your clipboard and its tab comes to
the front, to paste. Team members keep their names, since the team finds them by it.

## Space

Space is the window's first view (`v` switches between it and the Table, Board or Live behind it): every open session is a
small face, and what they have to do with each other is drawn between them.

**The bars** say the same in every view. Above on the left are the menu and those who need you, with their own
faces, then how many are open and how many stopped at a limit; a click on a number goes to the next one that needs you, shows
the open ones, or continues the stopped. In the middle you go to Space, the Table, the Board or Live, and the sleeping face
beside them adds the closed sessions to Space or takes them away. On the right are your plan's limits, a CLI by its name with its
`5-hour` and its `weekly` window and how much of each is used; one that is nearly full says when it starts anew, the others
when the pointer is on them, and a click opens the stats. The bar below has a picture for each: a new session, a new team,
search, the stats and Wrapped, and says its word under the pointer. With sessions ticked it says how many first: a click there opens
them, `×` unticks them. Beside it are the zoom, Fit and Physics.

- **A face** is round for Claude Code, square for Antigravity and six-sided for Codex, in its team's colour;
  a lead is larger, with a captain's hat. A member wears what it does, told from its name or from what it was given to do: a
  helmet builds, goggles test, a magnifier reviews, a beret designs, a pencil writes, a felt hat does research, wings
  speed things up, a headset runs and ships, a propeller cap works with data, a shield keeps it safe. Where that is told
  wrong, or not at all, pick it yourself: right-click the member, `Its work`. Its eyes say what it is at: they look about while it works, open wide at a
  permission, one goes up at a question, they are half shut while it waits for you and closed while it rests,
  and crossed out when it stopped. It looks at a message that comes to it. Under its name
  stands what it is at in a word (`editing`, `testing`), or else its model; hover it for the whole of it
  (`Edit src/payments.py`), the effort and the context's share. The short bar over it is how full its context is. A blue arc goes round while it works, and a stopped one has the table's own sign for
  why: `◐` a limit, `▲` cut off, `○` unanswered, `×` an error. One that asks you something has a white
  speech bubble with its question, or only a `?` when the question cannot be read (a click on it lets you
  answer, see below); a red ring with `!` means it needs your OK. A still green ring means its turn is over and it waits
  for you, the small green sign alone that it rests.
- **Everyone stays where you put them**, also after a restart. Drag a face anywhere; a lead or the team's name
  takes the whole team along, `Alt` the lead alone. Put one down on another and only the one under it goes aside,
  to the nearest free spot. A new member comes up near its lead and moves nobody. `Tidy up` in the ground's menu
  lays everyone out afresh, only when you ask.
- A team has a colour of its own, one of twelve. To choose it, right-click one of its faces or its name and pick `Colour`:
  the window shows the one under the pointer until you take it or go back with `Esc`. In New team it is the small face
  beside the name. `Let tabmancer choose` gives the choice back.
- To tidy one team quickly, hover one of its faces, click `Arrange` and pick a shape: ring, fan, tree, row, column, grid
  or a loose cloud. It takes that shape at once and is not held in it: drag anyone on from there. `As it was`, or
  `Ctrl+Z`, puts it back.
- To put all of them in order, click `Arrange the space` in the bar at the bottom right: eight small maps of your own space,
  and the big one shows the map under the pointer. *Room between teams* over them draws the teams closer or further apart, each
  in its place (`-` and `+` do it too), and is remembered; closer, more of the words beside the names stay readable.
- **You** have a spot of your own, tied to the sessions you wrote to. Sessions of their own stand
  outside the teams, those of one project together.
- **A link** joins each member to its lead, wider the more the two said to each other, with small arrows the way
  the last message went. What two members or two teams said to each other has a line only while you ask for it: hover a
  session for its own, a lead or a team's name for all of the team's. Each has its numbers: `12 · 3m ago` is twelve
  messages, the last one three minutes ago. The line waits while you go to it, tells the last message there, and a
  click on it opens all of them. In a busy team, with more than six links of its own, the numbers stand under the faces
  instead: the pointer on a session or a lead brings only its own lines, fainter the longer ago they last wrote, and under
  each face it talks with, in place of what that one is at, how much the two said. The team's name shows the whole web, thin
  and without numbers.

A click on a face opens it at the right side; a click on a team's name shows that team. The keys, the menu and the
buttons are for the one whose name stands there: with a face picked `s` sums it up and `h` hands it over, with a team's
name picked they start and hand over the whole team. Ticks made in the list count there alone. Drop one
session on another to tie them with a dashed line of your own, or to make them a team.

**The panels at the sides.** Projects and Up next fold to a button (`«`, `»`); `Esc` or `×` closes the one you picked.

- **Projects** has a line for each project: its mark, its name, and the faces of its open sessions as they are in
  Space. A click on a face picks that session and goes to it; a click on the rest of the line shows that project
  alone. `+2` stands for those that do not fit, and one that needs you is always among those shown. A project with
  none open has its number of sessions.
- **Tokens** has a bar for each of the last seven days, made of your projects in the colours the stats (`u`) give them,
  the small ones together in grey. Point at a part for its project, its number and its day; the average and the
  busiest day are in the tip.
- **Up next** has the four who come first: who needs you, who waits for you, who stopped at a limit or was cut off, then
  the latest. `+3 more` counts the others that want something, and goes to the list. With a session picked it stays
  over that one's panel, a line each.
- **Inbox** has the notes your sessions left you ([below](#the-inbox)). With a session picked it is one line.
- **The one you picked** says from the top who it is and how full its context is, what it wants of you or said last,
  what you can do with it (each with its key), its messages, and its details. In a low window the details fold to one
  line; a click opens them. At the foot is a box to write to it.
- **The minimap** comes when some of Space is out of sight, at a side where it covers no panel. In a small window
  with no such place it stays away.

| Key or click | In Space |
|---|---|
| drag | put it anywhere, it stays there; a lead or a team's name takes the team along, `Alt` the lead alone |
| `Shift`+drag on the ground | a frame round those to pick together |
| arrows | pick the nearest session that way; the panel at the right follows |
| `Shift`+arrows, `Shift`+click | pick several together (on a team's name: all its open members) |
| `Ctrl+Enter` | write one message to all those picked |
| `Home`, double click on the ground | everyone in view again |
| `Ctrl+Z` | undo the last link, pin or move by hand (never a message sent or a tab closed) |
| `Esc` | let those picked go; pressed again, what `Esc` does everywhere |
| click on a speech bubble | answer the question right there, or go to its tab when it cannot be answered from here |
| `1`-`9`, `Enter`, `Esc` | with a question open: that option, send, close (what you typed is kept) |
| right click on a dashed line | remove that link only |
| right click on the ground | the menu: new session or team, `Tidy up`, `Arrange all teams`, undo, unpin all, cluster by project |

One message to several goes to a team's members over the team bus; it is typed into the tab of any
other open session as soon as that one waits for you. Closed ones are left out, and tabmancer says so.

### Brought back in Space

Open closed sessions from the window (`Enter`, a closed team, a workspace) and they come back before your eyes.
Tabmancer goes to them in Space and brings its staff down, and each face comes together again out of small squares that
rise from under it; for up to three it writes a line of code for each first. The tabs open meanwhile and wait for
nothing here. A session that is slow keeps some of its squares under it; one that does not come falls apart again and
stands there closed. Out of Space, or with no room there, it only raises its staff where it stands. A Codex session is
seen a little later, and wakes then. Calm, away or with no motion, sessions just open.

### Answering a question from Space

A click on a session's speech bubble opens its question beside its head: the options with what each means, the
recommended one marked, a preview where there is one, and a box for your own words. With one question a click on an
option is the answer; several go one after another and are sent together. A plan can be read whole, then `OK, go on`
or `Send back` with what to change. The question stays open in the session's own tab as well: whichever answers first
counts, and the other says so.

This works for Claude Code sessions that tabmancer opened (a team's members and new sessions) since the version that
brought it. A session you opened by hand, one that was open before, a background one, and Antigravity and Codex
sessions are answered in their tab: the click takes you there, and Tabmancer says why. Permissions (the red `!`) are given in
the tab too, unless you switch on what follows.

### Allowing or refusing from the Table and Space

`Settings > Allow or refuse from here` is **off until you switch it on**, and a small window tells you its risk first. With it on, a
Claude Code session that needs your OK for a command or a change to a file can be answered where you see it:

- In the Table its row shows the command itself with `Allow once` and `Refuse` beside it, but only where all of it stands there to
  read. Otherwise there is `Look`, which opens the whole command or change; it can be allowed there once you have seen its end.
- In Space a small red bubble at its head says what it wants, and a click on the bubble opens the same.
- `Allow once` is for that one request and never for the next. `Refuse` stops the session as `No` does in its tab; in what `Look`
  opens you can say why as well, and the session goes on with your words.
- Only the mouse allows, no key does, and never several at once; in what `Look` opens, `Enter` refuses. For a blink after a row
  came or moved its buttons take no click. The session's own tab asks as well, and the first answer counts.

A session in auto mode, in plan mode or with its permissions bypassed shows nothing here: there Claude Code decides by itself, and
the little it still asks is asked in the tab. `Shift+Tab` in the tab changes the mode.

Codex, Antigravity, the helpers a session started, the sessions you opened by hand and those that an older tabmancer opened are
still answered in the tab. So is much of what deletes, publishes or changes settings, but a command does not always show that:
read before you allow.

**The risk:** your answer goes to the session as a small file. A program that runs as you could write one too, and so could a
session that may already run commands: it could allow its own requests or another's. tabmancer says so in red when an answer was
not yours. If that is too much for you, leave it off: nothing else depends on it.

### The inbox

A session in a tab you are not looking at may need something: a key, a decision, a file. The **Inbox** at the right, under Up
next, keeps what sessions **leave there on purpose** until you have dealt with it, in two parts:

- **Needs you**, with a red edge: something is missing that only you can give. The inbox's number counts these alone.
- **To know**: a line each, for what would do harm if it waited. Nothing is asked of you. The pointer over one marks it as
  read, a click opens it, and `Clear` puts them all away.

Sessions that tabmancer opens are told how: a line in their reply that begins with `[inbox needs]` or `[inbox tells]`. A line
that ends with a colon takes the list after it. They are told to leave one only when the work stands still without you, or
before a step that cannot be undone; what else you should decide they keep on a list and ask all at once, when you ask them or
when the work ends. A team's members tell their lead, who asks you.

**A team is one row.** With two or more notes of one team waiting, the box shows one row: the team, how many, since when, and
the newest words. A click unfolds them. On the row:

- **Ask me**: the lead gathers what is still open and asks it in one question with choices (an Antigravity or Codex session
  writes it at the end of its reply).
- **You decide**: the lead goes on with what it would recommend. Never with releasing or publishing, pushing, deleting,
  spending money, or what only you can do, such as signing in: those stay yours. It waits a few seconds, with `undo`.

**A question a session ends its turn with is not listed.** It was asked in the tab already, so it stands on the session: a
speech bubble on its face in Space, its words and `Answer` in its row of the Table, its words in Up next. A click opens it beside
the session, to read and to answer. It counts among those that need you until you have seen it, and stays on the session until
you write to it or put it away. When the session has closed meanwhile, it is listed under Needs you, so that it is not lost.
tabmancer reads it off the reply for a session in its own tab and for a team's lead, not for a lead's members, who ask their
lead; it goes by the words alone, in English and Turkish, so it misses some, and now and then it takes one that is none.
**Settings ▸ Questions in the inbox too** lists these in the inbox as well.

**What you do with one.** A click opens it: read it whole, answer it there in a line (`Enter` sends it), go to its
tab, or put it away.

- The answer goes to a team's member over the team bus, else into the session's tab as if you typed it, and the note is put away.
  Typing into a tab works on Windows, for Claude Code and Antigravity; elsewhere the note says so and takes you to the tab.
  A session that asks a question or waits for your OK gets nothing typed: answer that first. What could not go stays in the box.
- A question read off a turn is put away by itself once you write to that session, or once it asks something newer.
- A note you answered in the tab goes out of the box by itself: the answer to its question, or a message to that session
  about the same thing. A note that asks for two things waits for both. The same thing told anew takes the older note's
  place. When in doubt, the note stays.
- `undo` brings back what you put away a moment ago, `put away` shows the older ones. They go after 14 days.
- A note is plain text: tabmancer never runs what stands in it.

**In Space a note comes to you.** It runs from its session to the ring called *you* like any message, one that needs something
like a question, and waits beside the ring as a small block, with a red edge when it needs something. Answer it and it goes back
behind your message. A click on the ring opens the inbox. With little motion the blocks only stand there.

A session whose note or question needs something counts among those that need you, on the bar, on the taskbar and for
Tabmancer, until you have seen it; never twice. The inbox's own number stays until you have dealt with what needs you. A note
that only tells you is not counted there.

Over the Table, the Board and Live the inbox is a button at the top right. The classic panels have no inbox, and there the notes
wait unseen.

**What it costs.** How to leave a note is about 120 tokens in a session's instructions, once a session and then read from the
cache; a note is the words of its line. Reading one off a turn, showing and moving it cost none. A session that was not told
before is told when it is opened again only if its cache has run out anyway, so that no context is paid for twice.

### Messages in Space

Space shows a message as it goes from one session to another, once tabmancer has read it. With the pointer on a link a small note says
what was last said on it, and a click there opens all that the two said to each other in the side panel.

- **It is a body of small squares** in its sender's colour that runs along the link. It gathers at the head that speaks, and the
  one that listens turns to it and takes it in. The more there is to say, the fuller it is.
- **Each kind moves in its own way.** A question turns back once and waits, an answer comes back quicker with a loop, `done`
  bursts open over the listener, trouble comes in jerks, and a long report comes as several, nose to tail.
- **It leaves no line.** Between two teams and between two members it lays small squares on its way that crumble within seconds,
  from its sender's end on. A message between two teams never pulls them together.
- **Your own words** are cream and come out of the ring round "you", also those you type while the session is still working. Your
  answer to a question knocks the `?` out of its bubble and leaves a tick, your OK lifts a barrier, one word to several bursts
  over them, a thank-you ends in hearts. The first word of the day to a session brings a small sunrise over its head, a picture you
  send unfolds beside it and it looks, more than 600 letters go as one long wave, and one asleep for over ten minutes is
  poked awake with a fingertip, twice. An answer to you comes back.
- **One to everyone** is one body that parts, a piece for each member.

Now and then a message becomes something small on its way:

| It is | when |
|---|---|
| a flag | work is done |
| a cup | work is done and committed |
| a train | the report is long |
| a piece of a puzzle | the answer fits a question asked before |
| a bug | something went wrong |
| a box, pushed by one and pulled by the other | work is handed over |
| ping-pong | the two have talked back and forth within a minute |
| a snake | three short ones in a row went the same way |

The same one waits ten minutes before the same two show it again. `Settings > Special message animations` turns them off:
every message then goes in its plain form.

**What waits stands on the map.** A **stack beside a member** is mail it has not read yet; it goes once the member reads it, and
after twelve hours in any case. Messages to everyone are not counted there, nor is mail for a session outside a team: tabmancer
cannot tell whether those were read. A question nobody answers has a **snail** on its way back to who asked: the farther it came, the
longer the question waits. Rest the mouse on it and it says who asked whom, and since when. A message to one at its usage limit is an
hourglass that runs down till the limit lifts.

A member whose session is closed gets its message too, but it lands with one quiet dashed ring:
nobody is in to read it yet.

Views ▸ Reduce motion counts here. With **Calm** nothing travels: the way and the receiver light up
for a moment. With **No motion** no message is shown on its way. The unread mail stays in both.

## Tabmancer in the window

Tabmancer is the window's robot, a small necromancer: its head is a tab, its eyes two text cursors, and it has a
cape, a staff with a flame at its tip and, now and then, a little ghost. It was called Bit until 0.8.0.

In the window, Tabmancer walks on floors: each panel's title strip (it stands in the strip, never over
what the panel shows) and the window's bottom, just above the key bar. It strolls along the one
it is on and now and then hops onto a neighbouring panel's; when a panel closes under it, it
falls to the next floor below. A strip narrower than Tabmancer is a floor for its quiet moves only (it
does not call or cheer there: it hops to a wider floor first), and one narrower still is none.
What Tabmancer says, who acts and what a key just did, is a bubble over it (under it when the window's
top is too near), wherever it stands; who acts when another window does or none does stays in it
until that changes or a click on Tabmancer puts it away. A bubble about sessions has their faces: a click on it goes to the one
whose face is under it, and it stays while the pointer is on it. **Right-click Tabmancer ▸ Speech** says what it speaks of:
sessions that need you, sessions that are done, tips, small talk, and whether it speaks at the taskbar too. Answers to a
key you just pressed, a limit reached and what went wrong are always said. Drag it with the mouse and let go anywhere: it falls onto the floor below that point, and the next window starts it there. It
takes a click only on its own pixels, never on the table, the cards or anything else under it:
a click on Tabmancer makes it hop. When there is news it walks (and hops) to the session: to the
Sessions panel's floor over its card on the board or its row in the Table or Live view, its
right side by the card's or row's right end, so the session stays readable. For a
session needing you it calls there; for one done it cheers, and on the board, when the card went
to another lane, it carries a picture of the card from its old place to its new one first. A
session out of sight (the Sessions panel closed or behind a tab), and it calls or cheers where it
stands. Press b until it is away, or turn it off in Settings, and there is no robot in the window.

While the window reads your sessions for the first time, Tabmancer hangs over the empty space and a small spirit for each
session read goes into the flame of its staff; the top bar says how many are read. When the list is in it comes down on one
knee and the faces wake from there outward, all of them within a second; then it stands there a moment and flies to its
place. The window is yours as soon as the list is there: a key, or a drag, and every face is there at once. Over the Table,
the Board or Live it only flies to its place, and calm, with no motion or with the robot away there is none of this.

Let go of it with a flick and it flies: as fast as your hand was, with a green line behind it, and it brakes on its jetpack
before the wall and lands on its feet; down from high it lands on one knee and its staff. Flick it straight up and it stays in the air for a while. You can catch it on its way and
throw it again. Left alone it does tricks of its own now and then: a figure eight, a barrel roll, a loop, a corkscrew across
the window, a dive that ends just over the floor, and one with its jetpack off at the top; about once an hour two or three in
a row, with a bow. Its jetpack burns green, and one trick in five it does without it, sitting on its staff.
**Right-click Tabmancer ▸ Flying trick** asks for one at full speed, in turns on its staff and on its jetpack. By itself it does none while it says
something, somebody waits for you or something is open for you to read, and it keeps off the faces in Space. In a small window
the tricks are smaller; calm, it does none and drops when let go.

About three times an hour, in Space, it casts a small spell: it writes a line of code in the air with its staff, such as
`coffee()` or `print("boo")`, and the letters fly apart and turn into something small. They do nothing to your sessions or
your files. **Right-click Tabmancer ▸ Cast a spell** asks for one. It writes only where the line covers no face, name or panel,
and says so when there is no room, as over the list; while somebody waits for you, or calm, it casts none.

In Space it goes up to the session's head instead, to a free place beside it that covers no face, name or bubble, and
flies home a few seconds later: it calls when the session needs you, wonders at a question, cheers when it is done, and
worries when an open session has stopped at a usage limit or lost its connection. With several that need you it goes to
the one that has waited longest and says how many there are; the first time there are three or more it comes with both
arms over its head. Answer while it is up there, and it goes home at once. Calm, or with no room beside the head, it
goes along its floor as elsewhere.

Tabmancer sees the messages in Space too. Its eyes follow one while it flies, and now and then it does
more:

| What flies | What Tabmancer does | At most |
|---|---|---|
| a message between two teams, or with a session of its own | hops and says whom it is for ("Mail for blog!"); about one time in four it flies after it | once a minute |
| one to three members or more at once | spins | every 20 seconds |
| five messages or more within ten seconds | gets dizzy | once a minute |
| your own message | waves | every 8 seconds |

A session that asks you a question gets a visit of its own: Tabmancer goes to it, puts its head to one side
and says the question ("api asks: Auth method?"), once, with a small reminder every three minutes while
it stays open. With several asking at once it says how many, and in Space goes to the one that has waited longest. When
you have answered, it nods. The calls every few seconds are for a permission only.

News comes first: Tabmancer leaves the mail alone while a session needs you, while it is saying something
else, while you hold it, and while it runs somewhere or dozes. Messages that flew while the window
was out of sight are not played again. When Tabmancer is calm (`b`, or Views ▸ Reduce motion ▸ Calm) it
only glances at a message. With No motion, or with Tabmancer away, it does nothing about them.

The window's icon is Tabmancer's head. While someone needs you its beacon is red, its eyes are wide and a small red sign says
how many need you or ask you something, on the window's button in the taskbar and in the tray (`9+` for more than nine). It goes when nobody does. A
session that only waits for your next message does not count there.

While the window is minimised or in the tray, Tabmancer is at the taskbar. It flies there by jetpack from where the window was, lands by
the clock and holds on to the edge, its eyes in sight:

- **One needs you or asks you something:** it climbs up onto the edge and calls, again every eight seconds, under a card that says
  how many. The pointer on Tabmancer keeps it there. Settings ▸ **Names at the taskbar** lets the card say who and what for, and the
  pointer list them all, a click on one going to its tab. That is off at first, as it stands over your other programs.
- **Once each:** all done (nobody at work for twenty seconds), a usage limit and when it lifts, a lost connection, and your week
  being ready (a click opens [Wrapped](stats.md#tabmancer-wrapped)).
- **At night,** from 23 to 7 with nothing at work, it sleeps there.

A click on Tabmancer brings the window back, and Tabmancer goes down behind the edge; a click beside it is for what is under it. There is no
Tabmancer while a full-screen app or a presentation runs or the screen is locked, nor with `b` set to away. With no taskbar at the
bottom of that screen it holds on to the screen's own edge. Views ▸ Reduce motion counts there too: Calm comes without the flight and the
bounce, No motion shows Tabmancer up or down without moving.

## Write to a session

Press `p` on a session and type what Claude should do next (or use the inline **Quick Reply**
box under the session you picked in Space, which delivers over the team bus for bus members, types into a
running Claude or Antigravity tab, or resumes a closed session).

- **Enter** opens the session in a new tab with your prompt already sent
  (`claude --resume <id> "<prompt>"`).
- **Ctrl+B** runs it in the background instead (`claude --bg --resume <id> "<prompt>"`). The
  dashboard shows it working and tells you when it needs you. `Enter` on it attaches.
  `B` stops or removes it when you are done (see [Background sessions](#background-sessions)).

`Shift+Enter` is a new line. The dashboard stays open either way, so you can write to several sessions in a row.

A session that is already open in another tab cannot be written to from outside, so for
those `p` (or `Enter`) takes you there instead. It selects that session's tab and brings
its window to the front, ready for you to type: in Windows Terminal, in tmux (the pane
whose title is the session's), and on macOS in iTerm2 and Terminal. The tab is found by
its title, which Claude Code sets to the session's name.

Pick a session and the panel at the right shows how it stands, what it wants or said last, what was said
before that, and its facts; `s` adds the AI summary.

## Live view

![Live view: a lane for each open session with what it did in the last hour, its face at the right](live.png)

`l` in the dashboard, or `tabmancer live` to open it on that view (an open window turns to it),
shows only the sessions that are open right now, and what each of them did in the last hour. Each has a lane: the
time runs from left to right, and at its end, at "now", stands the session's face with how it is at this moment.

- **a bar in its colour**: it worked, with the last thing it did written in it; the bright one still goes on
- **a red line**: it waits for your OK. **A white one**: it asks you something, and a question with a few answers has
  them there as buttons. How long it has waited stands on the line, or beside it
- **an amber line**: it is at its usage limit
- **a green line**: its turn is over and yours has come (a team's member waits for its team then, and rests)
- **nothing**: it rested, or was not open yet. The members of a team that rested all the time are small faces beside the team's name
- **a dotted line from lane to lane**: one told another something at that minute. One between two teams is dim
  until the pointer is on either end. When they are too many to be read, as on a long day, only the picked session and the one under
  the pointer have their lines, and the others a notch in the sender's lane
- **a small heart**: you wrote to it, or answered its question

A session at work that has written nothing for five minutes, and has no command known to run still, says "quiet": a look
at its tab tells why. The Table and Space say it too.

Those that need you most come first when you open the view; after that nothing changes places while you look. When
one that needs you is out of sight, a small plate at that edge says who, and a click goes there.

Hold the pointer on a lane and it tells what ran last by that minute, and how each ended where that is known; on a name or a face, the title, the model, the
effort, the context and when it last wrote. `↑` `↓` pick a lane, and every key of a session, the right click and a double click work there as in
the Table. `+` and `-`, the mouse wheel with `Ctrl`, or the names at the top change the time in sight: 15 minutes, an
hour, or today.

**Live's line when you come back.** After five minutes or more away, Tabmancer stands at the top and says, of the sessions
still open, who needs you, who is done or at its limit, and how many messages went round. A click on a name goes to its lane, `×` puts
the line away. "Away" means that tabmancer's window was not in front and you did nothing in any open session: no word, no
answer, no OK. If you leave the window in front and walk off, this line takes you for being there. For this tabmancer notes when it
ran, when its window was in front and touched, and when which session waited: times only, no words, on your computer only, for about a day, and the last time before that your window was in front.
After an hour or more there is a [summary](#while-you-were-away) of all that was done meanwhile.

**What is not known** is not made up. A wait for your OK while tabmancer was not running looks like work: a transcript does not say
what a command waited for. Where one took more than a minute, the pointer says "it may have waited for your OK" on that bar; a
shorter one is not marked. Antigravity does not say since when it waits for an OK: the line begins when tabmancer first saw
it, and the pointer says "maybe for longer".

The old list of open sessions is the Table with `1` pressed. The terminal dashboard keeps its own live view
(`tabmancer --terminal live`): a list, sorted by what needs you first.

In every view and in Up next, a session that needs you or waits for you says for how long, from one minute on
(`needs your OK · 12m`, `waiting for you · 22m`). The one that has waited longest comes first. Where a CLI does not say since
when, nothing is said.

The dashboard stays live in both views. Every two seconds it reads Claude Code's
live-session files, which costs next to nothing. Every 16 seconds it also asks
`claude agents --json`, which covers background sessions and notices sessions that
have closed. When a session goes from working to waiting, a note pops up. In the terminal
dashboard's live view the terminal bell rings as well.

## While you were away

Come back after hours, and a summary says what became of your sessions meanwhile, the closed ones too:

- **who waits for you**: a question, a permission, or a note that needs something, the one that has waited longest first
- **what was finished**: each session's closing words, and how many commits it made. A team has one line, by its lead's words;
  "still working" stands there when some of it goes on. A member that waits for you has a line of its own above
- **what is stuck**: stopped at a usage limit, by an error, or closed in the middle of its work

Above them a strip shows at which hours something was finished or got stuck. A turn in which a team only passed messages round
counts as nothing finished.

**What you can do there.** Answer a question by its options, or a note in a line. A command that waits for your OK can be allowed or
refused there once you have [switched that on](#allowing-or-refusing-from-the-table-and-space); else a button takes you to its tab.
A click on a line goes to that session or team; a closed session is picked in the Table. `Esc` or `y` closes the summary.

**When it comes.** After one to four hours away Tabmancer says one line, and a click on it opens the summary. After four hours or more
it opens by itself, once, when you look at the window again. When nothing came of that time, neither happens. `y` opens it
whenever you like, for the time since you last left for an hour or longer. It looks back 14 days at most.

"Away" means that you were not at tabmancer's window and wrote to no session. You are at the window while it is in front, until
a quarter of an hour after the last key, click or move of the mouse in it: left in front overnight, it counts the night as time
away. If you come back in a terminal, the summary waits until you look at
the window.

To have it come only by the key, click **Turn off** under the summary, or untick **Settings ▸ While you were away**. Switched on
again, it tells of the next time away, not of those that passed meanwhile.

**What it costs.** Nothing: it is read from the transcripts on your computer and from `git log`, without a model. Of the summary
only the time it was last shown is kept, none of its words. What a CLI does not write down is left out, not guessed.

## Background sessions

A background session (`claude --bg`) keeps its process running after Claude has
finished, waiting for a next message, and Claude Code keeps its entry after the process
ends. Both pile up. Press `B` to see every background session Claude Code knows:

- **Enter** attaches to it in a new tab (`claude attach <id>`).
- **x** stops it (`claude stop <id>`). Its conversation is kept, and attaching starts it
  again. A session that is working or waiting for an answer asks you to press `x` twice.
- **d** removes it (`claude rm <id>`), after a second press. That deletes the entry and
  its worktree. The transcript stays, so the session is still in the list and can be
  resumed. If the worktree has unpushed commits, Claude Code does not discard them; it reports them instead.
- **c** cleans up: it removes every background session that is idle or has stopped,
  after a second press. Sessions that are working or waiting for you are left alone.

In the window the buttons ask themselves (`Really remove 3?`): the same key or button again does it, `Esc` or another
row takes it back.

Tabmancer mentions it when background sessions sit idle.

## Fresh sessions

A long conversation carries its whole history into every turn, so starting clean is
often the better move. Press `n`:

- The projects you worked in lately are listed, newest first, with the folders of your
  workspaces. Type to filter them, or type any folder path to add it.
- `Space` ticks a project. Write a first message if you want one: every new session
  gets it, so they all start working right away.
- **Improve it (`Ctrl+E`).** Claude (Sonnet at a low effort, no tools) rewrites the first
  message so a session can act on it at once: what is to be done, where, what must hold and when
  it is done, as far as your words say so, in your language and with nothing made up. One line
  stays one line, since each line is a session. The rewrite goes into the box as one edit:
  `Ctrl+Z` there puts yours back.
  In the window it sees the project's file names and the start of its README too, so it names the file or folder your words
  speak of, and your text keeps its lines. When the work cannot start well without something you did not say, it asks
  (`Tabmancer asks: Which screen is slow, and when?`), at most twice, under the box: the question stays while you write the answer
  into your text. A text longer than 12,000 characters is left as it is.
- **Several topics at once (the terminal dashboard).** In the message box `Enter` adds a line, and each line is a session
  of its own, in every ticked folder: two related topics in one project are two lines. The tab of
  each is titled by its line.
- **Linked.** With one folder ticked and two lines or more, `Ctrl+L` opens them as a
  [team of peers](teams.md#peers-no-lead): no lead, each line a member's part, and they know of
  each other and message each other about what touches the other's. A line written
  `api: the endpoints` names its member api; the others are first, second and so on.
- `Ctrl+S` (or `Enter` outside the message box) opens a fresh session in each ticked folder,
  each in its own tab.
- In the window the message is one, of as many lines as you like, and every ticked project gets all of it; for several
  topics there press `Ctrl+M`: a team, with the line-up *two topics* for one without a lead. `?` (outside a text box) lists
  every key, and the line at the foot says what will open before you press `Ctrl+S`.
- With more than one CLI on, `Ctrl+O` picks which one to start.
- **Model** and **Effort** pick the model and effort (`low` to `max` on Claude Code, or
  dynamically discovered Antigravity models and their effort levels) for these sessions: `Tab` to
  the row, `←`/`→` to change it, and a line under them says what the pick is good for. Left at
  *your default*, nothing is passed and your own CLI settings decide. **Context** is the context cap
  they start with, 300k unless you pick another (see [the context cap](handover.md#the-context-cap)).
- **Advisor** gives these sessions Claude Code's advisor (`--advisor opus` or `fable`): a stronger
  model each one asks at the turns that matter, before it settles on an approach, when an error
  keeps coming back, before it says it is done. Given as a flag, it holds for these sessions only
  (`/advisor` in a session saves it for all of them), and tabmancer gives it again when they are
  resumed. Only a model as strong as the session's or stronger can advise it (a Fable session takes
  only Fable): the row says so when the pick cannot. Each time it is asked, the advisor reads the
  whole conversation again, uncached, so it costs most on a long session.
- **The router (`Ctrl+R`)** picks single session vs. team, CLI, models, effort and context cap
  from your prompt: write what you want done (three words or more), then press `Ctrl+R`. One quick
  call (reading the message, project folders, active teams, enabled CLIs and live quotas) fills in
  whether a lone session or a team fits best — and why (`✓ the router's pick — ...`). It is never
  asked by itself, so nothing is sent while you are still writing; the pick stays yours to change
  after. It weighs the cost to your plan: the cheapest CLI, model and effort that will still do the
  work well, and a wider cap only where the work needs much of a codebase in view at once. A CLI that is nearly out of its
  limit gets small work only.
- **The other way (`Ctrl+J`), and back (`Ctrl+Shift+R`), in the window.** Under the router's plan stands the other way it could
  be done: *or one session: Claude Code · opus · high* under a team, *or a team: a lead and 3 members* under a session. A
  click goes there without asking again, and back; work too small to split has none. *Undo Route* puts everything the plan
  laid out back as it was, never your words; if you changed something on the plan since, it says so first and does it at the
  second press. Pick another project and the plan for the first one is not used.

Claude Code resumes a session on the model it ran on, but at your default effort. So a session
opened here with an effort gets its id from tabmancer (`--session-id`), and whenever tabmancer
resumes, forks or hands it over, it passes the same effort again. The list's **Model** column
and the preview's **Model** row show the model a session last answered with and the effort it ran
at, as Claude Code writes it on each reply (since 2.1.319), else as tabmancer started it.

These start clean. To carry a session's work on in a fresh one, hand it over with `h`
instead (see [Crowded sessions and handing over](handover.md#crowded-sessions-and-handing-over)).

From a shell or a script:

```sh
tabmancer new web-app api-server --prompt "Run the tests and fix what fails"
tabmancer new C:\dev\new-idea --cli codex
tabmancer new docs-site --model sonnet --effort medium
tabmancer new docs-site --autocompact 400k
tabmancer new shop --prompt "api: the refund endpoint" --prompt "web: the refund page" --linked
```

A name is matched against the projects you worked in lately; a path works anywhere.

## Workspaces

A workspace remembers folders, not sessions. Session ids go stale as soon as you
`/clear` or start a new session. Opening a workspace therefore continues the most
recent session in each folder, the way `claude --continue` would. A folder saved
twice continues its two most recent sessions. Sessions that are already open count,
so nothing opens twice. Rows set to **new** in the picker are saved as "start a fresh
session here".

```sh
tabmancer open "PCB work"                    # open it without the picker
tabmancer workspaces                         # list them (--delete NAME to remove one)
tabmancer shortcut --workspace "PCB work"    # Windows: a desktop shortcut for it
```

## Hide and pin

Old work and test sessions need not crowd the list, and nothing has to be deleted for that.
`x` hides the ticked sessions, or the picked one; with a project picked on the Projects rail,
it hides the whole project. Hidden ones drop out of the list, the counters and the rail,
and are not ticked for reopening; their transcripts stay where they are. The status line
says how many are hidden, `X` lists them too (marked `hidden`), and `x` on one brings it
back. An open session always shows. `f` pins sessions: they stand under **★ PINNED**,
above the rest. Both are kept in `marks.json` in tabmancer's own folder.

## The terminal dashboard

The dashboard in the terminal, as it was before the window, comes with the `terminal` extra
([setup](setup.md#the-window-and-the-terminal-dashboard)). It is kept as it is: it gets fixes,
not new features. Its keys are the window's, laid out for a terminal:

- The sessions are one list, OPEN NOW over EARLIER, under counter cards: OPEN NOW, NEED YOU,
  TO CONTINUE, and TOKENS TODAY with a bar for each hour (a click on it opens the stats). In a
  window under 40 rows each card is two lines, its number and then what it counts. The project
  sidebar beside the list has a 14-day token chart, and `Tab` moves between the two.
- The footer shows most keys, on two rows when one is too narrow for them (three in a very
  narrow window), so none is cut off. It follows the highlighted row: on a team's row `s` reads
  "Start rest" and `x` "Close team", with sessions ticked `Enter` reads "Open 2", and a key that
  does nothing on the row is dimmed there (never hidden). Under the highlighted session the
  preview says what `Enter` will do with it, as it stands.
- Click a session, or press `e`, to open its row and see what it came to: Claude's answer for a
  finished session, the question left hanging for a cut-off one, or the AI summary once one
  exists. Click it again to close it; clicking its `[ ]` box ticks it instead. Opened rows stay
  open while the list updates.
- The preview stands under the list, or beside it at full height (`V`); in a window of at least
  180 columns and 40 rows it stands beside it by itself, a team's cards in it.
- `Enter` on a team's row shows its members, then the team view; on a closed team's row it
  starts the team. `T` lists the teams, to open one or make a new one
  ([teams](teams.md#in-the-terminal-dashboard)).
- `t` cycles the colour themes, and Tabmancer is drawn in real pixels or block characters
  ([Tabmancer in the terminal dashboard](setup.md#tabmancer-in-the-terminal-dashboard)).
