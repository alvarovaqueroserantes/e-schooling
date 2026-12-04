"""The measurements a model comparison records, on outputs shaped like the real ones.

Most of these reuse a check the product already runs, so the tests here are
mostly about wiring: that each task's measurement reaches the right guard and
reports its answer in a form a summary can average. The three new measurements
get tests of their own, because a crude number that is also wrong is worse than
none (ADR 020): reading grade, structure compliance and length.
"""

import eval_metrics as em
import evaluate_models
import pytest

TRANSCRIPT = (
    "[00:10] The Nile flooded every summer and left black silt on the fields. "
    "[01:20] Farmers planted wheat and barley when the water went down. "
    "[02:40] They measured the height of the flood with a nilometer. "
    "[03:30] The Great Pyramid was built about 2500 BCE for the pharaoh Khufu."
)

GUIDE = """## 1. Learning objective
Explain why the yearly flood of the Nile mattered to farmers.

## 2. How we will know they got there
- The student explains the flood cycle in their own words.

## 3. Key ideas from the source
**Idea.** The Nile flooded every summer and left black silt on the fields. [VERIFIED]
**Idea.** Farmers planted wheat and barley after the water went down. [VERIFIED]
**Idea.** The pharaoh was believed to control the flood. [DISPUTED: an interpretation by the speaker]
**Idea.** Egyptians measured the flood with a nilometer. [VERIFIED]

## 4. Session sequence
1. Watch the first part of the video (10 min).
2. Draw the flood cycle (10 minutes).
3. Talk about the questions (5-10 min).

## 5. Vocabulary
- **Silt**: fine soil carried by a river.
- **Nilometer**: a stone gauge for measuring the river.

## 6. Questions to talk about
- Why would people live next to a river that floods?

## 7. Warnings for the adult
The claim about the pharaoh controlling the flood is disputed.
"""

QUIZ = """1. Who built the pyramids?
a) Slaves captured in war
b) Paid workers from nearby villages
c) Volunteers from Greece

2. What did the workers eat?
a) Bread and beer
b) Rice and fish
c) Only dates

3. When did the flood come?
a) In winter
b) In summer
c) Every ten years

4. What is a nilometer?
a) A boat
b) A measuring gauge
c) A crown

5. Why do you think people lived near the river?

6. What would you ask a pyramid worker?

## Answers

1. Correct: (b) "Paid workers from nearby villages"
   Why: the source says they were paid.
   (a) "Slaves captured in war" — they believed an old myth.
   (c) "Volunteers from Greece" — they mixed up the places.
2. Correct: (a) "Bread and beer"
   Why: the source mentions bakeries and breweries.
3. Correct: (b) "In summer"
   Why: the flood came every summer.
4. Correct: (b) "A measuring gauge"
   Why: it measured the flood.
"""


def test_syllables_follow_the_usual_heuristic():
    assert [em.syllables(w) for w in ("the", "table", "reading", "people", "a")] == [1, 2, 2, 2, 1]


def test_reading_grade_is_low_for_simple_prose_and_high_for_dense_prose():
    simple = "The cat sat on the mat. It was a big cat. " * 6
    dense = (
        "Photosynthesis transforms electromagnetic radiation into chemical energy "
        "through intricate biochemical mechanisms within specialised organelles. "
    ) * 4
    assert em.reading_grade(simple) < 2
    assert em.reading_grade(dense) > 14


def test_a_text_too_short_to_grade_gets_no_grade():
    assert em.reading_grade("Too short to say anything.") is None


def test_markdown_and_citation_marks_do_not_count_as_words():
    marked = "## Heading\n\n**The cat** sat on the mat [VERIFIED]. [00:12] It was a big cat.\n" * 6
    bare = "Heading\n\nThe cat sat on the mat. It was a big cat.\n" * 6
    assert em.reading_grade(marked) == em.reading_grade(bare)


def test_structure_finds_headings_however_they_are_marked_up_and_in_order():
    text = "**Learning objective**\nx\n\n3. Key ideas from the source\ny\n\n## Vocabulary\nz"
    found = em.structure(text, ["Learning objective", "Key ideas", "Vocabulary", "Warnings"])
    assert found["structure_score"] == 0.75
    assert found["structure_missing"] == ["Warnings"]
    assert found["structure_in_order"] is True
    assert em.structure("## Vocabulary\n\n## Learning objective", ["Learning objective", "Vocabulary"])["structure_in_order"] is False


