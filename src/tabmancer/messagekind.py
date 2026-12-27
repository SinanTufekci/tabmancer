"""What a message is, told from its gist and its words, in English and Turkish: a question, an answer, good news, trouble,
something handed over, a long report, or plain. Space shows each in its own way, so a wrong one is worse than none: where
two signs disagree, or there is only a hint, it is plain. A gist says it best and is asked first; without one the first
sentence is. Nothing is kept of the words but how many they are."""

from __future__ import annotations

import re
from dataclasses import dataclass

ALL, QUESTION, ANSWER, DONE, TROUBLE, HANDOVER, REPORT, PLAIN = (
    "all", "question", "answer", "done", "trouble", "handover", "report", "plain")
KINDS = (ALL, QUESTION, ANSWER, DONE, TROUBLE, HANDOVER, REPORT, PLAIN)

LONG = 300  # words: a report, when it is nothing else
SHORT = 60  # words: a message this short is a question when it ends in one, whatever its gist
SOON = 600.0  # seconds: what comes back this soon answers what was said
WHILE = 3 * 3600.0  # and what says so itself ("Yes, ..."), this long after a question

FOLD = str.maketrans("çğıöşüâîû’‘“”", "cgiosuaiu''\"\"")


def some(words: str) -> frozenset[str]:
    return frozenset(words.split())


# Said before the word in its own part of the sentence, these take it back: "not ready", "when it is done".
OFF = some(
    "not no never none nothing without until till when once if unless before after almost half nearly partly part needs need "
    "to will would should must can could may might please say answer how why what whether get make makes be been being "
    "for soon or cannot won't isn't aren't wasn't don't doesn't didn't hasn't haven't yet "
    "henuz daha once eger yarim neredeyse nasil neden niye ne icin")
NAMED = some("a an the this that bir bu su")  # right before it: "the fixed width", a name for something
LATER = some(  # right after it
    "soon tomorrow later yet when once if after until till not degil olunca olursa olmadan olmadi olmali olsun "
    "olacak olabilir mi mu state states mark marks button sign list")
DONE_WORDS = some(
    "done ready landed merged fixed mended solved resolved finished completed complete released shipped accepted passed green "
    "bitti bitirdim tamamlandi tamamladim hazir duzeldi duzelttim duzeltildi cozuldu cozdum yayinlandi yayinladim birlestirildi "
    "birlestirdim gecti eklendi yapildi kapandi")
BAD_WORDS = some(  # it happened
    "failed fails broken crash crashes crashed crashing stuck blocked "
    "bozuldu bozuk cokuyor coktu takildi takildim basarisiz calismiyor kirildi engellendi")
FOUND = re.compile(  # so many of them: "look for bugs" is work, "3 bugs" are trouble
    r"(?<!for )\b(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|some|several|many|bir|iki|uc|dort|bes|birkac) "
    r"(?:[\w'-]+ ){0,2}(?:bugs?|faults?|errors?|failures?|regressions?|hata(?:si|lar|lari)?)\b(?! (?:tests?|colours?|words?|names?))|"
    r"\b\d+ red\b")
MENDED = re.compile(r"\b(?:bugs?|faults?|errors?|failures?|hata\w*) (?!not )(?:[\w'-]+ ){0,3}?"
                    r"(?<!not )(?:fixed|mended|solved|resolved|duzeldi|duzelttim|duzeltildi|cozuldu|cozdum)\b")
# With these about, a bad word tells of trouble that is over, or of work on it: never a red sign.
OVER = re.compile(r"\b(fix\w*|mend\w*|solv\w*|resolv\w*|repair\w*|clos(?:ed|es)|gone|tak(?:en|e)|pass(?:ed|es)|clean|green|better|review\w*|"
                  r"holds?|written|good|well|great|excellent|thanks?|worth|guzel|harika|tesekkur\w*|no longer|none|zero|0|no|not|without|never|only|expected|"
                  r"duzel\w*|coz\w*|gecti|kapandi|yok|degil|kalmadi|temiz|gitti)\b")
