"""Which answer is to which note (settle), and where it was given: the lead's tab, a fresh member's, another CLI's. All made up."""

import json
import time
from datetime import datetime
from types import SimpleNamespace

import pytest
from test_inbox_take import began, claude, reply, stamp, whose, you

from tabmancer import agy, codex, inbox, settle
from tabmancer.sessions import Exit, Session, Status

BANNER = ("Which banner comes fourth: a basket on a shelf, or a window with two lamps? The picture is C:\\shop\\shots\\fourth.png "
         "(basket left, window right). I would take the basket. Until you choose, neither goes in.")
ICON = "Which icon shall the app have: A (a cup before the lamp) or B (seen from the street: a cup and plates)? I suggest B. Until then A is in."
REPORT = "Shall the correction of the tax report go into this version?"


@pytest.mark.parametrize("note, row", [
    (BANNER, "New banner\nWhich new banner shall come after the door? Both are in the picture I opened.\nShelf basket (Recommended)"),
    (ICON, "Icon\nWhich app icon shall stand on the phone? A is left in the picture, B right.\nB: seen from the street"),
    (REPORT, "1.7.0\nToday the tax report says PAID by mistake. The correction makes it 'not sent'. Shall it go in?\nYes, into this version"),
    ("Do you like the casserole (shots/casserole.png)? The next two wait for that.", "Casserole\nIs the casserole all right? It is the round brown dish.\nFine, go on"),
    ("Sepetin rengi hangisi olsun, mavi mi yeşil mi?", "Renk\nSepetin rengi mavi mi olsun, yeşil mi?\nMavi (Önerilen)"),
    ("Tabağın kapağı bu boyda kalsın mı?", "Kapak\nTabak kapağının boyu iyi mi?\nİyi"),
])
def test_a_dialog_of_the_same_matter(note, row):
    assert settle.by_dialog(note, row)


@pytest.mark.parametrize("note, row", [
    (BANNER, "Icon\nWhich app icon? In the picture A stands left and B right.\nB: seen from the street"),
    (ICON, "Phone\nHow shall we try the shop on your phone? It was never opened on one.\nI install the file myself"),
    ("Is the new look of the dish all right? The next kinds are casserole and pie.", "Casserole\nIs the casserole all right? It is the round brown dish.\nFine, go on"),
    ("Shall the cart be kept for a day when a payment fails?", "Cart\nWhich colour for the cart button?\nBlue"),
    ("Shall I publish the app to the store?", "Docs\nShall I publish the docs?\nYes, publish them"),
    ("Shall the correction of the tax report go into 1.7.0?", "Report\nShall the correction of the tax report go into 1.8.0?\nYes"),
])
def test_a_dialog_of_another_matter(note, row):
    assert not settle.by_dialog(note, row)


@pytest.mark.parametrize("picked", ["Not yet", "Later", "Skip this one", "I'm not sure", "Henüz yapmadım", "daha sonra bakarım", "Sonra", "Bekle",
                                    "Şimdi aç", "Show me first", "Type something", "", "I haven't played it yet, ask me tomorrow"])
def test_an_answer_that_puts_it_off_settles_nothing(picked):
    assert not settle.by_dialog(BANNER, f"Banner\nWhich banner comes fourth, the basket on the shelf or the window?\n{picked}")
    assert not settle.by_words(BANNER, picked or "?", True)


@pytest.mark.parametrize("picked", ["The basket", "Önce sepet, sonra vitrin girsin, ikisi de olsun", "Neither", "Hayır", "I did not like either", "Beğenmedim"])
def test_a_no_or_an_order_of_two_is_an_answer(picked):
    assert settle.by_dialog(BANNER, f"Banner\nWhich banner comes fourth, the basket on the shelf or the window?\n{picked}")


@pytest.mark.parametrize("typed, alone, answers", [
    ("the second", True, True), ("the second", False, False), ("go on", True, False), ("Devam et.", True, False), ("why?", True, False),
    ("/compact", True, False), ("show me the pictures", True, False), ("pass it on to the lead", True, False),
    ("shelf basket", False, True), ("I would take the basket on the shelf for the fourth banner, not the window", False, True),
    ("the tax in the shop's menu looks bad", False, False)])
def test_what_you_type(typed, alone, answers):
    assert settle.by_words(BANNER, typed, alone) is answers


@pytest.mark.parametrize("older, newer, same", [
    (REPORT, "One thing is left for 1.7.0: the tax report, does its correction belong in the version?", True),
    ("Shall the price be shown with tax?", "Shall the price be shown without tax?", False),
    ("Shall I publish it to PyPI?", "Shall I publish the docs?", False),
    ("May I delete the old order table and its rows?", "The old order table and its rows: are they still used?", False)])