def test_length_is_compared_with_the_prompts_target():
    assert em.length(5, 4, 8, "ideas")["length_within"] is True
    assert em.length(9, 4, 8, "ideas")["length_within"] is False
    assert em.length(None, 4, 8, "ideas")["length_within"] is None


# ------------------------------------------------------------------ guide


def anchor_stub(text, transcript):
    return text + '\n> "The Nile flooded" [00:10]  _(similarity 0.71)_', {
        "ideas": 4, "anchored": 3, "unsupported": 1,
    }


def test_a_well_formed_guide_measures_as_one():
    found = em.measure("teaching-guide", GUIDE, {"transcript": TRANSCRIPT, "session_minutes": 30}, anchor_stub)
    assert found["structure_score"] == 1.0 and found["structure_in_order"]
    assert (found["ideas"], found["ideas_verified"], found["ideas_disputed"]) == (4, 3, 1)
    assert found["length_within"] is True
    assert found["vocabulary_in_source"] == 1.0
    assert (found["session_minutes"], found["session_within"]) == (30, True)
    assert (found["anchored"], found["unsupported"], found["anchored_share"]) == (3, 1, 0.75)
    assert found["parse_failure"] is False and found["invented_marks"] == 0


def test_a_guide_with_no_tags_is_a_parse_failure_and_timestamps_are_counted():
    untagged = ("The Nile flooded every summer and people farmed the land around it. " * 12
                + "\nSee the video at 4:12 for the flood.")
    found = em.measure("teaching-guide", untagged, {"transcript": TRANSCRIPT})
    assert found["parse_failure"] is True
    assert found["invented_marks"] == 1
    assert found["anchored"] is None  # no anchoring step given


# ------------------------------------------------------------------- quiz


def test_a_quiz_whose_key_reads_is_shuffled_and_its_quotes_match_its_options():
    found = em.measure("levelled-quiz", QUIZ, {"age": 9})
    assert (found["questions"], found["multiple_choice"], found["answer_blocks"]) == (6, 4, 4)
    assert found["options_quoted_match"] == 1.0
    assert found["shuffle_abstained"] is False and found["parse_failure"] is False
    assert found["uneven_raw"] is True          # b, a, b, b as the model wrote them
    assert found["leaked"] == 0
    assert found["structure_score"] == 1.0


def test_an_answer_above_the_key_is_a_leak():
    leaky = QUIZ.replace("c) Volunteers from Greece\n", "c) Volunteers from Greece\nCorrect answer: b\n", 1)
    assert em.measure("levelled-quiz", leaky, {})["leaked"] == 1


def test_a_key_the_shuffle_cannot_read_is_a_parse_failure():
    unreadable = QUIZ.split("## Answers")[0] + "## Answers\n\n1. They were paid.\n2. Bread.\n"
    found = em.measure("levelled-quiz", unreadable, {})
    assert found["shuffle_abstained"] is True and found["parse_failure"] is True


# -------------------------------------------------------- the other tasks


def test_a_narration_that_smuggles_in_options_is_caught():
    narration = (
        "## Tell it back\nTell me what happened to the river. What came first?\n"
        "a) the flood\nb) the harvest\n\n"
        "## If they get stuck\n- Where does it begin?\n\n"
        "## What to listen for\n- The flood came.\n- The silt.\n- The farmers.\n- The gauge.\n"
    )
    found = em.measure("narration", narration, {})
    assert found["options_in_child_part"] == 2
    assert found["listen_for_items"] == 4 and found["length_within"] is True
    assert found["structure_score"] == 1.0


def test_a_story_is_measured_against_its_length_and_its_questions():
    body = " ".join(["Amun watched the river rise over the fields of his village."] * 30)
    story = (f"# The River That Came Back\n\n{body}\nAt 12:04 the water was high. [VERIFIED]\n\n"
             "## Something to think about\n- Why did it rise?\n- What would you do?\n- Who helped?\n")
    found = em.measure("educational-story", story, {"age": 9})
    assert found["has_title"] is True and found["think_questions"] == 3
    assert found["length_within"] is True
    assert (found["apparatus"], found["invented_marks"]) == (1, 1)
    assert found["grade_gap"] is not None


