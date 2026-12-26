"""What a member does in its team, told from its name, else from what it was given to do: for what it wears in the
window. English and Turkish. A wrong hat looks silly and a bare head does not: where the words do not say it, "".

Whole words with the endings a word takes, never how a word begins: 'latest' and 'contest' test nothing, 'checkout'
checks nothing. Turkish is read with or without its own letters."""

from __future__ import annotations

import functools
import re

JOBS = ("build", "test", "review", "design", "docs", "research", "speed", "ops", "data", "security")
# What names a kind of work, in a name or a task. 'speed up': two words. English ones take -s, -ed, -er, -ing.
WORDS = {
    "review": "review critic critique audit auditor inspect inspector approve approval proofread second-opinion code-review",
    "test": "test testing qa quality-assurance e2e end-to-end fuzz verify verification validate validation regression playwright pytest reproduce repro",
    "security": "security secure auth oauth authentication authorization permission secret vulnerability threat pentest crypto encrypt encryption "
                "hardening privacy",
    "speed": "speed perf performance latency optimize optimise optimization optimizer benchmark profiler profiling faster start-up-time",
    "ops": "ops devops sre deploy deployment release ci cd infra infrastructure pipeline docker kubernetes k8s monitoring packaging hosting "
           "cluster staging backup",
    "data": "data database db sql dataset etl schema ml embedding scrape scraper crawl crawler csv migration sqlite postgres warehouse import importer ingest",
    "docs": "doc documentation document readme changelog guide tutorial manual handbook translate translation translator copywriter copywriting "
            "copy release-note blog-post faq",
    "research": "research investigate investigation investigator explore explorer exploration analyst analysis analyse analyze literature paper "
                "compare comparison root-cause scout",
    "design": "design ui ux user-interface layout icon logo animate animation motion illustrate illustration theme typography branding mockup "
              "mock-up wireframe palette video film colour color",
    "build": "build implement implementation implementer develop development dev developer coder coding backend frontend server client api endpoint "
             "engine module feature fix bugfix refactor refactoring cleanup core web mobile router parser cli plugin webhook service checkout "
             "payment billing integration firmware simulation sim cad route back-end front-end render app ios android",
}
# The same in Turkish, written without its letters (fold); they take -ler, -i, -in, -de and the like.
TURKISH = {
    "review": "inceleme inceleyici denetim denetci denetmen gozden-gecirme gozden-geciren elestirmen",
    "test": "test testci sinama dogrulama kalite",
    "security": "guvenlik yetki sifre sifreleme gizlilik",
    "speed": "hiz hizlandirma performans yavaslik",
    "ops": "yayin surum dagitim altyapi yedek yedekleme",
    "data": "veri veritabani veri-tabani dizin",
    "docs": "belge belgeler belgeleme dokumantasyon dokuman ceviri cevirmen metin kilavuz surum-not",
    "research": "arastirma arastirmaci analiz karsilastirma",
    "design": "tasarim tasarimci arayuz on-yuz gorsel cizim cizer animasyon simge logo",
    "build": "gelistirme gelistirici kod yazilim yazilimci sunucu servis motor modul arka-uc uc-nokta duzeltme eklenti sepet odeme",
}
# What it does, where a task begins with it (English): 'releases', or 'release the ...', but not 'release notes'...
DOES = {
    "review": "review audit inspect criticise criticize critique approve judge proofread",
    "test": "test verify validate reproduce",
    "docs": "document translate",
    "research": "research investigate explore compare study analyse analyze",
    "speed": "optimise optimize benchmark",
    "ops": "deploy release publish package",
    "data": "scrape crawl train",
    "design": "design draw animate illustrate sketch",
    "build": "build implement develop code program port refactor fix",
    "": "read ask check look sign lead help plan say watch decide explain",  # says nothing of the kind of work
}
# ...the same in more words, looked for before those...
SAYS = {
    "review": r"(?:checks?|reads?|looks? (?:at|over)|goes (?:over|through)) (?:what \w+ \w+|(?:every|each|all|the)(?: \w+)? "
              r"(?:changes?|diffs?|commits?|code|merges?|pull requests?|tests?))",
    "test": r"clicks through|tries (?:every|each|all)",
    "research": r"why|finds? (?:out|where|why)|looks? (?:for|into)|reads? (?:the|all the|up on the) (?:papers?|literature)",
    "speed": r"speeds? up|makes? .{1,40} faster",
    "": r"what|which|whether|how|who|whatever|whoever",
}
# ...and where it ends with it (Turkish).
YAPAR = {
    "review": r"(?:gozden gecir|denetle|incele|elestir)(?:ir|r|en|yen|iyor|yor|mek|me|sin)?",
    "test": r"(?:dener|sinar|dogrular|test ed(?:er|en|iyor)|test et)",
    "docs": r"(?:cevirir|belgeler|dokumante eder)",
    "research": r"(?:arastirir|karsilastirir|neden\w* (?:\w+ )?(?:bulur|arar)|analiz eder)",
    "speed": r"(?:hizlandirir|yavasligi giderir)",
    "ops": r"(?:yayinlar|dagitir)",
    "design": r"(?:cizer|tasarlar)",
    "build": r"(?:gelistirir|kodlar|uygular|duzeltir|programlar)",
}
FIRST = ("review", "test")  # in a name: 'ui-tests' tests and 'security-review' reviews, whatever comes first
PLAIN = ("dev", "developer", "development", "coder", "web", "app", "core", "service", "copy", "feature")  # in a name: only where nothing else is
ALONE = {"writer": "docs", "yazar": "docs"}  # a name that says it only by itself: 'test-writer' tests, and in a task it is somebody else
NO_NAMES = ("paper", "film", "color", "colour", "dizin", "building")  # words of a task that alone, as a name, mean something else
FOLD = str.maketrans("ıİşŞğĞüÜöÖçÇâîû", "iissgguuoocc" + "aiu")
SUFFIX = r"(?:l[ae]r)?(?:s?[iu])?(?:n?[iu]n|n?[iu]|y[iu]|n?[ae]|y[ae]|n?[dt][ae]n?)?"  # test, testler, testleri, testlerini, sunucunun
TURKISH_WORDS = re.compile(r"[ıİşŞğĞçÇöÖüÜ]|\b(?:ve|ile|her|bir|icin|yazar|eder|kurar|yapar|bulur|\w{3,}(?:lari|leri|ini|iyor))\b")
JOINS = re.compile(r"\s(?:of|for|that|which|and|with|to|behind|from|in|on|so|when|before|after)\s")


