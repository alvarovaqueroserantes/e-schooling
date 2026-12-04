"""The answer key, and the two ways it goes wrong without anyone noticing.

The quiz now carries, for each wrong option, a line saying what picking it would
suggest. That is the half an adult actually uses — knowing a child missed
question three says almost nothing; knowing that (b) means they have the two
kings swapped says where to go back to. It is also the half that can be quietly
wrong, in two different ways:

  * the key names a letter, and `shuffle_options` moves the options underneath
    it. Every letter in the answers has to travel with the option it describes.
  * the model gets its own letters wrong. It wrote `Correct: (a) — the speaker
    likens myth-making to renovating a house` under a question whose (a) was
    "Baking bread". So the text is the answer and the letter is only a hint.

And the whole thing has a third failure with no symptom at all: the shuffle
quietly not running, which is how a quiz ends up with the correct answer at (a)
four times. It has happened twice, both times because the model started writing a
shape these patterns did not know. So it does not get to fail quietly again.
"""

import re

import generate_child_material as m
import pytest

# A real answer block, kept in the shape the model writes it.
BLOCK = """1. Who is Gilgamesh according to the transcript?
a) he is a farmer
b) he is the king of Uruk
c) he is a priest

2. What did the gods do to create Enkidu?
a) Gilgamesh invites him to war
b) Enkidu is born to a goddess
c) the gods create Enkidu from clay

3. What does Gilgamesh learn about immortality?
a) only gods can be immortal
b) immortality means living forever
c) immortality is about being remembered forever

4. Why did the gods decide to kill Enkidu?
a) to punish Gilgamesh
b) to protect natural order
c) to make Gilgamesh feel grief

**Answers**

1. Correct: (b) "he is the king of Uruk"
   Why: the transcript says Gilgamesh is the first king of Uruk.
   (a) "he is a farmer" - he is not a farmer.
   (c) "he is a priest" - he is not a priest.

2. Correct: (c) "the gods create Enkidu from clay"
   Why: the transcript states the gods create Enkidu from clay.
   (a) "Gilgamesh invites him to war" - misreads Gilgamesh's role.
   (b) "Enkidu is born to a goddess" - not mentioned in the transcript.

3. Correct: (c) "immortality is about being remembered forever"
   Why: the transcript explains immortality is being remembered.
   (a) "only gods can be immortal" - not supported.
   (b) "immortality means living forever" - contradicts the transcript.

4. Correct: (b) "to protect natural order"
   Why: the gods were upset at the natural order being disrupted.
   (a) "to punish Gilgamesh" - not the stated reason.
   (c) "to make Gilgamesh feel grief" - not the stated reason.
"""

OPTION = re.compile(r"^\s*\(?([a-c])[).]\s+(.+?)\s*$")
KEY = re.compile(r'^\s*\(?([a-c])\)?\s*"([^"]+)"')
HEADER = re.compile(r'^\s*(\d+)\.\s*Correct:\s*\(([a-c])\)\s*"([^"]+)"')


def options_of(quiz: str) -> dict[str, dict[str, str]]:
    """Every question's options, letter to text, from the part before Answers."""
    found: dict[str, dict[str, str]] = {}
    number = None
    for line in quiz.split("\n")[: quiz.split("\n").index("**Answers**")]:
        question = re.match(r"^\s*(\d+)\.\s", line)
        option = OPTION.match(line)
        if question and not option:
            number = question.group(1)
            found[number] = {}
        elif option and number:
            found[number][option.group(1)] = option.group(2)
    return found


