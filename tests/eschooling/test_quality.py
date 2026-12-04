"""Measuring the material, and the measurement being wrong.

This file counts things so nobody has to read six guides to notice a regression.
Which makes its own failure mode the interesting one: **a metric that is
confidently wrong is worse than no metric**, because it is the thing people stop
checking by hand once they have it.

Both of these are real. Run against this installation for the first time, it
reported "0 ideas, 8 citations" for one guide and no answer letters at all for
three quizzes — neither of which is a shape that exists. The material was fine;
the patterns were not. The shapes that broke them are the fixtures here.

The rest is the list of failures this codebase has actually had, each one written
down so it cannot happen a fourth time quietly.
"""

from quality import complaints, leaks, looks_spanish, of_guide, of_quiz, uneven

# Ideas with a bullet, with a number, with bold, and with nothing at all. The
# last is the shape that reported zero.
GUIDE = """**3. Key ideas from the source**

**Idea 1.** Gilgamesh was king of Uruk. [VERIFIED]
> "he is a king" [0:12]  _(similarity 0.81)_

- The pyramid was a temple. [VERIFIED]
> "the ultimate temple" [1:30]  _(similarity 0.76)_

2. The drought caused the collapse. [DISPUTED: historians disagree]
> "a great drought" [4:02]  _(similarity 0.71)_

The Great Pyramid was built about 2500 BCE. [VERIFIED]
> "built about 2500 BCE" [0:30]  _(similarity 0.88)_

Tesla thought it was a battery. [UNSUPPORTED — similarity 0.29]
"""


def test_an_idea_is_counted_however_the_guide_writes_it():
    """The correction that mattered: one guide writes its ideas as bare lines.

    Requiring a bullet, a number or bold reported "0 ideas, 8 citations", which
    is not a shape that exists — and it read as a catastrophic anchoring failure
    rather than as a broken pattern.
    """
    measured = of_guide(GUIDE)
    assert measured["ideas"] == 5
    assert measured["anchored"] == 4
    assert measured["verified"] == 3
    assert measured["disputed"] == 1
    assert measured["unsupported"] == 1


def test_a_guide_with_ideas_and_no_citations_is_the_loudest_complaint():
    """The `parecido` → `similarity` regression: anchoring produced nothing, and
    nothing errored. It took reading six guides to notice."""
    uncited = "\n".join(
        line for line in GUIDE.split("\n") if "similarity" not in line
    )
    why = complaints(of_guide(uncited), None)
    assert why and "not one citation" in why[0]


def test_the_old_spanish_citations_still_count_as_citations():
    """A pattern that only knew the new word would report every old guide as
    uncited — which is the same false alarm, from the other side."""
    legacy = "Una idea. [VERIFICABLE]\n> \"el pasaje\" [0:12]  _(parecido 0.81)_\n"  # english-guard: allow
    measured = of_guide(legacy)
    assert measured["ideas"] == 1
    assert measured["anchored"] == 1
    assert complaints(measured, None) == []


def test_a_guide_where_most_ideas_rest_on_nothing_is_worth_a_look():
    thin = (
        "1. One. [VERIFIED]\n2. Two. [VERIFIED]\n3. Three. [VERIFIED]\n"
        "4. Four. [VERIFIED]\n> \"only one passage\" [0:12]  _(similarity 0.7)_\n"
    )
    why = complaints(of_guide(thin), None)
    assert any("rests on nothing you can check" in w for w in why)


# ------------------------------------------------------------------ quizzes

KEY_SHAPES = {
    "bare letter":  "**Answers**\n1. b) The king of Uruk\n2. a) Enkidu\n3. c) Gold\n4. b) Rome\n",
    "bold letter":  "**Answers**\n1. **B** – The king of Uruk\n2. **A** – Enkidu\n3. **C** – Gold\n4. **B** – Rome\n",
    "correct with": '**Answers**\n1. Correct: (b) "The king"\n2. Correct: (a) "Enkidu"\n3. Correct: (c) "Gold"\n4. Correct: (b) "Rome"\n',
    "bracketed":    '**Answers**\n1. (b) "The king"\n2. (a) "Enkidu"\n3. (c) "Gold"\n4. (b) "Rome"\n',
}


def test_every_shape_the_key_has_ever_been_written_in_is_read():
    """The bold one is what the first version missed.

    Three quizzes came back with no letters, so they were silently exempt from
    the shuffle check — a metric quietly not measuring is the exact opposite of
    the point.
    """
    for name, text in KEY_SHAPES.items():
        assert of_quiz(text)["letters"] == "bacb", name


