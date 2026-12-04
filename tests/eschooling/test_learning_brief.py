"""The learning brief: the consultant step before a plan, and what it changes.

The project lead's two complaints, as tests:

  * **the plan ignored the child's age.** A 12- and a 17-year-old now get a
    different depth line in every input the plan and the weeks are made from.
  * **the plan covered everything in the sources.** With a brief, every input
    carries the parent's goal and the instruction to leave out what it does not
    need.

And the promise that makes it safe to ship: **the child's age guides weekly
material even when the parent skips the optional brief.**
"""

import learning_brief as lb
import pytest
from generate_child_material import week_material_input
from generate_guide import profile_block
from generate_week_guides import week_guide_input
from sequence_curriculum import render, sequencer_input

TWELVE = {"age": 12, "description": "Likes building things", "name": "Nora"}
SEVENTEEN = {"age": 17, "description": "Wants to study archaeology"}
CANDIDATES = [{"id": "source:1", "title": "The pyramids", "full_text": "How they were built"}]
BRIEF = {
    "goal": "How the pyramids were built",
    "reason": "We are visiting Egypt in spring",
    "questions": ["What do they already know?"],
    "answers": ["Only that they are tombs"],
    "brief": "Goal: How the pyramids were built\nExpected outcome: Explain the ramps",
}


# ------------------------------------------------------------------- parsing


def test_questions_are_read_from_their_lines_and_capped_at_five():
    output = "\n".join(f"QUESTION {n} | Question number {n}?" for n in range(1, 8))
    questions, warnings = lb.parse_questions("Sure, here you go:\n" + output)
    assert questions == [f"Question number {n}?" for n in range(1, 6)]
    assert warnings == ["7 questions, keeping the first 5"]


def test_questions_without_the_format_are_rescued_and_reported():
    output = "Here are my questions:\n1. What do they know already?\n- **How deep?**\nThanks"
    questions, warnings = lb.parse_questions(output)
    assert questions == ["What do they know already?", "How deep?"]
    assert "ignored the QUESTION format" in warnings[0]


def test_a_repeated_question_is_asked_once():
    questions, _ = lb.parse_questions("QUESTION 1 | Why?\nQUESTION 2 | why?")
    assert questions == ["Why?"]


def test_the_brief_is_the_four_sections_in_order():
    output = (
        "OUTCOME | Explain how ramps were used\n"
        "GOAL | How the pyramids were built\n"
        "**PRIOR KNOWLEDGE** | They are tombs\n"
        "EVIDENCE | A model and a short talk\n"
    )
    text, warnings = lb.parse_brief(output)
    assert warnings == []
    assert text.splitlines() == [
        "Goal: How the pyramids were built",
        "Prior knowledge: They are tombs",
        "Expected outcome: Explain how ramps were used",
        "How you will know: A model and a short talk",
    ]


def test_a_missing_section_is_reported_and_marked_not_stated():
    text, warnings = lb.parse_brief("GOAL | Pyramids\nOUTCOME | Explain ramps")
    assert "Prior knowledge: Not stated" in text
    assert warnings == ["the brief has no PRIOR KNOWLEDGE line", "the brief has no EVIDENCE line"]


def test_nothing_parsed_is_an_empty_brief():
    assert lb.parse_brief("I cannot help with that")[0] == ""


def test_the_fallback_is_the_parents_own_words():
    text = lb.fallback_brief("Pyramids", "A trip", ["What do they know?", "How deep?"], ["Tombs", ""])
    assert text.splitlines() == ["Goal: Pyramids", "Why it matters: A trip", "What do they know? Tombs"]


# --------------------------------------------------------------- the inputs


def test_twelve_and_seventeen_get_a_different_depth():
    assert lb.depth_for(12) != lb.depth_for(17)
    assert "12-year-old" in lb.depth_for(12) and "17-year-old" in lb.depth_for(17)
    assert lb.depth_for(None) == ""


def test_the_consultant_never_sees_the_childs_name():
    text = lb.consultant_input(TWELVE, "Ancient Egypt", "Pyramids", None)
    assert "Nora" not in text
    assert "GOAL: Pyramids" in text and "REASON: Not stated" in text


def test_the_consolidation_pairs_each_question_with_its_answer():
    text = lb.brief_input(TWELVE, "Egypt", "Pyramids", "Trip", ["Q one?", "Q two?"], ["A one"])
    assert "Q: Q one?\nA: A one" in text
    assert "Q: Q two?\nA: Not answered" in text


