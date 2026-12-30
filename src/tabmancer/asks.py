"""What a session's reply wants of you, read from its words alone, in English and Turkish.

wanted(): the last reply of a turn that asks you for something ("Shall I open a pull request?", "I need the API key to
go on."), in its own words. A note is made of it, so a wrong one is worse than none: what is only polite ("Anything
else?"), what the reply answers itself, code, tables and what somebody else said are none.

left(): the lines a session wrote for you on purpose while it works on (TOLD is how it is told of them)."""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass

from .messagekind import fold

VERY_LONG = 20_000  # letters: of a longer reply only the start and the end are looked at
FENCE = re.compile(r"\s*(?:```|~~~)")
NO_PROSE = re.compile(r"\s*(?:\||#{1,6}\s|(?:[-*_]\s*){3,}$|:?-{2,}:?\s*\|)")  # a table's row, a heading, a rule
ITEM = re.compile(r"\s*(?:[-*+•]|\d{1,3}[.)])\s+")
MARKUP = re.compile(r"!?\[([^\[\]\n]{0,200})\]\([^)\s]{0,500}\)|(?<!\w)[*_]{1,3}(?=\S)|(?<=\S)[*_]{1,3}(?!\w)|[`]+|\*\*")
SENTENCE_END = re.compile(r"""(?<=[.!?…])(?:["”’')\]]{0,2})\s+(?=["“‘'(\[]?[^\Wa-z_])""")


@dataclass
class Part:
    """A paragraph or an item of a list."""

    words: str
    listed: bool = False
    quoted: bool = False  # behind a >

    @property
    def sentences(self) -> list[str]:
        return [one for one in SENTENCE_END.split(" ".join(MARKUP.sub(lambda m: m[1] or "", self.words).split())) if one]


def parts(reply: str) -> list[Part]:
    """What a reply says: without its code, tables, headings and rules."""
    if len(reply) > VERY_LONG:
        reply = f"{reply[:VERY_LONG // 2]}\n\n{reply[-VERY_LONG // 2:]}"
    out: list[Part] = []
    fenced, going_on = False, False
    for line in reply.splitlines():
        if FENCE.match(line):
            fenced, going_on = not fenced, False
        elif fenced or not line.strip() or NO_PROSE.match(line):
            going_on = False
        elif item := ITEM.match(line):
            out.append(Part(line[item.end():], listed=True))
            going_on = True
        elif going_on:
            out[-1].words += f" {line.strip()}"
        else:
            out.append(Part(line.lstrip(" >"), quoted=line.lstrip().startswith(">")))
            going_on = True
    return out


# --- what it asks ------------------------------------------------------------------------------------------

QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”|«[^»]*»|(?<!\w)'[^']*'(?!\w)")
ENDS_ASKING = re.compile(r"\?[)\]\"'”’*]*$")
# (the patterns look at folded words: small letters, none of Turkish's marks)
POLITE = re.compile(  # said to be kind, or offered: nothing waits for it
    r"\b(?:anything|something|what) else\b|\b(?:any|more|other|further) (?:other )?questions?\b|\bmake sense\b|\bsound good\b(?!.* or )"
    r"|\b(?:want|like) (?:me to )?(?:(?:to )?(?:know|hear|see) more|(?:more|further) (?:detail|info)\w*)"
    r"|\b(?:want|like) (?:me to |a |an |some )?(?:explain|elaborat\w+|go (?:deeper|into)|walk (?:you )?through|expand|clarif\w+|summari\w+|break (?:it|this) down|dig)"
    r"|\bhow (?:can|may|else can) i help\b|\bcan i help\b|\bready (?:to (?:go|start|dive)|for more)\b"
    r"|\bbaska (?:bir )?(?:sey|soru\w*|iste\w*|konu\w*|ne)\b|\byardimci ol(?:abil|ay|mami)\w*|\bnasil yardim"
    r"|\b(?:daha )?(?:ayrintili|detayli|detaylandir\w*|ayrintilandir\w*) (?:bir )?(?:anlat|acikla|bilgi)\w*|\bdetaylandir\w+ mi\b"
    r"|\b(?:anlatayim|aciklayayim|ozetleyeyim) mi\b|\bsorun var mi\b|\bsorulariniz? var mi\b|\banlasildi mi\b")
