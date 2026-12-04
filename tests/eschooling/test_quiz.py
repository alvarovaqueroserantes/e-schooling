"""The guards on the quiz.

Shuffling a quiz's options looks harmless and is not: reordered without being
able to update the answer key's letter, you get a quiz where the correct answer
points at something else. It really happened, with an answer format the regex did
not cover, and it raised no error at all: just badly marked quizzes.
"""

import generate_child_material as material

# The Spanish fixture is deliberate: it is material generated before the product
# turned English-native, and it is still in the database. QUIZ_EN, further down,
# covers what the prompts write now.
QUIZ = (
    "**1.** ¿Quién era Gilgamesh?\n"  # english-guard: allow
    "a) Un rey gigante de Uruk\n"  # english-guard: allow
    "b) Un sacerdote\n"  # english-guard: allow
    "c) Un agricultor\n"  # english-guard: allow
    "\n"
    "**2.** ¿Quién creó a Enkidu?\n"  # english-guard: allow
    "a) Gilgamesh\n"
    "b) Los dioses a partir de barro\n"  # english-guard: allow
    "c) El león\n"  # english-guard: allow
    "\n"
    "## Soluciones\n"  # english-guard: allow
    "1. a) Un rey gigante de Uruk\n"  # english-guard: allow
    "2. b) Los dioses a partir de barro\n"  # english-guard: allow
)


def correct_letters(quiz: str) -> dict[str, str]:
    cut = next(
        (
            i
            for i, line in enumerate(quiz.split("\n"))
            if material.ANSWERS_HEADING.search(line)
        ),
        0,
    )
    out = {}
    for line in quiz.split("\n")[cut:]:
        m = material.ANSWER.match(line)
        if m:
            out[m.group(2)] = m.group(3).lower()
    return out


def options_by_question(quiz: str) -> dict[tuple[str, str], str]:
    """From (question, letter) to that option's text."""
    lines = quiz.split("\n")
    cut = next(
        (i for i, line in enumerate(lines) if material.ANSWERS_HEADING.search(line)),
        len(lines),
    )
    out, current = {}, None
    for line in lines[:cut]:
        p = material.QUESTION.match(line)
        if p:
            current = p.group(1)
            continue
        o = material.OPTION.match(line)
        if o and current:
            out[(current, o.group(2).lower())] = o.group(4)
    return out


def test_shuffling_keeps_the_answer_pointing_at_the_same_text():
    """The one thing that must not happen: the answer changing meaning."""
    before = options_by_question(QUIZ)
    correct_before = {
        n: before[(n, letter)] for n, letter in correct_letters(QUIZ).items()
    }

    shuffled = material.shuffle_options(QUIZ)

    after = options_by_question(shuffled)
    correct_after = {
        n: after[(n, letter)] for n, letter in correct_letters(shuffled).items()
    }
    assert correct_before == correct_after


def test_shuffling_loses_no_option():
    before = sorted(options_by_question(QUIZ).values())
    after = sorted(options_by_question(material.shuffle_options(QUIZ)).values())
    assert before == after


def test_when_the_answer_key_is_unreadable_nothing_is_shuffled():
    """Abstaining beats reordering blind.

    Here the answers come in a format the regular expression does not
    recognise. The right thing is to return the quiz untouched, not to shuffle it
    leaving the letters pointing at what is no longer there.

    A useful note for whoever touches this: `shuffle_options` has TWO guards —
    the one that cuts at the start and the one that leaves the block alone when
    it cannot tell which is correct — and this test only fails if both go. That
    was checked by disabling them separately. It is deliberate: it tests the
    observable behaviour, not which of the two mechanisms holds it up.
    """
    unreadable = QUIZ.replace("1. a) Un rey", "Question 1 -> the first one").replace(  # english-guard: allow
        "2. b) Los dioses", "Question 2 -> the second one"  # english-guard: allow
    )
    assert material.shuffle_options(unreadable) == unreadable


def test_stripping_emphasis_unmarks_the_correct_option():
    """The model bolds the correct option and gives the answer away."""
    with_giveaway = "a) A giant king\n**b) The gods, out of clay**\nc) The lion"
    assert "**" not in material.strip_emphasis(with_giveaway)


QUIZ_EN = """\
**1.** Who was Gilgamesh?
a) A giant king of Uruk
b) A priest
c) A farmer

**2.** Who created Enkidu?
a) Gilgamesh
b) The gods, out of clay
c) The lion

## Answers
1. a) A giant king of Uruk
2. b) The gods, out of clay
"""


def test_shuffling_works_on_the_english_quiz():
    """The heading the English prompt writes has to be found too.

    When it was not, `shuffle_options` failed safe and shuffled nothing: every
    quiz kept the correct answer wherever the model had put it, which is exactly
    the bias the shuffle exists to break. Nothing errored, so nothing showed.
    """
    before = options_by_question(QUIZ_EN)
    correct_before = {
        n: before[(n, letter)] for n, letter in correct_letters(QUIZ_EN).items()
    }
    assert correct_before, "the English answers section was not read"

    shuffled = material.shuffle_options(QUIZ_EN)

    after = options_by_question(shuffled)
    correct_after = {
        n: after[(n, letter)] for n, letter in correct_letters(shuffled).items()
    }
    assert correct_before == correct_after