def test_before_consolidation_the_goal_and_reason_stand_in_for_the_brief():
    block = lb.brief_block({"goal": "Pyramids", "reason": "A trip", "brief": None})
    assert "Goal: Pyramids\nWhy it matters: A trip" in block
    assert lb.brief_block(None) == ""
    assert lb.brief_block({"goal": "", "brief": ""}) == ""


def test_the_sequencer_gets_the_depth_always_and_the_brief_when_there_is_one():
    without = sequencer_input(TWELVE, "Egypt", 6, CANDIDATES)
    assert lb.depth_for(12) in without
    assert "LEARNING BRIEF" not in without
    with_brief = sequencer_input(SEVENTEEN, "Egypt", 6, CANDIDATES, BRIEF)
    assert "LEARNING BRIEF" in with_brief
    assert "Expected outcome: Explain the ramps" in with_brief
    assert with_brief.index("LEARNING BRIEF") < with_brief.index("CATALOGUE")


def test_the_sources_are_ranked_against_the_goal_too():
    assert lb.focus_of("Egypt", None) == "Egypt"
    assert lb.focus_of("Egypt", BRIEF) == "Egypt. How the pyramids were built"


def test_without_a_brief_the_week_inputs_keep_the_age_depth():
    guide = week_guide_input(TWELVE, "Egypt", "Explain the ramps", "excerpt")
    material = week_material_input(TWELVE, "Egypt", "Explain the ramps", "excerpt")
    assert "LEARNING BRIEF" not in guide + material
    assert lb.depth_for(12) in guide
    assert lb.depth_for(12) in material
    assert "Every objective must serve this brief" not in guide + material
    assert guide == (
        f"{profile_block(TWELVE, 'Egypt', None)}\n"
        f"{lb.depth_for(12)}\n"
        "Objective for this session, set by the syllabus: Explain the ramps\n\n"
        "---\nTRANSCRIPT\n\nexcerpt"
    )


def test_with_a_brief_every_week_input_carries_it_and_the_depth():
    for build in (week_guide_input, week_material_input):
        text = build(SEVENTEEN, "Egypt", "Explain the ramps", "excerpt", BRIEF)
        assert lb.depth_for(17) in text
        assert "Every objective must serve this brief" in text
        assert text.index("LEARNING BRIEF") < text.index("Objective")


def test_the_review_note_shows_the_brief_the_plan_was_made_to():
    unit = {"id": "curriculum_unit:1", "subject": "Egypt", "weeks": 1}
    plan = [{"week": 1, "source": CANDIDATES[0], "objective": "Explain the ramps", "builds_on": []}]
    note = render(unit, TWELVE, plan, "Arc.", [], brief=BRIEF)
    assert "## Learning brief" in note and "> Expected outcome: Explain the ramps" in note
    assert "## Learning brief" not in render(unit, TWELVE, plan, "Arc.", [])


# ------------------------------------------------------------------ the steps


@pytest.fixture
def fake_db(monkeypatch):
    """A brief table in a dict, and a model that answers from a script."""
    stored: dict = {}
    calls: list[tuple[str, str]] = []
    replies: dict[str, str] = {}

    def rows(query):
        if query.startswith("SELECT * FROM learning_brief"):
            return [dict(stored)] if stored else []
        if query.startswith(("CREATE learning_brief", "UPDATE learning_brief")):
            stored.setdefault("id", "learning_brief:1")
            stored["last_write"] = query
            return [dict(stored)]
        raise AssertionError(query)

    def fetch_one(query):
        if "curriculum_unit" in query:
            return {"subject": "Ancient Egypt", "student_profile": "student_profile:1"}
        return dict(TWELVE)

    def execute(transformation_id, text, report=None):
        calls.append((transformation_id, text))
        return replies[transformation_id]

    monkeypatch.setattr(lb, "rows", rows)
    monkeypatch.setattr(lb, "fetch_one", fetch_one)
    monkeypatch.setattr(lb, "execute", execute)
    monkeypatch.setattr(lb, "get", lambda path: [
        {"id": "t:consultant", "name": lb.CONSULTANT}, {"id": "t:brief", "name": lb.BRIEF},
    ])
    return stored, calls, replies


