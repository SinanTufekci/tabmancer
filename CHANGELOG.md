# Changelog

## 0.9.3

- **The weekly limit says again when it starts anew.** Claude Code names the year once that is in the next one ("resets Jan 6,
  2027, 8am"), which tabmancer could not read: in the last week of a year the bar, Stats and your accounts said nothing of it.
- **A session stopped at such a weekly limit goes on when it lifts,** not five hours later, when it was still full.
- Your accounts (`A`) say of each one when its week starts anew, not only of a full one.

## 0.9.2

- **An inbox you can cope with.** A team's notes are one row, with **Ask me** (the lead asks you what is still open, in one
  question with choices) and **You decide** (it goes on with what it recommends; never with releasing, pushing, deleting,
  spending money or what only you can do).
- **What you answered in the tab goes out of the box by itself,** and so does a note that the same thing was told anew. When
  in doubt, a note stays.
- **Sessions leave fewer notes.** Sessions opened from now on collect what stops nothing and ask it all at once, when you ask
  or when their work ends; a note is for what stops the work or cannot be undone.
- **Faces stay large when many sessions are open:** full size down to 75 % zoom, and further out they shrink less than before.
- **No black window flashes** any more when you send an answer from tabmancer.

## 0.9.1

- **A question's bubble in Space keeps its place.** It no longer jumps aside for whatever comes by, slides when it must go
  elsewhere, and stands still while the pointer is near it; a click beside it counts too. The card a click opens stands near
  its session.
- **A busy team is readable under the pointer.** On somebody of a team where many talk, only their own lines come, and what two
  said to each other stands under the other's name; the team's whole web comes on the team's name, thin and without numbers. The
  last message and the menu stand clear of the faces where there is room. It no longer slows the window down: a picture that
  took 50 ms takes 14 in a team of 13. Small teams look as before.
- **A full limit is told once.** The robot said it again for each session that stopped at the limit, and again each time a message
  woke one of them; now it says it once, with how long it lasts, and once more when it lifts. It warns of a limit filling up
  at 85 % and at 95 %, no longer every five minutes. The desktop notification comes once a limit too.
- A click on your plan limits, at the right of the top bar, opens your accounts (`A`) and no longer Stats, which `u` and its own
  button at the bottom open.
- Whose conversation belongs to which team member (Antigravity and Codex members) is no longer lost when two members start
  together and the disk stands still for more than a second.

## 0.9.0

- **The robot has a new name and a new look.** Bit is now Tabmancer, a small necromancer: a tab for a head, cursors for
  eyes, a cape, a staff and now and then a little ghost. The icon changes with it. Your settings stay as they are.
- **Closed sessions come back before your eyes.** Open them from the window and, in Space, Tabmancer brings its staff down
  and their faces come together out of small squares; for up to three it writes a line of code for each. Nothing waits for
  it, and calm, away or with no motion sessions open as before.
- **The window opens sooner:** with a few busy teams, about two seconds instead of ten. What your teams said is kept between
  two runs, so their transcripts are not read whole each time. The first opening after an update takes longer, and the messages follow a little after the list.
- **The window opens with a landing.** While your sessions are read, a small spirit for each goes into the flame of Tabmancer's
  staff; the list in, it lands on one knee and the faces wake around it. Nothing waits for it, and a key or a drag ends it.
- **Its jetpack burns green, and now and then it rides its staff.** A throw leaves a green line, and a fall from high ends on one
  knee. One of its own tricks in five it does sitting on its staff. **Right-click Tabmancer ▸ Flying trick** (it was *Jetpack
  trick*) asks for one, in turns on its staff and on its jetpack.
- **It casts small spells.** About three times an hour, in Space, it writes a line of code in the air, such as `coffee()`, and
  the letters turn into something small. **Right-click Tabmancer ▸ Cast a spell** asks for one.
- **A calmer inbox.** A question a session ends its turn with now stands on the session itself (a bubble on its face, its words
  and `Answer` in its row, Up next), not in the inbox. The inbox lists what sessions leave on purpose, **Needs you** apart from
  **To know**. A closed session's question is listed, and **Settings ▸ Questions in the inbox too** lists them all. Sessions
  opened from now on are told to leave fewer notes.
- **The robot's new look has terms of its own** ([LICENSE-ROBOT](LICENSE-ROBOT)): all rights reserved, and it says what you may
  do without asking. The code stays under Apache 2.0, the first look (Bit) under CC BY 4.0.
- `tabmancer --demo` shows its plan limits as read a moment ago, whatever the hour you open it.

## 0.8.0

- **While you were away.** Come back after an hour or more and Bit says in one line what became of your sessions; a click shows it
  all. After four hours a summary opens once by itself: who waits for you, answered right there, what was finished, with its
  commits, and what is stuck, over a strip of the hours. `y` opens it any time. No model is asked and no quota is used, and
  *Turn off* at its foot, or Settings, ends it.
- **Throw Bit and it flies as fast as your hand.** It brakes on its jetpack before the wall and lands on its feet, and no longer
  knocks into anything. Catch it on its way and throw it again.
- **Bit's own tricks are bolder.** A wide figure eight and a barrel roll, and four new ones: a loop, a corkscrew across the window,
  a dive that ends just over the floor, and one with its jetpack off at the top. Now and then it makes a show of a few and bows.
  It does none while you write, read or are waited for. **Right-click Bit ▸ Jetpack trick** asks for one.
- **Arrange the space leaves room between the teams, and how much is yours to set.** *Room between teams* in its panel, or `-` and
  `+`: the teams keep their places and only draw closer or apart, and it is remembered. Their names no longer run into each other,
  and *Tidy up* no longer puts one team into another.
- The window no longer stops for a quarter of a second now and then when you have many sessions.
- Bit no longer stands in front of the quick tour's card.

## 0.7.2

- **Improve (`Ctrl+E` in New) knows your project.** It sees the project's files and names the one your words speak of. Where the work
  cannot start well without something you left out, it asks instead of guessing: *Bit asks: Which screen is slow, and when?* The
  question stays under the box while you write the answer into your text.
- **Route (`Ctrl+R`) gives you the other way too.** Under its plan stands *or one session: …* or *or a team: …*: a click, or `Ctrl+J`,
  goes there without asking again, and back. *Undo Route* (`Ctrl+Shift+R`) puts everything back as it was before it, but for your words.
- Route no longer leaves out a member called `cli`, `model` or `context`, no longer lays the plan for one project out on another you
  picked meanwhile, and says its reason whole. When only Fable's week is used up it still picks the other Claude models, and it
  gives a CLI that is nearly out small work only.
- Installed with the Windows setup, `tabmancer updates`, `tabmancer doctor` and the note of a newer version point to the setup; before,
  they named a `uv` command that could not upgrade it.
- Improve and Route pressed together wait for each other, so no answer is thrown away. A text too long for one rewrite is left as it
  is; before, its end was gone.
- **In Space, rest the mouse on a member's unread stack or its hourglass** and it says what it is: *api has not read 3 messages, the
  first 4m ago*, or *docs is at its limit till 16:00, 2 messages wait*, with the first message under it. A click opens that talk.
- **Bit's bubble stays where it opened.** Only its tail follows as Bit stirs, and it glides after Bit when Bit leaves; it no longer
  jumps from side to side.
- In a crowded Space the blocks of what a member has not read keep off the names beside it: they go to its other side, or over its
  head.
- Space: an answer said to the whole team ends its question's snail too. On a small map the snail is as small as the rest and keeps
  off the heads it passes. A team's name no longer goes under the line at the foot.
- **Two members that write at the very same moment are both heard.** On Windows one of the two messages could be gone, though both
  were told *Sent*. It is now said only of a message that stands in the team's log, and one that could not be written says so and
  keeps your words.
- Two tabmancers that save a setting, a pin or a team's colour at the same moment no longer undo each other, nor do they lose each
  other's out-of-quota notes, reports, readings of the limits or Antigravity settings. A saved report no longer writes over another
  one of the same dates.

## 0.7.1

- **The snail in Space says what it is.** A question nobody answers has a snail on its way back to who asked. Rest the mouse on it:
  *tests asked lead 3m ago, no answer yet*, and the question under it.
- The demo stays lively however long it is open. After five minutes a session at work there stood as *quiet*, as if it were stuck.
- Terminal dashboard: a session that finishes is told once, also when two readings overlap, and a handover queued for its end no longer
  goes in while it is at work again.

## 0.7.0

- **An inbox for what your sessions need of you.** It stands at the right, under Up next, and keeps short notes until you have
  dealt with them: a key that is missing, a choice that is yours, something you should know. A session leaves one while it works
  on, or tabmancer reads it off the end of a turn that closes with something it wants. Answer it right there: the words go to
  the session's tab, or over the team bus to a member ([how](docs/using.md#the-inbox)).
- **You see a note come to you in Space.** It runs from its session to the ring called *you* as a message does, waits there as a
  small block, with a red edge when it needs something, and goes back behind your answer.
- **A session whose note waits counts among those that need you**, on the bar, on the taskbar and for Bit, and never twice.
- Sessions that tabmancer opens are told how to leave a note, in about 120 tokens a session. One you open again is told only
  when that writes no context into the cache anew. Reading a note off a turn costs nothing.
- After a handover a note goes on to the session or the team that took over.
- From the classic panels back to Space the window no longer stands empty until you resize it.
- **The demo works like the real thing.** Going to a session's tab says what it would do instead of failing, a new session or team
  finds the demo's projects, and Improve and Route answer without asking a model. It starts none of your programs, asks nothing
  of the web and leaves your Downloads alone, which before it did not everywhere.

## 0.6.1

**From 0.6.0, press `Update`.** From 0.4.0 or 0.5.0 its button is fine too and asks for `Restart now` one last time. From 0.3.5 or older,
update by hand this once, as 0.4.0 says below.