TO_YOU = re.compile(  # a question for you to decide or answer, wherever in the reply it stands
    r"^(?:\W|\w+[,:] |(?:so|and|or|now|then|also|one|two|quick|last|next|open|first|second) (?:question[:,]? |thing[:,]? )?)*"
    r"(?:(?:shall|should|may|can|could) (?:i|we)\b|ok(?:ay)? (?:to|if|with)\b|is (?:it|this|that) (?:ok|okay|fine|alright|all right)\b"
    r"|(?:do|would|did|are|have|can|could|will) you\b|want me to\b)"
    r"|\b(?:or )?(?:shall|should) (?:i|we)\b|\b(?:do|would|did) you (?:want|like|prefer|mean|agree|approve)\b"
    r"|\w[ae]?y?[aeiu][yl]?im mi\b|\b\w+[ae]l?[yl]?im mi\b|\b(?:mi|mu)s[iu]n(?:[iu]z)?\b|\b\w+s[iu]n(?:lar)? m[iu]\b"
    r"|\bm[iu] \w+(?:s[iu]n|l[iu]m)\b|\w[dt][iu]n(?:[iu]z)? m[iu]\b"
    r"|\bister m[iu]s\w+|\bistersin\w*|\bhangisi\w*|\bne dersin\w*|\btercih\w*|\bolur mu\b|\buygun mu\b|\bonay\w* (?:var mi|veriyor)")
WHICH = re.compile(  # ...and one that a text also puts to its reader, to answer it: only where nothing follows it
    r"^(?:\W|\w+[,:] |(?:so|and|or|now|then|also|one|two|quick|last|next|open|first|second) (?:question[:,]? |thing[:,]? )?)*"
    r"(?:which (?:one|of|\w+)\b.*\b(?:you|i|we)\b|(?:what|how|where|when) (?:\w+ ){0,3}(?:do|would|should|shall) (?:you|i|we)\b)")
ANSWER = re.compile(r"^\W*(?:yes|no|nope|not|never|evet|hayir|yok)\b(?! (?:der\w+|ise|means)\b)")  # what the next sentence begins with when it answers itself
TELLING = re.compile(r"\b(?:ask(?:s|ed|ing)|sa(?:ys|id)|wr(?:ites|ote)|sormus(?!tum)\w*|sord\w+|soruyor\w*|dedi\w*|diyor\w*)\b[^?]*:")  # somebody's question
OFFERED = re.compile(  # what the list after it holds is not asked now: it could be done, or it was written somewhere
    r"^(?:\w+ ){0,3}?(?:added|wrote|covers?|answers?|explains?|includes?|lists?|ekledim|eklendi|yazdim|yanitliyor|anlatiyor)\b|\bif you(?:'d| would)? (?:want|like|wish)\b|\b(?:ister|diler)sen(?:iz)?\b")
