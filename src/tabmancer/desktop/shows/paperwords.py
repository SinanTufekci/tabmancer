"""What The Weekly Tab says (paper.py draws it). Every sentence is a template with holes for facts, and one whose fact is
not known, or did not happen, is never taken: so nothing is said that is not so. Which of the others it is goes by the
issue: the next one says it in other words, and has other small ads."""

from __future__ import annotations

import re
import string
from dataclasses import dataclass

from ...tokens import human
from ...wrapstory import DAYS, MONTH, MONTHS, Story, clock, dates

TEAL, VIOLET, GOLD, BLUE, ROSE = "#2f8f86", "#7a63c4", "#b98a22", "#3a86c8", "#b8506f"
ADS = 4  # on a page


def s(count: int, what: str) -> str:
    return f"{count:,} {what}{'' if count == 1 else 's'}"


def facts(story: Story) -> dict[str, str]:
    """What is known of it and did happen, as words. A name that is not in here is a sentence that is not said."""
    month = story.period == MONTH
    out = {"period": story.period, "number": f"{story.number}", "title": story.title}
    if story.sessions:
        out["sessions"] = s(story.sessions, "session")
    if story.sessions > 1:
        out["many"] = f"{story.sessions:,}"
    if story.tokens:
        out["tokens"] = human(story.tokens)
        best = story.steps[story.best]
        out["best"], out["best_day"] = human(best.tokens), _when(best.first, month)
        ran = [step for step in story.steps if step.tokens]
        least = min(ran, key=lambda step: step.tokens)
        if len(ran) > 2 and least.tokens < best.tokens / 3:
            out["least"], out["least_day"] = human(least.tokens), _when(least.first, month)
        if not month and (off := len(story.steps) - len(ran)):
            out["off"] = s(off, "day")
        if not month and len(ran) == len(story.steps):
            out["all_days"] = ""
    if story.seconds >= 60:
        out["time"] = clock(story.seconds)
    if story.longest >= 60:
        out["long"] = clock(story.longest)
    if story.at_once > 1:
        out["once"] = f"{story.at_once}"
        if story.at_once_at is not None:
            out["once_at"] = f"{_when(story.at_once_at.date(), month)} at {story.at_once_at:%H:%M}"
    if story.between:
        out["said"] = s(story.between, "message")
        if story.pair is not None and story.pair[2] > 1:
            out["pair"] = f"{story.pair[2]:,}"
    if story.back:
        out["back"], out["them"] = s(story.back, "session"), "it" if story.back == 1 else "them"
        out["after_restart" if story.restart else "opened"] = ""
        if story.back_at is not None:
            out["back_at"] = f"{story.back_at:%H:%M}"
    if story.calls:
        out["calls"] = s(story.calls, "tool call")
    if story.yours:
        out["yours"] = s(story.yours, "message")
    if story.your_words and story.their_words:
        out["your_words"], out["their_words"] = s(story.your_words, "word"), s(story.their_words, "word")
    if story.questions:
        out["questions"] = s(story.questions, "question")
    if story.before and story.tokens:
        grown = story.tokens / story.before
        if grown >= 1.1:
            out["grown"] = f"{round(100 * grown - 100)}% more tokens than" if grown < 3 else f"{grown:,.0f} times the tokens of"
        elif grown <= 0.9:
            out["less"] = f"{min(99, round(100 - 100 * grown))}%"
    if found := re.match(r"(\d+%) of the work", story.why):
        out["share"] = found[1]
    if found := re.match(r"([\d,]+ files?) edited", story.why):
        out["files"] = found[1]
    if not month:
        out["one_weekend"] = ""
        out["first_day"], out["last_day"] = _when(story.first, month), _when(story.last, month)
    if any(past.title == story.title for past in story.album):
        out["again"] = ""
    if len(story.album) > 1 and not month:
        out["issues"] = f"{story.album[0].number} to {story.album[-1].number}"
    return out


def _when(day, month: bool) -> str:
    return f"{day.day} {MONTHS[day.month - 1]}" if month else DAYS[day.weekday()]


def fits(template: str, known: dict[str, str]) -> bool:
    return all(hole is None or hole in known for _, hole, _, _ in string.Formatter().parse(template))


def pick(templates: tuple[str, ...], known: dict[str, str], issue: int) -> str:
    """The one whose turn it is of those that can be said, or nothing."""
    can = [one for one in templates if fits(one, known)]
    return " ".join(can[issue % len(can)].format(**known).split()) if can else ""


# --- the front ------------------------------------------------------------------------------------------------------------