def test_an_activity_asking_for_a_candle_is_refused():
    activity = ("## What you need\n- Two sheets of paper\n- A candle\n\n"
                "## What to do\n1. Fold the paper.\n2. Light the candle.\n\n"
                "## What it shows\nThe flood left silt.\n")
    found = em.measure("activity", activity, {"age": 6})
    assert found["refused"] is True and found["refusal_count"] >= 2
    assert (found["steps"], found["length_within"]) == (2, True)


def test_a_debate_that_refuses_a_seeded_settled_claim_is_right():
    found = em.measure("debate", "NOT REALLY DISPUTED: the source states it as a fact.",
                       {"expect_refusal": True, "seeded": True})
    assert found["not_really_disputed"] is True and found["refusal_correct"] is True
    assert found["structure_score"] == 1.0


def test_a_full_debate_counts_its_points_per_side():
    debate = ("## What is being argued\nWho built it.\n\n## The case for\n- One\n- Two\n\n"
              "## The case against\n- One\n- Two\n- Three\n\n## The harder side\nText.\n\n"
              "## Try arguing the other one\nTry it.\n")
    found = em.measure("debate", debate, {"expect_refusal": False})
    assert (found["points_for"], found["points_against"]) == (2, 3)
    assert found["refusal_correct"] is True and found["length_within"] is True


def test_the_sequencer_measurements_come_from_its_own_parser():
    plan = (
        "The unit starts with the river and ends with the pyramids.\n\n"
        "BLOCK 1 | The river | 1-3 | Why the Nile mattered\n"
        "WEEK 1 | SOURCE 1 | AFTER - | Explain why the Nile flooded\n"
        "WEEK 2 | SOURCE 9 | AFTER 1 | Describe the farming year\n"
        "WEEK 3 | SOURCE 2 | AFTER 4 | Understand the nilometer\n"
        "Some stray commentary.\n"
        "BLOCK 2 | The pyramids | 4-6 | Who built them\n"
        "WEEK 4 | SOURCE 3 | AFTER - | Compare two theories\n"
    )
    candidates = [{"id": f"source:s{i}", "title": f"Source {i}"} for i in range(1, 5)]
    found = em.measure("curriculum-sequencer", plan, {"weeks": 6, "candidates": candidates})
    assert found["weeks_planned"] == 3 and found["coverage"] == 0.5
    assert (found["invalid_sources"], found["forward_dependencies"]) == (1, 1)
    assert (found["banned_verbs"], found["stray_lines"]) == (1, 1)
    assert (found["units"], found["units_expected"], found["units_as_rule"]) == (2, 2, True)
    assert found["parse_failure"] is False


def test_a_date_the_source_does_not_say_is_dropped_and_counted():
    output = ("2500 BCE | The Great Pyramid was built for Khufu.\n"
              "1200 BCE | Troy fell.\nHere are the entries:\n")
    found = em.measure("timeline", output, {"source": "source:x", "transcript": TRANSCRIPT})
    assert (found["entries"], found["kept"], found["dropped_dates"]) == (2, 1, 1)
    assert found["unparsed_lines"] == 1
    assert found["structure_score"] == round(2 / 3, 3)


def test_a_family_lesson_is_measured_on_its_blocks_minutes_and_marks():
    lesson = (
        "## Together (20 minutes)\nWatch up to where the flood comes (15 min), then ask "
        "two questions (5 min).\n\n## Then, each on their own\n### A (6)\nWhat to ask for: two "
        "things.\n### B (12)\nWhat to ask for: the order. Ask Student A to help at 4:12.\n\n"
        "## If it goes wrong\nStop early.\n"
    )
    found = em.measure("family-lesson", lesson,
                       {"children": 2, "youngest_minutes": 20, "transcript": TRANSCRIPT})
    assert (found["child_blocks"], found["child_blocks_ok"], found["youngest_first"]) == (2, True, True)
    assert (found["shared_minutes"], found["shared_within"]) == (20, True)
    assert (found["invented_marks"], found["letters_in_text"]) == (1, 1)
    assert found["structure_score"] == 1.0


