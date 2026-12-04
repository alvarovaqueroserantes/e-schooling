"""The family’s own passages decide whether a goal can enter a syllabus."""

import anchor_citations
import readers
import sequence_curriculum
import source_fit


def source(identifier="source:history", text=None):
    return {
        "id": identifier,
        "title": "A history source",
        "full_text": text or (
            "Document: history.md\n\n"
            "[p. 12] The Nile flooded each year and left rich soil on its banks. "
            "Farmers planned their planting around the flood season."
        ),
    }


def exact_report(status="supported", passage="P1", mark="[p. 12]", quote=(
    "The Nile flooded each year and left rich soil on its banks."
)):
    return "\n".join((
        "OBJECTIVE | 1 | Explain how the Nile flood shaped farming",
        f"FIT | 1 | {status} | {passage} | {mark} | {quote} | The passage describes the annual flood and planting.",
        "READING | SOURCE 1 | likely_accessible | It uses short, concrete sentences.",
    ))


def retrieve(monkeypatch, sources, focus="how rivers shaped farming"):
    monkeypatch.setattr(anchor_citations, "embed", lambda values: [[1.0, 0.0] for _ in values])
    return source_fit.retrieve_passages(sources, focus)


def test_retrieves_real_marked_passages_and_accepts_an_exact_local_citation(monkeypatch):
    material = source()
    passages = retrieve(monkeypatch, [material])
    report = source_fit.parse_report(
        exact_report(), [material], passages, max_objectives=4, age=10,
    )

    assert passages[0]["text"].startswith("The Nile flooded")
    assert report["objectives"][0]["status"] == "supported"
    assert report["objectives"][0]["source_id"] == "source:history"
    assert report["objectives"][0]["mark"] == "[p. 12]"
    assert source_fit.supported_objectives(report) == report["objectives"]


def test_partial_and_unsupported_objectives_remain_out_of_the_plan(monkeypatch):
    material = source()
    passages = retrieve(monkeypatch, [material])
    output = "\n".join((
        "OBJECTIVE | 1 | Explain how the Nile flood shaped farming",
        "FIT | 1 | partial | P1 | [p. 12] | The Nile flooded each year and left rich soil on its banks. | It does not explain irrigation or harvests.",
        "OBJECTIVE | 2 | Compare the laws of two Roman emperors",
        "FIT | 2 | unsupported | - | - | - | None of the selected passages discusses Roman law.",
    ))
    report = source_fit.parse_report(output, [material], passages, max_objectives=4, age=10)

    assert [item["status"] for item in report["objectives"]] == ["partial", "unsupported"]
    assert source_fit.supported_objectives(report) == []
    assert len(source_fit.gaps(report)) == 2


def test_a_fabricated_quote_cannot_make_an_unrelated_goal_supported(monkeypatch):
    material = source()
    passages = retrieve(monkeypatch, [material])
    report = source_fit.parse_report(
        exact_report(quote="Roman emperors wrote laws for every farmer."),
        [material], passages, max_objectives=4, age=10,
    )

    assert report["objectives"][0]["status"] == "unsupported"
    assert report["objectives"][0]["source_id"] is None
    assert report["warnings"]
    assert source_fit.supported_objectives(report) == []


def test_missing_or_invalid_material_produces_no_supported_objective(monkeypatch):
    passages = retrieve(monkeypatch, [])
    assert passages == []
    report = source_fit.parse_report(
        exact_report(), [], passages, max_objectives=4, age=None,
    )
    assert report["objectives"][0]["status"] == "unsupported"
    assert source_fit.supported_objectives(report) == []

    invalid_id = source("source:bad-id; DELETE curriculum_week")
    assert retrieve(monkeypatch, [invalid_id]) == []


def test_family_book_notes_are_ingested_as_notes_with_their_own_citations(
    tmp_path, monkeypatch,
):
    path = tmp_path / "family-notes.md"
    path.write_text(
        "# Family-authored notes about “The Odyssey”\n\n"
        "This source contains notes written by the family about the book. "
        "It is not the full book text. Answers and citations from this source "
        "must refer only to these notes.\n\n"
        "**Book title:** The Odyssey\n"
        "\n"
        "**Author:** Homer\n"
        "\n"
        "**Edition:** School library edition\n\n"
        "## Family notes\n\n"
        "Our notes say Athena guides Telemachus as he searches for news of Odysseus.\n",
        encoding="utf-8",
    )
    positions = readers.plain_paragraphs(path)
    marked = readers.with_marks(positions)
    material = {
        "id": "source:familynotes",
        "title": "Family notes - the-odyssey.md",
        "full_text": f"Document: {path.name}\n\n{marked}",
    }
    passages = retrieve(monkeypatch, [material], "Athena and Telemachus")

    assert source_fit.is_family_notes(material)
    assert source_fit.source_title(material) == "Family-authored notes about The Odyssey"
    assert source_fit.provenance(material) == {
        "author": "Homer",
        "publisher": "Unknown",
        "date": "Unknown",
        "edition": "School library edition",
        "book_title": "The Odyssey",
    }
    assert passages and any("Athena guides Telemachus" in p["text"] for p in passages)
    cited = next(p for p in passages if "Athena guides Telemachus" in p["text"])
    output = (
        "OBJECTIVE | 1 | Describe whom Athena helps in the family's notes\n"
        f"FIT | 1 | supported | {cited['passage_id']} | {cited['mark']} | "
        "Athena guides Telemachus as he searches for news of Odysseus. | "
        "The family notes state this directly."
    )
    report = source_fit.parse_report(output, [material], passages, max_objectives=2, age=11)
    assert report["objectives"][0]["status"] == "supported"
    assert "not the full book text" in material["full_text"]


