"""More of what a reply asks of you, or does not (asks.wanted): how Claude ends its turns in English, and some in Turkish.
A wrong note is worse than none, so every WRONG here is a fault; of the asks, those a turn mostly ends with."""

import pytest

from tabmancer import asks

ASKS = [
    "I've finished the refactor and all tests pass. Want me to commit this?",
    "The fix is in place. Should I also update the changelog?",
    "There are two ways to do this:\n\n1. Keep the old API and add a wrapper\n2. Break it\n\nWhich would you prefer?",
    "There are two ways to do this:\n\n1. Keep the old API\n2. Break it\n\nI'd go with the first. Let me know which one you'd like.",
    "Before I delete the 14 branches, can you confirm that none of them is needed?",
    "I couldn't push: the remote asks for a password. Could you run `git push` yourself?",
    "You'll need to run `gh auth login` first; then I can open the pull request.",
    "Please run `! gcloud auth login` and tell me when it's done.",
    "What should the default be, 10 or 20?",
    "How would you like to handle the old rows?",
    "Would you rather have it as a tab or a panel?",
    "One question before I start: is the staging database safe to wipe?",
    "Three questions:\n- Which region should it run in?\n- Who may see the page?\n- What is the budget?",
    "Everything is staged. Say the word and I'll push.",
    "I'll wait for your go-ahead before touching the live site.",
    "I have not pushed anything. Tell me if I should.",
    "I stopped here because the next step deletes data. Do you want to proceed?",
    "OK to delete them?",
    "Can you paste the full error message here?",
    "I need your decision on two points before I continue.",
    "Your call: keep both, or drop the old one?",
    "Commit edeyim mi?",
    "Hepsi hazır, push'layayım mı yoksa bekleyeyim mi?",
    "İki seçenek var:\n1. Eski sürümü tutmak\n2. Yenisine geçmek\n\nHangisiyle devam edeyim?",
    "Devam edebilmem için API anahtarı lazım.",
    "Bunu senin yapman gerekiyor: konsoldan alan adını doğrula.",
    "Onay verirsen yayınlıyorum.",
    "Şu komutu çalıştırıp çıktısını bana yazar mısın?",
    "Kararı sana bırakıyorum: A mı, B mi?",
    "Ne yapmamı istersin?",
]
NONE = [
    # it asks and answers itself
    "Should we worry about the cache? No, it is rebuilt on start.",
    "Can we trust the clock? Not across machines, so I use a counter.",
    "Do you need a restart afterwards? No.",
    "When should you use it? When the list is longer than a page.",
    "So what do you do if it fails? Run it again; it goes on where it stopped.",
    "How do we know it works? The new test fails without the fix.",
    "FAQ:\n- Can I use it offline? Yes.\n- Do I need an account? No.",
    "Would this ever be null? No: the caller checks it.",
    "What does this mean for users? Nothing changes for them.",
    "Dosya silinecek mi? Hayır, yalnızca taşınıyor.",
    "Sormuştun: bu renk uygun mu? Evet, kontrast yeterli.",
    # it tells what somebody else asks or waits for
    "The reviewer asked: should we keep the old rows? I kept them.",
    "You asked whether we should cache it. I did, for an hour.",
    "The bot posts \"Do you want to continue?\" and waits for your reply in Slack.",
    "The worker awaits your input stream and closes it.",
    "The dialog now asks the user whether to save, and waits for their answer.",
    "Kullanıcıya \"Silinsin mi?\" diye soruyor.",
    "Kullanıcı onay verirse siliniyor.",
    "Sunucunun cevabını bekliyorum, iki dakika sürer.",
    # what it needs is no matter of yours
    "I need to run the tests first, then I'll continue.",
    "I need the parser to run before the linter, so I moved it.",
    "After you sign in, I can see the token refresh in the log.",
    "Once you restart the app, you will see it.",
    # polite, or offered
    "All 214 tests pass. Let me know if you'd like any changes.",
    "Done. Let me know how it goes!",
    "Need anything else from me?",
    "Next steps, if you want:\n- Should we add dark mode?\n- Could we cache the images?",
    "Please note that the first run takes longer.",
    "Please see the README for the details.",
    "Testler geçti. Başka bir şey lazım olursa yaz.",
    "İstersen devam edebilirim.",
]


@pytest.mark.parametrize("reply", ASKS)
def test_it_waits_for_you(reply):
    assert asks.wanted(reply)


@pytest.mark.parametrize("reply", NONE)
def test_it_does_not(reply):
    assert asks.wanted(reply) == ""


def test_something_told_is_no_answer_to_what_it_asks():
    """A note that tells is another matter than the question at the end of the same reply."""
    assert asks.wanted("The cart is in.\n\n[inbox tells] The old log is 4 GB.\n\nShall I open a pull request?") == "Shall I open a pull request?"
    assert asks.wanted("[inbox needs] The key is missing.\n\nShall I go on without it?") == ""


@pytest.mark.parametrize("first, then", [
    ("I need the contract text for the start page.", "I need the content text for the start page."),
    ("Which internal address should the mail server use?", "Which international address should the mail server use?"),
    ("Shall the price be shown with tax?", "Shall the price be shown without tax?"),
    ("The key for the shop is missing. Where is the test one?", "The key for the shop is missing. Where is the live one?"),
])
def test_two_needs_a_word_apart_are_two(first, then):
    """The first would be put away unread for the second, left later in the same turn."""
    assert not asks.said_again(first, then)
