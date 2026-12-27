"""What a message is (messagekind.py): the sign on the map must never be a wrong one."""

import pytest

from tabmancer import messagekind
from tabmancer.messagekind import (
    ALL,
    ANSWER,
    DONE,
    HANDOVER,
    PLAIN,
    QUESTION,
    REPORT,
    TROUBLE,
    Talks,
    kind_of,
)

WORDS = "The form now reads the new field and the page shows it under the total."


@pytest.mark.parametrize("gist", [
    "May I change two lines in cart.py?", "How far is the form?", "Form taken; does it hold with long names?", "Names agreed, ok?",
    "Form accepted; two questions", "Bunu ben mi yapayım?", "Bir sorum var", "Hangi dalda çalışıyorsun?",
])
def test_a_gist_that_asks_is_a_question(gist):
    assert kind_of(WORDS, gist) == QUESTION


@pytest.mark.parametrize("gist", ["The ? key is drawn", "? list drawn again", "The user said 'why so slow?', so it goes first", "No questions left"])
def test_the_sign_a_key_or_somebody_elses_question_is_none(gist):
    assert kind_of(WORDS, gist) == PLAIN


def test_without_a_gist_only_a_short_message_that_ends_in_one_asks():
    assert kind_of("I read the form. Which branch is it on?") == QUESTION
    assert kind_of("The form asks 'really?' twice. " + WORDS) == PLAIN
    assert kind_of("Which branch? " + "The form is long and has many parts to look at. " * 12) == QUESTION  # it opens with it
    assert kind_of("The form is long and has many parts to look at. " * 12 + "Is it?") == PLAIN  # one small question at its end


@pytest.mark.parametrize("gist", [
    "Form ready: 3 pictures", "All landed; quiet till I write", "Both faults mended on branch cart", "Three small bugs are fixed", "Tests passed on Linux",
    "Done, thank you", "The form is finished", "Form hazır", "Üç hata düzeltildi", "Testler geçti, dal yayınlandı", "İş bitti", "SEPET HAZIR",
])
def test_good_news(gist):
    assert kind_of(WORDS, gist) == DONE


@pytest.mark.parametrize("gist", [
    "The form is not ready", "Form not done yet", "Write when it is ready", "Patch half done, notes kept", "Restart at eight: save, then answer 'ready'",
    "To be merged tomorrow", "The form should be fixed first", "A fixed width for the names", "Form hazır değil", "Hazır olunca yaz", "Bitince haber ver",
    "The done state in the list", "ready-made parts for the form", "Form is ready soon", "Draw the signs: question, done, trouble, plain",
])
def test_what_is_only_hoped_for_is_no_good_news(gist):
    assert kind_of(WORDS, gist) == PLAIN


@pytest.mark.parametrize("gist", [
    "The form crashes on an empty cart", "Suite failed on Linux", "3 real bugs in the cart", "I am stuck on the login", "Usage limit: stop here",
    "The page is broken since noon", "Sepet çöktü", "Testte takıldım", "İki hata var", "Giriş çalışmıyor",
])
def test_trouble(gist):
    assert kind_of(WORDS, gist) == TROUBLE


@pytest.mark.parametrize("gist", [
    "No errors on Linux", "6,184 passed, none failed", "0 failures, clean", "The crash is gone", "Look for bugs in the cart", "bar-faults taken over",
    "Error colours for the form", "errors.py split in two", "Crash fix, first try", "Hata yok", "Hatasız geçti sayılır", "Sorun kalmadı, hata yok",
    "Form ready; 2 bugs left in the cart", "Excellent, those four faults were worth it", "Broken links: never again", "The cart holds; 2 faults and a pixel",
])
def test_no_red_sign_for_trouble_that_is_over_or_mixed(gist):
    assert kind_of(WORDS, gist) != TROUBLE


def test_the_words_can_take_a_gists_trouble_back():
    assert kind_of("Suite failed once, then it passed.", "Suite failed on Linux") == PLAIN
    assert kind_of("Two bugs came up and both are fixed now.", "2 bugs in the cart") == PLAIN


@pytest.mark.parametrize("gist", ["cart.py is yours", "Everything handed over", "Handover: the cart", "Sepeti sana devrediyorum", "The form is yours now; a picture first"])
def test_handed_over(gist):
    assert kind_of(WORDS, gist) == HANDOVER


@pytest.mark.parametrize("gist", ["Yes, take both", "No: keep the old one", "You were right about the cart", "Evet, ikisi de", "Hayır, kalsın", "Tamam, başla"])
def test_yes_and_no_answer(gist):
    assert kind_of(WORDS, gist) == ANSWER


def test_no_at_the_start_of_something_else_is_no_answer():
    assert kind_of(WORDS, "No heavy runs until eight") == PLAIN