def every_letter_names_its_own_text(quiz: str) -> None:
    """The invariant the whole marking help rests on.

    Not "the answer is (b)" — where the correct one lands is randomised on
    purpose. What has to hold is that a line quoting an option's text carries the
    letter that option now has. Anything else is a key that marks a child wrong
    for being right.
    """
    options = options_of(quiz)
    body = quiz.split("**Answers**", 1)[1]
    number = None
    checked = 0
    for line in body.split("\n"):
        header = HEADER.match(line)
        if header:
            number, letter, text = header.groups()
        else:
            key = KEY.match(line)
            if not (key and number):
                continue
            letter, text = key.groups()
        assert options[number][letter] == text, (
            f"question {number}: the key says ({letter}) is {text!r}, "
            f"but ({letter}) is {options[number][letter]!r}"
        )
        checked += 1
    assert checked == 12, f"only {checked} of the 12 lines were checked"


def test_the_key_follows_the_options_when_they_move():
    out = m.shuffle_options(BLOCK)
    assert out != BLOCK, "nothing moved at all"
    every_letter_names_its_own_text(out)


def test_the_model_getting_its_own_letter_wrong_is_corrected_not_copied():
    """It writes the right text next to the wrong letter, and the text wins.

    Trusting the letter here writes the model's slip into the document the adult
    marks with, which is the one place in this product where being wrong costs
    the child something directly.
    """
    quiz = BLOCK.replace(
        '1. Correct: (b) "he is the king of Uruk"',
        '1. Correct: (a) "he is the king of Uruk"',
    )
    out = m.shuffle_options(quiz)
    every_letter_names_its_own_text(out)


def test_options_written_in_brackets_are_still_options():
    """`(a) text` instead of `a) text`, which is what stopped the shuffle once.

    Nothing failed: the options were simply never recognised, no question was
    ever reordered, and the correct answer stayed wherever the model had put it.
    """
    quiz = re.sub(r"(?m)^([a-c])\) ", r"(\1) ", BLOCK)
    out = m.shuffle_options(quiz)
    assert out != quiz
    assert "(a) " in out, "the shape the model wrote them in was not kept"


def test_the_old_one_line_answer_format_still_works():
    """Material generated before the key became a block is still in the database."""
    quiz = (
        "1. Who was Gilgamesh?\n"
        "a) A farmer\nb) The king of Uruk\nc) A priest\n\n"
        "2. Who was made from clay?\n"
        "a) Enkidu\nb) Utnapishtim\nc) Gilgamesh\n\n"
        "3. What did he seek?\n"
        "a) Gold\nb) Immortality\nc) A palace\n\n"
        "4. Who killed Enkidu?\n"
        "a) Gilgamesh\nb) The gods\nc) Nobody\n\n"
        "**Answers**\n"
        "1. b) The king of Uruk\n"
        "2. a) Enkidu\n"
        "3. b) Immortality\n"
        "4. b) The gods\n"
    )
    out = m.shuffle_options(quiz)
    assert out != quiz
    options = options_of(out)
    for line in out.split("**Answers**", 1)[1].split("\n"):
        answer = re.match(r"^(\d+)\.\s*([a-c])\)\s*(.+?)\s*$", line)
        if answer:
            number, letter, text = answer.groups()
            assert options[number][letter] == text


@pytest.mark.parametrize(
    "broken, complaint",
    [
        # The answers are there but in a shape nothing recognises.
        (lambda q: q.replace("Correct: (", "The right one is "), "answers"),
        # The options are there but in a shape nothing recognises.
        (lambda q: re.sub(r"(?m)^([a-c])\) ", r"\1 - ", q), "options"),
    ],
)
def test_abstaining_is_said_out_loud(broken, complaint, capsys):
    """Abstaining is right. Abstaining quietly is how this hid for six quizzes.

    Both times the prompt changed shape underneath these patterns, the shuffle
    stopped running and nothing said so — and a quiz with the answer at (a) four
    times looks exactly like a quiz.
    """
    quiz = broken(BLOCK)
    said = []
    out = m.shuffle_options(quiz, say=lambda text, *rest: said.append(text))
    assert out == quiz, "it changed something it did not understand"
    assert said and complaint in said[0], said
    # And the default reporter puts it on the console rather than swallowing it.
    m.shuffle_options(quiz)
    assert complaint in capsys.readouterr().out
