"""Whether what you said in a tab is the answer to a note in the inbox, from the words of both, in English and Turkish.

A need put away over a word that is alike is lost, and one too many only stands there: so all of it says no when it is not
sure, and one that is of two matters or in another language than its answer stays."""

from __future__ import annotations

import re
from collections.abc import Iterable
from difflib import SequenceMatcher

from . import asks
from .messagekind import fold

WORD = re.compile(r"\d+(?:\.\d+)+|[^\W_]+")
FILE = re.compile(r"(?:[A-Za-z]:|~|\.{1,2})?(?:[\\/]?[\w.+-]+)?[\\/][^\s,;()]*")  # a path: only its last name says something
ASKING = re.compile(r"[^.!?…]*(?:\.(?=\S)[^.!?…]*)*\?")  # a sentence that asks; the dot of a file or a version ends none
# what begins another ask, and what is one without a question mark
ANOTHER = re.compile(r"^\W*(?:also|besides|and also|another thing|in addition|bir de|ayrica|bunun disinda|(?:the )?(?:first|second|third|fourth)(?:ly)?"
                     r"|birincisi|ikincisi|ucuncusu|\(?[1-9a-d][.)])(?=[\s,:])")
WANTS = re.compile(r"\b(?:needs?|could you|please|gerek\w*|lazim)\b")
PIECES = re.compile(r"[,;]\s+(?:and\s+|ve\s+)?|\s+(?:and|ve)\s+")
ASIDE = re.compile(r"\([^()]*\)")
SENTENCE = re.compile(r"(?<=[.!?…])\s+|\s*\n\s*|\s·\s")
PARTICLE = re.compile(r"\bm[iu]\b")
STEM = 5
SAME = 0.5  # more than this part of what the note asks must be in the answer's words
ALIKE = 0.6  # of the words of two notes, in their order
NO = frozenset({"no", "not", "non", "without", "never", "nor", "none", "degil", "yok", "olmasin", "haric"})
SHORT_ANSWER = 2  # words: "tamam", "the second"; three already ask for a picture, or send it on to somebody else
GO_ON = re.compile(r"^\W*(?:(?:please|ok|okay|tamam|lutfen|hadi|haydi)\W+)?(?:continue|go(?= on\b|\W*$)|keep going|carry on|proceed|resume|devam(?: et\w*)?|surdur\w*)\b")
# an answer that puts it off, or was left empty: a long one may say "first this, then (sonra) that", so there only the plain ones
NOT_YET = re.compile(r"\b(?:not (?:\w+ ){0,2}yet|not now|haven t|have not|did ?n t|later|skip\w*|postpone\w*|undecided|not sure|don t know|no idea|remind me|type something"
                     r"|henuz|simdi degil|daha sonra|sonraya|ertele\w*|kararsiz\w*|bilmiyorum|emin degil\w*|(?!begen)\w+m[ae]dim)\b")
NOT_YET_SHORT = re.compile(r"\b(?:wait|sonra|bekle\w*|dursun|bakarim|bakacagim|dusun\w*"
                           r"|show(?: me| it| them)?|open (?:it|them|now)|let me see|goster\w*|goreyim|simdi ac|ac bakayim)\b")
COMMON = frozenset(word[:STEM] for word in ("""
the and for with from this that these those what which when where who how why are was were will would should could shall can may must
have has had not you your yours our its their them they then than there here into onto over under also only just still more most less
one two three four first second third next last new now yet until till before after once again ever some any all both each other
please need needs want like let make take get give go stay keep use put set say tell write ask answer choose pick decide decision
question option options way ways yes recommended recommend suggest better best good okay fine right left same much many long too
bir iki uc dort ilk ikinci son yeni eski simdi sonra once kadar icin ile gibi daha cok az en her hic bu su o bunu bunun bunlar sey
ne nasil neden hangi hangisi hangileri hangisini hangisinin kim nerede olsun olur olsa olan olarak oldu olmus olmaz olmali var yok
degil evet hayir tamam ister isterse isterim istersin istersiniz misin misiniz musun gelsin girsin kalsin gelene gelince gelir kalir
kaldi gerek gerekiyor lazim karar karari kararin kararlar secim secimi secene cevap cevabi cevabin yanit yazar yazin soru sorusu oneri
onerim onerilen oneririm bence ben sen siz biz bana sana size bize onu ona onun ikisi ikisini ucu ayni baska diger bile ama veya ise
begen begendin acik kapali ustte altta solda sagda resim resmi resimde resmin ekran ekranda tek hepsi hepsini hala henuz bugun yarin
""").split())  # noqa: SIM905  (a list of 200 strings reads worse)


