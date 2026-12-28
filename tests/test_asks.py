"""What a reply wants of you (asks.py): the inbox makes a note of it, so a wrong one is worse than none."""

import time

import pytest

from tabmancer import asks


@pytest.mark.parametrize(("reply", "words"), [
    ("All green. Shall I open a pull request?", "Shall I open a pull request?"),
    ("Done.\n\nWhich one do you want, A or B?\n\nBoth are drawn in options.png.", "Which one do you want, A or B?"),
    ("Two things are open:\n1. Should we keep the old rows?\n2. May I drop the index?\n\nThe rest is in.",
     "Should we keep the old rows?\nMay I drop the index?"),
    ("The build is in. I need the API key to go on.", "I need the API key to go on."),
    ("I still need your approval for the release.", "I still need your approval for the release."),
    ("The migration is written and waits for your OK.", "The migration is written and waits for your OK."),
    ("Everything is ready, waiting for your decision on the name.", "Everything is ready, waiting for your decision on the name."),
    ("Please confirm the two names below.", "Please confirm the two names below."),
    ("I'll push it once you approve.", "I'll push it once you approve."),
    ("**Is it okay to delete `old.db`?**", "Is it okay to delete old.db?"),
    ("Do you want me to push it? (It is only on your disk.)", "Do you want me to push it?"),
    ("I need two things from you:\n- the name of the shop\n- its colour\n\nThen I go on.",
     "I need two things from you:\nthe name of the shop\nits colour"),
    ("Üç yol var. Hangisini istersin?", "Üç yol var. Hangisini istersin?"),
    ("Devam etmem için onayın gerekiyor.", "Devam etmem için onayın gerekiyor."),
    ("Testler geçti. Şimdi yayınlayayım mı?\n\nDeğişenler:\n- sepet\n- form", "Testler geçti. Şimdi yayınlayayım mı?"),
    ("Sayfa için kararınızı bekliyorum.", "Sayfa için kararınızı bekliyorum."),
    ("Bu renk uygun mu, yoksa mavi mi kalsın?", "Bu renk uygun mu, yoksa mavi mi kalsın?"),
    ("Yedeği aldınız mı? Almadıysanız bekleyelim.", "Yedeği aldınız mı?"),
    ("Lütfen anahtarı gönder.", "Lütfen anahtarı gönder."),
    ("Şunu söyler misin: yenisi daha iyi mi? Evet dersen alırız.", "Şunu söyler misin: yenisi daha iyi mi?"),
    ("It works.\n\n**Open**\n- I don't have the address of your weather service. You need to set WEATHER_URL before you run it.",
     "I don't have the address of your weather service.\nYou need to set WEATHER_URL before you run it."),
    ("The page is up. The Stripe key is still missing.", "The Stripe key is still missing."),
    ("I still don't have access to the shop's account.", "I still don't have access to the shop's account."),
    (("**Açık kalanlar**\n- Servisin gerçek adresi ve ofisin şehri bende yok. Çalıştırmadan önce `CITY` değerini ayarlamanız gerekiyor.\n"
     "- Kod JSON bekliyor.\n\n**Önerilen adım:** Testi bir kez daha çalıştırın."),
     "Servisin gerçek adresi ve ofisin şehri bende yok.\nÇalıştırmadan önce CITY değerini ayarlamanız gerekiyor."),
    ("Oturum kapanmış; imza için girişiniz gerekiyor.", "Oturum kapanmış; imza için girişiniz gerekiyor."),
    ("Silmek için iznin gerekiyor.", "Silmek için iznin gerekiyor."), ("Yayın için imzanız lazım.", "Yayın için imzanız lazım."),
    ("The release needs your signature.", "The release needs your signature."), ("Your sign-in is needed for the upload.", "Your sign-in is needed for the upload."),
    ("The push needs your permission.", "The push needs your permission."),
    ("The device shows a code. Tell me when it is there.", "Tell me when it is there."),
    ("Two things are still open on your side: the logo and the name.", "Two things are still open on your side: the logo and the name."),
    ("Pick one: A keeps the old addresses, B redirects them.", "Pick one: A keeps the old addresses, B redirects them."),
    ("You'll need to accept the licence in the browser before the download works.", "You'll need to accept the licence in the browser before the download works."),
    ("Everything is staged for the release.\n\nShall I?", "Everything is staged for the release. Shall I?"),
    ("It is built. " + "It has a long story behind it, " * 8 + "so to say. Shall I?", "Shall I?"),
    ("Step 3 can't be undone, so I'd like your OK first.", "Step 3 can't be undone, so I'd like your OK first."),
    ("To test it on real data I need a file from last month's export.", "To test it on real data I need a file from last month's export."),
    ("What's left is your call: ship it now, or wait a day.", "What's left is your call: ship it now, or wait a day."),
    ("The address is wrong. Please give me the right one.", "Please give me the right one."),
    ("Beş sorunun cevabını bekliyorum.", "Beş sorunun cevabını bekliyorum."),
    ("Geçen sefer sormuştum: kabloyu taktın mı?", "Geçen sefer sormuştum: kabloyu taktın mı?"),
])
def test_what_waits_for_you(reply, words):
    assert asks.wanted(reply) == words