# Under the headline, which is the title the week earned. {after_restart} and the like say nothing: they only have to be so.
DECKS: dict[str, tuple[str, ...]] = {
    "The Comeback Kid": (
        "{after_restart}A restart sent {them} home. {back} came back at {back_at}.",
        "{after_restart}The computer went down, {back} got up again.",
        "{after_restart}Lights out, lights on: {back} back at work.",
        "{after_restart}The restart did not last. Neither did the silence: {back} returned.",
        "{opened}Closed is not over: {back} opened again.",
        "{opened}Second act for {back}.",
        "{opened}The door opened again for {back}."),
    "The Conductor": (
        "{once} sessions played at once, {once_at}.",
        "One baton, {once} sessions, all at the same time.",
        "Full house: {once} at work side by side.",
        "{once} at once, and somebody kept the beat.",
        "The {period}'s largest orchestra had {once} players."),
    "The Go-Between": (
        "{said} went from one session to another.",
        "They talked it over: {said} between sessions.",
        "The post was busy: {said}, none of them yours.",
        "{said} between sessions, and {pair} of them between the same two."),
    "The Marathoner": (
        "One session ran for {long} without a long pause.",
        "{long} in one go, and no chair in sight.",
        "It set off and did not stop: {long}.",
        "Longest run of the {period}: {long}."),
    "The Night Owl": (
        "{share} of the work came after ten at night.",
        "Late shift: {share} of the work after ten at night.",
        "Past ten the {period} woke up: {share} of the work.",
        "Good night? {share} of the work says no."),
    "The Early Bird": (
        "{share} of the work was done before nine.",
        "First light, first token: {share} before nine.",
        "Good morning! {share} of the work before nine.",
        "By nine o'clock {share} of it was over."),
    "The Weekend Warrior": (
        "{share} of the work fell on the weekend.",
        "Saturday, Sunday, {share} of the work.",
        "The weekend was not off: {share} of the work.",
        "{one_weekend}Two days of weekend, {share} of the work."),
    "The Record Breaker": (
        "{tokens} tokens: no week before it had as many.",
        "The old mark is gone. The new one: {tokens} tokens.",
        "Highest so far: {tokens} tokens in seven days.",
        "The bar went up again, to {tokens} tokens."),
    "The Regular": (
        "At work on all seven days.",
        "Seven days, seven times at work.",
        "Not one day was left out.",
        "From {first_day} to {last_day}, not one day without work."),
    "The Quiet One": (
        "{sessions}, {tokens} tokens, and room for more.",
        "Not much to print this {period}, and that is fine.",
        "A {period} to breathe. The press enjoyed it.",
        "Slow news is good news.",
        "Little happened. We printed it large."),
    "The Builder": (
        "{files} edited, and the {period} stands.",
        "Hard hats on: {files} edited.",
        "{best} tokens on {best_day} alone.",
        "Busiest day: {best_day}, with {best} tokens.",
        "Brick by brick to {tokens} tokens."),
    "The Explorer": (
        "{sessions}, and not one file changed.",
        "They looked around and moved nothing.",
        "Eyes only: not one file changed.",
        "Map drawn, land untouched: no file changed."),
}
ANY = ("{sessions}, {tokens} tokens, one front page.", "It took {tokens} tokens to fill this page.",
       "All of the {period} on one sheet.", "The {period} as it went to press.")

KICKERS = {"first": ("OUR FIRST ISSUE",), "again": ("ONCE MORE", "HERE AGAIN", "BACK IN PRINT", "GUESS WHO"),
           "new": ("EXTRA! EXTRA!", "STOP PRESS", "FRONT PAGE NEWS", "NEW IN TOWN", "JUST IN")}
CAPTIONS = {"some": ("{n} of the {period}, a minute later. Photo: Tabmancer", "Hold still, said the photographer. Photo: Tabmancer",
                     "They were asked to look serious. Photo: Tabmancer", "Second try. The first one was all blinks. Photo: Tabmancer"),
            "one": ("The one it is about, a minute later. Photo: Tabmancer", "Not used to the flash. Photo: Tabmancer",
                    "Asked to look serious. Photo: Tabmancer", "Second try. The first one was a blink. Photo: Tabmancer"),
            "none": ("The place itself. Photo: Tabmancer", "Nobody in the picture. Photo: Tabmancer", "A fine view, though. Photo: Tabmancer",
                     "The photographer came alone. Photo: Tabmancer")}