def test_a_quiz_where_one_letter_wins_too_often_is_worth_a_look():
    """Twice this shuffle silently stopped running, and both times the answer
    stayed wherever the model had put it."""
    assert uneven(list("aaaa")) is True
    assert uneven(list("aaab")) is True
    assert uneven(list("abca")) is False
    assert uneven(list("abcabc")) is False
    # Too few to say anything, and saying nothing is right.
    assert uneven(list("aaa")) is False
    assert uneven([]) is False

    why = complaints(None, of_quiz("**Answers**\n1. a) x\n2. a) y\n3. a) z\n4. a) w\n"))
    assert any("may not have been shuffled" in w for w in why)


def test_an_answer_written_above_the_heading_is_counted():
    """The phase 3 regression: the guard cuts at the heading, and this is above
    it. `REVEALS` is the guard's own pattern, so this measures what is deployed."""
    leaked = (
        "1. Who was Gilgamesh?\na) A priest\nb) A king\n"
        "Correct answer: **b** - the source says so.\n\n"
        "**Answers**\n1. b) A king\n"
    )
    assert leaks(leaked) == 1
    why = complaints(None, of_quiz(leaked))
    assert any("give the answer away above the key" in w for w in why)
    # And a quiz that keeps its key where it belongs is clean.
    assert leaks(KEY_SHAPES["bare letter"]) == 0


# ----------------------------------------------------------------- language


def test_material_still_in_the_old_language_is_flagged():
    spanish = (
        "Esta es una guia para el adulto que explica como se construyeron las "  # english-guard: allow
        "piramides y por que los egipcios las levantaron, con las ideas "  # english-guard: allow
        "principales del material y lo que hay que preguntar cuando termine la "  # english-guard: allow
        "sesion para saber si el niño lo ha entendido del todo o no."  # english-guard: allow
    )
    english = (
        "This is a guide for the adult that explains how the pyramids were built "
        "and why the Egyptians raised them, with the key ideas from the material "
        "and what to ask when the session is over so that you know whether the "
        "child has understood it or not."
    )
    assert looks_spanish(spanish) is True
    assert looks_spanish(english) is False


def test_something_too_short_to_judge_is_not_judged():
    """A heuristic asked of two words answers confidently and at random."""
    assert looks_spanish("Una idea.") is False  # english-guard: allow
    assert looks_spanish("") is False
    assert looks_spanish("para con los las una del por como pero") is False  # english-guard: allow


def test_material_that_is_fine_produces_no_complaints():
    """The usual case, and the one that has to stay quiet.

    A report that always says something is a report nobody reads, and then the
    one week that mattered goes past with the rest.
    """
    assert complaints(of_guide(GUIDE), of_quiz(KEY_SHAPES["bare letter"])) == []


def test_a_guide_with_no_ideas_at_all_is_the_one_this_file_could_not_see():
    """The failure the context-window bug produced, for days, in silence.

    Every other check here asks “how many of the ideas…”, so a guide with none
    answered none of them and passed quietly. What comes back in that case is a
    plausible, well-written lesson with no reliability tags anywhere — nothing
    for the anchoring to hold on to, and nothing in it traceable to the source.
    It looks finished. It is evidence-free.
    """
    lesson = (
        "**The Amazing Step Pyramid of Djoser**\n\n"
        "### 1. What you will need\n\nA big piece of paper, some crayons, and a "
        "small stack of blocks to see how the pyramid was built up in layers.\n\n"
        "### 2. Warm-up\n\nIn the land of the Nile the sky is ruled by a great "
        "god named Horus, whose head looks like a falcon and who watches over "
        "the land. Ask the child to picture him above a golden pyramid.\n\n"
        "### 3. The big house for the gods\n\nImagine you are in the time of a "
        "king named Djoser, who wants a very tall house for the gods to live in "
        "after he is gone, and who asks a clever builder called Imhotep.\n\n"
    ) * 2
    measured = of_guide(lesson)
    assert measured["ideas"] == 0
    why = complaints(measured, None)
    assert why and "not one idea" in why[0]
    assert "nothing in it is traceable" in why[0]


def test_something_too_short_to_be_a_guide_is_not_complained_about():
    """A stub, an error saved by mistake, a half-written note. “It has no ideas”
    says nothing about a heading and two lines, and a report that complains
    about those is a report nobody finishes reading."""
    assert complaints(of_guide("**Week 3**\n\nComing soon."), None) == []
    assert complaints(of_guide(""), None) == []