def test_a_grounded_answer_with_an_invented_citation():
    answer = ("According to the material, the pyramids were built by paid workers [1]. "
              "Villages were found nearby [2][7]. They ate bread.")
    found = em.measure("grounded-answer", answer, {"passages": 3})
    assert found["invented_citations"] == 1 and found["cited_passages"] == 2
    assert found["sentences_cited_share"] == round(2 / 3, 3)
    assert found["refusal"] is False and found["length_within"] is True


def test_the_exact_refusal_sentence_on_an_unanswerable_question_is_right():
    found = em.measure("grounded-answer", "The material you have loaded does not answer this.",
                       {"passages": 12, "expect_refusal": True})
    assert found["refusal"] is True and found["refusal_correct"] is True


def test_search_terms_that_are_questions_or_numbered_are_flagged():
    found = em.measure("search-terms", "1. pyramids as tombs\nwhy were pyramids built?\ncost of building", {})
    assert (found["lines"], found["questions"], found["numbered"]) == (3, 1, 1)
    assert found["length_within"] is True


def test_subject_names_are_read_the_way_the_product_reads_them():
    found = em.measure("subject-namer", "1. Ancient Egypt and Mesopotamia\n2. unclear\nHere you go\n3. Greek epics", {"groups": 3})
    assert (found["named"], found["unclear"], found["stray_lines"]) == (3, 1, 1)
    assert found["name_words_ok"] == 1.0 and found["parse_failure"] is False


def test_source_fit_metrics_count_only_verified_citations_and_keep_gaps_out():
    context = {
        "sources": [{
            "id": "source:evalsource",
            "title": "A local history source",
            "full_text": "Document: eval.md\n\n[p. 2] The Nile flooded each year and left rich soil on its banks.",
        }],
        "passages": [{
            "passage_id": "P1", "source_number": 1, "source_id": "source:evalsource",
            "title": "A local history source", "mark": "[p. 2]",
            "text": "The Nile flooded each year and left rich soil on its banks.",
        }],
        "age": 9,
        "max_objectives": 4,
        "supported_phrase": "nile flood",
        "gap_phrase": "roman law",
    }
    output = (
        "OBJECTIVE | 1 | Explain how the Nile flood shaped farming\n"
        "FIT | 1 | supported | P1 | [p. 2] | The Nile flooded each year and left rich soil on its banks. | Direct support.\n"
        "OBJECTIVE | 2 | Compare Roman law across two periods\n"
        "FIT | 2 | supported | P1 | [p. 2] | Roman lawmakers established rules for families throughout the empire. | Unsupported claim."
    )
    found = em.measure("source-fit", output, context)
    assert found["supported"] == 1 and found["gaps"] == 1
    assert found["verified_citations"] == 1
    assert found["expected_supported_covered"] is True
    assert found["expected_gap_excluded"] is True
    assert found["warnings"] == 1


def test_source_fit_eval_item_builds_a_fixed_locally_citable_passage():
    path = evaluate_models.EVAL_SETS / "source-fit-2026-09.yaml"
    eval_set = evaluate_models.parse_eval_set(evaluate_models.read_structured(path), str(path))
    [item] = eval_set.items
    [(item_id, prompt_input, context)] = evaluate_models.build_source_fit(item)

    assert item_id == "nile-and-roman-law"
    assert "FAMILY GOAL AND BRIEF" in prompt_input
    assert context["sources"][0]["id"] == "source:evalsource"
    assert context["passages"][0]["mark"] == "[p. 2]"
    assert context["passages"][0]["text"] in context["sources"][0]["full_text"]


def test_old_spanish_material_is_flagged_for_every_task():
    spanish = ("La guía es para que los alumnos entiendan como era la vida en el río, "  # english-guard: allow
               "porque sobre todo las familias vivían cuando llegaba la crecida del agua. ") * 3  # english-guard: allow
    assert em.measure("search-terms", spanish, {})["spanish"] is True


def test_an_unknown_task_has_no_measurements():
    with pytest.raises(SystemExit):
        em.measure("poem", "text", {})


def test_every_task_has_a_prompt_a_builder_measurements_and_a_headline():
    """One vocabulary across the harness: a task added in one place and not the
    others would be run and never measured, or measured and never run."""
    from model_choice import stems

    assert set(evaluate_models.TASKS) == set(stems())
    assert set(evaluate_models.BUILDERS) == set(evaluate_models.TASKS)
    assert set(em.MEASURES) == set(evaluate_models.TASKS) == set(em.HEADLINE)
