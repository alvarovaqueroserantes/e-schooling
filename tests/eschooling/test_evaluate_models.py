"""Comparing models without touching a family's material, and without fooling ourselves.

The promises the evaluator makes, each tested offline with the transport
(`models._execute`) replaced:

  * **an eval set is validated whole**, and a misspelt task or field stops it
    before anything runs;
  * **every model gets the same input**, and nothing is saved as a note or
    written to the database;
  * **an interrupted evaluation resumes** without asking a model again for what
    it already answered, and a failed run is recorded and retried later;
  * **the blind bundle hides who wrote what**, the sealed key restores it and
    refuses to be edited, and the aggregator joins the scores through it;
  * **the summary separates noise from difference**: the run-to-run spread is
    reported next to every mean.
"""

import csv
import io
import json
import urllib.error

import eval_metrics
import evaluate_models as ev
import models
import pytest
import yaml
from test_eval_metrics import GUIDE, QUIZ, TRANSCRIPT

# ======================================================================
# The eval set
# ======================================================================

SET = """
name: bakeoff-test
repetitions: 2
defaults: {max_tokens: 8192}
models:
  - gpt-oss:20b
  - {name: "gemma4:26b-a4b-it-qat", label: gemma, params: {reasoning: "off"}}
tasks:
  teaching-guide:
    params: {temperature: 0.2}
    items:
      - {id: guide-one, unit: "curriculum_unit:u1", week: 1, params: {max_tokens: 4096}}
      - {source: "source:s1", student: "student_profile:p1"}
  levelled-quiz:
    items:
      - {id: quiz-one, unit: "curriculum_unit:u1", week: 1}
  grounded-answer:
    notebooks: ["notebook:n1"]
    questions: ["Who built the pyramids?"]
    items:
      - {id: ask-refusal, question: "How does photosynthesis work?", expect_refusal: true}
"""


def parsed(text: str = SET) -> ev.EvalSet:
    return ev.parse_eval_set(yaml.safe_load(text))


def test_an_eval_set_is_read_with_its_items_and_layered_parameters():
    found = parsed()
    assert found.name == "bakeoff-test" and found.repetitions == 2
    by_id = {(i.task, i.id): i for i in found.items}
    guide = by_id[("teaching-guide", "guide-one")]
    assert guide.fields == {"unit": "curriculum_unit:u1", "week": 1}
    # defaults, then the task, then the item
    assert guide.params == {"max_tokens": 4096, "temperature": 0.2}
    assert by_id[("levelled-quiz", "quiz-one")].params == {"max_tokens": 8192}
    asks = [i for i in found.items if i.task == "grounded-answer"]
    assert len(asks) == 2
    assert all(i.fields["notebooks"] == ["notebook:n1"] for i in asks)
    assert found.tasks() == ["grounded-answer", "levelled-quiz", "teaching-guide"]


@pytest.mark.parametrize(
    "broken, says",
    [
        ("name: x\ntasks: {poem: {items: [{unit: 'curriculum_unit:u', week: 1}]}}", "unknown tasks"),
        ("name: x\ntasks: {narration: {items: [{unit: 'curriculum_unit:u', wek: 1}]}}", "do not take wek"),
        ("name: x\ntasks: {narration: {items: [{unit: 'source:u', week: 1}]}}", "not a curriculum_unit id"),
        ("name: x\ntasks: {narration: {items: [{unit: 'curriculum_unit:u'}]}}", "needs unit and week"),
        ("name: x\ntasks: {family-lesson: {items: [{source: 'source:s', students: ['student_profile:a']}]}}", "at least two"),
        ("name: Bad Name\ntasks: {narration: {items: [{unit: 'curriculum_unit:u', week: 1}]}}", "name has to be"),
        ("name: x\ndefaults: {reasoning: a-little}\ntasks: {narration: {items: [{unit: 'curriculum_unit:u', week: 1}]}}", "reasoning"),
        ("name: x\ntasks: {narration: {items: [{id: same, unit: 'curriculum_unit:u', week: 1}, {id: same, unit: 'curriculum_unit:u', week: 2}]}}", "used twice"),
    ],
)
def test_a_mistake_stops_the_tool_before_anything_runs(broken, says):
    with pytest.raises(SystemExit) as why:
        parsed(broken)
    assert says in str(why.value)


def test_an_item_id_depends_on_what_it_is_not_where_it_is():
    one = "name: x\ntasks: {narration: {items: [{unit: 'curriculum_unit:u', week: 1}, {unit: 'curriculum_unit:u', week: 2}]}}"
    swapped = "name: x\ntasks: {narration: {items: [{unit: 'curriculum_unit:u', week: 2}, {unit: 'curriculum_unit:u', week: 1}]}}"
    assert {i.id for i in parsed(one).items} == {i.id for i in parsed(swapped).items}


