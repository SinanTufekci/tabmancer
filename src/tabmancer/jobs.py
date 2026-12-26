"""What a member does in its team, told from its name, else from what it was given to do: for what it wears in the
window. Words of English and Turkish; "" where none of them is there."""

from __future__ import annotations

import functools
import re

JOBS = ("build", "test", "review", "design", "docs", "research", "speed", "ops", "data", "security")
# Whole words, or how they begin (-). What is told by a rarer word stands first: the first to be found is taken.
WORDS = {
    "speed": "perf- speed- fast- latency optimi- benchmark- profil- hız- hiz hizlan- performans-",
    "security": "security secur- auth authent- permission- secret- vulnerab- threat- pentest- crypto- encrypt- hardening privacy güvenlik- "
                "guvenlik- yetki- şifre- sifre- gizlilik-",
    "ops": "ops devops sre deploy- release- ci cd infra infrastructure pipeline- docker- kubernetes k8s monitor- host- server-setup packag- publish- "
           "yayın- yayin- dağıt- dagit- sürüm- surum- altyapı- altyapi- kurulum-",
    "data": "data database- db sql dataset- etl import- ingest- index- schema- ml train- embed- scrap- crawl- csv veri- veritaban- tablo- "
            "eğitim- egitim- içe-aktar-",
    "test": "test- qa quality regression- verif- e2e fuzz- coverage doğrula- dogrula- sına- kalite",
    "review": "review- audit- critic- criti- inspect- check- approve- second-opinion denet- incele- gözden kontrol-",
    "docs": "doc docs document- readme changelog write-up writer writes guide- translat- copy manual belge- yazar yazı- "
            "yazi- metin- çevir- cevir- başvuru basvuru kılavuz-",
    "research": "research- investigat- explor- analy- analiz- stud- find-out compar- why root-cause araştır- arastir- incelik- derin",
    "design": "design- ui ux look- layout- visual- style- icon- brand- animat- motion- film- video- draw- art graphic- tasar- "
              "arayüz- arayuz- görsel- çiz- animasyon-",
    "build": "build- implement- code- coding develop- backend frontend server client api engine- module- feature- fix- port- "
             "migrat- refactor- core app web mobile router picker sim simulat- cad "
             "geliştir- gelistir- yaz- kodla- motor- makine modül- modul- sunucu- yap- kur- düzelt-",
}


def _pattern(words: str) -> re.Pattern[str]:
    each = (re.escape(w.rstrip("-")).replace(r"\-", r"[\s-]") + (r"\w*" if w.endswith("-") else "") for w in words.split())
    return re.compile(rf"(?<!\w)(?:{'|'.join(each)})(?!\w)")


@functools.lru_cache(maxsize=1024)
def of(name: str, focus: str = "") -> str:
    """One of JOBS, or "". The word that comes first counts: 'reviews the tests' reviews."""
    for said in (name, focus):
        said = re.sub(r"[_./]", " ", said.replace("İ", "i").replace("I", "ı" if "ı" in said else "i").lower())
        if "-" in said and said is name:
            said = said.replace("-", " ")
        found = [(m.start(), job) for job in WORDS if (m := _patterns()[job].search(said))]
        if found:
            return min(found, key=lambda one: one[0])[1]
    return ""


@functools.cache
def _patterns() -> dict[str, re.Pattern[str]]:
    return {job: _pattern(words) for job, words in WORDS.items()}