def test_a_matter_told_anew(older, newer, same):
    assert settle.told_anew(older, newer) is same


COLOUR = "Colour\nWhich colour shall the cart button have?\nBlue"
GUEST = "Guests\nMay a guest pay without an account?\nYes"
KEY = "Stripe key\nWhere is the Stripe test key?\nIn the settings now"


@pytest.mark.parametrize("note, first, second", [
    ("Which colour for the cart button? And may a guest pay without an account?", COLOUR, GUEST),
    ("First, which colour for the cart button? Second, may a guest pay without an account? I would say blue and yes.", COLOUR, GUEST),
    ("May a guest pay without an account? I also need the Stripe test key.", GUEST, KEY),
    ("I need the Stripe test key and the colour of the cart button.", KEY, COLOUR),
    ("Sayfa açılışı böyle olsun mu? Bir de yarın sabah Stripe'ı açmanız gerekecek.",
     "Sayfa\nSayfanın açılışı ekrandaki gibi olsun mu?\nEvet", "Stripe\nStripe'ı yarın sabah açabilir misiniz?\nOnda"),
    ("Sepet penceresi A mı B mi, ödeme penceresi A mı B mi?", "Sepet\nSepet penceresi hangi düzende olsun?\nB", "Ödeme\nÖdeme penceresi hangi düzende olsun?\nA"),
])
def test_a_note_with_two_asks_waits_for_both_answers(note, first, second):
    one, other = ("dialog", first, False), ("dialog", second, False)
    assert len(settle.asks_in(note)) == 2
    assert not settle.answered(note, [one]) and not settle.answered(note, [other])
    assert not settle.answered(note, [one, ("typed", "yes", True)])
    assert settle.answered(note, [one, other]) and settle.answered(note, [other, one])


@pytest.mark.parametrize("note, asks", [  # as Haiku and Sonnet wrote theirs when they were told to name all they need (2026-12-30)
    ("Fiyat listesi (ürün adı ve fiyatlar), dükkânın gerçek adı, adres ve telefon, altta adres mi harita mı seçimi. Bunlar gelmeden sayfa eksik kalır.", 4),
    ("Site için fiyat listesi (dosya yolu ya da metin), açık adres ve harita seçimi, dükkânın adı; ayrıca renk #9a4a1c için onay.", 4),
    ("The price list, the shop's address and its name. Without them the page stays half done.", 3),
    ("Could you give me the price list, the shop's address and its name?", 3)])
def test_a_list_of_what_it_needs_does_not_go_with_the_first_of_them(note, asks):
    assert len(settle.asks_in(note)) >= asks
    for given in ("Fiyat listesi\nFiyat listesi nerede?\nMetin olarak yapıştırıyorum", "Price list\nWhere is the price list?\nI paste it here",
                  "Address\nWhat is the shop's address?\nMain street 4"):
        assert not settle.answered(note, [("dialog", given, False)])


@pytest.mark.parametrize("note", [BANNER, ICON, REPORT,
    "Bu hafta bir seçim yapmanız lazım: fatura düzeltmesi yeni sürüme girsin mi? Ayrıntısı altta.",
    "Dükkânın simgesi hangisi olsun: A (lambanın önünde fincan, altında tabak) mı, B (sokaktan bakınca fincanlar ve raf) mi? Ben B'yi öneriyorum.",
    "Yeni tabağı (shop/shots/tabak.png) beğendin mi? Beğenirsen iki çeşit daha çiziyoruz, içine sinmeyen bir yer varsa önce orası düzelir."])
def test_a_choice_with_its_reasons_is_one_ask(note):
    assert len(settle.asks_in(note)) == 1


# what Sonnet left in a try on 2026-12-30: all it needed, then what was open after its dialog, then that once more
FIRST = ("Fırın sitesi için fiyat listeniz (ürün adları ve fiyatlar; buraya yapıştırın), fırının gerçek adı (şimdilik 'Mahalle Fırını' yazıyor), "
         "adres mi harita mı kararınız ve açık adres; ayrıca ana renk ve yazı tipi için onayınız gerekiyor.")
THEN = "Fırın sitesini bitirmek için tek mesajda şunları yazın: ürün adları ve fiyatları, fırının gerçek adı, açık adresi."
AGAIN = "Fırın sitesini bitirmek için ürün adları ve fiyatları, fırının gerçek adı ve açık adresi gerekiyor."