- **One line installs tabmancer on macOS and Linux.** It needs no Python, no uv and no administrator, puts tabmancer into the
  menu and takes it away again with `--remove` ([the line](README.md#try-it)).
- **`tabmancer shortcut` puts tabmancer into the applications menu on Linux and macOS**, with Bit's head; `tabmancer shortcut off`
  takes it away, on Windows too. Started from there or at login, it finds the programs your terminal finds.
- **The Windows setup can take the place of a tabmancer that uv or pipx installed.** It asks first. Your settings, teams and
  sessions stay, your shortcuts and hooks open the new one, and the old one goes last, once the new one starts; if anything
  fails, it stays. Codex then asks once more about tabmancer's two hooks. `tabmancer doctor` says when there are two, which one
  the command starts and how to take the other away.
- **Allow or refuse a permission from the List and from Space.** Off until you switch it on in `Settings > Allow or refuse from here`,
  which tells its risk first. The row of a Claude Code session that needs your OK shows the command with `Allow once` and `Refuse`;
  what is too long to read there opens with `Look`. One request at a time, and only the mouse allows.
- **Space is calmer: messages leave no lines behind.** A message lays small squares on its way that crumble within seconds. The
  lines between teams and between two members, which stood there for good or for ten minutes, show while you point at a session,
  a lead or a team's name, each with how much was said and when.
- **The panel at the right no longer flickers or jumps while the session in it works.** Its blocks keep their place and grow
  once at most. The List's Preview is the same panel, so it holds still too.
- Bit no longer warns of a full context in a session's first hour, or in the first after you opened it again: what it read to
  begin with is no reason to hand it over. A team's member goes by its team and name in that warning, not by its project.
- A small window that opens has the keys in its field each time. Now and then a label got them, and the first words you typed were lost.
- A Linux that lacks one of the libraries Qt needs says which one, and where to read on, instead of a traceback.
- **A link in Space says what was last said on it.** The pointer on it brings a small note: who to whom, when, and the message's
  gist; a click opens all that the two said to each other in the side panel. With the pointer elsewhere the space stays as it is.
- **`Enter` twice opens a closed team in Space too**, as in the Table and on the Board: the first press says how many sessions, and
  what it costs where their cache is gone. The rest of a team partly open takes two presses there as well.
- **New session says which Claude account it opens in, and you can pick another.** The row is there once tabmancer has seen more than
  one account. Each account needs a Claude Code folder of its own: `Another account…` leads to where you add one, once. A team opens
  in your usual account.

## 0.6.0

**From 0.3.5 or older, update by hand this once**, as 0.4.0 says below: do not press its "Update now". From 0.4.0 or 0.5.0 its own
button is fine; it asks for `Restart now` one last time.

- **A setup for Windows: `tabmancer-setup.exe`.** No terminal, no Python and no administrator needed. It puts tabmancer into a folder
  of its own, into the Start menu and on your PATH, and Windows' Settings > Apps takes it away again. It is not signed yet, so Windows may say
  "unknown publisher".
- **One press updates, from this version on.** `Update` gets the new version ready, tries it and puts it in place, and the window comes back by itself: no
  `Restart now` in between and no command to type. With a form open, words half typed or a handover on its way it waits for that first.
  A newer version is told on your desktop too, and a click on that note updates.
- **Wrapped comes on the day you choose.** Bit asks once which day of the week you want it on; `Settings > Your Wrapped` changes it.
  On that day a note on the desktop says it is ready while you are elsewhere, and a click plays it. The films take turns by themselves, and with
  every fourth week your month comes too. Once you watched it, `W` says when the next one comes and asks whether you want to
  see it again. The buttons for the film, `Week` and `Month`, and the keys `T`, `1` and `2` are gone with that.
- **Three new films for Wrapped: the newspaper, the cassette and the match.** Your week as the front page of *The Weekly Tab*, with the weather by
  how much ran each day and small ads that do not repeat; and as a mixtape whose label Bit writes by hand, your sessions singing
  out of the two speakers; and as a match on television, this week against the last, the score in tokens.
- **Wrapped's first four films are drawn finer.** In the sky each day has its own colour, those who worked leave clouds in theirs, and the
  team is seen from another side each time; its messages are the same small squares as in Space. On the card each number flies into its row, and the room's light goes from noon to night.
  In Bit's game each day is its own ground, from sand to snow, everyone has legs to walk on, and the picture runs on from scene to scene
  where it went dark. On the posters each page has a colour of its own, and the first number is as large as its page.
- **Messages in Space are made of small squares now**, one lively body that runs along the link, and each kind moves in its own way: a
  question turns back once and waits, an answer comes back quicker with a loop, `done` bursts open over the listener, trouble
  comes in jerks, a word to all is one body that parts, a long report comes as several, nose to tail. Yours are cream and leave from the ring round `you`, which comes apart and grows again.
  An answer waits until its question is heard.
- **The conversation in the List's preview moves too.** A message that comes while you look at its team runs once along its own row,
  slim and quick, and leaves its arrow; its words are there from the first moment. With motion reduced the arrow just stands there.
- **Now and then a message becomes something small on its way**: work that is done a flag, and a cup when it is committed too; a long
  report a train; an answer the piece of a puzzle that fits its question; trouble a bug; work handed over a box that one
  pushes and the other pulls; two who talk back and forth play ping-pong, and three short words in a row are a snake. Not for each
  message: the same one waits ten minutes between the same two. `Settings > Special message animations` turns them off.
- **Yours have moments of their own.** The answer to a question knocks the `?` out of its bubble and puts a tick there, your OK lifts the
  barrier it waited at, a word to several bursts over them all, and a thank-you ends in hearts.
  Your first word of the day to a session brings a small sunrise over it, a picture you send unfolds beside it, a long word goes as one
  long wave, and one that has slept for more than ten minutes is poked awake with a fingertip.
- **The space shows how messages stand.** What a busy session has not read yet is a stack beside it, a question nobody answers has a
  snail on its way back, a message to one at its limit is an hourglass till the limit lifts, one that slept for long is
  tickled awake, two teams lay a bridge for theirs, a word to all is a cell that parts, and the first one to a new team is a flower.
- **Space: arrange everything at once.** The new button in the bar down on the right (or `Arrange the space` in the ground's menu,
  or Ctrl+K) opens eight small maps of your own space: a grid, round you, columns, rows, who needs you, by project, the largest in
  the middle, close together. Under the pointer the big map shows one, a click keeps it, and a team's own shape can go with it.
  Nobody is pinned by it, and what you pinned stays unless you tick it. `As it was` and Ctrl+Z bring back what was.
- **The bars of the window are drawn anew.** Above are three small ones: those who need you with their own faces and the
  counts, then Space, Table, Board and Live a click each, then your limits. Below is a short one of pictures that say their word under
  the pointer. The bars grow and shrink smoothly, and orange is only for what you ticked.
- **Your limits say what they are.** Each CLI stands there by its name, and each line says `5-hour` or `weekly`. One that is
  nearly full says when it starts anew. In a narrow window the coloured blocks go first; a name or a window's word never does.
- The sessions ticked are a short `7 ticked` in the bar below, `Open them` under the pointer, with an `×` that unticks them.
- The account Claude Code is signed in as stands under its name in the limits' bar, whole in its tip.
- A team's colour can be changed from the right-click menu of each of its members too (`Team's colour`), not only from the team's own.
- **`Enter` twice opens a closed team in the Table and on the Board.** The first press says how many sessions that is and, when it was closed for
  long, what it costs; one press opened them all. `Focus in Teams` on a closed team no longer starts it.
- **Bit speaks in a bubble of its own kind now**, cream and in squares, from its mouth: the face and the name of the session it
  speaks of, in its team's colour, and what it wants under it. A click on the bubble goes to that session, the pointer
  holds it, and it stays as long as its words need: 3 seconds for a short answer (it was 7), up to 14 for a long tip. At the taskbar
  it speaks the same way.
- **Right-click Bit ▸ Speech** says what it speaks of: sessions that need you, sessions that are done, tips, small talk, and
  whether it speaks at the taskbar too, where it has a menu of its own now.
- In Up next a single session's question is white, as everywhere else; it was red, which is for what needs your OK.
- Space: the minimap no longer covers a team's name.
- A team whose last Codex or Antigravity member is taken off keeps its team bus: those who stay were started on it. One of them
  closed and opened again came back without it, and could no longer be written to.
- Space: a team's name no longer goes under the Projects panel, and a small window is filled by its heads.
- Preview says what the OK is for that a session needs, not only its last words.
- Table, Board or Live picked in a menu or with a key from Space is shown, also when it was the view behind it.

### Codex and Antigravity

- **A Codex session that waits for your OK says so.** Codex writes nothing down when it asks, so it showed as working; now it
  is told by a call that is not back when it had to be, some seconds late.
- What a Codex session does is said in words, `Run pytest` or `Edit note.txt`, where it was `exec`, and the files it changed are
  counted.
- `could not start the turn` is no longer said of a message that did arrive at a Codex member.
- **An Antigravity member gets its messages between two steps** of its work, not only when its turn ends. This needs its plugin
  installed again: `tabmancer agy-plugin install`.
- New: `tabmancer codex-hooks install` lets a Codex member get its messages while it works, and tells tabmancer at once when
  Codex asks for your OK. It is off until you install it, and Codex asks you for each of the two in its `/hooks`. Not tried in a
  running Codex yet.
- The limits stay when only the folder of a second account is signed in.

## 0.5.0

**From 0.3.5 or older, update by hand this once**, as 0.4.0 says below: do not press its "Update now".

The List, the Board, Live, Wrapped and every small window are drawn anew, and each member of a team shows by its face what it does.

### tabmancer Wrapped, made anew

- **Your week is a little film now, and there are four of them.** A flight through your week's sky, a game Bit runs
  through, posters in letters as large as the page, and a collector's card for your album. They take turns, a
  different one each week; `T`, or their names at the top, shows the same week in another.
- **You click it on.** A scene plays to its end and waits, alive, for a click (`Space`, `Enter`, `→`); `←` goes one back.
  `Space` makes Bit jump in its game.
- **It tells the week that is finished**, Friday to Thursday, or the last four (`2`), and tells what is worth telling: how many
  worked at once, what they said to each other and to you, the two who talked most, the questions you answered, who
  came back after a restart. What is not known is left out. The old slides' models, tools and hours are in the stats (`u`).
- **Twelve titles**, each for what the week did most of, with the number that earned it; one you just had has to be
  earned by more.
- **Taking it with you:** `S` the picture, `A` the tall one for a story, `V` the film, `P` to X, Bluesky, Threads or Instagram.
  Names of teams and projects are off until you press `N`, and off again the next time.
- On Fridays the week is read before Bit says that it is ready, so `W` opens on it at once. The very first reading goes
  through all your weeks and takes about a minute; Bit wakes your sessions meanwhile.
- `tabmancer wrapped --show` saves the window's picture without opening the window (`--show sky`, `game`, `posters` or
  `card`). Without `--show`, and in the terminal dashboard, the pixel card stays as it was.
- The numbers of a day (messages, words, questions, never what was said) are kept with the finished days from now on, so
  a week can be told after its transcripts are gone.
- No page flashes from dark to light at once, and small words are large enough to be read from a chair.

### Space

- **What you can do at a session is a small menu now.** Two short rows, 150 to 280 pixels wide, not one of up to 726: `Focus` and
  `Reply` in words, the rest as pictures that say their word and key the moment the pointer is on them, the handover in
  words with its share once the context fills up. It opens where it hides the fewest faces, names and links, never on
  its own session, and stays on that side. Nothing is gone from it.
- **The sessions' faces are finer, everywhere they stand.** The face is set into the head, the ring follows the head's own
  shape, small ones have eyes of whole pixels, and a closed session is a dim head, not an empty outline.
- **Every session has a face of its own.** Eyes, a mark in a lighter shade and something on its head (a cap, a band, two nubs)
  are its own for good. In a team no two of the first six have the same mark, and nobody's changes when another one leaves.
  It is the same face in Space, the List, the panels, the stats and Wrapped.
- **A member wears what it does.** A helmet builds, goggles test, a magnifier reviews, a beret designs, a pencil writes, a
  felt hat does research, wings speed things up, a headset runs and ships, a propeller cap works with data and a shield keeps it
  safe. It is told from the member's name, else from what it was given to do; one whose work is not told keeps its own cap or band.
  Its eyes, its mark and its colour stay its own. Where that is told wrong, or not at all, pick it yourself: right-click the
  member, `Its work`.
- **The lead has a captain's hat**, in place of the antenna.
- **You can choose a team's colour.** Right-click one of its faces or its name, `Colour`: twelve, each on its lead's face, and the
  whole window shows the one you point at before you take it. In New team it is the small face beside the name. The team
  keeps it after a restart and a handover; `Let tabmancer choose` gives it back. No colour is one that means a state.
- Seven to twelve teams no longer share colours: there are twelve now, and each new team gets a free one.
- **Work begins and ends with a movement of its own:** the helmet comes down and its lamp goes on, the goggles go over the eyes,
  the pencil comes from behind the ear and writes, the felt hat is lifted once the work is done. So a still picture says it
  too: at work it is worn one way, at rest another. A message makes a hat hop. With Reduce motion they stand still.
- They read while they work, hop for your OK, lean towards a message and are glad of it, and sleep with a z. From one state
  to the next the eyes go over, they no longer jump. With nobody at work Space stands still, and costs nothing.
- **What you do at a head is done to that one.** `Close`, `x` and `f` there acted on the sessions ticked in the List, `s` and `h` on the
  whole team, and with the Board as the list's view a member's menu was its team's, `Close team` in it. The keys, the menu
  and the buttons are for the one whose name stands at the right side now; for the team, click its name first.
- **The keys in Space are for the head with the ring**, else the team in focus, else what the preview shows. `E`, `1`, `2`, `3` or
  `Space` moved them unseen onto another: `E` on a member and `x` twice closed its whole team's tabs. `j` and `Ctrl+K` go to the
  head there, and a key with nobody picked says so. From the List to Space the row's own head has the ring.
  When the head picked goes by itself, the keys stay with its session; they went to its whole team.
- `g` on a member opens its team's goal, and `a` in Space no longer ticks sessions that show no tick there.
- A right click after a menu that a drop had opened no longer runs into an error.
- **What a session of no team says flies as it is sent.** To a team's member it was seen once that one had read it, up to twelve
  seconds later, and between two sessions of no team it never flew. The link between them stays, as between teams.
- Zooming in Space and in the stats no longer waits for the faces to be drawn anew at each size.
- Unread letters no longer cost anything while they lie there (they were a third of what Space painted at rest), and minimised
  or in the tray the window's faces and clock stand still.
- A team's name no longer lies on the face of a session that is in no team: those get their places beside it, and where one
  already stands there the name goes to the side or below. Nobody you placed yourself is moved.

### The List

- **The List is drawn anew**, with the same rows, order, columns and keys. A session is its face, as in Space; a team is one
  block in its colour with its members' faces side by side, their names under them, and how many need you, work or rest.
- **A second line where there is something to say:** what one that needs your OK wants to do, the question one asks, the
  last sentence of one that waits for you, the command or file of one at work. One that rests has none, and its row is lower.
- **You can answer a question in its row.** One question with one choice of up to three has its answers as buttons there; a
  click gives it, and the tick of squares goes into the session's face. Any other question opens as before. A button
  takes no click while rows move, or right after, so a click meant for something else answers nothing.
  And it is for the question it was pressed on: not for one that came while the button was down. The question itself stands
  beside its answers, cut where it is long, and in full at the pointer.
- **It moves when something happens, and only then.** A session whose state changed glides to its new place, a team's faces
  go to rows of their own as it opens, a message flies from face to face. With Reduce motion the rows are there at once.
- **A row's menu is for that row.** Its `Hide` and `Pin` acted on the ticked sessions. On one of several ticked it is for all of
  them and says how many (`7 ticked sessions`, `Hide 7`); the buttons beside the list go by the same rule.
- What you read stays where it is when a session comes or goes; the list jumped back to the picked row. It follows the
  pick only while that is in sight.
- A title or line that is cut is told whole under the pointer, a face in a folded team says whose it is, and a screen reader
  gets the words of every cell; it got none.
- The faint lines between the columns are gone, and the light that ran over `working`: the faces move instead.

### Live

- **Live shows the last hour now.** Every open session has a lane, with its face at "now" and what it did behind it: work in
  its colour, a red line where it waits for your OK, a white one for a question, a green one where it is your turn. A message goes from
  lane to lane at its minute, and a small heart is you, writing to it.
- **While you were away:** after five minutes or more Bit tells at the top which of your open sessions need you, which are done and how
  many messages went round. A click goes there, `×` puts it away.
- `+` and `-`, or the wheel with `Ctrl`: 15 minutes, an hour or today. The pointer tells what ran by a minute and how it ended.
- Questions are answered there with a click, as in the List. Every key of a session, the right click, `/` and `l` work as before. Nothing
  changes places while you look, and who needs you out of sight is named at the edge.
- It reads all three CLIs. What a transcript does not say is not made up: the pointer says so where a wait may have been longer.
- The table of open sessions that Live was is the Table with `1` pressed. The terminal dashboard's live view stays as it is.

### The Board

- **A team is one band across the Board**, no longer a card in a lane: on its left the members that want you, each with what it
  wants, on its right those at work or at rest, by their faces. A lone session is a band of its own on the side it belongs to.
- **It says how long each has waited**, and the longest stands first: one that needs your OK before one that asks, and that
  before one whose turn is over. What you pinned stays at the top.
- **To continue** stands beside the bands, and **Done** is a shelf of small faces at the edge that opens at a click.
- With nobody open it says so, and what opens someone.
- A simple question has its answers there as buttons, as in the List. One whose state changes walks over to its new side;
  with Reduce motion it is there at once.

### Right-click menus

- **They say who they are for**, with its face and state at the top, and have a picture before each line and its key at the end.
  What closes or deletes stands last, apart.
- **A line that would do nothing is off and says why** (`all open`, `4 still busy`, `nobody is open`). `Start rest`, `Hand team over` and `Close
  team` could be pressed and did nothing, or only said so in a note.
- With the Preview closed, the menu of the row already picked was out of date: it offered to pin what was pinned.

### New session and New team

- **One window, drawn anew.** Your projects on the left in real columns, with the faces of the CLIs they were worked in on; the
  prompt or the goal above, Bit standing on *Improve* and *Route*; and below it the one who will do the work.
- **A team is a row of cards now, one a member**, each with the face it will have in Space: its name, what it does, its CLI,
  model and effort, the folder it has as its own. Click a thing to change it, or go through them with the arrows; `+` adds one,
  `Del` takes one out, `Ctrl+Z` brings it back. From five on the cards are small, and thirteen fit.
- **The line-up as text is still there** (`Ctrl+P`), the same as before: what you write by hand stays as you wrote it, and the
  cards say so where a line has something no card can show.
- **What you typed is never lost.** On a card it counts as `Ctrl+S` or closing comes; and where nothing started after all (the name
  taken, the terminal would not open) `n` and `T` have it again. It never lands on another member, whatever Route answers meanwhile.
  `Ctrl+Z` takes back Route's line-up and a ready-made one too, and what a member does may end in `@admin` or `[old]`.
- **Route answers on the cards:** Bit reads while Claude thinks, then the heads turn to the CLIs that were picked, one by one.
  With motion off nothing moves.
- A session's card shows where it opens and what every pick means, and three ticked projects are three faces.
- **The foot says what the button will do** ("Opens 4 tabs in web-app"), or what is still needed. `?` lists every key.
- What a team at work is told, who is added to it and what is wrong with a name stand on the team's own card.
- **A new team flies from its cards to its places in Space**, the lead last, in the colour it keeps there. Its heads doze
  until their sessions are open, where Space stayed empty until the first tab reported.

### Every small window

- **They are one family now.** The limit, the handovers, workspaces, `Ctrl+K`, background sessions, writing to a session, names,
  adding members, the goal, deleting a team, a member's role, the CLIs, accounts and profiles, free disk space, closing with
  handovers waiting and the list of keys: one frame, Bit at its corner, the sessions by their faces, real columns, and the
  keys written on the buttons.
- **The foot says what the main button will do**, or what is still needed, before you press it.
- **What cannot be taken back asks on its own button** (`Really remove Lab?`): the same key or button again does it, `Esc` or another
  row takes the question back. A key held down or a double click is one press and answers nothing.
- **Free disk space** shows the room your sessions take as blocks. `Enter` twice moves the ticked ones; `y` and `n` still
  answer.
- **Removing a Claude profile asks first**, and `Ctrl+Z` brings it back. It went at the first click.
- `A` has the accounts in columns, their limits in red while one is full, and its profiles go by the keys too (`Tab`, `E`, `R`, `+`).
  What is wrong in a profile is said at its field while you write.
- **`Ctrl+K` starts with those who want you**, with their faces, then what you ran last, then everything.
- Handing a team over shows the handover as a page, and who goes on as rows with their faces.
- Writing to a session takes several lines (`Shift+Enter`). Saving a workspace says when it would take another's place, and
  the list of workspaces when each was last opened.
- `?` finds a key as you type, and has each one's words whole.

### What a session does, and what it asks

- **What a session does now is said in words.** A command is told by the sentence its CLI writes beside it (`Run the checkout
  in a browser`), else by where its work begins: a leading `cd`, variables and comments are skipped. Nothing is told any
  more once its turn is over, where `Msg → lead` could stand for an hour.
- **How long one has waited for you stands beside its state**: `needs your OK · 12m`, `asks you · 3m`, `waiting for you · 22m`, in
  the List and Live, in Up next, and in Space when you point at it. From one minute on, in quiet letters, and the first thing
  to go where there is little room. Where a CLI does not tell since when (an Antigravity session that needs your OK),
  nothing stands there.
- **Who has waited longest comes first**, among those that want the same of you: in the List and Live, in Up next, for `j`,
  for the count at Space's top and in the list at the taskbar. A row moves only when a state changes, not because time passes.
  `j` no longer skips one when you answered the one before, and a lead waits for you since the last of its team came to rest.
- **`quiet` stands in the List and in Space too**, not in Live alone: at work, but nothing written for five minutes. One
  whose command still runs is no longer called that.
- **A question from Codex or Antigravity counts as needing you.** It was seen in Space, but not in `need you` at the top, by
  `j`, in the list's order, by Bit or by a note. Now it is, as Claude Code's.
- A note, and the one on the desktop, says what is asked: `api asks: Auth method?`.
- The preview has the question a long reply ends with over its first lines; it stood where the reply was cut.

### The window

- The classic window's list has its width back when the window was made narrow and is wide again.
- **Sharp at 125 and 150 % too.** The letters beside a moving face in the List shifted by a pixel at every beat there, the first
  window was higher than such a screen, and after a move to a screen of another scale Space kept the old one's picture.
- **What tabmancer keeps is safe.** While a file could not be read for a moment, as when a virus scanner holds it, the next save wrote
  over all it held: the days of your stats, what sessions were opened with, faces, Wrapped's album, settings, links and places
  in Space. Now nothing is written then, and a broken file is put aside beside it (`history-broken.json`).
- **An error in a drawing no longer ends tabmancer.** Wrapped says which show could not be shown and has the others; quitting while
  a film is made leaves no half film, and a full disk is named and spoils nothing that was there.
- Space takes less memory the longer it is open: in a hard trial, with hundreds of zooms, 145 MB where it was 580.
- A message to a team that is gone by now is on the clipboard, and `T` has what you typed again. A title with a tag in it
  (`Fix the <div> layout`) is whole in its tip.
- **A second Claude account no longer takes the first one's sessions out of the list.** Your usual account always counts, and
  its sessions keep their MCP servers and trusted folders. The accounts window (`A`) says in plain words when one account at
  a time is enough and when two at once are worth it, and `S` there signs in to the second one.
- `tabmancer --json` no longer stops with an error once a Codex or Antigravity session waits for you.
- `Esc` with an empty search open puts the search away; it closed the window.
- A click on Bit at the taskbar, or the tray's Open, brings the window back as large as it was: a maximised one came back small.
- The × on the top bar's words takes the ticks off, once no filter is left; they stayed. After Live, Space counts every session again.
- The `?` list no longer leaves a copy of itself in memory each time it is opened.
- The list is made in a third of the time with many sessions (1,000: 25 ms, it was 72).
- **The sessions ticked for you after a restart are there for `Enter`** (and `w`), and the pill at the top says so. `x` and `f` are for
  the row you are on; they hid or pinned all that you were about to open. Once you tick one yourself, the ticks are yours
  for every key. They open in the list's order; they came up in any. In Live, `Enter` and `x` are for the row they
  are on, not for closed sessions ticked out of its sight.
- Up next says until when a limit holds, and that it lifted; Bit says how many more than three it stopped.
- `↓` goes from the search box to the list in the canvas window too.
- **New session: `Enter` opens the project you are on.** It opened the one that came ticked. The window ticks nothing by
  itself any more; ticks you make win, and the foot names them. They come back after a look at Team.
- **`Esc` keeps what you typed** in New session and New team, with the ticks and picks, until you start it or close tabmancer.
- `d` on a workspace asks for a second press, as everywhere else.
- **A key held down is one press.** Where `x`, `d` or `h` waits for a second one, holding it closed a team's tabs, took a member
  off or handed the whole team over by itself. In the New window `Del` held down took every member out, and `Ctrl+L` forgot
  a kept line-up.
- The New window, the limit's, the workspaces' and a team's handover fit a small screen: the middle scrolls, the title
  and the buttons stand.
- The limit's button names what it does (`Continue 2 when it lifts`), Clean up says that it moves, a note at the foot of the New
  window goes away, and the router counts a team's lead as the tabs do.
- **A new icon: Bit's head, larger and finer, drawn for each size.** While someone needs you its beacon is red, and a red sign says
  how many, on the taskbar's button and in the tray.
- **Bit comes to the taskbar by jetpack** when the window goes away, lands by the clock and holds on to the edge with both hands. One
  needs you: it climbs up and calls, with a card. Once each it tells that all are done, that a limit was reached and when it
  lifts, and that your week is ready. At night it sleeps there. `Settings ▸ Names at the taskbar` lets the card say who and what for;
  it is off at first, and then no name stands over your other programs.
- **There is one Bit.** While a small window, Wrapped, the tour, an update or the taskbar has it, it is not in the window too;
  after the taskbar it comes up from below by jetpack to where it stood. It gets sooner to a session that needs you, and
  in the List it stands under that one's face, where it went to the row's far end.
- **The Quick Tour is five short cards with a small moving picture each.** Four of the five had cut their last line.
- The menus and `Ctrl+K` name each key by words that stand alone (`Find by project, title or anything said`, where it said
  `Find by project`). The `?` list has the window's own keys too: `Ctrl+K`, `v`, `[`.
- **One colour, one meaning, in the whole window.** Red needs you, white asks you, green is your turn, blue is at work, amber
  is to be continued. The Board, the projects, Up next, the preview and the teams had red for your turn as well.
- The Board's lane is `WAITING FOR YOU` and says how many of them need you: the top bar said 4 where it said `NEED YOU 7`.

## 0.4.0

**From 0.3.5 or older, update by hand this once: do not press its "Update now".** On Windows it can lose tabmancer's
commands (uv) or tabmancer itself (pip). Close tabmancer, and terminals in which a team listens, then run the one you
installed it with (those of uv and pip also bring back what was lost):

- uv: `uv tool install --force "tabmancer[desktop]"` (`"tabmancer[desktop,terminal]"` with the terminal dashboard; uv keeps
  only the extras you name)
- pipx: `pipx upgrade tabmancer`
- pip: `pip install --upgrade tabmancer`, in its environment

From 0.4.0 on the window does it, or changes nothing and says what to run.

Space, the stats, Bit and updating are gone over from end to end, and Antigravity and Codex sessions are followed
much more closely.

### Space

- **Space: everyone stays where you put them.** Drag a session, or a whole team by its lead or its name (`Alt`: the
  lead alone), and it stands there from then on, after a restart too. Nothing drifts or pulls: put one down on
  another and only the one under it goes aside. A newcomer comes up near its team or project and moves nobody.
  The first layout, and `Tidy up` when you ask for it, spread the teams loosely over the open ground. Everyone is
  laid out once afresh after this update; pins are kept.
- **A team takes a shape at a click.** Hover one of its faces, `Arrange`, and pick: ring, fan, tree, row, column, grid or a
  loose cloud. Its sessions glide there, clear of the others, and are not held in it: drag anyone on from there.
  `As it was` puts it back. Also in the team's menu, in `Ctrl+K`, and for all teams at once in the ground's menu.
- **Space is calmer.** Links are straight and only bow round a face or words in the way, those inside a team fade ten
  minutes after the last word, and all that two teams say to each other is one line; hover for who and how much.
  Under a name stands one word (`editing`, `testing`) or the model; the whole command, the effort and the context's
  share come on hover, the context bar stays. Faces and words are larger. A message or a change of state no longer
  redraws all of it.
- **Every session in Space is a small face.** Round for Claude Code, square for Antigravity, six-sided for Codex,
  in its team's colour, the lead with an antenna. The eyes tell its state: looking about at work, wide open at a
  permission, half shut while it waits for you, closed at rest; and they turn to a message that comes in. The same
  faces stand in the Teams panel and a team's picture. The rings and glows round teams and dots are gone, and
  everything is drawn sharp at any zoom.
- **Messages between teams fly in Space.** So do those between a team and a lone session, to everyone, and your
  prompts to Codex members; before, only a team's own messages did. One between teams is a letter that takes on
  the colour of the team it goes to. Many at once are drawn as fewer, thicker ones, and one to a closed
  session lands quietly.
- **Your own message in Space is made of pixels.** Your dot falls apart into white squares; they hop over to the
  session, stand over it as a heart, a tick or a smile, and drop into its head, which looks up and smiles. The glow
  behind the teams is gone.
- **An answer of yours is seen too.** Answer a session's question and a tick of the same squares drops into its
  speech bubble, which says your answer for a moment and goes into the head. A permission you give is a small tick,
  one you refuse a small cross. Read from the session's own file, so a question sent away with `Esc` shows nothing.
- **Answer a session's question from Space.** A click on its speech bubble opens the question beside it: the options
  (`1`-`9`), your own words, several questions one after another, or a plan to read, OK or send back. The dialog in
  the session's tab stays open too, and the first answer counts. For Claude Code sessions tabmancer opens from now
  on; for any other the click goes to its tab, as before, and Bit says why. Permissions stay in the tab.
- **A question, a permission and an idle session no longer look the same.** In Space, in a team's picture and
  on the team rows a session that only waited for your next message had the red `!` of one that needs your
  OK. One that asks you something now has a white speech bubble (a click goes to its tab), one that needs a
  permission the red `!` with `needs your OK` under its name, and one that waits for you a still green ring.
  The bubble has the question's own words for a team's member opened from now on (and for Antigravity); Claude
  Code writes a question down only with its answer, so any other session's bubble is a plain `?`.
- **Space: the links say something.** The more two said to each other the wider their link, the more recently
  the brighter, with arrows the way the last message went; hover a session for the counts (`12 · 3m ago`). Teams
  that talk to each other are joined by a line from one's colour to the other's. A
  small letter by a member is mail it has not read. A stopped session shows why, with the table's own sign.
- **Space: keys of its own, and one message to several.** The arrows pick the nearest session that way; `Shift`
  with them, or `Shift`+click, picks several, and a bar sends them all one message (over the team bus, or
  typed into the tab once it waits for you; closed ones are left out, and it says so). `Ctrl+Z` undoes a
  link, a pin or a move. A right click on a link you tied removes that one only, and the ground's menu has
  `Tidy up`. No session stands under a panel any more, down to a window 960 pixels wide, and the zoom's number
  follows Fit.
- **The small Teams panel is easier to read.** A team's name keeps clear of its lead's antenna and context bar, the fit
  leaves the hint's line free, and a hint too long for the panel is one part shorter, not cut in the middle.
- **`Enter` in the Preview's quick reply sends it.** The window's own `Enter` got there first and opened the
  session's tab instead, the words left in the box.
- **Your own message's pixels have no lines between them** on a screen at 110, 125 or 150 %.
- **The panel of the one you picked is in a better order.** Its face, name, state, model and context come first, then
  what it wants of you or said last, what you can do with it, its messages, and its details; so all you can do with it is
  in sight without scrolling, in a small window too. A team's shows who of it wants something, and what. No boxes in boxes,
  `Delete team` stands apart, `Send` lights up when there are words, and orange is only on what you picked.
- **Up next stays while a session is picked**, over it in four lines with their faces, the picked one marked; `+3 more`
  says how many others want something, and opens the list.
- **Projects shows who is open.** Each open session's face as it is in Space, in its project's line: a click picks it
  and goes to it. The panel is as tall as its rows and cuts none in half.
- **Tokens has your projects' colours**, the same as in the stats: each day's bar is made of its projects; point at a
  part for its name and number. The average and the busiest day are in the tip.
- **The panels beside Space speak its colours.** One waiting for your next message was red in Projects and in the
  panel and green in Space; now it is green in all of them, red is one that needs you, blue one at work. Beside the
  table they keep the table's.
- **Words you typed for one session no longer go to another.** Left unsent in the box while you picked another session,
  they were sent to that one at `Enter`. Now they stay with the session they were written to, and are there again when
  you come back to it; a reply that is refused stays in the box.
- **The side panels glide in and out** in a sixth of a second; not in calm mode or with motion off. The minimap no longer
  covers a panel: where there is no free place at a side it stays away until there is one.

### Bit

- **Bit is drawn finer.** The same Bit in smooth lines at your screen's own sharpness, with legs and shoes, soft elbows,
  white hands and eyelids: in the window, by the clock, in the first reading, in Wrapped and on the update's card. The
  window used to cut its jetpack's flames off at its edge; now they are seen whole, long and hot on the way, short and
  blue while it floats, with a line behind them that cools and thins out. A click still counts only on Bit itself.
- **Bit has weight.** One move grows out of the last, each part at its own pace; it turns head first, with a blink; a
  foot it has set down stays where it is, and it sets off and stops in small steps. Standing, it now and then shifts its
  weight, glances aside, taps a foot or takes a breath, but not in calm mode nor while a session waits for you.
- **Bit's moves are its own in the window**: it sinks before a hop and lands in its knees, types in
  bursts and looks up from its laptop, takes its coffee to its face, frowns over what it reads, nods off a little at a
  time and breathes as it sleeps. In the air it lies into the wind, brakes with its feet ahead, and hangs and swings when
  you hold it. Its signs (`?`, `!`, Z, notes, hearts) are drawn as finely as it is.
- **Bit goes up to a session in Space** that needs you, asks, is done, or has stopped at a usage limit or lost its
  connection: to a free place beside its head, round the face and the name, and home a few seconds later. With several it
  picks the one that has waited longest and says how many; three or more, and it comes with both arms over its head.
- **Bit flies about half as often**, never twice on end, and walks more; its figure eight comes a little more often.
- **Bit sees the mail.** Its eyes follow a message; one between teams makes it hop or fly after it, one to
  everyone spin, too many at once make it dizzy, and yours get a wave. Never while a session needs you.
- **Bit goes to a session that asks**, says its question once, and nods when you have answered; it no longer
  calls every few seconds for a question. A permission still gets the call.

### Stats and Wrapped

- **New stats.** `u` opens on a timeline: a lane for each team, blocks where it worked, thicker where it used
  more, your own sessions in grey under them. A day opens in place into its hours and what was done, a team into
  its members, and the pointer says the exact numbers. The Teams page shows the period as Space does, every member
  a head as large as what it used, and plays it day by day. Teams you have removed since are counted too. A team
  has its Space colour, orange is only what you picked, and the other pages lost their boxes. A comparison with a
  period that had next to nothing in it (`+1040%`) is left out. The terminal dashboard's stats are as they were.
- **Stats: a colour is a project**, the same on Tokens, Hours and Report as on the timeline: a day's bar is cut into
  its projects, an hour of the week has the colour of the one most worked on in it, and the kinds of tokens are one
  blue. The Report page draws what was written, with the reports before it (the last 60) beside it.
- **Stats by project** (`b`): the Timeline and the Teams page with a lane for each project instead of each team. Days
  kept before teams were show their projects now, where they were one grey row; a period made mostly of such days
  opens so by itself.
- **Older days are told in full.** When one session's file of a day was gone, the stats put the day's kept sum in the
  place of all of it: the sessions still there left the lists, and their hours and names with them. Now only what is
  missing comes from the history. So a session that ran on several days counts once, not once a day, and the number of
  sessions over 30 days or more can be much lower than before; the tokens are the same.
- **The history keeps whose work a day was**, by team, member and hour, so a long period will tell it too. The stats
  say since when teams are known.
- **Stats: the cache pill counts what was written into the cache.** It said "Cache saved 100%" for nearly
  everyone, beside a card that said 95%. It now says how much of the input came from the cache.
- **The stats' head fits a narrow window**, and wide letters as many a Linux has: the words come closer to each other, then
  the project's name gets shorter, where the last page's name ran under them.
- **A click on an earlier report in the stats is safe.** The page it was made in was deleted while the click was still
  being handled.
- **Claude Code Wrapped is called tabmancer Wrapped**, as its cards already said: in the window, the terminal and
  the docs, in the words to share (`#tabmancerWrapped`), and in a saved picture's name (`tabmancer-wrapped-…`).
- **A Wrapped slide saved as a GIF has a clean dark ground.** Its soft light came out as rings of other colours;
  the GIF is up to twice as large for it.

### Loading and updates

- **The first reading draws your Space.** Bit flies its figure eight over the empty window, and every session read is
  left on it as a dot in its project's colour; with the list in, each dot flies to its place and becomes that
  session's face, and Bit lands. The window is yours from that moment, and a key or a drag brings Bit down at once.
  The panels show quiet bars meanwhile and the top bar how many are read; the old card, its percent and its glow are
  gone. A reading that failed says why, with `Try again`. With motion off or Bit away nothing flies.
- **An update is got ready while you work.** With uv, `Update now` fetches the new version into a folder aside and
  starts it there once, with `Cancel` all the way; only `Restart now` puts it in place, closes the window and opens it
  again. `Later` changes nothing. pip and pipx have no such folder: they upgrade first, then it waits for the restart.
- **The update has a card of its own** at the lower right, over nothing you read: what is being fetched, `Hide` while it
  goes on, `Restart now` or `Later` once it is ready, and what is new, before the restart and once after it. One that
  did not come says why, whether anything was changed and the command to run by hand. Nothing is dimmed any more, and
  Bit no longer flies up large to tell of it.
- **Bit is renewed as tabmancer is.** On the update's card Bit stands in a workshop: an arm wipes it and, as each package
  arrives, puts in a new light, screen, antenna and ears, and the old ones hop into a box. Called off, it gets them back.
  Calm or with motion off it is a still picture.
- **"Update now" works with uv on Windows.** uv cannot write over a program that runs: the new version came, but
  the `tabmancer` command and the window's own were gone, and a second try said it had updated. The ones in use are
  moved aside first, "Updated" is said only when the new version is there and starts, and a command lost before is put
  back at the next start.
- **With pip on Windows an update can no longer take tabmancer away.** pip took the old version out, then could not replace
  the program that ran, and nothing was left. Now, if one of tabmancer's programs runs, pip is not started: the card
  says so, with the command for when it is closed. uv and pipx are known wherever their folders are.
- **In a venv made by uv, which has no pip,** the window shows the `uv pip install` line that works there; before, it
  tried pip and failed.

### Teams

- **An idle Claude Code member of a team on the bus wakes by itself for a message**, also when it ended its turn
  without its listen: a hook waits beside it, with no model and no tokens, and starts a turn with the message.
  Never one you stopped with `Esc`, until you write to it again, and at most 10 times an hour without a word from
  you. For members opened from now on; off with Settings ▸ Wake idle members for team messages.
- **A member that is idle and does not listen no longer leaves its mail lying unseen.** `tabmancer team send` and
  the `team_send` tool tell the sender that nobody has read it, and the member's card and its dot's menu in Space
  have `Wake`: one line typed into its tab, at its prompt only, so that it listens again and reads its mail. Off,
  with the reason, where it is not certain which tab is its own. On Windows, for Claude Code and Antigravity.
- **A team's messages are no longer counted twice, nor left "on its way" for good.** Claude Code may end a
  message with a note of its own when the receiver gets it (seen on 2.1.358), and tabmancer matched a
  message sent with the same one read by its exact words: each one showed twice, once as still on its
  way, and the counts on the wires were double. The note is taken off, so a team's counts can drop by
  half. The same words sent again ("go on") are a message of their own now.
- **The Live view's context of a team's member is of the team's cap**, as in the table: it was of the model's whole
  window, so a member at 79 % of its cap read 24 %.
- **What you type while a Claude Code session is at work counts too**: as its last prompt, in its team's
  conversation and as your message in Space. It was read by nobody before. The session list is read anew once
  after this update.

### Antigravity and Codex

- **Antigravity: no more ghost sessions, and a much cheaper reading.** A conversation Antigravity left marked
  as loaded showed as open for days after its tab was gone; Windows is asked now whether an `agy` holds it.
  One left so after a finished turn reads `done`, not `cut off`. The reading every two seconds takes about
  a sixth of the time it did (config, folder, index and processes are each read once).
- **Antigravity: what it is doing now, with nothing switched on.** The preview, a team's rows and Space say
  `Edit panel.py`, `Msg → lead` or `Replying` for an Antigravity session as they do for Claude Code, read from
  its own transcript, from where the last reading ended. It no longer needs `agy_experimental_telemetry`.
- **Antigravity and Codex: how full the context is.** Their open rows, previews and team members show the model
  and the context's share (`Antigravity 43%`), amber from 60%, red from 85%; a model whose window is not
  known shows none.
- **Antigravity: going to its tab, closing it and typing into it find the right `agy`.** With several open, none
  was found; now the one that has the conversation open, or none when that is not certain.
- **Going on after a limit, and a note to a team member, now reach an Antigravity tab.** They were looked for
  among Claude Code's processes and never typed. After a `/resume` inside an `agy`, nothing is typed unless it
  is certain which conversation is on its screen.
- **Codex sessions are followed every two seconds**, not once a minute: new ones appear, what they are doing
  moves on, closed ones close, and one waiting at its prompt stays open (on Windows, while a running Codex has
  its session file open; not yet checked against a live Codex).
- **Bit says once when a CLI is installed but off**, as nothing else told why its sessions were not listed; the
  `,` dialog says what works with each one as it is now.
- **Antigravity: a step that ends as it is being read is seen at the next look.** It could stay `at work` until the
  conversation's next change, on Linux above all.
- **An older Antigravity session no longer stays at work after it answered**: its transcript names a tool's result
  after the tool, and only two such names were known.

### Speed, memory and the rest

- **The window's memory no longer grows by the day.** Each look at Windows' process list, every two seconds
  with Antigravity on, left 7 KB behind for good: some 800 MB after two and a half days. Going to an
  Antigravity tab, closing it or typing into it now does nothing when its `agy` has let go of the conversation.
- **The window no longer hitches while the tokens are counted.** A frame drawn during the count, once a minute,
  could wait over 120 ms for it; the reading threads now let the window in sooner, and `tokens.json` is
  written a part at a time.
- **Transcripts are read a line at a time.** The teams' messages and `/` search read a whole transcript into
  memory, and some are hundreds of megabytes: six large ones took 640 MB at their peak and held the window up
  for 0.2 s at a time; now 29 MB and 0.01 s.
- **Open sessions no longer look finished in the window's list.** A session open in a terminal had its
  project and title dimmed, as in the terminal dashboard, where it means there is no box to tick; the
  sessions at work read fainter than the ones that had ended. They are in the plain ink now.
- **The find box shows all its words**, and the new-team dialog opens tall enough for a team of four.
- **The terminal dashboard's team rows show their tokens as soon as they are counted**, not at the next change.
- **PySide6 6.12.0 is left out for the window.** Its Linux build ends the program with Python 3.10 and 3.11; 6.12.1 does
  not.

## 0.3.5

- **Checked with Opus 5.6 and Sonnet 5.6** (Claude Code 2.1.354, the first version that runs them):
  their names, 1M context windows, advisors and the notices of another model taking over read as
  they should. `opus` and `sonnet`, as you pick them for a session or a member, now open 5.6. A
  session of your own that you resume stays on the version it ran on; a team's member with
  `@opus` or `@sonnet` moves to 5.6 when it is reopened, which writes its context into the cache
  once more.
- **A team made from open sessions no longer stays on an old model.** Dropping one session onto
  another, or onto a team, saved the member with the full id its transcript named
  (`claude-opus-5-5`), so its handovers and fresh sessions kept opening on that version after a
  newer one was out. It is saved by its alias now (`opus`). A member saved so before keeps its id.

## 0.3.4

- **First-class Codex live state, tool actions, and approval alerts.** Codex rollout events now
  drive live session states (`busy`, `permission` for command/patch approval prompts, `waiting` for
  user input requests, and `idle` on turn completion/abort), live Canvas Space tool action labels
  (`Run ...`, `Edit ...`, `Read ...`, `Msg → ...`, `Web ...`, skipping keep-warm sleeps), rate-limit
  detection (`Status.LIMIT` with `resets` populated from `token_count.rate_limits`), and cached
  live-state persistence across polls for both standalone sessions and team members.
- **Process-backed live open detection for standalone Codex sessions.** Added lightweight,
  cached OS process detection (Win32 `Toolhelp32Snapshot`, Linux `/proc`, macOS `ps`) so actively
  running Codex tabs (`codex resume <id>` or recently written active rollouts while `codex` is
  running) appear as `Exit.RUNNING` in Canvas Space, Up Next, and Live views without false positives
  when Codex is closed.
- **Full `.jsonl.zst` compressed Codex rollout support across Stats, Usage, and Search.** Fixed
  `tokens.py`, `usage.py`, and `search.py` to unpack Codex's week-old `.jsonl.zst` archives (with
  UUID extraction via `codex.rollout_id` and cached compressed-size tracking in `search.Index`) so
  30-day Stats, Wrapped, quota bars, and `/` full-text search retain older Codex history.
- **Cross-platform Linux desktop fixes.** Handled Windows and POSIX separators uniformly in
  `sessions._tool_action` and `spacecanvas.session_project_name`, locked the classic top bar height
  against 1 px DejaVu glyph shifts on Linux, and hardened tabified dock settling in desktop tests.

## 0.3.3

- **Per-team quiet workers (`quiet_workers`, default on).** Lead-coordinated teams now default to
  keeping non-lead worker terminal output concise while workers report full details to `lead` over
  the team bus — cutting routine token usage without changing direct user interactions (if you
  message a worker directly, it still replies in full). Configurable per team in **New session or
  team** (`--quiet-workers` / `--no-quiet-workers` in CLI), preserved across team handovers and
  restarts, and automatically off for peer-to-peer linked teams without a lead.
- **Unified Obsidian Hairline desktop design language.** Polished the floating Projects & Tokens
  rail, Up Next queue, Preview drawer, List/Board/Table views, `StatsDialog`, editorial `Wrapped`
  slides & Story Poster, and Bit's `Speech` & `UpdateBubble` overlays with consistent obsidian
  surfaces, crisp 1 px hairlines, semantic accent rims, subtle frosted gradients, and clean
  typography across Windows and Linux fonts.
- **Frameless acrobatic loading and seamless Bit update/landing handoffs.** Replaced the boxed
  loading card with a full-stage frameless sky where Bit performs continuous C¹-smooth figure-8
  flights, 360° flip-loops, and 10°-step 3D corkscrew barrel spins leaving a glowing stardust
  comet trail above a minimal floating progress ribbon. When discovery finishes, the HUD ribbon
  cross-fade dissolves while Bit carries its exact coordinate, logical scale, and comet wake
  straight into either a 3D perspective spotlight rush (`UpdateSpotlight` + transparent spring
  pop-in `UpdateBubble` with copy/dismiss reactions) when an update is waiting, or a graceful
  curved jetpack landing right onto its saved/home ledge when up to date.
- **Richer Bit mid-air hover, aerodynamic gliding, and multi-stage falling.** Upgraded Bit's
  suspended mid-air hover with dual-harmonic buoyancy, breathing thruster flames, elliptical cyan
  hover-cushion ripples, curious downward peeks, natural blinks, friendly waves, and spontaneous
  360° mid-air twirls. Upgraded glides with spring-smoothed aerodynamic banking (`air_lean`),
  S-curve swoops, and outer-glow ribbon trails; upgraded tall falls with 3 expressive phases
  (drop shock, wind-rush speed lines, last-instant emergency jetpack brace flare) plus dust and
  shock-ring touchdown feedback.
- **Faster CI and test reliability (#2).** Parallelized tests with `pytest-xdist`, enabled `uv`
  caching in GitHub Actions, fixed Windows desktop CI lists and `actor.py` / `UNREADABLE` test
  isolation leaks, and fixed `test_wall_impact_squash_motion_trails_rings_and_floor_skid` so
  right-wall impact rings are triggered deterministically regardless of Qt/PySide6 dock metrics.

## 0.3.2

- **Multiple Claude Code account profiles and cross-CLI handover (#1).** Configure multiple
  `CLAUDE_CONFIG_DIR` profiles with custom colors and `allowed_folders` guardrails directly from
  the **Accounts (`A`)** dialog (with Add/Edit/Remove UI and scrollable list) or `config.json`.
  Sessions display colored account badges across List, Board, Drawer, and Canvas Space nodes, can
  be resumed onto another profile with transcript copy and folder warnings, preserve
  `CLAUDE_CONFIG_DIR` across handovers, prompts, and workspaces, and offer one-click cross-CLI
  handover (**Hand over to Antigravity** / **Hand over to Claude Code**) from the right-click menu
  and Drawer.
- **Unified Canvas Space chrome, direct team resume, and visual polish.** Canvas mode now folds
  menu (`☰`), active filter pill, account, and quota bars into a single floating glass `TopHud`
  (freeing ~42 px of canvas height), adds radial constellation nebulae, directional lead spokes,
  a breathing high-context (`≥85%`) halo, hover micro-peek status chips, and in-Space `/`
  spotlight search dimming without switching to List. Unfinished and closed teams can now be
  resumed directly from Canvas Space (team header right-click, `Enter`, Up Next `▶ Resume`,
  hover pill `Resume team`, and Drawer primary CTA); fixed the shutdown `preselect` bug that could
  open team workers while skipping `lead`, preserved manual pan/zoom on resize, docked
  `MinimapHud` cleanly beside Preview, and added a `Table | Board | Live` sub-switcher plus
  double-click-to-open on Board cards and Table rows.
- **Animated Bit loading screen and Look 2 `StatsDialog` redesign.** Replaced the static startup
  card with a Look 2 obsidian stage featuring an animated jetpack-hovering Bit, stardust motes,
  illuminated progress bar, and step chips (respecting `Reduce motion`). Redesigned `StatsDialog`
  to match the rest of the desktop window with 1 px hairline cards, semantic KPI rims, a unified
  top period + project filter bar, accent-underlined tabs, interactive hover crosshairs and
  tooltips on `DailyChart` and `LimitHistory`, a **Cache Saved (ROI)** pill and mini sparklines,
  and accurate project-filtered history and reports.
- **8-slide multi-CLI `tabmancer Wrapped` with live Story Poster preview.** Upgraded Wrapped to
  8 animated slides covering Claude Code, Codex, and Antigravity with token anatomy, projects,
  milestones, Cache Shield / multi-CLI badges, interactive desktop navigation and clickable
  `Save (s)` / `GIF (g)` buttons, an in-dialog `★ Poster Preview` toggle for the 1080×1920 vertical
  poster, and export concurrency guards.
- **Dynamic Antigravity models, experimental safe-mode gating, and newer Claude `/usage` support.**
  Discovers Antigravity models and effort levels dynamically in `New session or team` (with cached
  quota headroom badges, out-of-quota submit protection, and hardened `Ctrl+R` unified routing).
  Marked Antigravity CLI support explicitly as experimental and gated undocumented SQLite/protobuf
  probes behind opt-in `"agy_experimental_telemetry": true` (default off) while fixing `.db-shm` /
  0-byte `.db-wal` ghost-session bugs, teambus listener background filtering, and Windows `teambus`
  concurrent read retries. Updated Claude `/usage` parsing to handle newer elapsed-window segments
  (`· 1h 23m of 5h`, `· day 3 of 7`) and pass `DEVNULL` stdin (~3 s faster per read).
- **Broader reliability, search, and UX fixes.** Added full-text `/` search indexing for Codex and
  Antigravity transcripts, Turkish `İ`/`I` router folding, team folder cleanup on delete, quota
  forecast ±2 min jitter clustering, Look 2 global dark styling for `QDialog` / `QMessageBox` /
  buttons, clickable action buttons across `Limit`, `Handover`, `TeamHandover`, `Accounts`, and
  `CLI settings` dialogs, **Help ▸ Quick Tour…** and **Check for updates…**, and removed the
  legacy desktop monitor window (keeping `tabmancer --terminal team watch` intact).

## 0.3.1

- **Faster Canvas Space rendering and smoother animations.** Replaced the per-frame dot-grid
  ellipse loop in `_draw_canvas_grid` with an opaque cached 6×6 `QPixmap` super-tile (`~13×`
  faster), pre-rendered soft radial glow and N5 bioluminescent core sprites to eliminate dozens of
  per-frame CPU `QRadialGradient` fills across nodes, working auras, and flying T8-B/M3-B message
  particles, added world-space clip-rect culling to `draw_auras`, skipped empty `draw_flights`
  passes, kept the dual-layer pixmap cache hot when sending messages along existing links, and
  precomputed per-team lead lookups outside the link loop.
- **Eliminated periodic 2-second UI and background polling spikes.** While in Canvas Space mode,
  hidden List (`Table`/`Board`) and closed `Preview` drawer rebuilds are now deferred until opened
  (`~6.5×` faster `refilter()`), `shown()` is computed once per poll instead of three times,
  `SpaceCanvas.layout_huds()` avoids redundant `setGeometry()` and 8-widget `raise_()` calls when
  nothing moved, `TokensPanel` skips recomputation when the token report is unchanged, minimap
  updates throttle to ~15 Hz during active panning/zooming, and Bit's global `eventFilter` exits
  immediately for unrelated Qt events. In `DashboardStore`, mixed-CLI teams no longer trigger a
  full 14-day `agy.find()` SQLite/transcript scan on every 2-second poll — running it only on
  startup, the 60-second refresh, or when team-bus presence reports a newly started session.
- **Updated README and 0.3.x Canvas Space visuals.** Added a full-window Canvas Space hero
  screenshot (`docs/canvas-space.png`) and refreshed the animated `docs/session-space.webp`
  capture to showcase bioluminescent nodes, distinct lead/peer links, context bars, and the new
  message animations.

## 0.3.0

- **Infinite Canvas Space workspace.** The desktop window now opens into a full-bleed interactive
  constellation of your sessions and teams over a spatial dot grid, framed by floating matte carbon
  HUDs: a collapsible Projects & Tokens rail (with project spotlight and clustering), a top status
  and `All nodes` / `Live only` scope bar, an Up Next queue, a right-hand session/team inspector
  with quick reply, a bottom action bar, zoom & fit controls, a floating hover quick-action pill,
  and a smart auto-hiding minimap. Switch between **Space** and **List** (the classic 5-dock
  workspace) at any time; `All nodes` / `Live only` scope and left-rail preferences persist across
  restarts.
- **Bioluminescent nodes, distinct team links, and large-team auto-spacing.** Canvas Space draws
  session nodes with soft glowing auras, a non-red horizontal context fullness bar above each node
  (amber at 75–84%, magenta at 85%+), a red ring and `!` badge reserved strictly for `needs you`,
  live working tool activity traces, and clear visual separation between live and closed sessions.
  Member-to-lead connections render as straight glowing spokes while peer-to-peer messages render
  as outward-curved dashed arcs, and teams with more than four members automatically widen their
  rest length and intra-team repulsion so dense clusters stay clean and readable.
- **Drag-to-team fusion, visual relation links, and persistent pinning.** Drag a session onto
  another session or team on the Canvas Space to either link them visually or fuse them directly
  into a real team (with an **Introduce** option), and unlink or remove members cleanly. Pin or
  unpin individual nodes from the hover pill or right-click menu (`Unpin all nodes` from the canvas
  background menu); both manual pins and visual links persist across restarts.
- **Living message animations.** Agent-to-agent messages travel along team edges as tapered
  micro-comet particle rivers with a wire glow wave, while messages you send from tabmancer launch
  to the target session as a luminous core surrounded by 3D-depth orbiting stardust comets and
  curling nebula mist.
- **Upgraded Bit physics, jetpack hover, petting, and command menu.** Dragging Bit drives a 2D
  spring pendulum with shake reactions and a drop guide; flinging Bit adds wall and ceiling squash,
  bounces, motion trails, shock rings, floor skids, and upward-toss jetpack recovery. Bit also gains
  extended mid-air jetpack hover, cursor-follow mode, aerobatic tricks, head petting, edge-dangle
  sitting, distance-paced jetpack speeds, and a right-click command menu (while keeping clear of
  Canvas team headers). The **Physics** tuning popover now flips upward inside screen bounds.
- **Obsidian bento Claude Code Wrapped cards.** Wrapped cards and the interactive desktop dialog
  now render with a high-resolution Qt obsidian bento layout, kinetic colour ribbons and badges,
  larger readable wide and story typography, and an animated Bit — while keeping the core package
  strictly Qt-free for headless CLI environments.
- **Unified Antigravity top-bar quota bars and live session stability.** Antigravity quotas in the
  top bar now match Claude Code and Codex's 8-cell bar format (`Antigravity 5h ... week ...`),
  deduplicating shared model buckets, refreshing automatically alongside plan limits in the acting
  dashboard, and displaying `Antigravity` consistently in the Canvas legend. Live Antigravity
  session detection now tracks SQLite `.db-shm` presence and handles transient locks so open
  sessions no longer flicker offline during mid-session WAL checkpoints, and Windows shutdown
  log reading handles non-UTF-8 `wevtutil` output cleanly.

## 0.2.0

- **Smooth desktop animations with zero full-window repaint stalls.** Bit's jetpack exhaust overlay
  and floor-drag glow now repaint only their tight dirty rectangles instead of the full window,
  Bit's SDF renderer (`bitart.drawn`) uses exact inverse-affine scanline bounds (~8× faster on
  turned 2× poses with bit-identical pixels), `Sprites` uses a two-level LRU cache sharing base
  renders and hit-masks across jetpack flame phases, static speech bubbles skip redundant repaints,
  whole-window cursor gaze is throttled to 20 Hz, and `Table` avoids duplicate column-width passes
  on periodic refreshes.

- **Antigravity live tracking, context window, and quota reset fixes.** Freshly started Antigravity
  sessions (without `--conversation`) now stay open and show as `waiting for you` when idle at the
  prompt (using their active uncheckpointed SQLite WAL while `agy.exe` runs, so Bit alerts and
  Enter/`x` focus/close work on idle fresh tabs too), and sessions that exit while `aside` cleanly
  close to done. Gemini/Antigravity models now default to a 1M context window (`context.window`)
  instead of 200k when status-line window sizes are absent, and Go's zero/epoch reset timestamps
  (`1970-01-01T00:00:00Z`) are filtered out of Antigravity quota limits.
- **Richer Bit look and livelier motion.** Desktop Bit now renders at 2× HiDPI (`66×48` logical)
  with a crisp dark silhouette rim, soft translucent ground shadow, eye catchlights with subtle
  visor glow, flickering cyan laptop-screen reflection on the lower visor while working, and soft
  radial beacon and chest glows. Motion now runs at 30 FPS while moving (still 0% CPU at rest):
  walking, hurrying, and skipping turn 3/4 into the direction of travel with a bouncy stride;
  jumps and drops play crouch anticipation and landing squash-and-rebound with twin dust puffs;
  dragging Bit swings it like a velocity-driven pendulum with kicking legs; moving the cursor
  anywhere in the window smoothly guides Bit's 2D gaze and head turn (still 0% CPU when idle); and
  longer cross-panel hops and occasional patrol flights fire a twin-nozzle jetpack cycling through
  four graceful flight styles (`arc`, `swoop`, `hover`, `loop`) with world-space smoke/spark trails
  and retro-thruster landing.
- **On-model pixel-art Bit head icon.** The window, tray, and desktop `.ico` icon (`bithead.py`,
  `desktop/icon.py`) now renders Bit's true rounded squircle helmet with side ear pods, three-tone
  curved shading and crown highlight, a metallic antenna stalk topped by a round highlighted orange
  beacon, and a dark glass visor with diagonal glint and rounded pill eyes, hard-edged at every
  size (`16` to `256` px) with a crisp dark outer rim for both light and dark taskbars. On Windows,
  starting the app writes a versioned `tabmancer-v2.ico`, refreshes the Explorer icon cache
  (`SHChangeNotify` + `ie4uinit`), and `tabmancer shortcut` / Settings > Desktop shortcut updates
  desktop shortcuts cleanly.
- **One dialog for a new session or a new team, with a cross-CLI router.** In the desktop window,
  `n` (Session mode) and `T` / **New team** (Team mode) now open one unified dialog (`Ctrl+M` or
  the top toggle switches between them). Enter in the prompt/goal box adds a newline; `Ctrl+E`
  improves it; `Ctrl+R` asks one router call (reading the project, active teams, enabled CLIs, and
  live quotas) to pick a single session, a new team (with an auto-suggested short name and mixed
  Claude Code, Antigravity, and Codex members when appropriate), joining an active team, or telling
  an active team. Session mode keeps multi-project ticking and quick blank-prompt launch on Enter in
  the folder list; Team mode keeps presets, `lead decides`, role preview (`Ctrl+G`), worktrees
  (`Ctrl+O`), tabs/background (`Ctrl+B`), Context and Advisor picks. Standalone Codex launches now
  also accept a router-chosen model (`-m`). The terminal dashboard (frozen) is unchanged.
- **The dashboards say Antigravity, not agy,** wherever they name the CLI: the top bar's model chain,
  Bit's line, the quota and pick words, the router's line, the new-session form, a handover's way,
  a member's model line and card tag, the Context cell and the Teams legend, in the window and the
  terminal dashboard alike. The command, its `@agy` tag and its settings stay `agy`.
- **Stats is a dashboard, and counts Antigravity and Codex too.** The overview puts the period's
  big numbers (tokens, time at work, sessions, projects) two by two beside one chart of every day
  (tokens as bars, time at work as a line), with the top projects, the models and where the tokens
  go as rings, and the records under it. Plan limits is a ring a limit, each with how it filled and
  where it heads; a full one says so in red, with when it resets. Stats now sums Claude Code,
  Antigravity and Codex together: a BY CLI card (tokens, sessions and time for each), a CLI column
  in the top and longest sessions, and each CLI's own tools marked with it. An Antigravity
  conversation's subagents fold into the conversation that started them, so they no longer show
  as a project of their own (`?`). Plan limits has an Antigravity section too: a ring for each
  model family and window, as full as Antigravity last said (it says so when a session opens, the
  router asks or a run fails), with how old that reading is. Lines changed and days from the
  archive still count Claude Code alone, and say so. The window says Antigravity, not agy, in
  Stats and in the monitor's limit rings (the model under it: Neon, Hydrogen).
- **A Windows Terminal window a team, and one a project.** The window no longer puts every tab it
  opens in the one window named `tabmancer`: a team's members open in their team's own window
  (`tabmancer-team-<team>`), a tab attached to one running in the background too, and any other
  session in its project's (`tabmancer-project-<folder>`). That holds for Enter and the ticked
  rows, a new session, a new team and a team's start, a handover (a whole team's or one
  session's), continue, and a monitor's open and hand-over; typed in a Windows Terminal tab too.
  Several opened at once go in one command line a window, in their order, so a team's lead still
  opens after its members. A window you closed is made again by the next tab for it. Names are
  letters, digits and dashes (a team named with spaces or `;` is safe; accents are taken off).
  `--tabs-window` still puts every tab in the one window it names. A sign-in tab goes to the
  `tabmancer` window. Enter, `x` and `h` find a tab in any window, as they did. The terminal
  dashboard (frozen) is unchanged.
- **A team member idle while another works says "waiting for team".** In the window, a member
  of a team that is idle while a teammate works no longer says "waiting for you" (red, your turn):
  it says `waiting for team`, grey and quiet, and sorts and counts as resting, so only the ones that
  need you ask for you. When nobody works, the lead waits for you again and the others rest; a
  member whose last message went to you, at a permission prompt, or at a limit keeps its own
  words; a session in no team still waits for you. The terminal dashboard (frozen) is unchanged.
- **No Bit panel.** Bit no longer has a panel of its own: it walks the title strip of every panel
  and the window's bottom, and what it says (who acts, what a key just did) is a bubble over it
  wherever it stands. This window acting is said for a few seconds; another window acting, or none,
  stays in the bubble until it changes or a click on Bit puts it away. A strip too narrow for all
  of Bit (a rail's) is a floor for its quiet moves, and for a call or a cheer it hops to a wider
  floor first; one narrower still is none. The panels' title strips are a little tighter (title to
  count, the two buttons), so Bit has room on the Projects panel too. Drag Bit between floors: let
  go and it falls onto the nearest floor below. While it is dragged, every floor it can stand on
  lights up, and the one it would land on shows a soft edge along its line; the light fades once
  it is let go (gently with Reduce motion's calm, not at all with motion off). `b` and Settings
  still turn it on and off, and the Panels menu has no Bit entry. The saved layout's version moved
  on, so the panels start as they do for a new install once after this update (the old layout
  would have left an empty strip where the Bit panel was).
- **A calmer Sessions table to draw.** While sessions work, the table paints again only the
  arcs going round, not a folded team's whole row: with Reduce motion on calm, that is all
  that moves (the pill's sign already took its words' colour); with full motion the light
  running across a working session's words and the red of one that needs you are painted too.
  With a wider font (Linux) a wide Status no longer pushes the table's last column a few
  pixels past the edge: the title is measured again and cut again till the columns fit.
- **The dialogs in the window's new look.** New session, new team, Settings (the CLIs), the
  accounts, the limit, workspaces, handovers, close and the others stand on the window's darker
  floor with cards on it, their words in the window's font (mono stays for keys, paths, models,
  numbers and emails), and a picked choice is lifted rather than framed. Nothing in them moved or
  went. In Settings each CLI's name, whether it is installed and what tabmancer reads from it
  line up in columns, and at 200% scale its second line is no longer cut off. The picked row in
  the accounts, limit and workspaces lists is no longer cut at its foot.
- **A new look for the window.** The panels are cards on a darker floor, with small corners
  (4 px for a card, 3 px for a button) and no borders where a tone says it. Each panel has a
  taller head: its title, a count (Sessions: how many are open of those listed; Projects: how
  many projects), and float and close at the right. A double click on a head still floats the
  panel. The Projects panel no longer repeats PROJECTS inside it. The Preview's first button
  (Open) is in the accent.
- **tabmancer's icon is Bit's head.** The tray and the windows (their title bars, Alt+Tab)
  show Bit's head, drawn pixel by pixel for each size they ask for (16 to 64 pixels), not Bit's
  whole figure scaled down: a white head with a dark rim, so it shows on a light tray as on a
  dark one, and the orange light on its antenna.
- **The desktop shortcut is tabmancer's.** `tabmancer shortcut`, and the window's new Settings >
  Desktop shortcut (Windows), make the shortcut with Bit's head on it rather than Claude Code's
  icon (an .ico in tabmancer's config folder, drawn for each size from 16 to 256 pixels) and a
  tooltip for every CLI it lists. Pinned to the taskbar, the window's shortcut and the open window
  are one button. Make it again to bring an older shortcut up to date.
- **The window says how far its first reading is.** While the window reads your sessions at
  its start, a card over the empty Sessions panel shows Bit, a line that fills as the transcripts
  are read (`31 of 78 transcripts`), and the steps (your sessions, then teams); the top bar says
  the same. The sessions show as soon as the list and its teams are read (about two seconds on a
  usual start, the first one ever takes longer), and the week's tokens and the plan limits follow
  on their own a moment later. If the reading fails, the card says why in amber with Try again
  (tabmancer also tries again by itself), and Bit waits on its floors meanwhile. With Bit away
  (`b`), the card has no Bit.
- **The week's tokens in a panel of their own.** The tokens chart (a bar a day over the week,
  today's in the accent) moved out of the Projects panel into a Tokens panel at the bottom of the
  left column, under Projects. Its head says today's tokens (`today 1.4B`, with the project's name
  when the list is narrowed to one). It moves, floats and closes as the other panels do, and the
  Panels menu brings it back; it keeps its height as the window grows (the room goes to Projects),
  and with Projects closed it stays and takes the column. The saved layout's version moved on, so
  the panels start this way once after this update.
- **A team's messages drawn as lanes.** The Preview draws a team's messages as lanes: each member
  a lane in the team's colour, each message an arrow from its sender's lane to its receiver's with
  its words under it, a broadcast reaching every lane, one not read yet dashed and marked on its
  way. A member's card shows its own messages the same way, its lane ringed. The newest come
  first and older ones load as you scroll; a right click copies a message's words, or all those
  shown.
- **The Teams space has settings.** The gear right of New team opens sliders for link force
  (softer by default), link distance, repel and centre force, link thickness, node size and text
  fade; the space follows each slider and is still again after, and they are kept for every
  window, even when the window closes with the sliders open. A lone session's dot takes its
  project's own bright colour (one project, one colour; never a team's colour or the red of one
  that needs you). Before the first reading the space says it is reading your teams, not that
  there are none.
- **Teams in a panel of their own, as one live space.** The teams moved out of the Projects panel
  into a Teams panel of their own, with how many teams and lone sessions are open in its head
  (`6 teams · 4 lone`) and a line saying how to make a team while there are none. It starts at the
  top of the right column, over Preview (about half each), and Projects keep the left column's
  full height. The saved layout's version moved on again, so the panels start this way once after
  this update. The panel is one space with every active team in it: each open member is a dot shaped
  by its CLI (a circle for Claude Code, a rounded square for agy, a hexagon for Codex) with its name
  and model under it, a lead tied to its members, and messages fly along the ties. One that needs
  you rings red, one at work turns. Drag to move, the wheel zooms, a double click fits it all; every
  dot's name and model stay at their own size at any zoom and fade out only far out; where two would
  sit on each other the less urgent one makes room (needs you, a lead, working, the rest), and the
  hovered dot and its neighbours always keep theirs. A team's name keeps one size at any zoom. A
  click on a member picks its session; a click on a team's name or its lead eases the space onto
  that team and dims the rest, as do a click on its row in the table and `Enter` on its card, and
  `Esc` or a click on the empty ground eases back. Right-click a member's dot for its menu. View >
  Reduce motion calms it or holds it still. While the panel is too small to read it (under 160x150),
  the teams' cards show instead. Open sessions in no team are in the space too, a dot each in the
  same words (its CLI's shape, its title and model, the red ring, the arc), free of the teams and
  tied to you by a faint line while they wait for you; a click picks its session. The Preview no
  longer draws the team (the Teams panel does): a team's card starts at its words and lists its
  messages under its members, newest first, with more as you scroll; a member's session starts at
  its words. The Team tab beside the Sessions table is gone.
- **The Sessions table drawn as an app draws it.** Its words are in the window's font (mono stays
  for models and numbers), its signs are drawn rather than taken from a font, a session's status is
  its sign and words in its colour on no box (only one that needs you sits on its red pill, and a
  status that just changed lights up on one for a moment), a context share is one bar, and the
  picked row is a raised band with the accent bar. A faint line parts the columns, from the header
  to the panel's bottom (the tick box and the project stay together). One at work has an arc going
  round instead of a star changing shape; View > Reduce motion holds it still. The Projects panel
  draws its marks and its picked line the same way, and its legend uses the same signs.
- **Open sessions sorted by what they need.** In the window's Sessions table, OPEN NOW lists the
  sessions that need you or your OK first, then those waiting for you, then those at work or
  running a command in the background, then the rest (at a limit, idle). A team stays one block
  (its row with its members under it) and goes where its most urgent member goes; inside it the
  lead comes first, then the members by the same order. A team's row shows that member's status,
  with the others counted beside it. Sessions alone keep a row each, and EARLIER is unchanged. The
  row you picked stays picked when it moves. The terminal dashboard keeps its order.
- **The picked row keeps its look while the table has the keys.** A blue tint no longer covers
  it, its status pill included. When a wide status needs more room, the title gives it up, so
  the last column is no longer cut off.
- **Words in the window's font everywhere else too.** The top bar, the menus, the find box, the
  Board's cards and lane headings, the Preview's buttons, a team member's card, the charts' titles
  and Bit's bubble are in Segoe UI Variable (the system's font elsewhere); monospace stays for
  models, numbers, times and the keys.
- **The terminal dashboard stays.** 0.1.11 said it was the last release with the terminal
  dashboard and that 0.2.0 would retire it. It is not retired: it is kept as it is, in the
  `terminal` extra (`uv tool install "tabmancer[terminal]"`). It gets fixes, not new features.
- **The dashboard comes in an extra.** `tabmancer[desktop]` is the window (Qt),
  `tabmancer[terminal]` the terminal dashboard (Textual), `tabmancer[desktop,terminal]` both.
  `tabmancer` opens the window when it is installed, else the terminal dashboard; with neither,
  the commands work and `tabmancer` says how to add one. With both, `--terminal` opens the
  terminal's (with `--demo`, `live` or `team watch` too).
- **Upgrading from 0.1.x with uv.** Textual moved into the `terminal` extra, so
  `uv tool upgrade tabmancer` removes it and the terminal dashboard with it. To keep it:
  `uv tool install "tabmancer[terminal]"`, or `uv tool install "tabmancer[desktop,terminal]"` if
  you have the window too (naming `terminal` alone would drop Qt). Later upgrades keep the extras.
- **With only the terminal extra**, `tabmancer live` and `tabmancer team watch` open the terminal
  dashboard's Live view and team monitor. `tabmancer cleanup` with no flag lists the sessions on
  disk to pick from in the terminal, as before; without the extra it prints the list and says
  where to pick them in the window (Settings ▸ Free disk space…). Start at login with neither
  extra opens nothing, and `tabmancer startup on` says so.
- **`T` in the window brings the Teams panel** with the keys on it, and `T` again with the panel in
  front makes a new team, as does New team in the panel's head. There `a`, `s`, `g`, `h` and `x` act
  on the team in focus, and `d` and `H` on the dot picked there.
- **The window opens on the Table.** The Board/Table/Live switch under the top bar is gone: the
  Board and the Live view are in the Views menu and `Ctrl+K`, and `l` brings the Live view as
  before.
- **The Preview's buttons wrap** to fewer a row where the panel is too narrow for three, and a
  team's lines no longer run past its right edge.
- **The team picture is redrawn.** The members stand evenly round the orchestrator, in the order
  whose wires cross least, and a wire between two members bows round the outside, so no two wires
  cross where that can be helped. Each member's words sit on a dark backing beside it, clear of the
  other members and their words. A message flies as a comet, and the latest one stays on a line at
  the picture's foot. It is the same picture in the monitor; it moves smoothly while a message
  flies, and at rest it redraws only the members that are working or need you.
- **Bit walks on the panels.** Bit stands on floors: each panel's title strip (never over
  what the panel shows) and the window's bottom over the key bar. It strolls along the one it
  is on and hops to a neighbouring panel's; a panel closed under it, it falls to the next floor
  (the Bit stage menu goes). Drag it anywhere and let go: it falls onto the floor below, and
  the next window starts it there. It takes a click only on its own pixels, and for news it
  walks and hops to the Sessions panel's floor over the session's card or Table row and calls
  or cheers there.