def test_yaml_reads_a_bare_off_as_false_and_that_still_means_off():
    found = parsed("name: x\ndefaults: {reasoning: off}\ntasks: {narration: {items: [{unit: 'curriculum_unit:u', week: 1}]}}")
    assert found.items[0].params == {"reasoning": "off"}


def test_the_template_in_the_repository_is_a_valid_eval_set_covering_every_task():
    found = ev.load_eval_set(ev.EVAL_SETS / "template.yaml")
    assert set(found.tasks()) == set(ev.TASKS)
    assert [c.label for c in ev.candidates_from(found.models, "template")] == [
        "gpt-oss-20b", "gemma4-26b-a4b", "qwen3.5-9b",
    ]


# ======================================================================
# The candidates
# ======================================================================


def test_models_come_from_names_mappings_and_tier_files(tmp_path):
    tier = tmp_path / "medium.local.json"
    tier.write_text(json.dumps({
        "default": "openai/gpt-oss-20b",
        "prompts": {"teaching-guide": "gemma4:26b-a4b-it-qat"},
    }), encoding="utf-8")
    found = ev.candidates_from(
        ["gpt-oss:20b", {"name": "qwen3.5:9b", "params": {"reasoning": "off"}},
         {"tier": str(tier), "label": "medium"}],
        "test",
    )
    plain, qwen, medium = found
    assert (plain.label, plain.model_for("narration")) == ("gpt-oss-20b", "gpt-oss:20b")
    assert qwen.params == {"reasoning": "off"}
    assert medium.model_for("teaching-guide") == "gemma4:26b-a4b-it-qat"
    assert medium.model_for("levelled-quiz") == "openai/gpt-oss-20b"
    assert medium.models() == ["gemma4:26b-a4b-it-qat", "openai/gpt-oss-20b"]


def test_two_models_cannot_share_a_label():
    with pytest.raises(SystemExit):
        ev.candidates_from(["gpt-oss:20b", {"name": "qwen3.5:9b", "label": "gpt-oss-20b"}], "test")


def test_the_models_parameters_win_over_the_tasks():
    """gpt-oss cannot switch reasoning off, so a model has the last word."""
    item = parsed().items[0]
    model = ev.Candidate(label="g", model="gpt-oss:20b", params={"reasoning": "low", "max_tokens": 6000})
    assert ev.effective_params(item, model) == {"max_tokens": 6000, "temperature": 0.2, "reasoning": "low"}


def test_the_command_line_replaces_the_eval_sets_models():
    found = ev.resolve_candidates(parsed(), ["qwen3.5:9b"], None, [])
    assert [c.model for c in found] == ["qwen3.5:9b"]
    assert [c.label for c in ev.resolve_candidates(parsed(), [], None, [])] == ["gpt-oss-20b", "gemma"]


# ======================================================================
# Preparing the inputs, from a database that is a dict
# ======================================================================

EVERY_TASK = """
name: every-task
tasks:
  teaching-guide: {items: [{id: guide, unit: "curriculum_unit:u1", week: 1}]}
  levelled-quiz: {items: [{id: quiz, unit: "curriculum_unit:u1", week: 1}]}
  activity: {items: [{id: activity, unit: "curriculum_unit:u1", week: 1}]}
  debate:
    items:
      - {id: debate-real, unit: "curriculum_unit:u1", week: 1}
      - {id: debate-seeded, unit: "curriculum_unit:u1", week: 1, claim: "The Nile floods.", reason: "seeded", expect_refusal: true}
      - {id: debate-missing, unit: "curriculum_unit:u1", week: 1, claim: "Nobody flagged this."}
  curriculum-sequencer: {items: [{id: plan, unit: "curriculum_unit:u1", candidates: 2}]}
  timeline: {items: [{id: dates, unit: "curriculum_unit:u1"}]}
  family-lesson:
    items: [{id: family, source: "source:s1", students: ["student_profile:p14", "student_profile:p9"]}]
  grounded-answer: {notebooks: ["notebook:n1"], questions: ["Why did the river flood?"]}
  search-terms: {questions: ["Why did the river flood?"]}
  subject-namer: {items: [{id: names, notebook: "notebook:n1", groups: 2}]}
"""

NORA = {"id": "student_profile:p9", "name": "Nora", "access_token": "tok-secret-nora",
        "age": 9, "description": "reads fluently", "interests": ["boats"]}
OWEN = {"id": "student_profile:p14", "name": "Owen", "access_token": "tok-secret-owen", "age": 14}