def test_what_is_open_still_and_said_again_is_one_note():
    dialogs = [("dialog", "Adres/harita\nSayfanın altında adres mi olsun, harita mı?\nAdres (Önerilen)", False),
               ("dialog", "Ana renk\nSitenin ana rengi ne olsun?\nSıcak kahverengi (Önerilen)", False),
               ("dialog", "Yazı tipi\nSayfada yazı tipi ne olsun?\nKarışık (Önerilen)", False)]
    assert settle.told_anew(THEN, AGAIN)
    assert settle.answered(FIRST, [*dialogs, ("told", THEN, False)])
    assert not settle.answered(FIRST, dialogs) and not settle.answered(FIRST, [*dialogs[1:], ("told", "Fırının gerçek adı nedir?", False)])
    assert not settle.answered("Which icon, A or B?", [("told", "Which icon for the phone, A or B?", False)])


@pytest.mark.parametrize("older, newer", [("Shall the price be shown with tax?", "Shall the price be shown, not with tax?"),
                                          ("The key for the test shop is missing.", "The key for the live shop is missing.")])
def test_a_no_or_another_word_makes_another_matter(older, newer):
    assert not settle.told_anew(older, newer) and not settle.told_anew(newer, older)


def test_one_that_says_half_of_it_anew_does_not_replace_it():
    both = "May a guest pay without an account? And which colour for the cart button?"
    assert not settle.told_anew(both, "Before the release: may a guest really pay without an account, or not?")


# --- where it was answered ---------------------------------------------------------------------------------

NOW = time.time()


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    global NOW
    NOW = time.time()  # of this test: in a full run it comes minutes after the file was read, and "a moment ago" must be so
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(inbox, "_done", set())
    began(NOW - 3600)


def dialog(question, picked, at, head="Banner"):
    asked = {"questions": [{"question": question, "header": head, "options": []}]}
    call = reply("", at) | {"uuid": f"q{at}"}
    call["message"] = {"role": "assistant", "stop_reason": "tool_use", "content": [{"type": "tool_use", "id": f"t{at}", "name": "AskUserQuestion", "input": asked}]}
    return [call, you([{"type": "tool_result", "tool_use_id": f"t{at}", "content": "Your questions have been answered"}], at + 1,
                      toolUseResult=asked | {"answers": {question: picked}})]


def shop(**sessions):
    team = SimpleNamespace(name="shop", lead=SimpleNamespace(name="lead"), created="", first="")
    return {"shop": SimpleNamespace(team=team, sessions=sessions)}


def left(words=BANNER, sid="s1", ago=100, **more):
    return inbox.leave(words, session_id=sid, at=time.time() - ago, **({"who": "cart", "team": "shop"} | more))


def open_now():
    return [n.words for n in inbox.notes() if not n.away]


def test_a_members_note_goes_by_its_leads_dialog_and_never_by_what_the_lead_is_typed(tmp_path):
    left()
    member = claude(tmp_path, you("go", NOW - 200), reply("Done.", NOW - 90))
    typed = claude(tmp_path, you("go", NOW - 200), reply("Hm.", NOW - 90), you("the second", NOW - 60), sid="s2")
    inbox.take([member, typed], whose, shop(lead=typed, cart=member))
    assert open_now() == [BANNER]
    asked = claude(tmp_path, you("go", NOW - 200), *dialog("Which new banner comes fourth?", "Shelf basket", NOW - 50), sid="s2")
    inbox.take([member, asked], whose, {})  # a session of nobody's team
    assert open_now() == [BANNER]
    inbox.take([member, asked], whose, shop(lead=asked, cart=member))
    assert open_now() == []


def test_the_lead_tells_a_members_matter_anew(tmp_path):
    left(REPORT)
    lead, member = claude(tmp_path, you("go", NOW - 200), sid="s2"), claude(tmp_path, you("go", NOW - 200))
    again = left("One thing is left for 1.7.0: the tax report, does its correction belong in the version?", sid="s2", ago=50, who="lead")
    inbox.take([lead, member], whose, shop(lead=lead, cart=member))
    assert open_now() == [again.words]


def test_a_short_word_is_to_the_question_the_turn_ended_with(tmp_path):
    left(team="")
    inbox.take([claude(tmp_path, you("go", NOW - 200), reply("Shall I open a pull request?", NOW - 90), you("yes", NOW - 60))], whose)
    assert open_now() == [BANNER]
    inbox.take([claude(tmp_path, you("go", NOW - 200), reply("All done.", NOW - 90), you("the first", NOW - 59))], whose)
    assert open_now() == []