WHY = re.compile(r"^(?:\W|and |so |but |peki |ama )*(?:why|how come|what (?:happened|changed|was|is|are|does|did|went)|who|neden|niye|niçin|nicin|ne oldu|ne degisti|nedir|bu ne)\b")
NEEDED = re.compile(  # no question, and yet it waits for you
    r"\bi(?:'ll| will)?(?: still| only| just| also)? need (?:you to|your|the|an?|one|two|access|from you)\b.*?\b(?:to (?:go|continue|proceed|finish|start|run(?! before| after| first)|test|publish|push|deploy|move)|before (?:i(?!'m| am)|we|going)|from you|so (?:that )?i can)\b"
    r"|\bi(?:'ll| will)?(?: still| only| just| also)? need (?:you to|your|from you)\b"
    r"|\b(?:needs?|requires?|awaits?|wait(?:s|ing)? (?:for|on)) your (?:\w+ )?(?:ok|okay|answer|approval|decision|confirmation|input|go(?:-ahead)?|yes|call|choice|review|sign-?in|login|password|signature|permission|reply|word)\b(?= (?:on|to|for|before|about|first|and|here)\b|\W*$|[.,;:!)])"
    r"|\bi(?:'ll| will| can)\b.*\b(?:once|after|as soon as|when) you (?:confirm|approve|decide|choose|pick|reply|answer|sign in|log in|say (?:so|yes|go))\b"
    r"|^(?:once|after|as soon as|when) you (?:confirm|approve|decide|choose|pick|reply|answer|sign in|log in|say (?:so|yes|go))\b.*\bi(?:'ll| will| can(?! see))\b"
    r"|\byou(?:'ll| will)? need to\b.*\b(?:then|so) i can\b|\bplease run\b.*\b(?:tell|send|paste|show|share)\b|\bsay the word\b"
    r"|^(?:(?:then|and|so) )?tell me (?:when|if)\b|\b(?:open|left|waiting) (?:on|at) your (?:side|end)\b|^your (?:turn|call)\b|\bis your call\b|\bi(?:'d| would) like your (?:ok|okay|approval|decision|answer|go-ahead)\b"
    r"|^to (?!be\b)[^,.]{3,80},? i(?:'ll)? need (?!to\b)(?!.*\bso i\b)|^(?:pick|choose) (?:one|which)\b"
    r"|\bplease (?:give me|confirm|choose|pick|decide|approve|send|provide|paste|share|reply|answer|sign in|log in|tell me|let me know (?:which|whether|if you (?:want|prefer|agree)|how you|what you))\b"
    r"|^(?:tell me|let me know) (?:which|whether|if i should|how you|what you (?:want|prefer|decide))\b"
    r"|\bi (?:can't|cannot|can not) (?:go on|continue|proceed|finish|do (?:it|this|that)) (?:without|until|before)\b"
    r"|\b(?:karar|cevab|yanit|onay|secim|donus)[iu]n[iu]z[iu]\w* (?:\w+ )?(?:bekliyor\w*|gerekiyor|gerek|lazim)\b|\b(?:onayi|girisi|izni|imza|sifre|parola)n(?:[iu]z)? (?:gerekiyor|gerek|lazim)\b"
    r"|\byour (?:\w+ )?(?:ok|approval|decision|sign-?in|login|password|signature|permission) (?:is|are) (?:still )?(?:needed|required|missing)\b"
    r"|\bonay verirsen(?:iz)?\b|\b\w+m[ae]m icin\b.*\b(?:lazim|gerekiyor|gerek)\b|\b(?:senin|sizin) \w+m[ae]n(?:iz)? (?:lazim|gerekiyor|gerek)\b"
    r"|\b(?:kararini|cevabini|yanitini|onayini|secimini|donusunu) bekliyorum\b"
    r"|\b(?:senden|sizden) (?:\w+ ){0,5}(?:gerekiyor|gerek|lazim|bekliyorum)\b|\bbana (?:\w+ ){0,6}(?:gerekiyor|gerek|lazim)\b"
    r"|\blutfen (?:\w+ ){0,8}(?:sec|onayla|soyle|yaz|gonder|paylas|yapistir|bildir|ver|giris yap|cevapla|yanitla)(?:in|iniz|un|unuz|yin|yiniz)?\b")
NOT_NEEDED = re.compile(
    r"'n?[iu]n (?:\S+ )?(?:karar|cevab|yanit|onay|secim|donus)[iu]n[iu]\b|\bwill be waiting\b"
    r"|\b(?!senin\b|sizin\b|icin\b|soru)\w{2,}[iu]n (?:kararini|cevabini|yanitini|onayini|secimini|donusunu) bekliyorum\b|"
    r"\b(?:no need|don't need|doesn't need|do not need|does not need|didn't need|needn't|no longer|nothing (?:is )?(?:needed|waiting|to do))\b"
    r"|\bif you(?:'d| would)? (?:want|like|wish|prefer|need|ever)\b|\bfeel free\b|\bany(?:thing|time)\b"
    r"|\bgerek (?:yok|kalmadi|kalmaz|olmadi)\b|\bgerekmiyor\b|\bgerekmez\b|\bbeklemi?yor (?:degil)\b|\bister(?:sen|seniz)\b|\bdilersen\w*\b|\bihtiyac\w* (?:yok|kalmadi)\b")


LACKING = re.compile(  # "These need information from me": said of what stands in the sentence before it
    r"\b(?:bilgi|karar|onay|yanit|cev[ab]b|liste|dosya|anahtar|sifre|adres|izn|erisim)\w*(?: \w+)? ihtiyacim var\b")
_KEY = r"(?:keys?|tokens?|passwords?|credentials?|secrets?|logins?|certificates?|licen[cs]es?)"
MISSING = re.compile(  # it went on without something only you have, or leaves you a step: said as an open point, not asked
    rf"\bi (?:still )?(?:don't|do not) (?:yet )?have (?:the|your|an?|its)?\b(?: \S+){{0,5}}? ?\b(?:{_KEY}|address|url|link|files?|access|permission|account|city|region|domain|username|logo)\b"
    rf"|\b{_KEY} (?:is|are) (?:still )?missing\b(?! (?:a|an|from|in)\b)"
    r"|\byou(?:'ll| will)?(?: still)? (?:need|have) to (?:set|add|provide|give|create|enter|fill in|sign in|log in|accept|unlock|enable|approve|put|paste|supply|choose|upload|replace)\b"
    r"|\b(?:bende|elimde) (?:hala |henuz )?yok\b|\b(?!bil|gor|anla)\w{2,}m[ae]n(?:iz)? (?:gerekiyor|lazim)\b")