- **The window no longer closes with its terminal.** `tabmancer`, `tabmancer desktop`, `live`
  and `team watch` typed in a terminal start the window on its own, so closing that terminal
  leaves it open and the prompt comes back at once; `--wait` keeps it with the terminal as
  before. A start that fails at once is reported in the terminal.
- **Open agy sessions show as open.** An agy conversation that sits open in a tab with its turn
  over shows as waiting for you, not cut off; on Windows tabmancer reads which conversation each
  running `agy` has open (only the id from its command line). A conversation agy left marked busy
  with no `agy` on it is still cut off. On macOS and Linux agy's own records alone say, as before.
- **tabmancer finds an open agy session's tab** (Windows). The tabs it opens for agy and Codex
  keep the title it gives them, so they are found by it as Claude Code's are. An agy tab you
  opened yourself is found by its process: its title turns to a marker for a moment and then gets
  its old title back. So `Enter` on an open agy session brings its tab, and `x` on a team and `h`
  close an agy tab opened by hand too, where its title finds none or two agy tabs share it. They
  wait for that agy to exit; one still running after 10 seconds is said, and a handover stops
  there rather than resume a conversation the old agy still holds.
- **An agy team member is in its project.** agy lists the team's bus folder (`--add-dir`) before
  the project, and the member's session was put in the bus folder: it was missing from its team,
  and it resumed as a plain `agy --conversation`, outside the team. It is now in the project, in
  its team, and resumes as the member.
