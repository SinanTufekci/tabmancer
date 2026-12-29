# Stats, reports and summaries

[← tabmancer](../README.md)

## Stats

Press `u` for the stats. `1` to `4` look back 7, 14, 30 or 90 days and `5` over all the time
kept (see [all time](#all-time)), `p` shows one project only (`P` the one before, again until
all of them), `Tab` goes to the next page, and `x` saves everything as JSON and CSV in
your Downloads folder. The stats are counted in the background: the window opens at once and you can
move about meanwhile. A colour is a project, the same on every page and as near as it can be to the one it has in
Space; by team, a team has its Space colour and your own work outside teams is grey. The six projects with the
most tokens have one each, the others are grey, and orange is only what you picked.

**Timeline.** The first page: a lane for each team and one for your own sessions, a block for each time
it was at work, thicker where it used more tokens. Rest on a day, or go to it with `←` `→`, and it opens in
place: its hours, who worked in them, and what was done outside teams. A click on a team, or `↑` `↓` and
`Enter`, opens it into its members. Over the lanes stand the period's figures (each against the period
before it, as long, where that one had enough to compare with), under them the time at work each day, the
models, the tools, the projects and the records: the most days in a row, the busiest hour, the longest
session. The pointer says the exact numbers of anything it is on. A team you have removed since is still there,
known by its sessions' names.