def test_sequencer_cannot_assign_a_different_goal_or_source():
    candidates = [
        {"id": "source:other", "title": "The Matrix"},
        {"id": "source:history", "title": "A history source"},
    ]
    supported = [{
        "id": 1,
        "source_index": 2,
        "objective": "Explain how the Nile flood shaped farming",
        "mark": "[p. 12]",
        "quote": "The Nile flooded each year and left rich soil on its banks.",
        "explanation": "The passage describes the annual flood and planting.",
    }]
    valid = (
        "WEEK 1 | SOURCE 2 | GOAL 1 | AFTER - | "
        "Explain how the Nile flood shaped farming"
    )
    plan, warnings = sequence_curriculum.parse_plan(
        valid, candidates, weeks=1, supported=supported,
    )
    assert warnings == []
    assert len(plan) == 1
    assert plan[0]["source_fit"] == supported[0]

    wrong_source = valid.replace("SOURCE 2", "SOURCE 1")
    wrong_goal = valid.replace("GOAL 1", "GOAL 2")
    for output in (wrong_source, wrong_goal):
        plan, warnings = sequence_curriculum.parse_plan(
            output, candidates, weeks=1, supported=supported,
        )
        assert plan == []
        assert warnings


def test_mythology_stops_on_geopolitics_and_the_matrix_then_sequences_family_notes(
    monkeypatch,
):
    unit = {
        "id": "curriculum_unit:mythology",
        "notebook": "notebook:mythology",
        "student_profile": "student_profile:child",
        "subject": "Greek mythology",
        "weeks": 1,
    }
    profile = {"id": "student_profile:child", "age": 11}
    irrelevant = [
        {
            "id": "source:geopolitics",
            "title": "Geopolitics and borders",
            "full_text": "Document: borders.md\n\n[p. 1] Diplomats negotiate borders and maritime boundaries.",
        },
        {
            "id": "source:thematrix",
            "title": "The Matrix",
            "full_text": "Document: matrix.md\n\n[ch. 1] Neo discovers a simulated world controlled by machines.",
        },
    ]
    relevant = [{
        "id": "source:familynotes",
        "title": "Family notes - odyssey.md",
        "full_text": (
            "Document: odyssey.md\n\n"
            "[§ Family-authored notes about “The Odyssey”] These are the family's notes, not the book.\n"
            "[§ Family notes] Athena guides Telemachus as he searches for news of Odysseus."
        ),
    }]
    fit_bad = (
        "OBJECTIVE | 1 | Explain whom Athena guides in Greek mythology\n"
        "FIT | 1 | unsupported | - | - | - | Geopolitics and a science fiction film do not cover this goal."
    )
    fit_good = (
        "OBJECTIVE | 1 | Describe whom Athena guides in The Odyssey\n"
        "FIT | 1 | supported | P1 | [§ Family notes] | "
        "Athena guides Telemachus as he searches for news of Odysseus. | The family's notes state this directly.\n"
        "READING | SOURCE 1 | likely_accessible | It uses a short, concrete sentence."
    )
    sequenced = (
        "WEEK 1 | SOURCE 1 | GOAL 1 | AFTER - | Describe whom Athena guides in The Odyssey"
    )
    transformation_rows = [
        {"id": "transform:sourcefit", "name": "Source fit"},
        {"id": "transform:sequencer", "name": "Curriculum sequencer"},
    ]
    saved_reports = []
    stored = []
    executed = []

    def configure(sources, fit_output):
        fetched = iter((unit, profile))
        monkeypatch.setattr(sequence_curriculum, "fetch_one", lambda _query: next(fetched))
        monkeypatch.setattr(sequence_curriculum, "notebook_sources", lambda _notebook: sources)
        monkeypatch.setattr(sequence_curriculum, "brief_of", lambda _unit: {"brief": "Explain Greek gods and their stories."})
        monkeypatch.setattr(sequence_curriculum, "focus_of", lambda *_args: "Greek mythology")
        monkeypatch.setattr(sequence_curriculum, "shortlist", lambda catalogue, _focus, _want: catalogue)
        monkeypatch.setattr(source_fit.anchor_citations, "embed", lambda values: [[1.0, 0.0] for _ in values])
        monkeypatch.setattr(sequence_curriculum, "get", lambda _path: transformation_rows)
        monkeypatch.setattr(sequence_curriculum, "sequencer_input", lambda *_args: "verified input")

        def generate(transform_id, _text, report=None):
            executed.append(transform_id)
            if transform_id == "transform:sourcefit":
                return fit_output
            return sequenced

        monkeypatch.setattr(sequence_curriculum, "execute", generate)
        monkeypatch.setattr(
            sequence_curriculum, "update_fit_report",
            lambda unit_id, gaps, reading, report: saved_reports.append((unit_id, gaps, reading, report)),
        )
        monkeypatch.setattr(
            sequence_curriculum, "store", lambda *args: stored.append(args)
        )
        monkeypatch.setattr(sequence_curriculum, "save_note", lambda *_args: "note:review")

    configure(irrelevant, fit_bad)
    rejected = sequence_curriculum.sequence("curriculum_unit:mythology")
    assert rejected["weeks"] == 0
    assert executed == ["transform:sourcefit"]
    assert "unsupported" in rejected["gaps"][0]
    assert not stored

    executed.clear()
    configure(relevant, fit_good)
    accepted = sequence_curriculum.sequence("curriculum_unit:mythology")
    assert accepted["weeks"] == 1
    assert executed == ["transform:sourcefit", "transform:sequencer"]
    assert stored and stored[-1][-1][0]["source_id"] == "source:familynotes"
    assert stored[-1][-1][0]["quote"] == (
        "Athena guides Telemachus as he searches for news of Odysseus."
    )