- **One-shot agy runs from Claude Code are left out.** The `agy` calls a Claude Code session makes
  through an MCP tool (`antigravity_ask` and the like) run in its scratchpad; they are listed only
  with `--all`, as `claude -p` runs are.
- **Codex sessions say more.** A Codex row shows its model and effort and how much of its context
  is used, of its size, and older Codex sessions, kept compressed (`.jsonl.zst`), are listed too.
  Codex's usage limits show where the plan's limits do (the window's top bar, the monitor's rings,
  Stats, the limit dialog): one for each window, `codex 5h`, `codex 7d`, with when each resets.
- **agy's quota says how old it is.** The quota read from agy's `/usage` shows when it was read,
  so an old reading is not taken for today's.
- **An agy session with a command still running in the background says "background command"**
  once its turn is over, as a Claude Code session does.
- **`tabmancer agy-statusline install`, `remove` and `status`.** `install` wraps your own agy
  status line command so the dashboard learns agy's context window size, quota and plan; what the
  status line shows stays as it was, and `remove` puts the original command back. Nothing is
  installed unless you run it.

## 0.1.11

- **The last release with the terminal dashboard.** 0.2.0 retires it: the window (the `desktop`
  extra) is then the only dashboard, and `tabmancer --terminal` only says so. To keep the terminal
  one, stay on `tabmancer==0.1.11`.
