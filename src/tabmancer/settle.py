"""Whether what you said in a tab is the answer to a note in the inbox, from the words of both, in English and Turkish.

A need put away over a word that is alike is lost, and one too many only stands there: so all of it says no when it is not
sure, and one that is of two matters or in another language than its answer stays."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from . import asks
from .messagekind import fold

WORD = re.compile(r"\d+(?:\.\d+)+|[^\W_]+")
FILE = re.compile(r"(?:[A-Za-z]:|~|\.{1,2})?(?:[\\/]?[\w.+-]+)?[\\/][^\s,;()]*")  # a path: only its last name says something
ASKING = re.compile(r"[^.!?…]*(?:\.(?=\S)[^.!?…]*)*\?")  # a sentence that asks; the dot of a file or a version ends none
STEM = 5
SAME = 0.5  # more than this part of what the note asks must be in the answer's words
ALIKE = 0.6  # of the words of two notes, in their order
SHORT_ANSWER = 2  # words: "tamam", "the second"; three already ask for a picture, or send it on to somebody else
GO_ON = re.compile(r"^\W*(?:(?:please|ok|okay|tamam|lutfen|hadi|haydi)\W+)?(?:continue|go(?= on\b|\W*$)|keep going|carry on|proceed|resume|devam(?: et\w*)?|surdur\w*)\b")
# an answer that puts it off, or was left empty: a long one may say "first this, then (sonra) that", so there only the plain ones
NOT_YET = re.compile(r"\b(?:not yet|not now|haven t|have not|did ?n t|later|skip\w*|postpone\w*|undecided|not sure|don t know|no idea|remind me|type something"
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
    tax) are two matters. One of a step that cannot be taken back only gives way to one that
    speaks of that step too."""
    if not asks.steps_of_yours(older) <= asks.steps_of_yours(newer):
        return False
    if SequenceMatcher(None, *(WORD.findall(fold(words)) for words in (older, newer)), autojunk=False).ratio() > ALIKE:
        return False
    return _covered(older, stems(newer))