@pytest.fixture
def database(monkeypatch):
    import anchor_citations
    import ask
    import migrate
    import onclient
    import sequence_curriculum

    queries: list[str] = []

    def rows(query):
        queries.append(query)
        if query == "SELECT * FROM curriculum_unit:u1;":
            return [{"id": "curriculum_unit:u1", "subject": "Ancient Egypt", "weeks": 6,
                     "student_profile": "student_profile:p9", "notebook": "notebook:n1"}]
        if query == "SELECT * FROM student_profile:p9;":
            return [NORA]
        if query == "SELECT * FROM student_profile:p14;":
            return [OWEN]
        if query.startswith("SELECT * FROM curriculum_week"):
            return [{"week": 1, "source": "source:s1", "objective": "Explain why the Nile flooded"}]
        if query.startswith("SELECT guide_note.content"):
            return [{"guide": GUIDE}]
        if query.startswith("SELECT week, source.id"):
            return [{"week": 1, "source": "source:s1", "transcript": TRANSCRIPT},
                    {"week": 2, "source": "source:s2", "transcript": "[00:01] No dates in here."}]
        raise AssertionError(f"unexpected query {query}")

    sources = [{"id": f"source:s{i}", "title": f"Source {i}", "full_text": f"[00:01] text {i}"}
               for i in range(1, 7)]
    monkeypatch.setattr(migrate, "rows", rows)
    monkeypatch.setattr(onclient, "get", lambda path: {"full_text": TRANSCRIPT, "title": "The Nile"})
    monkeypatch.setattr(sequence_curriculum, "notebook_sources", lambda notebook: sources)
    monkeypatch.setattr(sequence_curriculum, "shortlist", lambda found, subject, want: found[:want])
    monkeypatch.setattr(anchor_citations, "embed",
                        lambda texts: [[1.0, 0.0] if i % 2 else [0.0, 1.0] for i, _ in enumerate(texts)])
    monkeypatch.setattr(ask, "sources_of", lambda notebooks: {"source:s1"})
    monkeypatch.setattr(ask, "search", lambda terms, only_in: [
        {"source": "source:s1", "text": "the river flooded every summer", "mark": "0:10",
         "similarity": 0.7}])
    monkeypatch.setattr(ask, "with_their_source", lambda found: [
        {**p, "heading": "The Nile", "origin": {"kind": "video", "video_id": "a" * 11}} for p in found])
    return queries


def test_every_input_is_built_with_the_generators_own_assembly(tmp_path, database):
    from generate_week_guides import week_guide_input

    layout = ev.Layout(tmp_path)
    prepared, failed = ev.prepare(parsed(EVERY_TASK), layout, say=lambda m: None)
    by = {(p.task, p.parent): p for p in prepared}

    guide = by[("teaching-guide", "guide")]
    assert guide.text == week_guide_input(NORA, "Ancient Egypt", "Explain why the Nile flooded", TRANSCRIPT)
    assert guide.context["session_minutes"] == 30 and guide.context["transcript"] == TRANSCRIPT

    real = by[("debate", "debate-real")].context
    assert real["claim"] == "The pharaoh was believed to control the flood" and real["seeded"] is False
    assert by[("debate", "debate-seeded")].context["expect_refusal"] is True
    assert list(failed) == ["debate/debate-missing"]

    assert [p.item for p in prepared if p.task == "timeline"] == ["dates--s1"]
    assert by[("family-lesson", "family")].context["youngest_minutes"] == 30
    assert len(by[("curriculum-sequencer", "plan")].context["candidates"]) == 2
    assert by[("subject-namer", "names")].context["groups"] >= 1
    ask_input = next(p for p in prepared if p.task == "grounded-answer")
    assert "the river flooded every summer" in ask_input.text and ask_input.context["passages"] == 1
    assert next(p for p in prepared if p.task == "search-terms").text == "Why did the river flood?"


def test_no_name_or_access_token_is_ever_written_to_an_input(tmp_path, database):
    """The inputs are what the models are sent. They sit in a folder on disk for
    days, and a family's child is not in them."""
    layout = ev.Layout(tmp_path)
    ev.prepare(parsed(EVERY_TASK), layout, say=lambda m: None)
    written = "".join(p.read_text(encoding="utf-8") for p in (tmp_path / "inputs").rglob("*.json"))
    for secret in ("Nora", "Owen", "tok-secret"):
        assert secret not in written