def test_asking_stores_the_goal_and_the_questions(fake_db):
    stored, calls, replies = fake_db
    replies["t:consultant"] = "QUESTION 1 | What do they know?\nQUESTION 2 | How deep?"
    result = lb.ask("curriculum_unit:1", "  Pyramids  ", "A trip", report=lambda *a: None)
    assert result == {"questions": 2, "warnings": []}
    write = stored["last_write"]
    assert write.startswith("CREATE learning_brief SET unit = curriculum_unit:1")
    assert 'goal = "Pyramids"' in write
    assert 'questions = ["What do they know?", "How deep?"]' in write
    assert "brief = NONE" in write
    assert "Nora" not in calls[0][1]


def test_a_goal_is_required(fake_db):
    with pytest.raises(SystemExit):
        lb.ask("curriculum_unit:1", "   ", None, report=lambda *a: None)


def test_quotes_in_what_the_parent_types_cannot_break_the_query(fake_db):
    stored, _, replies = fake_db
    replies["t:consultant"] = ""
    lb.ask("curriculum_unit:1", 'The "real" story\\', None, report=lambda *a: None)
    assert 'goal = "The \\"real\\" story\\\\"' in stored["last_write"]


def test_consolidating_writes_the_parsed_brief(fake_db):
    stored, calls, replies = fake_db
    stored.update({"id": "learning_brief:1", "goal": "Pyramids", "reason": "A trip",
                   "questions": ["What do they know?"]})
    replies["t:brief"] = "GOAL | Pyramids\nPRIOR KNOWLEDGE | Tombs\nOUTCOME | Explain ramps\nEVIDENCE | A talk"
    result = lb.consolidate("curriculum_unit:1", ["Tombs", "extra answer"], report=lambda *a: None)
    assert result == {"fell_back": False, "warnings": []}
    assert stored["last_write"].startswith("UPDATE learning_brief:1 SET")
    assert 'answers = ["Tombs"]' in stored["last_write"]
    assert "Expected outcome: Explain ramps" in stored["last_write"]
    assert "Q: What do they know?\nA: Tombs" in calls[0][1]


def test_an_unusable_brief_falls_back_to_the_parents_words(fake_db):
    stored, _, replies = fake_db
    stored.update({"id": "learning_brief:1", "goal": "Pyramids", "questions": []})
    replies["t:brief"] = ""
    assert lb.consolidate("curriculum_unit:1", [], report=lambda *a: None)["fell_back"]
    assert 'brief = "Goal: Pyramids"' in stored["last_write"]


def test_no_goal_no_consolidation(fake_db):
    with pytest.raises(SystemExit):
        lb.consolidate("curriculum_unit:1", ["x"], report=lambda *a: None)


def test_the_parents_edit_replaces_the_brief(fake_db):
    stored, _, _ = fake_db
    stored.update({"id": "learning_brief:1", "goal": "Pyramids"})
    lb.edit("curriculum_unit:1", "  My own words  ")
    assert stored["last_write"] == 'UPDATE learning_brief:1 SET brief = "My own words";'


def test_a_missing_transformation_says_how_to_fix_it(monkeypatch):
    monkeypatch.setattr(lb, "get", lambda path: [])
    with pytest.raises(SystemExit, match="transformations.py"):
        lb.transformation_id(lb.CONSULTANT)


# ------------------------------------------------------------------- the BFF


def test_another_familys_unit_is_not_found_before_anything_is_read(monkeypatch):
    import product
    from fastapi import HTTPException

    def not_ours(account, unit_id):
        raise HTTPException(404, "subject not found")

    monkeypatch.setattr(product, "_unit_of_the_account", not_ours)
    monkeypatch.setattr(product.learning_brief, "brief_of",
                        lambda unit: pytest.fail("read another family's brief"))
    for call in (
        lambda: product.brief({}, "curriculum_unit:1"),
        lambda: product.ask_consultant({}, "curriculum_unit:1", "Goal", None),
        lambda: product.answer_consultant({}, "curriculum_unit:1", []),
        lambda: product.edit_brief({}, "curriculum_unit:1", "text"),
    ):
        with pytest.raises(HTTPException) as caught:
            call()
        assert caught.value.status_code == 404


def test_answers_before_a_goal_are_a_conflict(monkeypatch):
    import product
    from fastapi import HTTPException

    monkeypatch.setattr(product, "_unit_of_the_account", lambda a, u: {"subject": "Egypt"})
    monkeypatch.setattr(product.learning_brief, "brief_of", lambda unit: None)
    with pytest.raises(HTTPException) as caught:
        product.answer_consultant({}, "curriculum_unit:1", ["x"])
    assert caught.value.status_code == 409
    assert product.public_brief(None) == {
        "goal": "", "reason": "", "questions": [], "answers": [], "brief": "",
    }