def test_long_is_a_report_when_it_is_nothing_else():
    long = "One more line about the cart. " * 60
    assert kind_of(long, "What I saw in the cart") == REPORT
    assert kind_of(long, "Cart ready") == DONE
    assert kind_of(WORDS, "What I saw in the cart") == PLAIN


def test_to_all_is_to_all_whatever_it_says():
    assert kind_of(WORDS, "Cart ready", to_all=True) == ALL


@pytest.mark.parametrize("words", ["", "   ", "\n\n", "?", "...", "🙂", "a" * 50_000, "'" * 5000, "\"?" * 5000, "(" * 5000], ids=range(10))
def test_nothing_to_read_is_plain_and_quick(words):
    assert kind_of(words) in (PLAIN, QUESTION)
    assert kind_of(words, words) in (PLAIN, QUESTION)


def test_how_long_it_is():
    assert Talks().hear("a", "b", 0.0, "three small words").words == 3


def test_an_answer_knows_what_it_answers():
    talks = Talks()
    assert talks.hear("lead", "api", 100.0, "How far is it?").kind == QUESTION
    got = talks.hear("api", "lead", 160.0, "Half of it is drawn, the rest comes at noon.")
    assert (got.kind, got.answer, got.to) == (ANSWER, True, 100.0)
    again = talks.hear("api", "lead", 170.0, "And the names are in too.")
    assert (again.kind, again.answer, again.to) == (PLAIN, False, None)  # answered once


def test_an_answer_to_what_was_no_question_keeps_its_own_kind():
    talks = Talks()
    talks.hear("lead", "api", 0.0, "Please draw the cart.")
    got = talks.hear("api", "lead", 300.0, "Cart ready: two pictures.")
    assert (got.kind, got.answer, got.to) == (DONE, True, 0.0)


def test_trouble_that_answers_a_question_stays_trouble():
    talks = Talks()
    talks.hear("lead", "api", 0.0, "How far is the cart?")
    got = talks.hear("api", "lead", 60.0, "The cart crashes on an empty list.")
    assert (got.kind, got.answer, got.to) == (TROUBLE, True, 0.0)


def test_what_comes_much_later_answers_only_when_it_says_so():
    talks = Talks()
    talks.hear("lead", "api", 0.0, "May I take the cart?")
    assert talks.hear("api", "lead", messagekind.SOON + 60, "The names are in.").kind == PLAIN
    talks.hear("lead", "api", 10_000.0, "May I take the form?")
    assert talks.hear("api", "lead", 10_000.0 + messagekind.SOON + 60, "Yes, take it.").to == 10_000.0


def test_a_question_back_is_a_question():
    talks = Talks()
    talks.hear("lead", "api", 0.0, "May I take the cart?")
    got = talks.hear("api", "lead", 20.0, "Which part of it?")
    assert (got.kind, got.answer) == (QUESTION, True)


def test_others_and_a_message_to_all_answer_nothing():
    talks = Talks()
    talks.hear("lead", "api", 0.0, "How far is it?")
    assert not talks.hear("ui", "lead", 10.0, "The page is drawn.").answer
    assert not talks.hear("api", "all", 20.0, "I stop at noon.", to_all=True).answer
    assert talks.hear("api", "lead", 30.0, "Nearly there.").kind == ANSWER


def test_only_the_last_word_of_each_two_is_kept():
    talks = Talks()
    for n in range(500):
        talks.hear("a", "b", float(n), "More of it.")
    assert len(talks.last) == 1


@pytest.mark.parametrize("words", [
    "Thanks!", "thank you so much", "Teşekkürler", "tesekkurler", "çok teşekkür ederim", "Sağ ol", "sag olun", "Eline sağlık", "ellerine saglik, harika olmuş",
    "Thanks for fixing the tests", "ok thanks", "Harika!", "süper olmuş", "Great work", "Perfect."])
def test_a_short_message_that_is_mostly_thanks(words):
    assert messagekind.is_thanks(words)


@pytest.mark.parametrize("words", [
    "Thanks, that is wrong", "thanks for nothing", "thanks, now commit it", "Thanks! Push it", "teşekkürler, devam et", "sağ ol, bunu da düzelt",
    "", "thanks but it is still broken", "Teşekkürler ama hala çalışmıyor", "no thanks", "Thanks, now run all of the tests and push the branch",
    "teşekkürler, şimdi testleri çalıştır", "Can you say thanks?", "harika bir fikir, hemen başla", "great, but the bar is broken", "Now the tests",
    "Sağdaki kutuyu sola al", "add a thank you page to the shop", "Thanks. " + "And then this too. " * 6])
def test_what_says_more_than_thanks_is_none(words):
    assert not messagekind.is_thanks(words)