@pytest.mark.parametrize("reply", [
    "", "Done. All 14 tests pass.",
    "Why did it fail? The cache was stale. I cleared it.",
    "Neden bozuldu? Önbellek eskiydi, temizledim.",
    "It is in. Anything else?", "Done! Is there anything else I can help you with?", "Let me know if you have any questions.",
    "Want me to explain more?", "Would you like me to walk you through it?", "Would you like more details?", "Does that make sense?",
    "Hazır. Başka bir isteğin var mı?", "Daha detaylı anlatayım mı?", "Başka sorun var mı?", "İstersen testleri de yazarım.",
    "The page asks \"Shall I go on?\" twice.", "The test says 'Are you sure?' and passes.",
    "```\nShall I go on?\n```\nThat is the text of the page.",
    "> Shall I open a pull request?\n\nThat is what it said, and I did.",
    "| Question | Answer |\n|---|---|\n| Shall I? | yes |",
    "## What should we do?\nNothing, it is mended.",
    "You need to call close() before you use it again.", "If you want to run it offline, you need to set CACHE.",
    "Each time you need to add the row by hand.", "The parser says the key is missing a colon.", "I don't have an opinion on the name.",
    "The key is missing from the old file, so I read the new one.", "To do that you need to set the flag; I left it off.",
    "Her açılışta saati düzeltmen gerekiyor.", "Onlara göndereceksen önce paylaşıma açman gerekiyor.",
    "Virgül eksik kalırsa geri dönmen gerekiyor.", "Eskiden elle yüklemeniz gerekiyordu.", "Yükleme yetkisi bende yok, kural böyle.",
    "Your approval is not needed.", "Your password is no longer required.", "İzniniz gerekmiyor.", "Girişiniz gerekiyordu, artık açık.",
    "Tell me if you want more of it.", "You need to pass --force if the folder is not empty.", "You need to install Node 20 or newer to run it.",
    "The logs tell me when it stopped.", "It picks one at random.",
    "Added the FAQ:\n\n- How do I sign in?\n- Can I change my plan?\n- Where are my invoices?\n\nThe page is up.",
    "To run them I need to start the server first.", "To run them I need the old fixture, so I put it back.",
    "I need one more look at the tests before I'm done.",
    "You don't need to do anything.", "No need for your approval, it is a small one.", "If you want, I can add a test.",
    "Lead'in yanıtını bekliyorum.", "Bu teknik bir karar, sizin onayınızı gerektirmiyor.", "Onayına gerek yok, küçük bir iş.",
    "Bitince haber veririm.", "The API needs a key for each call.", "The form awaits your users' input.",
])
def test_what_does_not(reply):
    assert asks.wanted(reply) == ""


def test_a_note_left_on_purpose():
    reply = ("The cart is in.\n\n[inbox needs] The shop's API key is missing. Put it into the\nsettings page, please.\n\n"
             "- [Inbox tells]: **The old log** is 4 GB.\nNow the form.")
    assert asks.left(reply) == [("needs", "The shop's API key is missing. Put it into the settings page, please."),
                                ("tells", "The old log is 4 GB. Now the form.")]
    assert asks.left("**[inbox needs]** Which colour?") == [("needs", "Which colour?")]
    assert asks.wanted(reply + "\n\nShall I go on?") == ""  # it left what it needs