IN_CASE = re.compile(  # what would have to be done, or each time
    r"\b(?:if|unless|when(?:ever)?|in case|eger|ise|every|each|her|to do (?:that|so|this))\b|\b\w+(?:[aeiu]r|[ae]c[ae]k)s[ae](?:n|niz|k|lar|ler)?\b|\byetki\w* bende\b")
OPEN_POINTS = 8  # paragraphs and items from the reply's end where such a point counts


SHORT = 5  # words: "Shall I?" says nothing by itself; one below this has the sentence before it along
BEFORE = 160  # letters of that, at most


def _whole(asked: str, before: str) -> str:
    return f"{before} {asked}" if before and len(before) <= BEFORE and len(re.findall(r"\w+", asked)) < SHORT else asked


def wanted(reply: str) -> str:
    """What a finished reply asks you for, in its own words, one line for each ask; "" when it asks nothing, or it is not
    sure. One that left you a note of what it needs asks no more than that."""
    notes = left(reply)
    if any(kind == NEEDS for kind, _ in notes):
        return ""
    said = [part for part in parts(reply) if part.sentences and not (notes and _LINE.match(part.words))]
    out: list[str] = []
    offered = False  # the list being read is of what it could do
    for n, part in enumerate(said):
        sentences = part.sentences
        if not part.listed:
            offered = sentences[-1].endswith(":") and bool(OFFERED.search(fold(sentences[-1])))
        if part.quoted or part.listed and offered:
            continue
        for k, sentence in enumerate(sentences):
            plain = fold(QUOTED.sub("x", sentence))
            if POLITE.search(plain) or TELLING.search(plain):
                continue
            if ENDS_ASKING.search(QUOTED.sub("x", sentence).rstrip()):
                last = k == len(sentences) - 1
                if not last and ANSWER.search(fold(sentences[k + 1])):
                    continue
                if WHY.search(plain) and not (last and n == len(said) - 1):
                    continue  # it goes on to say why
                if TO_YOU.search(plain) or last and (n == len(said) - 1 or WHICH.search(plain)):
                    before = sentences[k - 1] if k else said[n - 1].sentences[-1] if n and not part.listed else ""
                    out.append(_whole(sentence, before if before not in out else ""))
            elif LACKING.search(plain) and not NOT_NEEDED.search(plain):
                out.append(" ".join([*sentences[max(0, k - 1):k], sentence]))
            elif not NOT_NEEDED.search(plain) and (NEEDED.search(plain) or (
                    n >= len(said) - OPEN_POINTS and MISSING.search(plain) and not IN_CASE.search(plain))):
                out.append(sentence)
                if sentence.endswith(":") and k == len(sentences) - 1:  # what follows says what
                    for one in itertools.takewhile(lambda one: one.listed, said[n + 1:]):
                        out.append(one.sentences[0])
    return "\n".join(dict.fromkeys(out))


# --- what it leaves on purpose -----------------------------------------------------------------------------

NEEDS, TELLS = "needs", "tells"
MARK = f"[inbox {NEEDS}]"  # in TOLD, however it is worded: a prompt with it told its session
TOLD = (  # to a session tabmancer opens; its members have it in their role. No quotes, no semicolon: a role may stand on a command line
    "When the user has a choice to make and the work can go on, do what you recommend and put it on a list. Ask it all at once "
    "when they ask for it, or when the work ends. Only when the work stands still without them, or before a step that cannot be undone, "
    f"write one line in your reply that begins with {MARK} and names all you need: they may be in another tab. "
    "Harm if they wait goes the same way, with [inbox tells]. Each line makes sense by itself. No note for progress, or for what you end your turn by asking.")
TOLD_MEMBER = (  # instead, to a member that has a lead: its name goes in
    "What only the user can give or decide goes to {lead}, who asks them: send it there with what you recommend, and go on with that where "
    "you can. Write no [inbox needs] line yourself. Only harm if the user waits goes in a line of your reply that begins with [inbox tells] "
    "and makes sense by itself.")
