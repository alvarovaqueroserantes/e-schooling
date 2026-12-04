"""Cards for review, and the two claims they must not make.

A deck is small and looks harmless, which is what makes both of its failure modes
easy to ship:

  * **a card with a wrong or missing back.** Whoever turns it over learns that
    the deck is not to be trusted, and after that the whole thing is furniture.
    So a card needs both halves or it is not made, and a quiz whose key cannot be
    read yields nothing rather than a guess.
  * **pretending to know what the child has forgotten.** Real spaced repetition
    schedules on whether they got it right. This platform records that a week was
    taught and never how it went, and it refuses to grade — so the schedule is a
    function of the calendar and says so. A card is here because time passed.
"""

from flashcards import (
    AFTER,
    cards_from,
    deck,
    due,
    plain,
    question_of,
    render,
)

QUIZ = """1. Who was made from clay?
a) Enkidu
b) Utnapishtim
c) Gilgamesh

2. What did Gilgamesh seek after Enkidu died?
a) A new palace
b) Immortality
c) The divine bull

3. Explain in your own words why his failure still made him a hero.

**Answers**

1. Correct: (a) "Enkidu"
   Why: the source says the gods made Enkidu from clay.
   (b) "Utnapishtim" — they have the survivor and the companion swapped.

2. Correct: (b) "Immortality"
   Why: he sets out on a quest for immortality.
"""


def test_a_card_is_the_question_and_the_answers_own_words():
    cards = cards_from(QUIZ)
    assert [c["number"] for c in cards] == [1, 2]
    assert cards[0]["front"] == "Who was made from clay?"
    assert cards[0]["back"] == "Enkidu"
    assert cards[0]["why"] == "the source says the gods made Enkidu from clay."
    assert cards[1]["back"] == "Immortality"


def test_an_open_question_makes_no_card():
    """The two at the end carry no answer on purpose: they are to be talked
    about. A card with a blank back is not a card."""
    assert all(c["number"] != 3 for c in cards_from(QUIZ))


def test_a_key_that_cannot_be_read_yields_nothing_rather_than_a_guess():
    """A wrong back is the one outcome worth avoiding entirely.

    Whoever turns the card over and finds the wrong answer learns that the deck
    is not to be trusted, and after that it is furniture.
    """
    assert cards_from(QUIZ.split("**Answers**")[0]) == []
    assert cards_from("") == []
    # A key naming a question that is not in the quiz makes no card either.
    orphan = "**Answers**\n\n9. Correct: (a) \"Something\"\n"
    assert cards_from(orphan) == []


def test_a_card_needs_both_halves_or_it_is_not_made():
    no_text = QUIZ.replace('1. Correct: (a) "Enkidu"', "1. Correct: (a)")
    numbers = [c["number"] for c in cards_from(no_text)]
    assert 1 not in numbers, "no answer text, no card"
    assert 2 in numbers, "and the others are unaffected"


def test_the_older_answer_format_still_yields_cards():
    """Material made before the key became a block is still in the database."""
    older = (
        "1. Who was made from clay?\na) Enkidu\nb) Utnapishtim\n\n"
        "**Answers**\n1. a) Enkidu\n"
    )
    cards = cards_from(older)
    assert len(cards) == 1
    assert cards[0]["front"] == "Who was made from clay?"
    assert cards[0]["back"] == "Enkidu"


def test_question_of_reads_the_childs_half_and_not_the_key():
    assert question_of(QUIZ, "1") == "Who was made from clay?"
    assert question_of(QUIZ, "9") is None


# ----------------------------------------------------------- what comes back


def test_a_week_brings_back_one_two_four_and_eight_weeks_ago():
    taught = list(range(1, 12))
    assert due(11, taught) == [3, 7, 9, 10, 11]
    assert AFTER == (1, 2, 4, 8)
    # The first week has only itself.
    assert due(1, taught) == [1]
    assert due(3, taught) == [1, 2, 3]


def test_only_weeks_that_were_actually_taught_come_back():
    """A card from a week nobody got to is not review, it is homework early."""
    assert due(11, [11, 10, 3]) == [3, 10, 11]
    assert due(11, []) == []
    # And never a week from the future, whatever is in the list.
    assert all(w <= 5 for w in due(5, list(range(1, 30))))


def test_the_schedule_never_asks_what_the_child_remembers():
    """It is a function of the week number and the weeks taught, and nothing
    else. Anything that took a score would be inventing the one measurement this
    project declines to take."""
    taught = list(range(1, 12))
    assert due(9, taught) == due(9, taught)
    assert due(9, taught) == [1, 5, 7, 8, 9]


def test_a_deck_says_which_weeks_had_nothing_to_give():
    quizzes = {1: QUIZ, 2: "no key here at all", 3: QUIZ}
    cards, empty = deck(3, quizzes, taught=[1, 2, 3])
    assert empty == [2]
    assert {c["week"] for c in cards} == {1, 3}
    # This week's cards are marked as new; the returning ones are not.
    assert [c["new"] for c in cards if c["week"] == 3] == [True, True]
    assert not any(c["new"] for c in cards if c["week"] == 1)


def test_a_deck_with_nothing_in_it_says_so_instead_of_printing_an_empty_page():
    page = render([], subject="Ancient history", week=4, child="Nora")
    assert "Nothing to review yet." in page
    assert "0 cards" in page


def test_the_page_says_where_each_card_came_from_and_prints():
    quizzes = {1: QUIZ, 3: QUIZ}
    cards, empty = deck(3, quizzes, taught=[1, 3])
    page = render(cards, subject="Ancient history", week=3, child="Nora", empty=empty)
    assert "Ancient history — review at week 3" in page
    assert "Nora · 4 cards" in page
    assert "this week" in page and "week 1" in page
    assert "@media print" in page and "break-inside:avoid" in page


def test_nothing_a_model_wrote_becomes_markup():
    nasty = [{
        "week": 1, "new": True,
        "front": '<script>alert("x")</script> & who?',
        "back": "<b>Enkidu</b>",
        "why": "because <i>the source</i> says so",
    }]
    page = render(nasty, subject="<b>S</b>", week=1, child="N & co")
    assert "<script>" not in page
    assert "&lt;script&gt;" in page
    assert "&lt;b&gt;Enkidu&lt;/b&gt;" in page
    assert "&lt;i&gt;the source&lt;/i&gt;" in page
    assert "&lt;b&gt;S&lt;/b&gt;" in page and "N &amp; co" in page


def test_emphasis_does_not_reach_a_card():
    """A card is one line, not a document.

    `*supposed*` printed with its asterisks is a question that looks broken, and
    the reader has no way to know the stars were ours and not the teacher's.
    """
    marked = QUIZ.replace(
        "1. Who was made from clay?", "1. Who was *really* made from clay?"
    ).replace(
        "Why: the source says the gods made Enkidu from clay.",
        "Why: the source says the gods **made** Enkidu from clay.",
    )
    card = cards_from(marked)[0]
    assert card["front"] == "Who was really made from clay?"
    assert "**" not in card["why"] and "made Enkidu" in card["why"]
    assert plain("`code` and **bold** and *slanted*") == "code and bold and slanted"
