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

In the terminal dashboard, where the terminal draws Bit in real pixels (Sixel or kitty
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
bar a day, in real pixels where the terminal draws Bit in them, in block characters elsewhere.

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

Your week, your month or all of your time across Claude Code, Codex and Antigravity as **8
animated slides** to share (drawn in 24-bit HiDPI in the desktop window, and in pixels in the
terminal). `1` shows the last seven days, `2` the last thirty, `3` all the days kept (see
[all time](#all-time)); click any slide tab or period/shape pill, or use `←` `→` to step through
the slides: **who you were** (persona, Chronotype & RPG Class badges, and Bit in its pose), **the
tokens** (full-period bars, prior-period delta, and cache / input / output token anatomy), **the
time** at work (24-hour chronotype dial and weekday rhythm), **the sessions** (parallel orbit
constellation, session depth, and daily pulse), **tools and models** (top 5 tool XP bars and model
affinity across CLIs), **projects and stack** (top projects, file extensions, and multi-CLI mix),
**rhythm and milestones** (unlocked achievements from your real metrics, cache hit rate, and
weekday intensity), and the all-in-one **summary** poster. Each slide has a theme of its own and
is saved, copied or shared as it is shown.

**Who the week made you.** Across the top, a name and the number behind it, the strongest of
these, each against the bar it has to clear: *the Conductor* (4 or more sessions at work at
once), *the Night Owl* (30% of the time at work between 22:00 and 5:00), *the Early Bird* (25%
before 9:00), *the Weekend Warrior* (35% on Saturday and Sunday), *the Marathoner* (one session
at work for 4 hours or more), *the Comeback Kid* (3 or more sessions brought back), *the Steady
Hand* (7 days in a row), *the Toolsmith* (10,000 tool calls). None cleared: *the Builder*. The
shares need 2 hours at work to count.

**The numbers.** The tokens and how they compare with the week before; the time at work; the
sessions and in how many projects; how many worked **side by side** at most (each in its own
tab, at work at the same time); what **Claude wrote**, its output tokens (its thinking among
them) and what that comes to in novels (about 120,000 tokens a novel of 90,000 words) or pages;
the **files edited** and the tool calls; the **models** it ran on, by share of the tokens; the
sessions tabmancer **brought back** where they left off (opened again, or told to carry on after
a reboot or a usage limit), or else the days at work in a row, or else the busiest day; the
**longest session** (its time at work in the week); and the tool called most.

**Two shapes.** The wide card (1200x675, for posts) has the name, Bit, a bar for each day and
six of the numbers, roomy enough to read at half size in a feed. The story card (1080x1920, for
Instagram and other stories; `f` turns the card) has all of them and a bar for each hour of the
day: when you worked.

**Bit's pose** says the name: the Conductor with both arms up, the Night Owl with a mug and a
moon, the Early Bird with a coffee, the Weekend Warrior in confetti, the Marathoner out of
breath, the Steady Hand with a clipboard, the Toolsmith with a wrench, the Builder with a box.

On Fridays from noon, or the first time the dashboard is open over the weekend after, Bit
says your week is ready, once a week. `W` shows the slides at any time: `s` saves the one shown
as a PNG in your Downloads, `g` as a GIF with its numbers counting up, `a` saves a 1080×1920
all-in-one Story Poster, `v` exports all 8 slides as a vertical Story Video (MP4 via `ffmpeg`, or
animated GIF fallback), and `c` copies the slide shown. The cards hold counts only; `n` (or the
Names button) reveals project names on the tools and projects slides, and it is off again the next
time. In the terminal dashboard, in a terminal that draws no pictures (or a window too small for
the story card), the numbers are shown in words; `s` still saves the picture.

```sh
tabmancer wrapped                                  # the week's card, in your Downloads
tabmancer wrapped --period month --slide tokens    # one slide of the last 30 days
tabmancer wrapped --period all --gif --story       # all time, moving, for a story
```

**Sharing it.** `p` lists the places, and a letter goes straight there:

| Key | Place | What happens |
|---|---|---|
| `x` | X | the wide card saved and copied; a new post opens in your browser with the words in it; paste the card in (`Ctrl+V`) |
| `b` | Bluesky | the same, in Bluesky's new post |
| `t` | Threads | the same, in Threads' new post |
| `i` | Instagram | the story card saved and copied, and its folder opened, with instagram.com: Instagram has no link for a new post, and stories are mostly posted from the phone |
| `w` | the words | copies what the post says, for anywhere else |

The words say the week in a line and the name it gave you, with `#tabmancerWrapped` and where
the card comes from; they fit X's 280 characters and Bluesky's 300. No platform takes a
picture through a link, which is why the card goes on the clipboard. Nothing is posted until you
post it. LinkedIn is not in the list: it has no documented way to start a post with words in it
(save the card with `s` and copy the words with `p` `w`).

```sh
tabmancer wrapped                  # save this week's card (--out a folder or a .png)
tabmancer wrapped --story          # the story card
tabmancer wrapped --share x        # or bluesky, threads, instagram
tabmancer wrapped off              # no word on Fridays (on again with: on)
```

The card holds counts only: no project names, no titles, nothing said in a session. The
sessions brought back are counted from when tabmancer opens them (it keeps their ids, in its
own folder, for two months), so a first week counts only what it has seen.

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