def test_inputs_already_built_are_read_back_not_rebuilt(tmp_path, database):
    layout = ev.Layout(tmp_path)
    first, _ = ev.prepare(parsed(EVERY_TASK), layout, say=lambda m: None)
    asked = len(database)
    again, failed = ev.prepare(parsed(EVERY_TASK), layout, say=lambda m: None)
    # Only the item that failed is tried again: no timeline, no second child.
    later = database[asked:]
    assert later and not any(q.startswith("SELECT week, source.id") for q in later)
    assert "SELECT * FROM student_profile:p14;" not in later
    assert list(failed) == ["debate/debate-missing"]
    assert [(p.task, p.item, p.sha256) for p in again] == [(p.task, p.item, p.sha256) for p in first]


# ======================================================================
# Running, with the transport replaced
# ======================================================================

SMALL = """
name: small
repetitions: 2
models: ["gpt-oss:20b", "gemma4:26b-a4b-it-qat"]
tasks:
  teaching-guide:
    items: [{id: guide-one, unit: "curriculum_unit:u1", week: 1}]
  levelled-quiz:
    items: [{id: quiz-one, unit: "curriculum_unit:u1", week: 1}]
"""


def store_input(layout, task, item, text, context):
    """What `prepare` writes, without a database behind it."""
    ev.write_json(layout.input(task, item), {
        "task": task, "item": item, "parent": item,
        "transformation": ev.prompt_of(task)["name"], "sha256": ev.sha256(text),
        "prepared_at": ev.now(), "text": text, "context": context,
    })
    ev.write_json(layout.root / "inputs" / task / f"{item}.index.json", [item])


@pytest.fixture
def harness(tmp_path, monkeypatch):
    """An evaluation folder with two prepared inputs and a recorded transport."""
    import context_window
    import migrate
    import onclient

    layout = ev.Layout(tmp_path / "evaluation")
    store_input(layout, "teaching-guide", "guide-one", "PROFILE\n---\nTRANSCRIPT\n\n" + TRANSCRIPT,
                {"transcript": TRANSCRIPT, "age": 9, "session_minutes": 30})
    store_input(layout, "levelled-quiz", "quiz-one", "PROFILE\nquiz input", {"age": 9})

    rows = {t: {"id": f"transformation:{t.replace('-', '_')}", "name": ev.prompt_of(t)["name"],
                "prompt": ev.prompt_of(t)["prompt"]} for t in ev.TASKS}
    outputs = {"transformation:teaching_guide": GUIDE, "transformation:levelled_quiz": QUIZ}
    calls: list[dict] = []

    def execute(transformation_id, text, **request):
        calls.append({"transformation": transformation_id, "text": text, **request})
        return {
            "output": outputs[transformation_id],
            "model_id": request.get("model_id"),
            "generation": {
                "model_id": request.get("model_id"), "model_name": "reported-name",
                "usage": {"input_tokens": 900, "output_tokens": 400, "total_tokens": 1300},
                "finish_reason": "stop", "prompt_tokens_estimate": 1000,
                "parameters": {"max_tokens": request.get("max_tokens", 8192),
                               "temperature": None, "reasoning": request.get("reasoning")},
            },
        }

    def never(*args, **kwargs):
        raise AssertionError("the evaluation tried to write something")

    monkeypatch.setattr(models, "_execute", execute)
    monkeypatch.setattr(models, "LOCAL", False)
    monkeypatch.setattr(models, "identifiers", lambda: (set(), set()))
    monkeypatch.setattr(models, "registered_models", lambda: [
        {"id": "model:gptoss", "name": "gpt-oss:20b", "type": "language"},
        {"id": "model:gemma", "name": "gemma4:26b-a4b-it-qat", "type": "language"},
    ])
    monkeypatch.setattr(ev, "installed_transformations", lambda: {r["name"]: r for r in rows.values()})
    monkeypatch.setattr(ev, "unload", lambda name: None)
    monkeypatch.setattr(ev, "ollama_facts", lambda name: None)
    monkeypatch.setattr(ev, "_placement", lambda name: {"loaded": False})
    monkeypatch.setattr(context_window, "model_window", lambda name: None)
    monkeypatch.setattr(onclient, "post", never)
    monkeypatch.setattr(onclient, "put", never)
    monkeypatch.setattr(migrate, "sql", never)
    eval_set = parsed(SMALL)
    return {"layout": layout, "calls": calls, "set": eval_set, "outputs": outputs,
            "candidates": ev.resolve_candidates(eval_set, [], None, []),
            "say": lambda message: None}


def run(h, **kwargs):
    return ev.run_all(h["set"], h["candidates"], h["layout"], say=h["say"], **kwargs)