TOLD_BEFORE = (  # by 0.9.1, word for word: a session with a warm cache is told it again (inbox.may_tell)
    "When the work lacks something only the user can give (a key, a file, a choice) and you go on without it, write a line "
    "in your reply right then that begins with [inbox needs]: they may be in another tab. Example: [inbox needs] Which city "
    "is the office in? Until I know, it is a setting. Harm that comes if they wait goes the same way, with [inbox tells]. "
    "Each line must make sense by itself. No note for a question you end your turn with, for progress, or for what a "
    "question tool asks.")
_LINE = re.compile(r"\s{0,8}(?:[-*+•]\s+)?[*_]{0,3}\[inbox (needs|tells)\][*_]{0,3}\s*:?\s*[*_]{0,3}(.*)", re.IGNORECASE)


def left(reply: str) -> list[tuple[str, str]]:
    """(kind, words) of each note in a reply: from its line to the end of the paragraph. None of what stands in code or
    in a quote, which only speaks of them."""
    return _apart(reply)[0]


def rest(reply: str) -> str:
    """The reply without the notes in it, for what is shown and sent of it elsewhere: they are for you alone."""
    return _apart(reply)[1]


def _apart(reply: str) -> tuple[list[tuple[str, str]], str]:
    if "[inbox " not in reply.lower():
        return [], reply
    out: list[tuple[str, str]] = []
    others: list[str] = []
    fenced, going_on, listing, shut = False, False, False, False  # shut: a line of settled() was left out; listing: a note ended with a colon, and takes the items after it
    for line in reply.splitlines():
        if FENCE.match(line):
            fenced, going_on, listing = not fenced, False, False
        elif listing and not fenced and not line.strip():
            going_on = False  # an item may still follow, a paragraph is no part of it
        elif fenced or not line.strip():
            going_on = False
        elif _SETTLED.match(line):
            going_on, listing, shut = False, False, True
            continue
        elif found := _LINE.match(line):
            out.append((found[1].lower(), found[2]))
            going_on, listing = True, found[2].rstrip(" *_").endswith(":")
            continue
        elif listing and (item := ITEM.match(line)):
            words = out[-1][1].rstrip()
            out[-1] = (out[-1][0], f"{words}{' ' if words.endswith(':') else ' · '}{line[item.end():].strip()}")
            continue
        elif going_on and not (ITEM.match(line) or NO_PROSE.match(line)):
            out[-1] = (out[-1][0], f"{out[-1][1]} {line.strip()}")
            listing = line.rstrip(" *_").endswith(":")
            continue
        else:
            going_on, listing = False, False
        others.append(line)
    said = ((kind, " ".join(MARKUP.sub(lambda m: m[1] or "", words).split())) for kind, words in out)
    notes = [(kind, words) for kind, words in said if len(re.findall(r"\w+", words)) > 1]  # "[inbox needs] ...": how it is written
    return notes, re.sub(r"\n{3,}", "\n\n", "\n".join(others)).strip() if out or shut else reply


def same_matter(one: str, other: str) -> bool:
    """Whether two notes of one session speak of the same thing: two words in common, by their beginnings."""
    one_has, other_has = ({word[:4] for word in re.findall(r"\w{4,}", fold(words))} for words in (one, other))
    return len((one_has & other_has) - _COMMON) > 1


_COMMON = {word[:4] for word in re.findall(r"\w+", (
    "that this with from have what which when would should could your before until then they them there these need needs want "
    "please shall will know without icin gerekiyor lazim daha once sonra kadar olarak bunu bunun hangi hangisi istersin yeni"))}
# How what the inbox's own buttons send begins (inbox.Press): tabmancer's words with the notes' in them, never taken for
# yours. Its id stands in it, and in the line that says which of its notes are settled.
FROM_INBOX = "[from tabmancer's inbox"
PRESS = re.compile(re.escape(FROM_INBOX) + r" ([0-9a-f]{4,12})\]")
_SETTLED = re.compile(r"\s{0,8}(?:[-*+•>]\s+)?[*_`]{0,3}\[inbox settled(?:\s+#?([0-9a-f]{4,12}))?\][*_`]{0,3}\s*:?\s*[*_`]{0,3}(.*)", re.IGNORECASE)
_NUMBERS = re.compile(r"#?\d{1,3}(?:\s*(?:,\s*and|,|;|&|and|ve|-|–)\s*#?\d{1,3})*", re.IGNORECASE)
_YOURS = re.compile(  # a step only you may take, or that cannot be taken back (folded words)
    r"\b(?:releas|publish|deploy|push|merg|delet|remov|eras|wip(?:e|ing)|overwrit|drop (?:the )?(?:table|database)|pay|paid|buy|bought|purchas|spend|price|cost|invoic|refund"
    r"|yayinl|yayimla|surum\w* cik|gonder|sil(?:in|me|ey|ec|er|di|sin)|kaldir|ode(?:me|yel|n)|satin al|ucret|harca)"
    r"|\b(?:sign(?:ing)?[ -]?(?:in|up)|log(?:ging)?[ -]?in|passwords?|passphrase|tokens?|(?:api|secret|license|test|access) keys?|credentials?|2fa|captcha"
    r"|giris yap|oturum ac|sifre|parola|anahtar|hesab|telefon|phone|irreversible|cannot be undone|can't be undone|geri alinamaz)")