- **The window is the dashboard.** `tabmancer` opens it, from the `desktop` extra
  (`uv tool install "tabmancer[desktop]"`, Qt): `--demo`, `--days`, `--all` and `--tabs-window`
  go to it, `tabmancer live` opens it on its Live view (or turns the open one to it), and
  `tabmancer team watch` opens the team's monitor in a desktop window. `D` in the terminal team
  monitor brings the window to the front (or opens it), not a second dashboard in the terminal.
  The terminal dashboard is `tabmancer --terminal` (with `--demo`, `live` or `team watch` too),
  kept for now; without the extra, `tabmancer` says how to add the window and offers it.
  `tabmancer desktop --m-opens` is deprecated.
- **Where the window's tabs open.** Started from its shortcut, the tray or at login, it puts them
  in one Windows Terminal window named `tabmancer`, as the terminal dashboard does
  (`--tabs-window` names another), not a new window each; typed in a Windows Terminal tab,
  `tabmancer` puts them in that window, as a command typed there does. With no console behind
  it, the window runs on `pythonw.exe`; what it starts (a team member's tab, its MCP server,
  agy's plugin and hook, the sign-in tab's browser launcher, typing into tabs) runs on the
  `python.exe` beside it.
- **The desktop shortcut and start at login open the window**, with no console behind it (a
  `tabmancer-desktop` launcher). A shortcut made by an earlier version opens the terminal
  dashboard: `tabmancer shortcut` writes it again, and `tabmancer doctor` says when one is old.