def test_every_model_gets_the_same_input_and_nothing_is_saved(harness):
    counts = run(harness)
    assert counts == {"total": 8, "todo": 8, "ok": 8, "failed": 0, "skipped": 0}
    calls = harness["calls"]
    # Same text for both models, by input.
    for transformation in ("transformation:teaching_guide", "transformation:levelled_quiz"):
        texts = {c["text"] for c in calls if c["transformation"] == transformation}
        assert len(texts) == 1
    assert {c["model_id"] for c in calls} == {"model:gptoss", "model:gemma"}

    layout = harness["layout"]
    output = layout.output("gemma4-26b-a4b-it-qat", "levelled-quiz", "quiz-one", 2)
    assert output.read_text(encoding="utf-8") == QUIZ
    record = json.loads(layout.record("gemma4-26b-a4b-it-qat", "levelled-quiz", "quiz-one", 2).read_text())
    assert record["status"] == "ok" and record["run"] == 2
    assert record["model_id"] == "model:gemma" and record["model_name"] == "reported-name"
    assert record["usage"]["output_tokens"] == 400
    assert record["input_sha256"] == ev.sha256("PROFILE\nquiz input")
    assert record["prompt_sha256"] == ev.sha256(ev.prompt_of("levelled-quiz")["prompt"].strip())


def test_an_interrupted_evaluation_resumes_without_asking_again(harness):
    run(harness)
    asked = len(harness["calls"])
    counts = run(harness)
    assert len(harness["calls"]) == asked
    assert counts["skipped"] == 8 and counts["todo"] == 0


def test_the_plan_counts_without_running(harness):
    counts = run(harness, only_plan=True, runs=3)
    assert counts["total"] == 12 and harness["calls"] == []


def test_a_failed_run_is_recorded_and_asked_again_next_time(harness, monkeypatch):
    def refuses(transformation_id, text, **request):
        raise urllib.error.HTTPError(
            "http://api", 422, "Unprocessable", {},
            io.BytesIO(b'{"detail": "The reasoning control is not supported"}'),  # type: ignore[arg-type]
        )

    monkeypatch.setattr(models, "_execute", refuses)
    counts = run(harness, tries=1)
    assert counts["failed"] == 8 and counts["ok"] == 0
    layout = harness["layout"]
    record = json.loads(layout.record("gpt-oss-20b", "teaching-guide", "guide-one", 1).read_text())
    assert record["status"] == "failed" and "not supported" in record["error"]
    assert not layout.output("gpt-oss-20b", "teaching-guide", "guide-one", 1).exists()
    assert run(harness, only_plan=True)["todo"] == 8


def test_a_privacy_refusal_is_a_recorded_result_and_nothing_goes_out(harness, monkeypatch):
    monkeypatch.setattr(models, "identifiers", lambda: ({"Nile"}, set()))
    counts = run(harness)
    record = json.loads(harness["layout"].record("gpt-oss-20b", "teaching-guide", "guide-one", 1).read_text())
    assert record["status"] == "refused" and "names a child" in record["error"]
    assert all(c["transformation"] != "transformation:teaching_guide" for c in harness["calls"])
    assert counts["ok"] == 4


def test_an_installed_prompt_that_is_not_the_committed_one_is_refused(harness, monkeypatch):
    stale = {ev.prompt_of(t)["name"]: {"id": f"transformation:{t}", "name": ev.prompt_of(t)["name"],
                                        "prompt": "an older prompt"} for t in ev.TASKS}
    monkeypatch.setattr(ev, "installed_transformations", lambda: stale)
    with pytest.raises(SystemExit) as why:
        run(harness)
    assert "transformations.py" in str(why.value)
    assert harness["calls"] == []


def test_a_local_tag_that_would_run_with_a_small_window_is_refused(harness, monkeypatch):
    import context_window

    monkeypatch.setattr(context_window, "model_window",
                        lambda name: 8192 if name.startswith("gemma") else 32768)
    with pytest.raises(SystemExit) as why:
        run(harness)
    assert "context_window.py --model gemma4:26b-a4b-it-qat" in str(why.value)
    assert harness["calls"] == []


# ======================================================================
# Scoring
# ======================================================================


def test_scoring_measures_every_run_and_reads_the_run_itself(harness):
    run(harness)
    results = ev.score_all(harness["layout"], anchor=False, say=harness["say"])
    assert len(results["runs"]) == 8
    guide = next(r for r in results["runs"] if r["task"] == "teaching-guide")
    assert guide["metrics"]["structure_score"] == 1.0
    assert guide["metrics"]["ideas"] == 4
    assert guide["metrics"]["input_tokens_ratio"] == 0.9
    assert guide["metrics"]["output_budget_hit"] is False
    assert guide["input_changed"] is False
    quiz = next(r for r in results["runs"] if r["task"] == "levelled-quiz")
    assert quiz["metrics"]["shuffle_abstained"] is False
    assert json.loads(harness["layout"].results.read_text())["runs"] == results["runs"]