def yours_alone(words: str) -> bool:
    """Whether a note speaks of something no session may settle for you: a release or anything sent out, deleting, money, a
    key or a sign-in. Rather once too often."""
    return bool(steps_of_yours(words))


def steps_of_yours(words: str) -> set[str]:
    """...and which, by their beginnings."""
    return {found[0] for found in _YOURS.finditer(fold(words))}


def settled(reply: str) -> list[tuple[str, frozenset[int]]]:
    """(the message's id or "", the numbers of its notes) of each line that says which are settled; none in code."""
    if "[inbox settled" not in reply.lower():
        return []
    out, fenced = [], False
    for line in reply.splitlines():
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced and (found := _SETTLED.match(line)):
            numbers: set[int] = set()
            if listed := _NUMBERS.match(found[2]):
                for first, last in re.findall(r"(\d+)(?:\s*[-–]\s*#?(\d+))?", listed[0]):
                    numbers.update(range(int(first), int(last or first) + 1))
            out.append(((found[1] or "").lower(), frozenset(numbers)))
    return out


Row = list  # [key, at (epoch seconds), kind, words, left]: a list, as sessions are kept in JSON
ROWS = 24  # of a session, the last ones
ANSWER_MOST = 1_000  # letters kept of what you answered


def rows(key: str, at: float, reply: str) -> list[Row]:
    """The notes left in a reply. key: the reply's own, no other in the world has it."""
    return [[f"{key}#{n}", at, kind, words, True] for n, (kind, words) in enumerate(left(reply))]


def said_rows(key: str, at: float, words: str, before: str = "") -> list[Row]:
    """What came in as a prompt: your own words ("typed"; "replied" where the turn before ended with asking you something else
    than a note, before being its words), or "heard": a message of the inbox's buttons, its id."""
    if FROM_INBOX in words:
        return [[key, at, "heard", one] for one in PRESS.findall(words)]
    return [[key, at, "replied" if before and wanted(before) else "typed", words[:ANSWER_MOST]]]


def answer_rows(key: str, at: float, asked: list[str], answers: object, result: str = "") -> list[Row]:
    """A question dialog that was answered: one row a question, its words and the answer picked. asked: its questions, each
    its heading and its text. answers: {question: answer}; not known, the tool's result tells of them all in one."""
    if isinstance(answers, dict) and answers:
        whole = {one.partition("\n")[2]: one for one in asked}
        return [[f"{key}#{n}", at, "dialog", f"{whole.get(question, question)}\n{answer}"[:ANSWER_MOST]]
                for n, (question, answer) in enumerate(answers.items())]
    return [[key, at, "dialog", "\n".join([*asked, result])[:ANSWER_MOST]]] if result.strip() else []


_TURNED_DOWN = re.compile(r"\b(?:cancel|den(?:y|ied)|reject|dismiss|declin|skip|abort|timed out|no answer)", re.IGNORECASE)


def result_rows(key: str, at: float, asked: list[str], result: str) -> list[Row]:
    """answer_rows() for a CLI that does not say apart what was picked: none where it sounds turned down."""
    return [] if _TURNED_DOWN.search(result[:200]) else answer_rows(key, at, asked, None, result)


def settled_rows(key: str, at: float, reply: str) -> list[Row]:
    return [[f"{key}#{n}", at, "settled", f"{press} {','.join(map(str, sorted(numbers)))}"] for n, (press, numbers) in enumerate(settled(reply))]


def last_row(key: str, at: float, reply: str) -> list[Row]:
    """...and what the reply a turn ended with asks."""
    words = wanted(reply)
    return [[key, at, NEEDS, words, False]] if words else []