- **Teams that mix Claude Code and Antigravity.** Tag a member `@agy` and it runs on `agy` in a
  tab of its own. A team with one talks over tabmancer's local bus (`tabmancer team send`,
  `listen`, `who`), which works inside `agy`'s sandbox; a pure Claude Code team keeps Claude's own
  messaging. agy sessions show in the list with their model, files and state, resume, and hand
  over; an agy member gets a worktree of its own like a Claude one. See [docs/teams.md](docs/teams.md).
- **agy models by quota: Neon, then Hydrogen.** Without a model named, an agy session or member
  gets `gemini-4-neon-high`, then `gemini-4-hydrogen-high` once Neon is out of quota. With both
  out, nothing opens and you are told until when, to name a model or wait. Claude and GPT models
  never run through `agy`. `agy_models` in `config.json` sets another chain. The Model column
  names them "Neon (High)".
- **agy's quota in the top bar.** While an agy session or member is in the list, the top bar
  shows how much of each model's quota is left, or until when it is out, and Bit says once when
  every model of the chain is out. Read from what tabmancer last saw, so it never runs `agy`.
- **Antigravity as the main CLI.** `tabmancer clis main agy` (or `m` in the `,` dialog) runs
  tabmancer without a Claude account: new sessions and untagged members start `agy`, and the
  router, summaries, handovers and the report run on the agy chain. The top bar puts agy's quota
  first. See [docs/setup.md](docs/setup.md).
