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
    "When you see that the work lacks something only the user can give (a key, an address, a choice, a file), do not keep "
    "it for the end: they may be in another tab and not see this one. Right then write a line in your reply that begins "
    "with [inbox needs], and work on with what you have. Example: [inbox needs] Which city is the office in? Until I know, "
    "it is a setting. What they should know at once goes the same way, with [inbox tells]. Not for progress, and not for "
    "what a question tool asks.")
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
    fenced, going_on = False, False
    for line in reply.splitlines():
        if FENCE.match(line):
            fenced, going_on = not fenced, False
        elif fenced or not line.strip():
            going_on = False
        elif found := _LINE.match(line):
            out.append((found[1].lower(), found[2]))
            going_on = True
            continue
        elif going_on and not (ITEM.match(line) or NO_PROSE.match(line)):
            out[-1] = (out[-1][0], f"{out[-1][1]} {line.strip()}")
            continue
        else:
            going_on = False
        others.append(line)
    said = ((kind, " ".join(MARKUP.sub(lambda m: m[1] or "", words).split())) for kind, words in out)
    notes = [(kind, words) for kind, words in said if len(re.findall(r"\w+", words)) > 1]  # "[inbox needs] ...": how it is written
    return notes, re.sub(r"\n{3,}", "\n\n", "\n".join(others)).strip() if out else reply


def same_matter(one: str, other: str) -> bool:
    """Whether two notes of one session speak of the same thing: two words in common, by their beginnings."""
    one_has, other_has = ({word[:4] for word in re.findall(r"\w{4,}", fold(words))} for words in (one, other))
    return len((one_has & other_has) - _COMMON) > 1


_COMMON = {word[:4] for word in re.findall(r"\w+", (
    "that this with from have what which when would should could your before until then they them there these need needs want "
    "please shall will know without icin gerekiyor lazim daha once sonra kadar olarak bunu bunun hangi hangisi istersin yeni"))}
_SMALL = set(re.findall(r"\w+", (  # words that say nothing of what a note is about; a number, a name, a not, a when or a where does
    "a an the s is are was be of for to in on at by and or it its i me my we us our you your do does did can could may shall should would will "
    "what which that this these there please need needs know have has get got one if so then also still yet now "
    "bir ve de da ki mi mu ile icin ne nedir hangi hangisi hangisidir bu su o ya veya hem en cok daha hala henuz lazim gerek gerekli "
    "gerekiyor lutfen bana ben biz siz sen sizin senin bizim misin misiniz musun musunuz var olarak")))


def _same_word(one: str, other: str) -> bool:
    """The same word, or it with an ending of a letter or two (yanit, yaniti; service, services)."""
    short, long = sorted((one, other), key=len)
    return short == long or len(short) > 3 and len(long) - len(short) < 3 and long.startswith(short)


def said_again(old: str, new: str) -> bool:
    """Whether a note only says an earlier one of its session once more in other words, so surely that it may take its
    place: what each says first is all in the other, in the same order, and most of whatever else the old one says is in
    the new one. One word that is another (the header for the footer, plan 2 for plan 1) makes it another matter."""
    def about(words: str) -> list[list[str]]:
        found = ([word for word in re.findall(r"\w+", fold(one)) if word not in _SMALL] for one in SENTENCE_END.split(words))
        return [one for one in found if one]

    def places(words: list[str], among: list[str]) -> list[int]:
        return [next((n for n, other in enumerate(among) if _same_word(word, other)), -1) for word in words]

    of_old, of_new = about(old), about(new)
    if not of_old or not of_new or len(of_old[0]) < 3:
        return False
    all_old, all_new = ([word for one in words for word in one] for words in (of_old, of_new))
    there, back = places(of_old[0], all_new), places(of_new[0], all_old)
    return (min(*there, *back) >= 0 and there == sorted(there) and back == sorted(back)
            and all(2 * sum(n >= 0 for n in places(one, all_new)) > len(one) for one in of_old[1:]))


Row = list  # [key, at (epoch seconds), kind, words, left]: a list, as sessions are kept in JSON
ROWS = 24  # of a session, the last ones


def rows(key: str, at: float, reply: str) -> list[Row]:
    """The notes left in a reply. key: the reply's own, no other in the world has it."""
    return [[f"{key}#{n}", at, kind, words, True] for n, (kind, words) in enumerate(left(reply))]


def last_row(key: str, at: float, reply: str) -> list[Row]:
    """...and what the reply a turn ended with asks."""
    words = wanted(reply)
    return [[key, at, NEEDS, words, False]] if words else []