def test_an_empty_output_is_a_failed_run_and_is_asked_again(harness):
    """A thinking model spent the whole budget before writing a word, twice in
    the September bake-off, and both runs were counted as ok documents."""
    harness["outputs"]["transformation:levelled_quiz"] = "   \n"
    counts = run(harness)
    assert counts["failed"] == 4 and counts["ok"] == 4
    layout = harness["layout"]
    record = json.loads(layout.record("gpt-oss-20b", "levelled-quiz", "quiz-one", 1).read_text())
    assert record["status"] == "failed" and record["error"].startswith("empty output")
    assert record["usage"]["output_tokens"] == 400
    assert not layout.output("gpt-oss-20b", "levelled-quiz", "quiz-one", 1).exists()
    assert run(harness, only_plan=True)["todo"] == 4


def test_scoring_some_tasks_keeps_the_results_of_the_others(harness):
    run(harness)
    layout = harness["layout"]
    ev.score_all(layout, anchor=False, say=harness["say"])
    again = ev.score_all(layout, anchor=False, tasks=["levelled-quiz"], say=harness["say"])
    assert sorted({r["task"] for r in again["runs"]}) == ["levelled-quiz", "teaching-guide"]
    assert len(again["runs"]) == 8
    assert json.loads(layout.results.read_text())["runs"] == again["runs"]


def test_the_family_lesson_is_not_blamed_for_tags_its_prompt_does_not_ask_for():
    lesson = ("## Together\nWatch the first part together (15 minutes).\n\n"
              "## Then, each on their own\n\n### A (9)\nDraw the river.\n\n### B (14)\nWrite a paragraph.\n\n"
              "## If it goes wrong\nStop and talk.\n")
    found = eval_metrics.measure_family_lesson(
        lesson, {"children": 2, "youngest_minutes": 20, "transcript": "the river rose"},
        anchor=lambda text, transcript: (text, {"anchored": 0, "unsupported": 0}),
    )
    assert found["complaints"] is None and "complaint_texts" not in found


def test_an_output_cut_by_the_budget_or_a_truncated_input_is_flagged():
    found = ev.runtime_metrics({"finish_reason": "length", "prompt_tokens_estimate": 20_000,
                                "usage": {"input_tokens": 8_100, "output_tokens": 8192}})
    assert found["output_budget_hit"] is True
    assert found["input_truncated_suspect"] is True


# ======================================================================
# The grounded answer's input
# ======================================================================


def test_the_grounded_answer_input_is_exactly_what_ask_would_send():
    import ask

    passages = [
        {"text": "the pyramids were built by paid workers", "mark": "3:12",
         "heading": "The Pyramids", "similarity": 0.7,
         "origin": {"kind": "video", "video_id": "a" * 11}},
    ]
    sent: dict = {}
    real = ask.run_transformation
    ask.run_transformation = lambda name, text: sent.setdefault("text", text)
    try:
        ask.draft("Who built them?", passages)
    finally:
        ask.run_transformation = real

    assert ev.draft_input("Who built them?", passages) == sent["text"]
    assert ask.run_transformation is real, "the module was left patched"


# ======================================================================
# The blind review
# ======================================================================


def test_the_bundle_hides_the_models_and_the_key_restores_them(harness):
    run(harness)
    layout = harness["layout"]
    ev.blind_bundle(layout, seed=7, say=harness["say"])

    names = [p.relative_to(layout.blind).as_posix() for p in layout.blind.rglob("*") if p.is_file()]
    assert not any("gpt" in n or "gemma" in n for n in names)
    assert "RUBRIC.md" in names and "scores.csv" in names
    assert "teaching-guide/guide-one/INPUT.md" in names

    key = ev.unseal(json.loads(layout.key.read_text()))
    group = key["mapping"]["levelled-quiz/quiz-one/run-01"]
    assert set(group) == {"A", "B"} and set(group.values()) == {"gpt-oss-20b", "gemma4-26b-a4b-it-qat"}
    for letter, label in group.items():
        shown = (layout.blind / "levelled-quiz" / "quiz-one" / "run-01" / f"{letter}.md").read_text(encoding="utf-8")
        assert shown == layout.output(label, "levelled-quiz", "quiz-one", 1).read_text(encoding="utf-8")

    with open(layout.blind / "scores.csv", encoding="utf-8") as sheet:
        rows = list(csv.DictReader(sheet))
    assert len(rows) == 4 and {r["label"] for r in rows} == {"A", "B"}