def stems(words: str) -> frozenset[str]:
    """The beginnings of the words that say what it is about."""
    out = set()
    for word in WORD.findall(fold(FILE.sub(lambda m: " " + re.split(r"[\\/]", m[0].rstrip("\\/."))[-1] + " ", words))):
        coded = any(c.isdigit() for c in word)  # A4, B12, 1.7.0
        if word.isdigit() or len(word) < (2 if coded else 3):
            continue
        stem = word if coded else word[:STEM]
        if stem not in COMMON:
            out.add(stem if coded else stem.translate(_SOFT) if len(stem) == STEM else stem)
    return frozenset(out)


_SOFT = str.maketrans("gbd", "kpt")  # Turkish: tabak, tabagi


def _in(stem: str, others: frozenset[str]) -> bool:
    return stem in others or not any(c.isdigit() for c in stem) and any(
        abs(len(stem) - len(one)) <= 2 and (one.startswith(stem) or stem.startswith(one)) for one in others)


def shared(some: frozenset[str], others: frozenset[str]) -> int:
    return sum(_in(one, others) for one in some)


def _asked(words: str) -> frozenset[str]:
    """What a note asks: of its questions, else of all of it."""
    return stems(" ".join(ASKING.findall(FILE.sub(" ", words)))) or stems(words)


def _versions(some: frozenset[str]) -> set[str]:
    return {one for one in some if "." in one}


def _other_version(note: frozenset[str], said: frozenset[str]) -> bool:
    named, meant = _versions(note), _versions(said)
    return bool(named and meant and not named & meant)


def _covered(note: str, said: frozenset[str]) -> bool:
    """Most of what the note asks is in these words, and they speak of no other version."""
    asked = _asked(note)
    if _other_version(asked, said):
        return False
    asked -= _versions(asked)
    common = shared(asked, said)
    return common >= 3 and common > SAME * len(asked)


def put_off(answer: str) -> bool:
    """Whether an answer decides nothing: not yet, later, show me first, or nothing at all."""
    said = WORD.findall(fold(answer))
    return not said or bool(NOT_YET.search(" ".join(said)) or len(said) <= 4 and NOT_YET_SHORT.search(" ".join(said)))


def _parted(sentence: str) -> list[str]:
    """A question that asks two things: "A or B for the cart, C or D for the payment?"."""
    pieces = re.split(r"[,;]\s+", sentence)
    heads = [n for n, one in enumerate(pieces) if len(PARTICLE.findall(fold(one))) >= 2 or re.search(r"\bicin\b|^for (?:the )?\w", fold(one))]
    if len(heads) < 2:
        return [sentence]
    return [", ".join(pieces[0 if n == 0 else at:end]) for n, (at, end) in enumerate(zip(heads, [*heads[1:], len(pieces)]))]


def asks_in(note: str) -> list[str]:
    """What a note asks, one by one: each needs its own answer. Its reasons and what goes on without you are none."""
    out: list[str] = []
    sentences = [one for one in SENTENCE.split(ASIDE.sub(" ", FILE.sub(" ", note))) if stems(one)]
    for one in sentences:
        plain = fold(one).strip()
        if plain.rstrip(" .;").endswith("?") and not WANTS.search(plain):
            out += _parted(one)
        elif WANTS.search(plain):
            out += PIECES.split(one)
        elif ANOTHER.match(plain):
            if not out and one is not sentences[0]:
                out = PIECES.split(sentences[0])  # what this one is besides
            out.append(one)
    if not out and sentences:
        out = PIECES.split(sentences[0])  # only what it needs, one after the other: "The price list, the address, the shop's name."
    return [one for one in out if stems(one)] or [note]