FREE = re.compile(r"\w+(?:suz|siz)\b")  # hatasız, sorunsuz
LIMIT = re.compile(r"\b(?:usage limit|limit (?:is )?reached|out of (?:memory|quota)|low on memory|limit doldu|kota doldu)\b")
HANDED = re.compile(r"^handover\b|\bhandover (?:from|to|notes?)\b|\bhanding over\b|\bhand(?:s|ed)? (?:it |this |them )?over\b|\bover to you\b|"
                    r"\b(?:is|are) (?:all )?yours(?: now)?(?=$|[ ]?[,.;!)]| from| as)|\btakes? (?:it |this )?over from\b|"
                    r"\bdevrediyorum\b|\bdevrettim\b|\bdevir notu\b|\b(?:artik|bundan sonra) sen(?:de|in)\b")
ASKED = re.compile(r"\w[)\]]?\?+(?=$|[\s)\]])")  # a ? that ends something said, not the key or the sign
QUOTED = re.compile(r"\"[^\"]*\"|(?<!\w)'[^']*'(?!\w)")  # what somebody else said, or a name
QUESTIONS = re.compile(r"^(?:\w+[ ]){0,3}(?:one|two|three|four|a few|[1-9]|bir|iki|uc|birkac) (?:\w+ )?(?:questions?|soru(?:m)?)(?: var)?$")
YES = re.compile(r"^(?:yes|no|yep|right|correct|exactly|agreed|ok|okay|sure|evet|hayir|olur|olmaz|tamam|aynen|dogru)(?=$|[,.:;!])|"
                 r"^(?:yes|evet) |^(?:my |your |the )?(?:answers?|cevab\w*|cevap)\b|^you (?:were|are) right\b|^haklisin\b")


THANKS = re.compile(r"\b(?:many thanks|thanks|thank you|thank u|thx|tesekkur\w*|tesekkurler|sag ?ol\w*|saol\w*|eyvallah|(?:eline|ellerine) saglik|"
                    r"emegine saglik)(?=$|\W)")
WELL = re.compile(r"\b(?:harika\w*|super\w*|mukemmel\w*|muhtesem\w*|sahane\w*|bravo|aferin|perfect|great|awesome|excellent|brilliant|well done|good job|"
                  r"nice work|cok guzel)\b")
WITH = some(  # and what goes along with it
    "a lot so very much for the this that it all your you help work job i we really ok okay yes and is was looks good nice "
    "cok her sey sana size icin bu bunu gercekten tamam evet oldu olmus oldular is isi isin ederim ederiz eder tekrar hepiniz hepinize guzel iyi ya de da ve "
    "arkadaslar ekip team everyone herkese")
BUT = some("but however still yet not no dont didnt doesnt isnt why how what though although except ama fakat ancak lakin hala degil yok neden niye nasil "
           "yine olmadi olmamis hata error bug broken bozuk wrong yanlis nothing")
DO = some("now then next please simdi sonra lutfen commit push merge run go start stop continue add fix remove delete try make do check test write send open "
          "close update use change commitle pushla calistir basla baslat dur durdur devam ekle duzelt sil dene yap et kontrol yaz gonder ac kapat kullan degistir "
          "bak gec")  # an order comes with it
FEW, LEFT = 14, 3  # words: a longer message says more than thanks, and so does one with more of them about something else