- **The team bus as MCP tools.** `tabmancer mcp` serves `team_send`, `team_inbox`, `team_wait`,
  `team_who`, `team_status` and, for the lead, `team_request`. `tabmancer agy-plugin install`
  gives them to agy members, adds the five everyday tools to agy's allow list so it stops asking
  (never `team_request`), and adds a Stop hook that hands a member the messages that came during
  its turn and notes a model that ran out of quota.
- **Codex members (not tested yet).** `@codex` runs a member on Codex, with the bus as MCP tools
  and its messages put into its thread with `codex queue`. A Codex lead is told its tools and adds
  or brings back members with `team_request`. This follows Codex's `--help`; it has not met a
  real Codex session.
- **`h` lets an agy or Codex session write its own handover**, resumed once in the background:
  agy on the chain's model, Codex with `codex exec resume`. Handing over an open agy or Codex
  member waits for it to exit.
- **A team's monitor (`M`).** One team's members, messages and quota in a window of its own,
  maximized on a second screen, with the team view's keys. In a window of 180x40 or more the
  preview stands beside the list, with a team's cards in it (`V` puts it back under the list).
- **The team's monitor in a desktop window.** `tabmancer desktop --monitor [team]` (or
  `tabmancer team watch`), from the `desktop` extra: the cards, the conversation as lanes, the
  messages, the team's hours and the limits as rings, in panels you can move, float and close;
  every key of the terminal monitor, in the menus and acting on the team. `M` in the window opens
  it; a team's window opens once, and `M` again brings it to the front.
- **The dashboard's window.** The top bar as the terminal dashboard's (the sessions, who each CLI
  is signed in as, the plan limits and agy's chain, a live dot, the clock), the sessions as a
  board or a table, the Live view, the teams, menus with every key of the dashboard, the key bar,
  `Ctrl+K` to find a command, and panels you can move, float and close, kept as you left them.
  Closing it puts it in the tray. The few keys still done only in the terminal dashboard are
  greyed and say so.
- **Bit on the board.** In the window, Bit perches on the board's lane tops (Views ▸ Bit, the
  default): it strolls along them, runs over a card's lane for its news, carries a done card's
  picture up out of its lane and down into the one it went to, and for a session needing you hops
  down onto its card's top edge to call. It takes a click only on its own pixels, so the cards
  under it stay yours. Views ▸ Bit ▸ Walks the floor of its panel keeps it under the board,
  covering no card; it walks there by itself while the board is out of sight.
- **Bit by the clock.** While the window is minimised or in the tray, Bit peeks over the taskbar
  by the clock, its head alone in sight. For a session needing you it climbs onto the taskbar and
  calls under a bubble saying how many need you; a click on it brings the window back, one beside
  it reaches what is under it. It stays away during a full-screen app or a presentation, with `b`
  set to away, and with the Bit panel closed.
- **One dashboard acts.** With several open, only one reads limits, sends desktop notes, updates
  Claude Code and runs queued handovers; the others watch and take over when it closes.
- **An account is an account in an organisation.** The same email in your personal plan and in a
  Team is two accounts: the top bar and `A` name the organisation when an email has more than
  one, and a seat in a Team is told apart by its ids, not its email. Accounts kept from before are
  taken over on the first sign-in.
- **Limits per account.** Each limit reading is kept with the account it was read on, and one
  taken across a switch is dropped and read again. `A` shows how each other account stood when
  last read, `c` lists them beside your plan, and at a limit Bit and the desktop note say whether
  another account has room (`A to switch`) or all are full and which opens first. The forecast,
  the monitor and the stats chart are the signed-in account's. The stats export calls the
  accounts "account 1", "account 2".
- **Another organisation, said before it goes there.** A session remembers the organisation its
  conversation last went to. Going on with it on another one (personal and a Team, or two Teams)
  sends its conversation there: `c` says so and offers the handover first, `h` and `s` say it in
  a line, naming what its tool calls read (mail, files, calendar, browser content, a connector's).
  Nothing is stopped. A handover sends a digest, not what its tools read.
- **The demo** has a second, work account in a made-up Team organisation and a session that ran
  on it, to show the above.

## 0.1.10

- **A member keeping its cache warm shows as waiting, not at work.** Claude Code calls a session
  busy while a command it started in the background runs, so every member running its keep-warm
  `sleep` looked at work. tabmancer reads the transcript: a sleep alone (`sleep 3300; echo done`
  too) is idle, with "warm to HH:MM" on its card; another command shows as "background command".
- **The dashboard says when a model falls back.** When another model answers in the one you picked
  (a safeguard notice, or a weaker model mid-turn), you get one warning and an amber arrow in the
  Model column, the member's card and the details, until the first model answers again or `/model`
  picks one. The Model column names the version ("sonnet 5.5·high") and follows the window: one
  made full screen from a small one no longer leaves it out.
- **The team handover names what git shows left:** files not committed and commits not merged in
  the team's folders and worktrees go into the lead's request. A member whose name the handover
  keeps goes on in its old worktree, on its branch, instead of being refused.
- **`g` edits a team's goal in a box of several lines** and keeps them. `Ctrl+E` shows a spinner
  while it runs and says what came of it; `Enter` meanwhile no longer throws the rewrite away.
- **Fixes.**
  - Saved files (teams, marks) survive a read and a write that collide on Windows: a read that
    lost read as no file, and the save after it could write `teams.json` back with teams gone.
  - A message sent to a background session through npm's `claude.cmd` reaches it as written
    (`%`, `&` and line breaks no longer go to cmd.exe), and a bare `--` reaches `claude.ps1`.
  - A finished session that was resumed and closed stays done, not "cut off".
  - `x` leaves the cursor where it was instead of jumping to the newest session.
  - `H` on a member whose tab won't close opens no second session with its name.
  - `B` shows a background job whose turn is over as idle, as the list does.
  - Bit moves smoothly on a second screen, where the window has no focus.
  - `--days` takes a number of days (`inf` and `1e9` ended in a traceback); `tabmancer list
    --json` no longer crashes on usage resets.

## 0.1.9

- **Wrapped's picture follows what you pick.** `← →`, `f`, `n` and `1 2 3` changed the slide, the
  shape, the names or the period, but the picture in the terminal stayed the first one drawn (who
  you were) until the window was resized; it is drawn again at each change. A card larger than the
  window (the story card in a 120x40 one) is shown in words, as it is meant to be, and no longer as
  a cropped picture over them.
- **`Ctrl+E` is easier to find in the new-team form.** It improved the goal already; now the Team
  card's border says so, says when it is at it (improving the goal with sonnet…), and the key joins
  the keys under the form where the window has room for it.

## 0.1.8

- **`E` unfolds every team, and folds them all again.** Each press goes the other way: the
  teams' members under their rows, or every team back to one row (any team still folded makes the
  next press unfold). From a member's row, folding takes the cursor to its team's row. `e` still
  does one team. Not in the live view, where no team shows.
- **The project sidebar lines up.** The list was 4 cells narrower than the sidebar (a dead strip
  on its right) and its lines started a cell to the left of the heading above them; now they fill
  the sidebar, the selection bar runs edge to edge, and the text starts where the heading's does.
  A rule sets All projects apart from the projects, and the legend of the marks follows the list
  instead of sinking to the bottom behind a dozen empty lines (a long list scrolls and leaves the
  legend and the token chart in sight).
- **A team spends less on waiting.** Measured on six teams' transcripts (31 sessions, some 20k
  replies): files read by more than one member cost 1.3% of what the teams used, and a message
  answered with nothing done about 1%, but sessions left for more than an hour cost 7.2% (Claude's
  cache keeps a conversation for an hour, then the next message writes all of it again, 220k on
  average) and waiting for a background command with `sleep` 4.1%. The roles now ask each
  session that waits with nothing to do to keep its cache with a background `sleep 3300` (three
  times in a row at most, a twentieth of writing it again), and never to wait for a command with
  `sleep` or a polling loop (Claude Code says when one finishes). Starting a closed team whose
  members' cache has gone, with 150k or more in them, now says first how much going on writes again
  and how much less a handover (`h` twice) would; `s` again starts it as it was.
- The dashboard's larger thread pool is set on every system (a test that called itself Linux on
  Windows ran short of threads on a 4-core CI runner).

## 0.1.7

- **No more freezes while you type.** Every few seconds the dashboard stood still for a quarter
  to half a second, in a dialog's boxes too (the first message in `n`). Two causes, both measured
  on a real day of 22 open sessions: Python's garbage collector walked the 460k objects the
  dashboard keeps (sessions, token counts, the search index) on every full collection, 150 to
  260 ms each, and the poll every 2 seconds read each session at work again from 2 MB back (a
  team member a lead started, from 8 MB, looking for a prompt of yours it never had). What is
  loaded at the start is now set aside from the collector (`gc.freeze`), and a session at work is
  read on from where the last read ended. Typing for 50 seconds in `n`: 0.07 s of stalls, from 5
  to 12 s.
- **The router waits for `Ctrl+R`.** It is no longer asked by itself once you stop typing, so
  nothing is sent while you are still writing; `Ctrl+R` asks it and puts its pick in. The dialog
  says that it needs the first message. `"router": false` and `TABMANCER_ROUTER` are gone with
  the automatic call.
- **`Ctrl+E` improves a prompt.** In `n` the first message, and in the new-team form the goal, is
  rewritten by Claude so a session can act on it: clearer, nothing made up, in your language, one
  line for each line in `n` (each line is a session). `Ctrl+Z` in the box puts yours back.
- **Stats: an overview, all time and one project.** A first tab sums the period up: tokens, time
  at work, sessions and projects, each against the period before it, as long; every day of it;
  the top projects, the models, where the tokens went and the records (busiest day, longest day,
  days in a row, longest session, busiest hour, top tool). The other tabs are framed in cards.
  `5` looks over all the time kept, `p` and `P` show one project. The tabs are counted in the
  background, so the screen opens at once.
- **Days kept past their transcripts.** Claude Code deletes a transcript some weeks after its
  last use, and its counts went with it. tabmancer now keeps each finished day as a summary
  (`history.json`, a few kilobytes a day) and takes the days before from Claude Code's own
  `stats-cache.json` (tokens and sessions only; the stats say where they stand in). `tabmancer
  stats --all-time`.
- **Wrapped: slides, a month, all time, and moving.** `W` shows slides now, `←` `→` between
  them, each in a sky of its own colour: who you were (Bit in a pose of the name's own), the
  tokens, the time, the sessions, tools and models, and the card that sums it up. `1` `2` `3`
  take the week, the month or all time. Every slide saves (`s`), copies (`c`) and shares (`p`) as
  shown, and `g` saves it as a GIF with its numbers counting up. `n` puts the top project's name on the tools slide; it is off by
  default. `tabmancer wrapped --period month|all --slide ... --gif --names`.
- **Claude Code up to date before your sessions open.** `tabmancer claude-updates on` runs
  `claude update` once a day before tabmancer opens a session: the dashboard as it opens, the
  sessions you ask for meanwhile waiting for it (Enter, `n`, a team, a prompt), and `tabmancer new`,
  `open` and `team` first. Claude Code's own update takes effect only the next time it starts, so
  the morning's sessions started on yesterday's version. A new version is checked at once for
  every flag tabmancer runs it with. Off by default; `tabmancer claude-updates now` runs it.
- **Fable 5.2's price, as the router and the model picker say it:** twice Opus's, the same for
  reading the conversation back (it said 2.5 times).
- **An advisor for a session or a team's lead.** `n` has an **Advisor** row (none, opus, fable),
  and the new-team form's Runs card one for the lead alone: Claude Code's `--advisor`, a stronger
  model the session asks at the turns that matter. Given as a flag it holds for that session only
  (`/advisor` would save it for every session), and tabmancer gives it again on resume. Only a model
  as strong or stronger can advise (a Fable session takes only Fable). `tabmancer new --advisor`.
- **`j` goes to a session that needs you first** (a question, a permission), round those while
  there are any, then round the ones waiting for you.
- **Fixed:** the stats could hang for good when a period or a project was picked while a tab was
  still being drawn; and counting the projects took a second and a half on a long period (it
  measured the time at work once for each project; now once for all).

## 0.1.6

- **The router.** `n` suggests the model, the effort and the context cap for the first message:
  once you stop typing, one quick call to Haiku reads it and says what will do the work at the
  least cost to your plan, and why. `Ctrl+R` takes the pick; nothing changes without it. Team
  line-ups (`Ctrl+R` in the new-team form) and a team's handover weigh models and efforts the
  same way.
- **A context cap.** The sessions tabmancer starts, and a team's members, start with Claude
  Code's `--autocompact 300k`: every reply reads the whole conversation again, and long ones are
  where most of a plan's limit goes. Pick another in the new **Context** row (in `n`, in the
  new-team form and in a team's handover), with `tabmancer new --autocompact`, or `context_cap` in
  `config.json`. Claude Code forgets the cap on
  resume, so tabmancer gives it again; a session from before caps gets it only while well under
  it. A capped session's context counts against its cap; one without is crowded past the cap new
  sessions get, and the preview says when a big one's cache has gone (an hour idle) and its next
  message writes all of it again.
- **A whole team handed over.** `h` twice in a team's view: its lead writes the handover and the
  line-up for the rest of the work, you see both and change the line-up, and `Ctrl+S` starts the
  team again as a new generation of itself: a fresh lead with the handover, fresh members. `H`
  hands the picked member over alone, as `h` did.
- **Model and effort in the list.** A **Model** column says each session's model and the effort
  it ran at (`opus·xhigh`), as Claude Code now writes it on every reply; on a narrow screen it
  leaves its room to the title.
- The demo's team shows as a team again (it was made after its members' sessions began, so
  they were not its members). `claude -p` calls (summaries, the router, suggestions) start no MCP
  servers: half of a short call's time went on them.

## 0.1.5

