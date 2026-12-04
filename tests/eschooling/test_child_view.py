"""What the child must not see.

The quiz ends with its answer key, and through all of phases B and C it got
shown: the child read the correct one three lines under the question. The code
assumed "the quiz was written for the child and goes through as it is", and that
assumption was false by one section.

Both vocabularies are tested on purpose. The product is English-native now, but
material generated before that is still in the database, and it is this same
guard that keeps it from reaching a child. The Spanish cases come out when that
material is regenerated, and not before.
"""

import app
import pytest

HEADINGS = [
    "## Answers",
    "### Answers",
    "**Answers**",
    "### Answer key",
    # Legacy: material generated before the product turned English-native.
    "## Soluciones",  # english-guard: allow
    "### Soluciones",  # english-guard: allow
    "**Soluciones**",  # english-guard: allow
]


@pytest.mark.parametrize("header", HEADINGS)
def test_the_answer_key_never_reaches_the_child(header):
    """The model writes the heading several ways. All of them have to fall."""
    quiz = (
        "**1.** Who was Gilgamesh?\n"
        "a) A giant king\n"
        "b) A priest\n\n"
        "---\n\n"
        f"{header}\n"
        "1. a) A giant king\n"
    )
    stripped = app.without_answer_key(quiz)
    assert "Answer" not in stripped
    assert "Soluciones" not in stripped  # english-guard: allow
    assert "1. a) A giant king" not in stripped
    # And the questions are still there: stripping too much is another bug.
    assert "Who was Gilgamesh?" in stripped
    assert "a) A giant king" in stripped
    # The separator that preceded the answers is not left dangling either.
    assert not stripped.rstrip().endswith("---")


def test_an_open_question_saying_answer_does_not_cut_the_quiz():
    """“Answer” is ordinary quiz vocabulary in English; a heading is not.

    The Spanish word it replaces never showed up inside a question, so the guard
    could afford to match anywhere on the line. This one cannot: cutting here
    would drop every question below it.
    """
    quiz = (
        "**1.** Who was Gilgamesh?\n"
        "a) A giant king\n\n"
        "**5.** Answer in one sentence: why did he go to the forest?\n\n"
        "**6.** Who created Enkidu?\n"
        "a) The gods\n"
    )
    assert app.without_answer_key(quiz) == quiz


def test_a_quiz_with_no_answer_key_is_left_alone():
    quiz = "**1.** Who was Gilgamesh?\na) A giant king\n"
    assert app.without_answer_key(quiz) == quiz


def test_the_adult_apparatus_never_reaches_the_child():
    """Reliability tags and citations are the evidence, not the content."""
    guide = (
        "## Key ideas\n"
        "- Gilgamesh was king of Uruk. [VERIFIED]\n"
        '> "he is a king" [0:12]  _(similarity 0.76)_\n'
        "\n## Warnings for the adult\n"
        "- This part of the video is disputed by historians.\n"
    )
    clean = app.for_the_child(guide)
    assert "[VERIFIED]" not in clean
    assert "similarity" not in clean
    assert "Warnings" not in clean
    assert "disputed by historians" not in clean
    assert "Gilgamesh was king of Uruk" in clean


def test_the_apparatus_of_older_material_does_not_reach_the_child_either():
    """Guides generated before the rename are still sitting in the database."""
    guide = (
        "## Key ideas\n"
        "- Gilgamesh era rey de Uruk. [VERIFICABLE]\n"  # english-guard: allow
        '> "he is a king" [0:12]  _(similarity 0.76)_\n'
        "\n## Advertencias\n"  # english-guard: allow
        "- Esta parte del video es discutida por los historiadores.\n"  # english-guard: allow
    )
    clean = app.for_the_child(guide)
    assert "[VERIFICABLE]" not in clean
    assert "similarity" not in clean
    assert "Advertencias" not in clean  # english-guard: allow
    assert "discutida por los historiadores" not in clean  # english-guard: allow
    assert "Gilgamesh era rey de Uruk" in clean  # english-guard: allow


def test_the_child_markdown_escapes_html():
    """A model wrote the text: it cannot sneak markup through."""
    out = app.markdown_to_html('<img src=x onerror="alert(1)"> hello')
    assert "<img" not in out
    assert "&lt;img" in out


def test_an_answer_written_above_the_heading_is_cut_too():
    """Cutting at the heading assumes the model put the key under the heading.

    Asking for a line per wrong option — the half an adult actually marks with —
    made it start writing “Correct answer: **A** — the transcript says…” directly
    under the question instead, above the heading, where the cut never reaches.
    Nothing fails: the child simply reads the answer three lines above where they
    were meant to think of it, which is the exact bug this whole file exists for.
    """
    quiz = (
        "**1.** Who was Gilgamesh?\n"
        "a) A giant king\n"
        "b) A priest\n"
        "Correct answer: **A** - the transcript calls him king of Uruk.\n"
        "Wrong B: choosing **B** would mean confusing him with the priests.\n\n"
        "**2.** Who was made from clay?\n"
        "a) Enkidu\n"
        "b) Utnapishtim\n"
    )
    clean = app.without_answer_key(quiz)
    assert "Correct answer" not in clean
    assert "king of Uruk" not in clean
    assert "Wrong B" not in clean
    # Every question and every option survives it.
    assert "Who was Gilgamesh?" in clean
    assert "Who was made from clay?" in clean
    assert clean.count("a) ") == 2
    assert clean.count("b) ") == 2


@pytest.mark.parametrize(
    "line",
    [
        "Correct: (b) the king of Uruk",
        "**Correct answer:** b",
        "Answer: b) the king of Uruk",
        "Respuesta correcta: b",  # legacy; english-guard: allow
        "- Correct option — b",
    ],
)
def test_the_shapes_that_announce_an_answer(line):
    quiz = f"**1.** Who was Gilgamesh?\na) A priest\nb) A king\n{line}\n"
    assert line not in app.without_answer_key(quiz)


@pytest.mark.parametrize(
    "line",
    [
        "**5.** Answer in one sentence: why did he go to the forest?",
        "Answer this one with your own words, not the book's.",
        "5. (Short answer)",
        "b) The correct order was reversed by the scribes",
    ],
)
def test_a_question_that_merely_says_answer_survives(line):
    """The guard is anchored to the announcement, not to the word.

    A looser pattern took a question with “Answer” in it for the start of the
    key and cut every question below it. The child got half a quiz, and nothing
    said so.
    """
    quiz = f"**1.** Who was Gilgamesh?\na) A priest\n{line}\n"
    assert line in app.without_answer_key(quiz)