@pytest.mark.parametrize("reply", [
    "I write [inbox needs] before a note.", "`[inbox needs] Which colour?`", "```\n[inbox needs] Which colour?\n```",
    "> [inbox needs] Which colour?", "[inbox needs]", "[inbox needs] ...", "[inbox needs] <words>", "[inbox asks] Which colour?",
])
def test_words_about_notes_are_none(reply):
    assert asks.left(reply) == []


def test_a_reply_without_its_notes():
    reply = "The cart is in.\n\n[inbox needs] The key is missing. Put it into\nthe settings.\n\nNow the form.\n- [inbox tells] The log is 4 GB.\n- the page"
    assert asks.rest(reply) == "The cart is in.\n\nNow the form.\n- the page"
    assert asks.rest("[inbox needs] Which colour?") == ""
    for whole in ("No note.\n\n\n\nAt all.", "`[inbox needs] Which colour?` is how\n\n\nit is written."):
        assert asks.rest(whole) == whole


@pytest.mark.parametrize(("old", "new", "again"), [
    ("Hava servisinizin adresi ne? Örnek bir istek ve yanıt da lazım; anahtar gerekiyorsa adını yazın, anahtarın kendisini buraya yapıştırmayın.",
     "Hava servisinizin adresi, örnek bir istek ve yanıtı nedir? Anahtar gerekiyorsa yalnız nasıl gönderildiğini yazın, anahtarın kendisini değil.", True),
    ("What is the address of your weather service?", "Which address does your weather service have?", True),
    ("Ofisin şehri hangisi?", "Hava servisinizin adresi ne?", False),
    ("What is the address of your weather service?", "What is the address of your weather service's backup?", False),
    ("What is the address of your weather service's backup?", "What is the address of your weather service?", False),
    ("Which colour should the cart's header have?", "Which colour should the cart's footer have?", False),
    ("What does plan 1 cost in the shop?", "What does plan 2 cost in the shop?", False),
    ("May I delete the old log files?", "May I keep the old log files?", False),
    ("What is the address of the weather service? And may I delete the old log?", "What is the address of the weather service?", False),
    ("The shop's API key is missing.", "The shop's API address is missing.", False),
    ("When should the new shop page go live?", "Where should the new shop page go live?", False),
    ("Did you delete the old log files?", "May I delete the old log files?", False),
    ("Eski sunucuyu bu akşam kapat.", "Eski sunucuyu bu akşam kapatma.", False),
    ("Send the invoice to the shop.", "Send the invoice from the shop.", False),
    ("Is the shop's check done today?", "Is the shop's checkin done today?", False),
    ("The old shop page is needed.", "The old shop page is not needed.", False),
    ("Which city?", "Which city, please?", False),  # too short to be sure
])
def test_a_note_said_again(old, new, again):
    assert asks.said_again(old, new) is again


def test_two_notes_of_one_matter():
    assert asks.same_matter("Ofisin şehri hangisi, hava servisinin adresi ne?", "Hava servisinin gerçek adresi ve ofisin şehri bende yok.")
    assert asks.same_matter("Which city is the office in? Until I know, it is a setting.", "I don't have the city of your office.")
    assert not asks.same_matter("Which colour should the cart have?", "Shall I open a pull request for the cart?")
    assert not asks.same_matter("Bunun için hangisini istersin?", "Yayın için hangi günü istersin?")


def test_what_a_session_is_told_can_stand_on_a_command_line():
    assert not set(asks.TOLD) & set("\"';%&|<>^`$\n") and len(asks.TOLD) < 520
    assert asks.left(asks.TOLD) == [] and asks.MARK in asks.TOLD


@pytest.mark.parametrize("piece", ["a. ", "*", "[", "- ", "a\n", "_a", "[inbox needs] a b\n", "you ", "i need ", "'a ", "mi ", "Shall I? ", "senden "])
def test_a_long_reply_is_soon_read(piece):
    began = time.perf_counter()
    asks.wanted(piece * (400_000 // len(piece)))
    assert time.perf_counter() - began < 1
