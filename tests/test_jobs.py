"""What work a member's name and task tell (jobs.of). Everybody here is made up. A wrong hat looks silly and a bare head
does not, so what a word list cannot tell must come out as nothing."""

from __future__ import annotations

import pytest

from tabmancer import demo, facemarks, jobs, teams

# job: the members that must come out so, as "name: task"; a name alone has no task
TOLD = {
    "build": """api: the server side, data and endpoints | web: the pages that use them | fix: find the cause and fix it | backend | server-side |
        parser: reads the old file format | cli | bugfix: the five open crashes | fastapi: the FastAPI service and its routes | router |
        checkout: the payment flow, from cart to receipt | alice: writes the payment endpoints | max: implements the design of the cart |
        paul: the build that broke on Windows | sunucu: uç noktalar ve oturumlar | motor: yerleşim motoru |
        geliştirici: sepeti ve ödemeyi yazar | burak: sunucu tarafını yazar | arka-uç | can: hataları düzeltir | emre: tasarımı uygular | düzeltme""",
    "test": """tests: tests for what the others build, and checking it end to end | verify: check the fix and look for the same bug elsewhere |
        reproduce: find a reliable way to reproduce the bug and write it down | ui-tests: clicks through the checkout | UI tests | qa | e2e |
        test-writer: covers what api and ui build | api-tests | manual-testing | deniz: writes the end-to-end tests | grace: keeps the tests green |
        emma: the tests of the parser and the fuzzing | kai: tests the design on small screens | gus: test the upload on slow lines |
        testler: ekranların ve sunucunun testleri | testleri yazan: iki tarafın testlerini yazar | testleri-yazan | ayşe: testleri yazar | testçi |
        cansu: testlerin eksiklerini bulur ve yazar | arayüz-testleri: her düğmeye basar | TESTLER | nil: UI testlerini yazar""",
    "review": """reviewer: reviews every change the writer makes, finds problems and asks for fixes | code-review: reads each diff | review the tests |
        review-tests: reviews the tests the others write | docs-review: reads the handbook for mistakes | security-review | frontend-review |
        bob: reviews what alice writes | liam: checks what emma and noah wrote before it is merged | nora: reads the tests and says what is missing |
        eva: reviews the docs | second-opinion | auditor | inceleme: her değişikliği girmeden önce okur | denetçi: yazılanları denetler |
        ece: yapılanları gözden geçirir | kontrol: değişiklikleri gözden geçirir | gözden-geçiren | kod inceleme""",
    "design": """ui: the screens and how they behave | ux | icons | layout | motion: the send and receive animations | level-design: the first three levels |
        mira: draws the icons and picks the colours | ada: designs the first page | ivy: the user interface of the installer | logo |
        tasarım: renkler, yazı tipleri ve boşluklar | arayüz: ayar ekranının görünüşü | mehmet: arayüzü çizer | elif: kullanıcı arayüzünü tasarlar | ARAYÜZ""",
    "docs": """writer: does the work | docs: the handbook and the changelog | readme | api-docs: every endpoint with an example | translator | copywriter |
        olga: release notes and the upgrade guide | ana: documents the API | felix: writes the user guide | yazar: kullanım kılavuzunu yazar |
        belgeler: kurulum sayfası ve sık sorulanlar | çeviri: arayüzün İngilizcesi | derya: sürüm notlarını yazar | pelin: API'nin belgelerini yazar""",
    "research": """research: compares three queue libraries | scout: looks for libraries that do this | literature | investigate | analyst |
        selin: reads the papers and sums them up | ivan: finds out why the cache misses | araştırma: üç kitaplığı karşılaştırır | analiz |
        umut: yavaşlığın nedenini araştırır | araştırmacı: neden yavaşladığını bulur""",
    "speed": """perf: the start-up time | speed | latency | benchmarks: measures the three parsers | sara: speeds up the first page load |
        theo: makes the search faster | hız: açılış süresini yarıya indirir | performans | tolga: raporu hızlandırır""",
    "ops": """ops: the servers and the deploys | release: builds the packages and publishes them | ci | devops | docker | infra |
        tomas: deploys to staging and watches the logs | dina: release the app to the store | yayın: paketleri hazırlar ve yayınlar | sürüm | altyapı""",
    "data": """database: the schema and its migrations | db | migrations: moves the old tables to the new schema | etl | ml | sql | data-engineer |
        lina: the schema of the orders and its migration | billing-import | omer: the import from the old database | veri: tabloların taşınması | veritabanı | VERİ""",
    "security": """security: tokens, permissions and what a stranger may do | auth: the login and its sessions | permissions | crypto | threat-model |
        iris: security of the public endpoints | güvenlik: anahtarlar ve yetkiler | arda: girişin güvenliği | şifreleme""",
    "": """latest: keeps the newest version in sync | contest: the page of the summer contest | content | elektrik: the wiring plan of the cabinet |
        protest | testimonials | attestation | greatest | fastest | author | portal | portrait | documentary | fixtures | studio |
        first: the first topic, and what is done when it is done | second: the second, related topic, and what is done when it is done |
        helper: gives the others a hand | worker1: takes the tasks the lead hands out | manager: hands out the work | north | rosa: does what is needed |
        sales: the offer for the new client | press: the kit for the papers | omar: asks the user when something is not clear |
        profile: what others see of you | checkers | building-7 | derin | deniz | art | yardımcı: ötekilere yardım eder | ikinci: işin ikinci yarısı |
        kurbağa: oyunun kahramanı | kurucu: şirketin tarihi | yapay-zeka | yapıştırma: panodan alma | testere: testere bıçağının ölçüleri | yaz |
        yaprak | denizci: haritadaki tekneler | belgesel: liman filmi | tablet | okan: ne gerekiyorsa onu yapar | ???""",
}
EACH = [(job, *(part.strip() for part in one.partition(":")[::2])) for job, those in TOLD.items() for one in " ".join(those.split()).split("|")]