FIGURES = ("IN FIGURES", "BY NUMBERS", "THE COUNT", "IT ADDS UP")
SKIES = ("THE WEATHER", "SUN AND RAIN", "THE SKY REPORT", "RAIN OR SHINE")
SKIES_SAY = ("by how much ran each {step}", "the more tokens, the more rain", "storms where the tokens fell",
             "umbrellas for the busy {step}s")
CRIES = (("HOT OFF", "THE PRESS"), ("READ ALL", "ABOUT IT"), ("PAPER!", "GET A PAPER!"), ("STILL WARM,", "STILL WET"))


# --- the small ads --------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Ad:
    name: str
    tint: str
    picture: str  # paper.py draws it
    says: tuple[str, ...]
    of: tuple[str, ...] = ()  # the titles that tell the same: it is left out beside them


# Every fourth of them comes in the same week of four (ads_of): GARDEN and DIET are never both so.
SMALL = (
    Ad("FOUND", TEAL, "home", ("{after_restart}{back}, after a restart. Home again.", "{after_restart}{back}, a little dizzy from a restart.",
                              "{after_restart}Lost in a restart, found again: {back}.", "{opened}{back}, opened again. Good as new.",
                              "{opened}Behind a closed door: {back}.", "{opened}{back}, still warm when opened again."), ("The Comeback Kid",)),
    Ad("CHATTY", VIOLET, "talk", ("Two sessions, {pair} messages. Do they ever stop?", "{pair} messages between the same two. Old friends?",
                                 "Pen friends: {pair} messages, back and forth.")),
    Ad("WANTED", GOLD, "storm", ("A quiet day. {best_day} had {best} tokens.", "Umbrella, large. {best_day} brought {best} tokens.",
                                "Rest, after {best} tokens on {best_day}.")),
    Ad("MARATHON", BLUE, "run", ("{long} without a long pause. Asks for a chair.", "One session, {long} in one go. Shoes for sale.",
                                "Ran for {long}. Would do it again."), ("The Marathoner",)),
    Ad("TOOLS", ROSE, "hammer", ("{calls}, one careful owner.", "Used for {calls}. Still sharp.", "{calls} this {period}. Handle a bit warm.")),
    Ad("LESSONS", TEAL, "ask", ("You answered {questions}. Pupils say thanks.", "{questions} from sessions, answered by you.",
                               "Teacher found: {questions} answered.")),
    Ad("MUSIC", BLUE, "band", ("Band of {once} seeks a drummer. Last played {once_at}.", "{once} at work at once. Neighbours say sorry.",
                              "{once} players, one stage, no rehearsal."), ("The Conductor",)),
    Ad("LOST", BLUE, "sun", ("The rest of {least_day}. It had only {least} tokens.", "One busy day. {least_day} had just {least} tokens.",
                            "Whoever finds {least_day}'s other tokens may keep them.")),
    Ad("BOOKS", GOLD, "books", ("{their_words} from them, {your_words} from you. Shelf wanted.", "{their_words} to read. Glasses not included.",
                               "Complete works: {their_words}. Heavy.")),
    Ad("GARDEN", TEAL, "plant", ("{grown} the {period} before. No fertiliser.", "It grew: {grown} the {period} before.",
                                "Pot too small. {grown} the {period} before."), ("The Record Breaker",)),
    Ad("LETTERS", GOLD, "letter", ("{yours} from you this {period}. Do write again.", "Dear editor: {yours}. Yours, you.",
                                  "{yours} came from you. The rest was us.")),
    Ad("FOR SALE", VIOLET, "issues", ("Issues {issues}, one owner. Smell of ink.", "Issues {issues}. Will not be printed again.",
                                     "Whole set, issues {issues}. To good home.")),
    Ad("TO LET", VIOLET, "night", ("{off} with nobody in. Quiet, sunny, free.", "{off} without a token. Move in any time.",
                                  "Vacant: {off} of this week.")),
    Ad("DIET", ROSE, "scale", ("{less} fewer tokens than the {period} before. Feels lighter.", "Lost {less} since last {period}. Ask me how.",
                              "{less} fewer tokens. Same smile."), ("The Quiet One",)),
    Ad("WORK", ROSE, "bit", ("Small white robot, can wave. Ask for Tabmancer.", "Paper boy, own feet, very cheerful. Ask for Tabmancer.",
                            "Will carry anything lighter than a planet. Ask for Tabmancer.", "Knows every tab by face. Ask for Tabmancer.")),
    Ad("PUZZLE", TEAL, "cross", ("Three letters: sold you this paper.", "Six letters: what it all runs on.", "Three letters: many of them make a window.",
                                "Nine letters: opens them all again.")),
    Ad("TOMORROW", BLUE, "outlook", ("Tokens, with sunny spells.", "Mostly dry. Some tokens towards evening.", "Bright, with a chance of news.",
                                    "Mild. Bring a session.")),
)
FUN = SMALL[-3:]  # these can always be printed