- **Each account signs in where it is signed in.** Claude Code's sign-in page took whichever
  claude.ai account the browser was signed in to, whatever account `A` asked for. Now `A` says
  where each account's page opens and `←`/`→` picks it: the browser profile signed in to that
  account (Chrome, Edge, Brave, Chromium; one click), a private window (you sign in afresh), or
  the default browser. An account opens in the profile that syncs with the same Google account
  until you pick another, and the pick is kept. tabmancer reads only the browsers' list of
  profiles, never their cookies or passwords; the sign-in stays Claude Code's.
- **`Ctrl+R` suggests the team's size, and why.** The suggestion says how many members the goal
  needs (2 to 8 besides a lead, up from 5, as few as can work at the same time) and why, in a note
  beside the line-up it writes. Where the lead decides, the size goes into *At most*, and the
  lead still picks the members (the suggestion used to replace that line-up with its own).
- **A goal weighed against the team at work.** With a team at work in the project, the new-team
  form says so, and `Ctrl+R` tells Claude of that team and decides first: a team of its own (its
  parts apart from that team's), members to add to that team (`Ctrl+S` adds them, its goal grows
  by yours and its lead is told who joins and why), or that the team has the goal already (a
  warning, and `Ctrl+S` sends the goal to its lead as a prompt you can change first). The lead's
  message is typed into its tab once it waits for you; `Ctrl+N` makes a team of its own after all.
- **The team's project, picked as in `n`.** While the new-team form's Project box has the
  cursor, the projects you have worked in are listed beside it, with their sessions and when
  you last worked in them: type to find one (those with the words in their name first), `↑`/`↓`
  and Enter (or a click) to pick it. A folder path written out still works. `n` finds them the
  same way now: the projects with the words in their name first, a folder typed out in full first
  of all.

## 0.1.4

- **`tabmancer team start`.** A team's closed members come back from the command line, as `s` brings
  them back in the dashboard: each as itself, where it left off, one that never started new, the
  lead last, in the background where the team runs its members there; name some, or none for every
  one that is not open. A lead may run it without asking and its role says so: `tabmancer team add`
  took only members new to the team, so a lead whose member had closed could not bring it back. A
  member open under its name (even one up and not yet written to), or opened by it a moment ago, is
  left be, so no two sessions answer to one name; where no tab could open, it says so and exits 1.
- **A new team is a fresh one.** A session counts as a team's member only if it began once the team
  was made: a team made again under an earlier one's name, in the same folder, took that team's old
  sessions for its own members, and `s` brought them back instead of starting afresh. The moment a
  team is made is kept with its time zone, so a change of zone or the clocks going back drop no
  member. A team with worktrees asks for another name where an earlier team of its name left its
  worktrees in the project: a fresh member would have started in the old one's, on its branch.
- **A member told only by its lead is in the list.** A member starts with no message of its own and
  waits for the lead's; one never typed into was taken for a session with nothing to resume and
  left out, so its team showed it as never started and `s` would have opened it a second time.
- **Fixed, from a sweep of the whole code for bugs:**
  - `s` twice on a team, while its first `claude --bg` calls were still running, started every
    member twice; a member opened a moment ago (from the dashboard or `team start`) is not opened
    again now.
  - A handover chosen while the session opened or closed behind the dialog went by the session as it
    was: an open one was written to by a second process and not closed.
  - An idle member waiting for its lead (resting) could never be handed over or continued.
  - Enter on a background session's row opened nothing ("open already"): it attaches now, as its
    preview says.
  - `tabmancer open` took a session running in the background for closed and resumed it a second
    time.
  - Clean-up asks again what is open before it moves anything: a session resumed while its screen
    stood open went to the Recycle Bin.
  - The stats screen crashed just after midnight with yesterday's report still in hand, and its days
    were named one off.
  - A 30- or 90-day report told only of the dashboard's last 14 days; a summary written before the
    latest work no longer stands in for the last reply.
  - A first message beginning with a dash (a list's line) was taken by claude for an option; one in
    quotes through npm's `claude.cmd` lost everything after an `&`.
  - A prompt beginning with markup (`<div …>`) was taken for Claude Code's own tag and its session
    left out; a transcript a backup held for a moment stayed out of the list until it changed.
  - A second team linked from `n` in a folder with a long name could be saved over the first.
  - A background session still starting was cleared away by `c` twice in `B`.
  - `tabmancer shortcut` and `startup` broke on a Desktop or Startup folder with non-ASCII letters
    (PowerShell's output read in the wrong code page).
  - Older model ids with a date (`claude-opus-4-20250514`) were read as 1M windows.
  - On Linux, a forked session's replies went to the wrong one of the two; copying the Wrapped card
    there froze the screen for 10 s; and in half-hour time zones the card's hours were 30 minutes out.
  - Hiding a project left its sessions ticked; the footer's "Open N" stood at the first count; the
    card's folder was not picked in Explorer where the path had a space.
  - A part of the dashboard drawn while it faded in could stay blended towards black for good (the
    preview's facts column): every part is drawn again once the fade is over.

## 0.1.3

- **Model and effort where sessions start.** The `n` dialog has Model and Effort rows (left at
  your default, nothing is passed), `tabmancer new` takes `--model` and `--effort`, and a team's
  line takes an effort after its model: `api: endpoints @sonnet @medium`. Claude Code resumes a
  session at your default effort, so tabmancer gives the sessions it opens with an effort their
  id and passes that effort again when it resumes, forks or hands them over. The preview has a
  Model row.
- **Claude Code Wrapped, to post.** The card now says who the week made you (the Conductor,
  the Night Owl, the Early Bird, the Weekend Warrior, the Marathoner, the Comeback Kid, the
  Steady Hand, the Toolsmith, or the Builder), with the number behind it, and what Claude wrote
  in novels' worth. A story card (1080x1920, `f`) adds the files edited, the models, the longest
  session, the top tool and the hours of the day you worked. `p` shares it: X, Bluesky or Threads
  open a new post with the words in it and the card on the clipboard to paste; for Instagram the
  story card is saved and its folder opened. `tabmancer wrapped --story` and `--share`. On the
  wide card the top tool gave its place to what Claude wrote; it is on the story card.
- **Teams of peers.** A team need not have a lead: leave the lead line out of the members box
  (or pick the line-up *two topics*) and each member owns a topic of its own, starts on it in its
  own tab, and tells the others what touches their work. You talk to each; an idle peer waits for
  you. In the list and the team view peers stand side by side on one wire, with what each sent
  and was sent counted on it.
- **Help with the roles.** In the new-team form, `Ctrl+R` has Claude suggest a line-up for the
  goal (each member's part, its own files, a model and an effort, a lead only when one is needed),
  from the project's files and README, in one call on your plan; `Ctrl+G` shows what the member on
  the cursor's line is told, word for word. `[src/api]` after a member's part names its own files,
  and members named review, tests, docs or research get their kind's rules.
- **Worktrees for a team's members.** `Ctrl+O` in the new-team form starts each member but the
  lead in a git worktree of its own (`claude --worktree <team>-<member>`, on the branch
  `worktree-<team>-<member>`), so two members' half-done changes never mix in one checkout; the
  lead merges (for peers, you). Members are still known as the team's in their worktrees, and
  are resumed there.
- **Several topics from `n`.** In the message box `Enter` adds a line and each line is a session of
  its own; with one folder, `Ctrl+L` opens the lines linked, as a team of peers. `Ctrl+S` starts.
  The tabs are titled by their lines. `tabmancer new` takes `--prompt` more than once, and
  `--linked`. The dialog keeps its message box, model, effort and keys on a 120x30 screen however
  many projects there are: the list of folders once pushed them out of sight.
- **A team with a long goal opens.** A member's role now goes to Claude Code in a file of its own
  (`--append-system-prompt-file`), and a first message names the goal on one line, cut short when
  it is long. With a plan of a few pages pasted in as the goal, each tab's command line carried it
  once or twice, six tabs came to 38,000 characters, past Windows' 32,767, and no tab opened. A
  goal keeps its lines now, so a pasted plan stays readable in the roles. Many tabs at once go to
  Windows Terminal in several command lines when one would be too long, and a terminal that will
  not start is said in the dashboard rather than ending it.
- **A `;` inside a member's part stays in it.** `art: drafts first; icons and the splash [assets/]`
  made a second member named after the words after the `;` (Claude's suggested line-ups write
  them too, and so does a lead adding members). A `;` starts another member only when a name
  follows it (`; ui: screens`, `; tests @haiku`). Names may be written in any letters.
- **A member that went into a folder of the project is still the team's.** A transcript keeps the
  folder its session was in last, so a member that had gone into `src/` showed as never started
  and `s` started a fresh one; it is found, and resumed in the project, now.
- **Wrapped under a night sky.** Both cards are drawn on a sky going from deep blue to purple, with
  stars where nothing is written and Bit glowing in the theme's colour; each number is a line of
  its own, with a sign, the number large and in a heavier stroke, and its name in a colour of its
  own. Labels are in small letters now (the pixel font has them, the tails of g, j, p, q and y
  under the line). The `W` window is the card's sky too, with the wide and the story card to pick
  at its top; the share menu matches it, and so does the card in words where no pictures are drawn.
- **`n` and the new-team form, made over.** Each is in framed cards, the one the cursor is in lit
  in the theme's colour, with one line of help for the box in focus instead of many grey ones, and
  its keys always on screen. `n` has two columns: the folders on the left (headings, ✓ for the ones
  ticked, where the highlighted one is under the list, your home as `~`, what the filter found
  lit), and on the right the first message, the model and effort, and every tab that will open.
  A `/` and a `\` are alike in the filter (`desktop/shop` finds `C:\...\Desktop\shop`) and in the
  team's project box, and every word typed must match. The new-team form has the team and its
  line-up on the left, and on the right the team it will open, drawn as the team view draws one
  (the lead on top, the members on their wires, each card with its model and effort), over where
  the members run. A goal written in the form keeps its lines.

## 0.1.2

- **Claude Code Wrapped.** Your last seven days as a card to share, in pixels like Bit: the
  tokens against the week before, the time at work, the sessions, how many worked side by side,
  the ones tabmancer brought back where they left off, the tool called most. On Fridays Bit
  says it is ready; `W` shows it, `s` saves it as a PNG, `c` copies it to paste. Counts only, no
  project names. `tabmancer wrapped` saves it from the command line; `tabmancer wrapped off`
  stops the Friday word.
- **Smoother.** Bit's new poses are drawn about two and a half times faster (front to back, and
  the pixels that cannot be inside a part are skipped), so the dashboard no longer stalls while
  it walks; a turning star draws its own row again, not the whole list; and with a dialog in
  front (the stats, the keys), the clock, the live dot, the stars and Bit behind it no longer
  have the whole screen sent to the terminal again ten times a second: behind a dialog they
  wait, and the clock still ticks.
- **The stats' charts in real pixels.** Where the terminal draws Bit in pixels, the bars by
  day, by project and by tool are drawn in them, of any length and with round ends, and the
  hours of the week are tiles with a gap around each. Scrolled partly out of sight, the part in
  sight is drawn; elsewhere they are the block characters `tabmancer stats` prints.
- **TOKENS TODAY in real pixels.** Where the terminal draws Bit in pixels, the card's chart has
  a place for each of the day's hours, the hours gone by on a floor and the hour now in white.

## 0.1.1

- **A newer tabmancer is told of.** Once a day the dashboard asks PyPI for the latest version
  and, when a newer one is out, shows it beside its name in the top bar and once in a note with
  the command that upgrades it the way you installed it. `tabmancer updates` says where you
  stand; `tabmancer updates off` stops the question.
- **Releases on GitHub.** Each version gets a release with its notes from this changelog: watch
  the repository's releases to hear of them.
- **The token chart in real pixels.** Where the terminal draws Bit in pixels, the sidebar's
  14-day chart is drawn in them too: a bar a day, all as wide, with a gap between them.
- **A tidier dashboard.** Key hints wrap between keys, never inside one, and a team's keys
  always show; the preview's status words hang under themselves, and how long a session ran is a
  line of its own; the footer's keys sit two cells apart where they fit; the column with an open
  session's context is headed Context; a team's row puts each member's sign before its name; the
  stats' bars stand apart.
- **Switch accounts from the dashboard.** `A` (or a click on the account in the top bar) lists the
  Claude accounts you use and opens Claude Code's own sign-in for the one you pick; once it
  lands, the sessions a usage limit stopped on the other account can go on at once.
- **What going on costs, said.** `c` lists the sessions stopped at a limit with how full each
  one's context is and what going on with the ticked ones costs on another account (each
  writes its whole context into the new account's cache), goes on with the ticked ones only,
  or hands them over to fresh sessions, the cheap way on.
- **Signed in again, on at once.** A session stopped at a usage limit in which you sign in with
  another account (`/login`) says so (`◐ signed in again`): `c` continues it now, and one waiting
  for its limit to lift goes on right away. The `/login` used to be taken for how it ended, and the
  limit was forgotten.
- **Fixed.** Clicking Bit again and again no longer lights up its strip (it was taken for text to
  select). Pictures in real pixels take the exact shade around them: Sixel colours were rounded
  down, a shade darker than the sidebar.

## 0.1.0

The first release.

- **The dashboard.** Every recent session from every project: how each closed one ended (done,
  stopped, cut off, unanswered, at a usage limit, connection lost) and what each open one is
  doing (working, waiting for you, needs you). Counters that filter the list (`1` `2` `3`), a
  project sidebar with a 14-day token chart, a preview that says what `Enter` will do, and a
  footer that follows the row you are on.
- **Call sessions back.** After a reboot or a crash, the sessions open at the shutdown are
  ticked; `Enter` opens each in its own tab and folder, and the ones cut off mid-reply carry on
  by themselves. Resume, auto-continue, fork or start fresh, per session (`m`).
- **Past a usage limit.** Sessions stopped at a limit say when it lifts; `c` continues them all
  then, or right away once you have signed in with another account. An open one gets the
  prompt in its own tab.
- **Teams.** Several sessions on one project with an orchestrator, talking through Claude Code's
  own messaging between sessions: one row in the list with each member's state, a team view with
  the conversation as a sequence diagram, members in tabs or in the background, a lead that picks
  its own members if you let it.
- **Crowded sessions.** How full every context is, and `h` to hand the work over to a fresh
  session with a full handover as its first message.
- **Write to a session** (`p`), in a tab or in the background; **background sessions** (`B`);
  **fresh sessions** in several projects at once (`n`); **workspaces**; **rename** (`r`);
  **hide and pin** (`x`, `f`); **search** everything said (`/`).
- **Stats** (`u`): tokens, when you work, tools and files, plan limits with a forecast, and a
  written report of a period.
- **Codex and Antigravity** sessions in the same list, if you turn them on (`,`).
- **Bit in real pixels** where the terminal draws Sixel (Windows Terminal, foot, xterm and
  others): a finer robot with dozens of moves that follow what your sessions do, drawn to the
  terminal's cells and again when the font changes. Elsewhere, in block characters as before.
- **A demo** (`tabmancer --demo`): the dashboard over made-up sessions, to try every key before
  you have sessions of your own. Nothing of yours is read or changed.
- **Windows first**: Windows Terminal tabs, start at login, desktop notifications, a desktop
  shortcut. macOS and Linux: tmux, WezTerm, kitty, iTerm2, Terminal.app, GNOME Terminal and
  Konsole tabs, and their own ways to start at login.