@pytest.mark.parametrize(("job", "name", "task"), EACH, ids=[f"{job or 'none'}-{name.strip()}" for job, name, _ in EACH])
def test_a_members_work(job, name, task):
    assert jobs.of(name, task) == job


# Tasks as they are really given: long, the deed often behind the first comma, or said of a place the name only points at.
LONG = """
build | harbour | the harbour pages and everything under src/harbour, implements the new booking form and keeps the old one working
build | meşe | src/liman altındaki sayfalar, yeni rezervasyon formunu geliştirir, eskisini bozmaz
build | pear | pear builds the page, plum tests it
test | plum | works with pear: pear builds the page, plum tests it on small screens
test | server | tests the server under load, then reports what falls over first
test | arayüz | ekranları telefonda dener, eksikleri yazar
test | quality | keeps an eye on the edges
test | söğüt | testlerden sorumlu; eksik durumları ekler, bozulanı sahibine bildirir
review | api | reviews what the others change under src/api and says what would break
review | fig | when the others are done, reviews everything and merges it
review | çam | ayar ekranını inceleyip eksikleri listeler, sonra lidere yazar
review | baykuş | gelen kodu okur, sorunları yazar, onay verir
design | lantern | takes the settings screen, redesigns its rows and draws the missing icons. Asks before touching shared files
design | ladin | ekranların görünüşünden sorumlu, simgeleri çizer, renkleri seçer
design | melis | kartların ve düğmelerin çizimi
docs | backend | documents every endpoint and its errors
docs | bülbül | duyuru metnini yazar, İngilizceye çevirir
research | cli | investigates why the second command loses its flags and writes an action plan
research | mapper | the map and its tiles: investigates why zooming is slow, writes up the cause, then waits for a go
research | kavak | haritanın neden yavaş olduğunu araştırır, bulduğunu yazar, onay bekler
speed | swift | makes the import twice as fast without changing what it writes
speed | kartal | haritayı hızlandırır, ölçer, sonucu yazar
ops | rowan | the release: changelog, version, packages, and a dry run before the real one
data | incir | veritabanı şemasını yeniler, eski satırları taşır
 | quince | waits until the design is approved
 | olive | not the tests, only the parser itself
 | çınar | açık işleri sıralar, kolay olanları yanıtlar
"""


@pytest.mark.parametrize("line", LONG.strip("\n").splitlines())
def test_a_long_task_is_read_part_by_part(line):
    job, name, task = (part.strip() for part in line.split("|"))
    assert jobs.of(name, task) == job


def members(lines):
    return [line.split(" [")[0].split(" @")[0].partition(": ")[::2] for line in lines.splitlines() if ": " in line]


def test_every_member_tabmancer_itself_offers_is_told():
    offered = {name: jobs.of(name, task) for lines in teams.TEMPLATES.values() for name, task in members(lines)}
    assert offered == {"api": "build", "ui": "design", "tests": "test", "reproduce": "test", "fix": "build", "verify": "test",
                       "writer": "docs", "reviewer": "review"}
    assert [jobs.of(*one) for lines in teams.PEER_TEMPLATES.values() for one in members(lines)] == ["", ""]  # a topic each: nothing to tell
    assert [jobs.of(name) for name in ("review", "tests", "docs", "research")] == ["review", "test", "docs", "research"]  # unirouter's
    for name, task, *_ in demo.TEAM[1:]:
        assert jobs.of(name, task) == {"api": "build", "ui": "design", "tests": "test"}[name]


def test_each_word_belongs_to_one_work_and_each_work_has_its_gear():
    assert set(jobs.JOBS) == set(jobs.WORDS) == set(jobs.TURKISH) == set(facemarks.GEAR)
    words = [w for those in jobs.WORDS.values() for w in those.split()]
    assert len(words) == len(set(words))
    turkish = [w for those in jobs.TURKISH.values() for w in those.split()]
    assert len(turkish) == len(set(turkish)) and all(w == w.translate(jobs.FOLD) for w in turkish)


def test_anything_may_be_a_name():
    for odd in ("", " ", "-", "…", "İ", "a" * 5000, "test" * 900, "((((", "日本", "\n\n"):
        assert jobs.of(odd, odd) in ("", *jobs.JOBS)