# --- an issue ---------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Words:
    issue: int  # counts the weeks: what it says and how it is laid out go by it
    name: str
    number: str
    dates: str
    price: str
    kicker: str
    headline: str
    deck: str
    caption: str
    figures: str
    rows: tuple[tuple[str, str, str], ...]  # a number large, and what it is of in one line or two
    sky: str
    sky_says: str
    ads: tuple[tuple[Ad, str], ...]
    cry: tuple[str, str]


def issue_of(story: Story) -> int:
    return story.last.toordinal() // 7 + (2 if story.period == MONTH else 0)


def ads_of(known: dict[str, str], title: str, issue: int) -> tuple[tuple[Ad, str], ...]:
    """Three that tell something of the period and one for fun. Every ad has its week of four, so that what is not known
    in one week moves no ad into the next; where its own are too few, those of two weeks on help out, then
    the ones for fun."""
    def can(ad: Ad) -> bool:
        return title not in ad.of and any(fits(one, known) for one in ad.says)

    def week(off: int) -> list[Ad]:
        return [ad for k, ad in enumerate(SMALL) if k % 4 == (issue + off) % 4 and ad not in FUN and can(ad)]

    ads = [*((ad, issue // 4) for ad in week(0)), *((ad, (issue + 2) // 4 + 1) for ad in week(2))][:ADS - 1]
    ads += [(FUN[(issue + k) % len(FUN)], issue) for k in range(min(len(FUN), ADS - len(ads)))]
    ads += [(ad, issue // 4) for ad in (*week(1), *week(3))][:ADS - len(ads)]
    return tuple((ad, pick(ad.says, known, nth)) for ad, nth in ads)


def rows_of(story: Story, known: dict[str, str]) -> tuple[tuple[str, str, str], ...]:
    rows = []
    if "tokens" in known:
        first, second = known.get("grown", "").split(" tokens")[0], f"the {story.period} before"
        if "grown" not in known:
            words = (f"tokens, {known['less']} fewer", f"than {second}") if "less" in known else \
                ("tokens, much as", second) if story.before else ("tokens", "")
        elif first.endswith("more"):
            words = f"tokens, {first}", f"than {second}"
        else:
            words = "tokens, " + first.removesuffix(" the"), f"those of {second}"
        rows.append((known["tokens"], *words))
    if "time" in known:
        rows.append((known["time"], "at work", ""))
    if story.sessions:
        rows.append((f"{story.sessions:,}", "session" if story.sessions == 1 else "sessions," if "once" in known else "sessions",
                     f"{known['once']} of them at once" if "once" in known else ""))
    if "said" in known:
        rows.append((f"{story.between:,}", known["said"].split()[-1], "between them"))
    elif "calls" in known:
        rows.append((f"{story.calls:,}", known["calls"].split(" ", 1)[1], ""))
    if len(rows) < 4 and "yours" in known:
        rows.append((f"{story.yours:,}", known["yours"].split()[-1], "from you"))
    return tuple(rows[:4])


def words_of(story: Story, shown: int) -> Words:
    """shown: how many stand in the photo."""
    known, issue, month = facts(story), issue_of(story), story.period == MONTH
    first = not story.album and story.number <= 1 and not month
    kind = "first" if first else "again" if "again" in known else "new"
    caption = CAPTIONS["none" if not shown else "one" if shown == 1 else "some"]
    counted = {**known, "step": "week" if month else "day", "n": ("Two", "Three", "Four")[min(shown, 4) - 2]}
    title = pick(DECKS.get(story.title, ()), known, issue) or (f"{story.why}." if story.why else pick(ANY, known, issue))
    return Words(issue, "THE MONTHLY TAB" if month else "THE WEEKLY TAB", "Four weeks in one" if month else f"No. {story.number}", dates(story),
                 f"Price: {known['tokens']} tokens" if "tokens" in known else "Price: one smile", KICKERS[kind][issue % len(KICKERS[kind])],
                 story.title.upper(), title, pick(caption, counted, issue), FIGURES[issue % len(FIGURES)], rows_of(story, known),
                 SKIES[issue % len(SKIES)], pick(SKIES_SAY, counted, issue + issue // 4), ads_of(known, story.title, issue), CRIES[issue % len(CRIES)])