def _english(word: str) -> str:
    stem = re.escape(word).replace(r"\-", r"[ -]")
    if word.endswith("e"):
        return rf"{stem[:-1]}(?:e|es|ed|er|ers|ing)"
    if re.search("[^aeiou]y$", word):
        return rf"{stem[:-1]}(?:y|ies|ied|ier|ying)"
    return rf"{stem}(?:s|es|ed|er|ers|ing)?"


def _third(verb: str) -> tuple[str, ...]:
    return (f"{verb[:-1]}ies",) if re.search("[^aeiou]y$", verb) else (f"{verb}s", f"{verb}es")


def _turkish(word: str) -> str:
    stem = re.escape(word).replace(r"\-", r"[ -]")
    return (rf"{stem[:-1]}(?:k|g(?=[iuae]))" if word.endswith("k") else stem) + SUFFIX


@functools.cache
def _patterns(turkish: bool) -> dict[str, re.Pattern[str]]:
    out = {}
    for job in JOBS:
        each = [_english(w) for w in WORDS[job].split()]
        if turkish:  # its words before the English ones: people write 'UI testleri' and 'API'nin belgeleri'
            each += [_turkish(w) for w in f"{TURKISH[job]} {WORDS[job]}".split()]
        out[job] = re.compile(rf"(?<![\w])(?:{'|'.join(sorted(each, key=len, reverse=True))})(?!\w)")
    return out


def _found(said: str, turkish: bool) -> list[tuple[int, int, str, str]]:
    """The words that name a kind of work: (where it ends, how long it is, its work, the word). Of two in one place the longer."""
    all_ = [(m.end(), len(m[0]), job, m[0]) for job, p in _patterns(turkish).items() for m in p.finditer(said)]
    return sorted(one for one in all_ if not any(o is not one and o[1] > one[1] and o[0] - o[1] <= one[0] - one[1] and one[0] <= o[0] for o in all_))


def _of_name(name: str, turkish: bool) -> str:
    found = [(end, job, word) for end, _, job, word in _found(name, turkish) if word not in NO_NAMES]
    for job in FIRST:
        if any(one[1] == job for one in found):
            return job
    found = [one for one in found if one[2] not in PLAIN] or found
    return found[-1][1] if found else ALONE.get(name.strip(), "")  # 'level design' designs, 'design docs' are docs


def _of_task(task: str, turkish: bool) -> str:
    """The first thing said of it: what it does, else what it does it to."""
    clause = re.split(r"[.;:,\n(]|\s[-–—]\s", task.strip(), maxsplit=1)[0].strip()
    if turkish:
        for job, verbs in YAPAR.items():
            if re.search(rf"\b(?:{verbs})$", clause):
                return job
        found = _found(clause, True)
        return found[-1][2] if found else ""
    clause = re.sub(r"^(?:please|you|to) ", "", clause)
    for job, words in SAYS.items():
        if re.match(rf"(?:{words})\b", clause):
            return job
    first, _, rest = clause.partition(" ")
    for job, verbs in DOES.items():
        for verb in verbs.split():
            if first in _third(verb) or (first == verb and re.match(r"(?:the|an?|every|each|all|what|how|its?|new|whatever|our|your)\b", rest)):
                return job
    # 'tests of the parser': the tests; 'the checkout UI tests': the last of them; 'an offer for the client': nothing.
    found = _found(JOINS.split(clause, maxsplit=1)[0], False)
    return found[-1][2] if found else ""


@functools.lru_cache(maxsize=1024)
def of(name: str, focus: str = "") -> str:
    """One of JOBS, or ""."""
    for said, reader in ((name, _of_name), (focus, _of_task)):
        turkish = bool(TURKISH_WORDS.search(said)) or reader is _of_name
        said = said.translate(FOLD).lower().replace("’", "'")
        said = re.sub(r"'\w+", "", said)  # API'nin, user's
        said = re.sub(r"[_/-]|(?<=\w)\.(?=\w)" if reader is _of_name else r"[_/]", " ", said)
        turkish = turkish or bool(TURKISH_WORDS.search(said))
        if job := reader(said, turkish):
            return job
    return ""