`b` cuts this page and the next by project instead of by team, and back: a lane for each project, which older
days know too (see [all time](#all-time)). A period most of which kept no teams opens that way by itself.

![The timeline: a lane for each team, a day opening in place into its hours](stats-timeline.webp)

**Teams.** The same period as a picture in Space's own language: every member a head as large as what it
used. `Space` plays it from the first day with work, and all on the page, the figures too, is as it was at
that moment; `←` `→` go by days. A click on a team goes onto it, a click on a head says what it used, how
long it worked, on which days and with what; `Esc` steps back out.

![The Teams page: the days played, then one team and one of its members](stats-teams.webp)

In the terminal dashboard the first tab is an **overview** instead, and `←` `→` move between the tabs: the
tokens, the time at work, the sessions and the projects against the period before; every day of the period (a
bar a day, a week or a month, as the period is long); then the top projects, the models, where the tokens went
and the records.

Where the period before is not all counted, the comparison says so rather than be wrong: with
nothing in it, one line says there is nothing to set the numbers against; where only Claude
Code's own record covers it (see below), the tokens and sessions are compared and the time and
projects are not.

In the terminal dashboard, where the terminal draws Tabmancer, the robot, in real pixels (Sixel or kitty
graphics), the bar charts and the map of the hours are drawn in them: bars of any length with round
ends, a tile for each hour with a gap around it. Scrolled partly out of sight, the part in sight
is drawn; elsewhere, and under a dialog, they are block characters, as `tabmancer stats` prints
them.

**Tokens.** Today, this week and the whole period; this week against the last (tokens,
output, time at work, sessions); then by day (by week or by month over a long period), project,
session and model. A day's bar is cut into its projects. The kinds of tokens are one blue, the brighter the more
such a token costs.

![Tokens by day, project, session and model](stats-tokens.png)

**Hours** (*When you work* in the terminal). Time at work over the period and per day, a map of the hours of the
week, how long sessions run, and the longest ones. Time at work counts the minutes in
which the agent replied; a gap of more than five minutes is a break, and sessions running
side by side count once on the clock. An hour of the map has the colour of the project most worked on in it, the
stronger the more time it saw.

![Hours of the week, time at work per day, longest sessions](stats-work.png)

**Tools.** Which tools were called most (MCP tools count per server), the
files edited most, and lines added and removed per project.

**Limits.** While the dashboard is open it reads your limits every five minutes and
keeps each reading. This tab charts the session limit over the last day and the weekly
one over the last week, and says how fast each one fills: "At 0.7% an hour it is full
around Sat 07:54, before it resets", or where it will stand at the reset.

![Plan limits: history and forecast](stats-limits.png)

**Report.** Press `r` and Claude writes a report of the period to share with your team:
a few sentences on the period, then what got done and what is still open in each
project, in the language you write your prompts in. The numbers at the end (sessions,
time at work, tokens per project) come from the stats; the model only translates the
table's header, and if it changes a number its table is replaced with tabmancer's own.
The report is saved as Markdown in your Downloads folder, and `c` copies it. In the window the ones written
before stand beside it (the last 60), to be read again with a click.

![A written report of the period](stats-report.png)

The report is one `claude -p --model sonnet` call on your plan, with no tools. Only what
the session list shows is sent: titles, first and last prompts, last replies or AI
summaries, file names and line counts. It is cached until those change. Set
`TABMANCER_REPORT_MODEL` to use another model. It reads everything the sessions were
about, so look it over before it goes beyond your team.

### All time

Claude Code deletes a session's transcript some weeks after it was last used (30 days unless
`cleanupPeriodDays` says otherwise), and its token counts go with it. So tabmancer keeps each
finished day as a summary in `history.json` in its own folder: the tokens by model and by
project folder, the time at work and in which hours, the sessions and the tools, and which team and member
did it, a few kilobytes a day. Where the files no longer tell a whole day, the stats take what is missing from
there: the sessions whose files are left stay in the lists, and only the rest is a sum.

The days before tabmancer kept any come from Claude Code's own record, `~/.claude/stats-cache.json`
(what its `/stats` shows as all time). It has the tokens by model, not split into cache reads,
writes and the rest, and the sessions and tool calls; no time at work and no projects. Such days
count in the tokens and sessions, and the stats say how much of a period comes from that record.
The days an earlier tabmancer kept have their projects, models and time at work, but no teams: the Timeline and
the Teams page say since when teams are known, and `b` shows those days by project. What nobody kept a project of
is one grey row, `not kept`. A session of a day whose file is gone has no name left, so over a long period one that
ran on several such days counts on each of them.

From a shell:

```sh
tabmancer report                # the last 7 days, as Markdown (--days 14, --save)
tabmancer stats                 # all of it, as text
tabmancer stats --all-time      # over all the days kept
tabmancer stats --days 30 --json
tabmancer stats --csv > days.csv   # one row per day: sessions, minutes, tokens
tabmancer tokens                # only the tokens
```

### How tokens are counted

The chart at the foot of the Projects rail counts what every session used over the last seven
days, for the project you pick there: a bar a day, today's in the accent, with today's tokens
over it, a 7-day summary strip (total, daily average, and output when present), and per-day hover
tooltips. The Preview panel shows each session's total. In the terminal dashboard the
**TOKENS TODAY** card counts what every session used today, with a bar for each hour beside the
number (the hour now in white), and the chart under the project list shows the last 14 days: a
bar a day, in real pixels where the terminal draws Tabmancer in them, in block characters elsewhere.

The counts come from the usage figures Claude Code writes into each transcript with
every reply, subagents included (and from Codex's and Antigravity's transcripts when enabled). A
reply that a forked session copied from its parent is counted once. They cover all four
kinds of tokens:

- **cache reads**: the conversation so far, read back on every turn. Long sessions
  are mostly this.
- **cache writes**: new context, written to the cache for the next turn.
- **fresh input**: input sent without the cache.
- **output**: what Claude wrote, its thinking included.

The totals show where the work went. How much of your plan's limits that used is what
the top bar and the Plan limits tab show.

Each session file is read once. After that, only what was added since is read, so the
count stays current every minute at next to no cost.

<a id="claude-code-wrapped"></a>

## tabmancer Wrapped

`W` plays your finished week as a little film: the seven days before your day. **Which day that is, Tabmancer asks you once**, after
the first start; `Settings > Your Wrapped` changes it, or turns it off. There are **seven films and they take turns**, so it is a
different one each week, and you never have to pick:

- **The sky.** Your week as Space: a camera flies through your teams, day by day, and draws back until the whole week
  is one picture.
- **Tabmancer's game.** The week as a level Tabmancer runs through, its days the ground, each of its own kind from sand to snow: a bridge built of messages, a gate where you
  answer the questions, those who fell in a restart fetched from the pit. `Space` makes Tabmancer jump.
- **Posters.** Each fact a page of one colour, in letters as large as the page, with your sessions' faces among them.
- **The card.** Tabmancer brings the week's collector's card: it is turned over, filled in, held against last week's and put in
  your album.
- **The newspaper.** *The Weekly Tab*, hot off the press: the week's title as its headline, a photo by Tabmancer, the weather by how much
  ran each day, and small ads.
- **The cassette.** A mixtape: Tabmancer writes the label by hand, your sessions sing out of the speakers, the days are the equaliser, and
  a restart eats the tape till Tabmancer winds it back with a pencil.
- **The match.** This week plays last week, and the score is tokens: the line-up, two who pass the ball as often as they wrote to
  each other, the longest run, the day it went past last week, and the cup. A first week plays against the clock.

**You move it on.** A scene plays, stops and waits, alive, till you click (or `Space`, `Enter`, `→`); `←` goes one back, `R`
starts again.

**Your month** comes with every fourth week, counted from the first after you chose your day: `Watch your month` stands at the end
of that week, and it is another of the films.

**Watched it already?** Then `W` says so, and when the next one comes. `Watch it again` plays the same one again, and `Your month
again` the last month.

**What it tells**, each only when there is something to tell: the sessions, the tokens and the largest day, how many
worked at once and when, the time at work, the messages between your sessions and yours to them, the two who wrote each
other most, the questions of theirs you answered, the longest at work without a long pause, those that came back where
they left off. A fact that is not known (a day kept by an older tabmancer has no messages counted) is left out, not told
as nothing.

**The week's title.** One of twelve, for what the week did most of, with the number that earned it: *the Comeback Kid*
(3 or more sessions brought back), *the Conductor* (5 at work at once), *the Go-Between* (150 messages between
sessions), *the Marathoner* (one at work for 3 hours), *the Night Owl* (30% of the work after ten at night), *the Early
Bird* (25% before nine), *the Weekend Warrior* (40% on Saturday and Sunday), *the Record Breaker* (more tokens than any
week before), *the Regular* (at work on all seven days), *the Quiet One*, *the Builder* and *the Explorer*. One you had
in the last three weeks has to be earned by more, so a busy year is not one title.

**Your names stay out of it.** The faces and colours are your sessions', the names of teams and projects are not shown;
`N` puts them in, and they are off again the next time.

**Taking it with you.** `S` saves the picture (1600x900, for posts), `A` the tall one (1080x1920, for stories), `C` copies
it, `V` makes the film (an MP4 where `ffmpeg` is installed, else a GIF of how it ends). `P` lists the places to share it:

| Key | Place | What happens |
|---|---|---|
| `X` | X | the picture saved and copied; a new post opens in your browser with the words in it; paste the picture in (`Ctrl+V`) |
| `B` | Bluesky | the same, in Bluesky's new post |
| `T` | Threads | the same, in Threads' new post |
| `I` | Instagram | the tall picture saved, copied and its folder opened, with instagram.com: Instagram has no link for a new post, and stories are mostly posted from the phone |
| `W` | the words | copies what the post says, for anywhere else |

The words say the week in a line, with `#tabmancerWrapped`; they fit X's 280 characters and Bluesky's 300, and have no
names in them. Nothing is posted until you post it. LinkedIn is not in the list: it has no documented way to start a
post with words in it.

On your day from noon, or the first time the window is open after that, tabmancer reads the week and says once that it is ready:
Tabmancer in the window, and a note on the desktop while you are elsewhere. A click on either plays it. A week in which nothing ran is
not spoken of. The very first time it looks through all the weeks it can still find, which takes about a
minute; after that a few seconds.

What it counts is kept with the [finished days](#all-time): numbers only, never what was said. Your weeks so far, for the
album and for "last week", are in `wrapped-weeks.json` beside it, without names.

**Without the window.** The terminal dashboard's `W` and the plain command have a card of their own, drawn in pixels, of
the last seven days, thirty days or all time:

```sh
tabmancer wrapped                                  # that card, in your Downloads (--out a folder or a .png)
tabmancer wrapped --period month --slide tokens    # one slide of the last 30 days
tabmancer wrapped --story --gif                    # the tall one, its numbers counting up
tabmancer wrapped --show                           # the window's picture instead (needs the desktop extra)
tabmancer wrapped --show card --period month       # of the four weeks, as the card (sky, game, posters, paper, cassette, match)
tabmancer wrapped --share x                        # or bluesky, threads, instagram
tabmancer wrapped off                              # none, and no word of it (on again with: on)
```

The sessions brought back are counted from when tabmancer opens them (it keeps their ids, in its own folder, for two
months), so a first week counts only what it has seen.

## AI summaries

Press `s` on a session. tabmancer sends a digest of it to Claude and shows what comes back.
The digest holds your messages, Claude's last three replies and the names of edited files.
It is sent with:

```sh
claude -p --model haiku --tools "" --no-session-persistence
```

That uses whatever Claude Code is logged in with: your plan's usage, or your API key.
It takes no tools and leaves no transcript behind. Each summary is cached until the
session changes, so viewing it again costs nothing. Set `TABMANCER_SUMMARY_MODEL` to use
another model.