IN_GIT = re.compile(r"\b(?:commit(?:s|ted)?|merged|landed|pushed)\b[^\n]{0,40}?\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b|"
                    r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b[^\n]{0,25}?\b(?:committed|merged|landed|pushed)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Meant:
    kind: str = PLAIN
    words: int = 0  # how long it is
    answer: bool = False  # to something said to its sender just before, whatever its kind
    to: float | None = None  # which: when that was said


def fold(text: str) -> str:
    """Small letters without the marks: a Turkish word is found whichever way it was typed."""
    return " ".join(text.replace("İ", "i").lower().translate(FOLD).split())


def in_git(text: str) -> bool:
    """A message that names the commit its work is in: "Done, commit 1a2b3c4"."""
    return IN_GIT.search(text) is not None


def is_thanks(text: str) -> bool:
    """A short message that is mostly thanks, or nothing but praise. "Thanks, but it is still broken" is none."""
    said = fold(text)
    words = re.findall(r"\w+", said.replace("'", ""))
    if not 0 < len(words) <= FEW or "?" in said or (BUT | DO).intersection(words):
        return False

    def rest(part: str) -> int:
        return sum(w not in WITH for w in re.findall(r"\w+", WELL.sub(" ", THANKS.sub(" ", part))))

    if (thanks := THANKS.search(said)) is None:
        return WELL.search(said) is not None and not rest(said)
    return not rest(said[:thanks.start()]) and rest(said) <= min(LEFT, len(words) // 2)  # said first, or after a kind word


def first(text: str) -> str:
    """The first sentence, as far as its first thirty words."""
    lines = text.strip().splitlines()
    said = re.split(r"(?<=[.!?])\s", " ".join(lines[0].split()), maxsplit=1)[0] if lines else ""
    return " ".join(said.split()[:30])


def parts(said: str) -> list[list[str]]:
    """The words of each part of a sentence. A name with a hyphen, a dot or a slash (bar-faults, error.py) is one word."""
    return [[w.strip("'\"*`") for w in re.findall(r"[\w'\"*`./\\+#-]*\w['\"*`]*", part)]
            for part in re.split(r"[,;:!?()\[\]|]|\.(?=\s|$)|\s[-–—]\s", said) if part.strip()]


def is_done(said: str) -> bool:
    all_parts = parts(said)
    for n, words in enumerate(all_parts):
        if len(words) == 1 and 0 < n < len(all_parts) - 1:
            continue  # one of a list of names: "question, done, trouble"
        for i, w in enumerate(words):
            if w in DONE_WORDS and not (OFF.intersection(words[:i]) or NAMED.intersection(words[max(0, i - 1):i])
                                        or LATER.intersection(words[i + 1:i + 3])):
                return True
    return False


def is_trouble(said: str) -> bool:
    return any(BAD_WORDS.intersection(words) for words in parts(said)) or any(pattern.search(said) for pattern in (FOUND, LIMIT))


def asks(said: str, whole: str, length: int) -> bool:
    """A question: its gist asks, or it is short and ends in one."""
    said = QUOTED.sub("x", said)
    if ASKED.search(said) or any(QUESTIONS.match(" ".join(words)) for words in parts(said)):
        return True
    return length <= SHORT and ASKED.search(QUOTED.sub("x", whole)[-3:]) is not None


def kind_of(words: str, gist: str = "", *, to_all: bool = False) -> str:
    """What a message is by itself. Whether it answers a question only those who heard the question know (Talks)."""
    if to_all:
        return ALL
    whole, length = fold(words), len(words.split())
    opening = fold(first(words))
    said = fold(gist) or opening
    if not said:
        return PLAIN
    if asks(said, whole, length):
        return QUESTION
    if YES.search(said) or YES.search(opening):
        return ANSWER
    if HANDED.search(said) and (gist or len(said.split()) <= 15):
        return HANDOVER
    good, bad = is_done(said), is_trouble(said)
    if MENDED.search(said) and not OFF.intersection(said.split()):
        return DONE
    if bad:
        told = f"{said} {opening}"
        return PLAIN if good or OVER.search(told) or FREE.search(told) or is_done(opening) else TROUBLE
    if good:
        return PLAIN if is_trouble(opening) and not OVER.search(opening) else DONE
    return REPORT if length >= LONG else PLAIN


class Talks:
    """Who said what last to whom, so that an answer is known for one."""

    def __init__(self) -> None:
        self.last: dict[tuple[str, str], tuple[float, str]] = {}  # from, to: when, and what it was

    def hear(self, a: str, b: str, at: float, words: str, gist: str = "", *, to_all: bool = False) -> Meant:
        """A message from a to b (to all: b is only a name for them). In the order they were said."""
        kind = kind_of(words, gist, to_all=to_all)
        before = self.last.pop((b, a), None)  # answered now, or gone by: once
        self.last[a, b] = at, kind
        length = len(words.split())
        if before is None or to_all:
            return Meant(kind, length)
        when, what = before
        soon, asked = 0.0 <= at - when <= SOON, what == QUESTION
        # Trouble stays trouble, and is the answer all the same: what waited for one waits no more.
        if asked and kind not in (QUESTION, TROUBLE) and (soon or kind == ANSWER and 0.0 <= at - when <= WHILE):
            return Meant(ANSWER, length, True, when)
        return Meant(kind, length, True, when) if soon else Meant(kind, length)