def _own(parts: list[str]) -> list[frozenset[str]]:
    """The words of each ask that no other one has."""
    each = [stems(one) for one in parts]
    return [frozenset(s for s in one if not any(_in(s, other) for m, other in enumerate(each) if m != n)) for n, one in enumerate(each)]


def _touched(own: frozenset[str], said: frozenset[str]) -> bool:
    return not own or 3 * shared(own, said) >= len(own)


def answered(note: str, rows: Iterable[tuple[str, str, bool]]) -> bool:
    """Whether you answered all a note asks. rows: (kind, words, alone) as by_dialog() and by_words() take them, each
    since the note: one of several asks may be answered in each. Kind "told" is a later note of the same session: what
    that one asks for still, this one need not."""
    parts = asks_in(note)
    if len(parts) < 2:
        return any(kind != "told" and (by_dialog(note, words) if kind == "dialog" else by_words(note, words, alone)) for kind, words, alone in rows)
    own, open_yet = _own(parts), set(range(len(parts)))
    for kind, words, _ in rows:
        if kind == "told":
            said = stems(words)
            open_yet -= {n for n in open_yet if 2 * shared(about := own[n] or stems(parts[n]), said) >= len(about)
                         and asks.steps_of_yours(parts[n]) <= asks.steps_of_yours(words)}
            continue
        by = by_dialog if kind == "dialog" else _by_its_words
        said, whole = stems(words), by(note, words)
        open_yet -= {n for n in open_yet if whole and _touched(own[n], said) or by(parts[n], words)}
    return len(open_yet) == 0


def _by_its_words(note: str, typed: str) -> bool:
    return by_words(note, typed, False)


def by_dialog(note: str, row: str) -> bool:
    """Whether a question of a dialog and your answer (asks.answer_rows) were of what the note asks."""
    parts = row.split("\n")
    if put_off(parts[-1]):
        return False
    head, question = (stems(parts[0]), stems(" ".join(parts[1:-1]))) if len(parts) > 2 else (frozenset(), stems(parts[0]))
    head -= _versions(head)
    whole, picked, all_of_it = stems(note), stems(parts[-1]), stems(row)
    if _other_version(whole, all_of_it):
        return False
    if len(picked) >= 2 and shared(picked, whole) == len(picked):
        return True  # what you picked is one of its choices
    if len(question) >= 2 and shared(question, _asked(note)) == len(question):
        return True  # the same question in fewer words
    if head and shared(head, whole) == len(head):  # a dialog's heading says its matter in a word
        if shared(whole - head, all_of_it - head) >= 2:
            return True
        asked = _asked(note)
        if shared(head, asked) == len(head) and shared(asked, all_of_it) > SAME * len(asked):
            return True
    return _covered(note, all_of_it)


def by_words(note: str, typed: str, alone: bool) -> bool:
    """Whether what you typed answers the note. alone: it is the only one of its session that waits, and this was the first
    you typed after it: a short answer is to that then, but for one that only says to go on."""
    if put_off(typed):
        return False
    said = stems(typed)
    if len(said) >= 2 and shared(said, stems(note)) == len(said) or _covered(note, said):
        return True
    return (alone and len(typed.split()) <= SHORT_ANSWER and not typed.lstrip().startswith("/")
            and not typed.rstrip().endswith("?") and not GO_ON.match(fold(typed)))


def told_anew(older: str, newer: str) -> bool:
    """Whether a need says again what an older one said, in other words: two that are alike but for a word (with tax, without
    tax) are two matters. One of a step that cannot be taken back only gives way to one that speaks of that step too, and
    one with several asks to one that has them all."""
    if not asks.steps_of_yours(older) <= asks.steps_of_yours(newer):
        return False
    before, after = (WORD.findall(fold(words)) for words in (older, newer))
    match = SequenceMatcher(None, before, after, autojunk=False)
    if match.ratio() > ALIKE:  # the same but for a word put in another's place, or a no: another matter
        for what, a, b, c, d in match.get_opcodes():
            if what == "replace" or what != "equal" and NO.intersection(before[a:b] + after[c:d]):
                return False
    said, parts = stems(newer), asks_in(older)
    return _covered(older, said) and (len(parts) < 2 or all(_touched(own, said) for own in _own(parts)))