def test_an_edited_key_is_refused(harness):
    run(harness)
    layout = harness["layout"]
    ev.blind_bundle(layout, seed=7, say=harness["say"])
    key = json.loads(layout.key.read_text())
    key["sha256"] = "0" * 64
    with pytest.raises(SystemExit):
        ev.unseal(key)


def test_a_second_bundle_does_not_reshuffle_the_first_by_accident(harness):
    run(harness)
    ev.blind_bundle(harness["layout"], seed=7, say=harness["say"])
    with pytest.raises(SystemExit):
        ev.blind_bundle(harness["layout"], seed=8, say=harness["say"])
    ev.blind_bundle(harness["layout"], seed=8, force=True, say=harness["say"])


def test_the_aggregate_joins_scores_through_the_key(harness):
    run(harness)
    layout = harness["layout"]
    ev.score_all(layout, anchor=False, say=harness["say"])
    ev.blind_bundle(layout, seed=11, say=harness["say"])
    key = ev.unseal(json.loads(layout.key.read_text()))

    filled = layout.root / "scores-owner.csv"
    with open(layout.blind / "scores.csv", encoding="utf-8") as sheet:
        rows = list(csv.DictReader(sheet))
    for row in rows:
        model = key["mapping"][f"{row['task']}/{row['item']}/run-{int(row['run']):02d}"][row["label"]]
        best = model.startswith("gemma")
        row.update(reviewer="owner", **{c: "5" if best else "3" for c in ev.CRITERIA})
    with open(filled, "w", encoding="utf-8", newline="") as sheet:
        writer = csv.DictWriter(sheet, fieldnames=ev.SCORE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    summary = ev.aggregate(layout, [filled], say=harness["say"])
    review = summary["review"]["levelled-quiz"]
    assert review["gemma4-26b-a4b-it-qat"]["overall"] == 5.0
    assert review["gpt-oss-20b"]["criteria"]["clarity"]["mean"] == 3.0
    assert summary["metrics"]["teaching-guide"]["gpt-oss-20b"]["ok"] == 2
    text = (layout.root / "summary.md").read_text(encoding="utf-8")
    assert "## levelled-quiz" in text and "| gemma4-26b-a4b-it-qat |" in text


def test_a_score_outside_one_to_five_is_refused(tmp_path):
    sheet = tmp_path / "scores.csv"
    sheet.write_text(",".join(ev.SCORE_COLUMNS) + "\nnarration,n1,1,A,owner,7,,,,,,\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        ev.read_scores([sheet])


# ======================================================================
# The summary: noise next to every mean
# ======================================================================


def test_the_spread_is_the_noise_of_asking_the_same_thing_again():
    found = ev.spread({"item-1": [1.0, 3.0], "item-2": [2.0, 2.0]})
    assert found == {"mean": 2.0, "run_sd": 0.5, "min": 1.0, "max": 3.0, "n": 4}
    assert ev.spread({"only": [4.0]})["run_sd"] is None


def test_the_summary_counts_failures_and_averages_flags_as_rates():
    runs = [
        {"task": "narration", "model": "m", "item": "i", "run": 1, "status": "ok", "seconds": 10,
         "output_chars": 100, "metrics": {"leaked": 1, "length_within": True}},
        {"task": "narration", "model": "m", "item": "i", "run": 2, "status": "ok", "seconds": 20,
         "output_chars": 300, "metrics": {"leaked": 0, "length_within": False}},
        {"task": "narration", "model": "m", "item": "i", "run": 3, "status": "failed"},
    ]
    found = ev.summarize_runs(runs)["narration"]["m"]
    assert (found["runs"], found["ok"], found["failed"]) == (3, 2, 1)
    assert found["metrics"]["seconds"]["mean"] == 15.0
    assert found["metrics"]["length_within"]["mean"] == 0.5
    assert found["metrics"]["leaked"]["run_sd"] == 0.5


# ======================================================================
# The speed probe
# ======================================================================


def test_speed_is_read_from_ollamas_own_counts_and_durations():
    found = ev.speed_rates({
        "prompt_eval_count": 12_000, "prompt_eval_duration": 24_000_000_000,
        "eval_count": 256, "eval_duration": 11_700_000_000,
        "load_duration": 31_000_000_000, "total_duration": 67_000_000_000,
    })
    assert found["prefill_tokens_per_second"] == 500.0
    assert found["decode_tokens_per_second"] == 21.9
    assert (found["load_seconds"], found["total_seconds"]) == (31.0, 67.0)
    assert ev.speed_rates({})["prefill_tokens_per_second"] is None


def test_the_synthetic_input_is_the_same_every_time_and_about_its_size():
    first, second = ev.synthetic_text(2_000), ev.synthetic_text(2_000)
    assert first == second
    # Two counters are possible: tiktoken's o200k_base when its encoding can be
    # loaded (CI has network, and it counts about 1,870 here) and the chars/4
    # estimate when it cannot (an offline container). "About its size" has to
    # hold for both, so the band is ±15% around the target.
    assert 1_700 <= ev._token_counter()(first) <= 2_300


def test_the_probe_is_labelled_apart_and_never_reuses_a_cached_prompt(tmp_path, monkeypatch):
    prompts: list[str] = []

    def ollama(path, body=None, timeout=30):
        prompts.append(body["prompt"])
        return {"prompt_eval_count": 12_000, "prompt_eval_duration": 30_000_000_000,
                "eval_count": 256, "eval_duration": 10_000_000_000, "load_duration": 1}

    monkeypatch.setattr(ev, "_ollama", ollama)
    monkeypatch.setattr(ev, "_placement", lambda name: {"loaded": True, "described": "38% GPU"})
    monkeypatch.setattr(ev, "ollama_facts", lambda name: {"digest": "abc"})
    layout = ev.Layout(tmp_path)
    found = ev.speed_probe(["gemma4:26b-a4b-it-qat"], layout, tokens=500, repeats=2, say=lambda m: None)
    assert [e["kind"] for e in found] == ["speed-probe", "speed-probe"]
    assert found[0]["prefill_tokens_per_second"] == 400.0
    assert len(set(prompts[1:])) == 2, "two timed calls with the same prompt would hit the cache"
    assert json.loads(layout.speed.read_text())[0]["note"] == "synthetic input, not an eSchooling task"


# ======================================================================
# The command line
# ======================================================================


@pytest.mark.parametrize("command", [[], ["prepare"], ["run"], ["score"], ["speed"], ["blind"], ["aggregate"]])
def test_every_command_explains_itself(command, capsys):
    with pytest.raises(SystemExit) as done:
        ev.main([*command, "--help"])
    assert done.value.code == 0
    assert "usage: evaluate_models.py" in capsys.readouterr().out


def test_the_metrics_module_is_the_one_the_summary_uses():
    assert ev.eval_metrics is eval_metrics


# ======================================================================
# A tier as a candidate (ADR 037)
# ======================================================================


def test_a_tier_by_name_runs_each_prompt_with_its_model_and_its_parameters():
    [free] = ev.candidates_from([{"tier": "free"}], "test")
    assert free.label == "tier-free"
    assert free.model_for("levelled-quiz") == "gemma4:26b-a4b-it-qat"
    assert free.params_for("levelled-quiz") == {"max_tokens": 16384, "reasoning": "on"}
    assert free.params_for("timeline") == {"max_tokens": 8192, "reasoning": "off"}


def test_a_tiers_own_parameters_come_after_the_item_and_the_candidate():
    """Item, then candidate, then the tier's per-prompt parameters: the tier is its routing."""
    item = ev.Item("levelled-quiz", "quiz-one", {}, {"max_tokens": 4096, "temperature": 0.2})
    [free] = ev.candidates_from(
        [{"tier": "free", "params": {"reasoning": "off", "temperature": 0.7}}], "test"
    )
    assert ev.effective_params(item, free) == {"max_tokens": 16384, "temperature": 0.7, "reasoning": "on"}


def test_a_tier_whose_values_are_still_placeholders_cannot_be_a_candidate():
    with pytest.raises(SystemExit) as why:
        ev.candidates_from([{"tier": "pro"}], "test")
    assert "placeholder" in str(why.value)


def test_a_tier_candidate_sends_its_parameters_with_every_request(harness):
    candidates = ev.resolve_candidates(harness["set"], [], None, ["free"])
    ev.run_all(harness["set"], candidates, harness["layout"], say=harness["say"], runs=1)
    sent = {c["transformation"]: {k: c.get(k) for k in ("model_id", "max_tokens", "reasoning")}
            for c in harness["calls"]}
    assert sent == {
        "transformation:teaching_guide": {"model_id": "model:gemma", "max_tokens": 8192, "reasoning": "on"},
        "transformation:levelled_quiz": {"model_id": "model:gemma", "max_tokens": 16384, "reasoning": "on"},
    }
    info = json.loads((harness["layout"].root / "runs" / "tier-free" / "model.json").read_text(encoding="utf-8"))
    assert info["per_prompt_params"]["levelled-quiz"] == {"max_tokens": 16384, "reasoning": "on"}