def test_one_brought_back_is_never_put_away_by_itself_again(tmp_path):
    note = left(team="")
    session = claude(tmp_path, you("go", NOW - 200), *dialog("Which new banner comes fourth?", "Shelf basket", NOW - 50))
    inbox.take([session], whose)
    assert open_now() == []
    inbox.bring_back([note.id])
    inbox._unlike.clear()  # another start of tabmancer
    inbox.take([session], whose)
    assert open_now() == [BANNER]


def test_two_answers_far_apart_close_a_note_with_two_asks(tmp_path):
    left("Which colour for the cart button? And may a guest pay without an account?", team="")
    turns = [you("go", NOW - 200), *dialog("Which colour shall the cart button have?", "Blue", NOW - 60, "Colour")]
    inbox.take([claude(tmp_path, *turns)], whose)
    assert len(open_now()) == 1
    inbox.take([claude(tmp_path, *turns, *dialog("May a guest pay without an account?", "Yes", NOW - 40, "Guests"))], whose)
    assert open_now() == []


def test_a_message_that_came_over_the_bus_reached_it_too(tmp_path):
    left(team="")
    press = inbox.ask_me(inbox.notes())
    inbox.mark_asked(press)
    call = reply("", NOW - 40, tool=True)
    heard = you([{"type": "tool_result", "tool_use_id": f"t{NOW - 40}", "content": f"from you: {press}"}], NOW - 39)
    inbox.take([claude(tmp_path, you("go", NOW - 200), call, heard)], whose)
    assert open_now() == [BANNER] and inbox.notes()[0].asked
    inbox.take([claude(tmp_path, you("go", NOW - 200), call, heard, reply(f"[inbox settled {press.id}] 1", NOW - 30))], whose)
    assert open_now() == []


# --- the other CLIs: records in their shape, neither tried live ---------------------------------------------

def test_agy_asks_answers_and_settles(tmp_path):
    left(sid="a1", team="", cli="agy")
    left(ICON, sid="a1", team="", cli="agy")
    press = inbox.ask_me(inbox.notes()[:1], "agy")  # the icon
    inbox.mark_asked(press)
    questions = json.dumps([{"question": "Which banner comes fourth, the basket on the shelf or the window?"}])
    path = tmp_path / "transcript.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in [
        {"type": "PLANNER_RESPONSE", "created_at": stamp(NOW - 60), "status": "DONE", "content": "", "tool_calls": [{"name": "ask_question", "args": {"questions": questions}}]},
        {"type": "GENERIC", "created_at": stamp(NOW - 50), "status": "DONE", "content": "The basket"},
        {"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": stamp(NOW - 40), "content": f"<USER_REQUEST>{press}</USER_REQUEST>"},
        {"type": "PLANNER_RESPONSE", "created_at": stamp(NOW - 30), "status": "DONE", "content": f"B it is.\n\n[inbox settled {press.id}] 1"}]), encoding="utf-8")
    meta = agy._read_transcript(path)
    session = Session("a1", path, cli="agy", exit=Exit.RUNNING, status=Status.RUNNING, answers=agy._for_you("a1", meta, "answers"),
                      last_active=datetime.fromtimestamp(NOW - 30))
    assert [row[2] for row in session.answers] == ["dialog", "heard", "settled"]
    inbox.take([session], whose)
    assert open_now() == []


@pytest.mark.parametrize("said, stays", [("The basket", False), ("The user cancelled", True)])
def test_codex(tmp_path, said, stays):
    left(sid="c1", team="", cli="codex")
    path = tmp_path / "codex" / "sessions" / "2026" / "12" / "28" / "rollout-2026-12-28T10-00-00-c1.jsonl"
    path.parent.mkdir(parents=True)
    asked = json.dumps({"questions": [{"id": "banner", "header": "Banner", "question": "Which banner comes fourth, the basket on the shelf or the window?"}]})
    rows = [("session_meta", {"id": "c1", "cwd": "/demo/shop", "originator": "codex-tui"}, 61), ("event_msg", {"type": "user_message", "message": "go"}, 60),
            ("response_item", {"type": "function_call", "name": "request_user_input", "call_id": "k", "arguments": asked}, 50),
            ("response_item", {"type": "function_call_output", "call_id": "k", "output": said}, 40)]
    path.write_text("".join(json.dumps({"timestamp": stamp(NOW - ago), "type": kind, "payload": what}) + "\n" for kind, what, ago in rows), encoding="utf-8")
    session = codex.read(path)
    session.exit = Exit.RUNNING
    inbox.take([session], whose)
    assert open_now() == ([BANNER] if stays else [])
