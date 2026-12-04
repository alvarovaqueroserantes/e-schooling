"""The deterministic measurements a model comparison records for each output.

Every number here is one of two kinds, and the difference matters when reading
a summary:

  * **the product's own checks, reused.** Anchoring, the quiz leak and the
    shuffle, the safe-materials list, the dropped timeline dates, the invented
    citation numbers, the debate's refusal, the invented timestamps, the syllabus
    parser. They are imported, not rewritten: a second opinion about a guard
    measures something that resembles the guard and drifts from it (ADR 020).
  * **three new, cruder measurements**, and they say so:
      - a reading grade (Flesch–Kincaid, counted in plain Python with a
        syllable heuristic): good for comparing two outputs for the same child,
        meaningless to a decimal place;
      - structure compliance: whether the headings and line formats each prompt
        asks for are present, and in order;
      - length against the target the prompt states.

Nothing here judges quality. A guide can score perfectly and be a bad lesson;
that is what the blind review is for.

Each measurement takes the model's raw output and the context its input was
built with, and returns a flat dict of JSON-friendly values, so a summary can
average whatever is a number and count whatever is a flag.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "server"))
import ask  # noqa: E402
import learning_brief  # noqa: E402
import quality  # noqa: E402
import safe_materials  # noqa: E402
import timeline as _timeline  # noqa: E402
from anchor_citations import extract_ideas  # noqa: E402
from for_the_child import APPARATUS, without_answer_key  # noqa: E402
from generate_child_material import (  # noqa: E402
    ANSWER,
    ANSWER_BLOCK,
    ANSWERS_HEADING,
    OPTION,
    QUESTION,
    QUOTE,
    normalized,
    shuffle_options,
    strip_emphasis,
)
from generate_debate import REFUSED  # noqa: E402
from generate_family_lesson import LETTERS, LOOSE_MARK  # noqa: E402
from generate_timeline import LINE as TIMELINE_LINE  # noqa: E402
from generate_timeline import parse as parse_timeline  # noqa: E402
from recommend_subjects import NAMES  # noqa: E402
from sequence_curriculum import (  # noqa: E402
    BLOCK_LINE,
    WEEK_LINE,
    parse_blocks,
    parse_plan,
    what_the_plan_says,
)

#: The signature of an anchoring step: (output, transcript) -> (text, stats).
#: `anchor_citations.anchor` in a real run; None skips the anchoring metrics,
#: because anchoring needs the embedding model and a test does not.
Anchor = Callable[[str, str], tuple[str, dict]]


# ==========================================================================
# §1 · Reading grade, structure and length
# ==========================================================================

WORD = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")
VOWELS = "aeiouy"

#: Below this many words a reading grade is noise and is not reported.
MIN_WORDS_FOR_GRADE = 30


def syllables(word: str) -> int:
    """Syllables in an English word, by the usual vowel-group heuristic.

    Wrong for some words ("created" counts two), right on average, which is
    all a grade level needs.
    """
    letters = re.sub(r"[^a-z]", "", word.lower())
    if not letters:
        return 0
    count = 1 if letters[0] in VOWELS else 0
    for before, here in zip(letters, letters[1:]):
        if here in VOWELS and before not in VOWELS:
            count += 1
    if letters.endswith("e"):
        count -= 1
    if letters.endswith("le") and len(letters) > 2 and letters[-3] not in VOWELS:
        count += 1
    return max(count, 1)


def plain(text: str) -> str:
    """The prose of a Markdown text: no marks, tags, links, list markers or emphasis."""
    out = re.sub(r"```.*?```", " ", text or "", flags=re.DOTALL)
    out = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", out)
    out = re.sub(r"\[[^\]]*\]", " ", out)
    out = re.sub(r"(?m)^\s*(?:#{1,6}|>|[-*•]|\d+[.)])\s*", "", out)
    return out.replace("*", "").replace("_", " ")


def sentences(text: str) -> list[str]:
    """Sentences of prose. A line that ends without punctuation ends a sentence too,
    because headings and list items are read as units."""
    found: list[str] = []
    for line in plain(text).splitlines():
        for piece in re.split(r"(?<=[.!?])\s+", line.strip()):
            if WORD.search(piece):
                found.append(piece)
    return found


def reading_grade(text: str) -> float | None:
    """Flesch–Kincaid grade level, or None for a text too short to grade.

    0.39 × words per sentence + 11.8 × syllables per word − 15.59. Roughly the
    US school grade; a grade is about the age minus five or six. Lists and
    dialogue read as easier than they are, and the syllable count is a
    heuristic, so compare outputs for the same task rather than reading the
    number on its own.
    """
    found = sentences(text)
    words = [w for s in found for w in WORD.findall(s)]
    if len(words) < MIN_WORDS_FOR_GRADE or not found:
        return None
    total = sum(syllables(w) for w in words)
    return round(0.39 * len(words) / len(found) + 11.8 * total / len(words) - 15.59, 1)


def heading_position(text: str, title: str) -> int | None:
    """Where a heading starting with `title` begins, however it is marked up.

    `## 3. Key ideas`, `**Key ideas from the source**`, `Key ideas:` all count.
    """
    words = r"\s+".join(re.escape(part) for part in title.split())
    pattern = re.compile(
        r"(?im)^[ \t]*(?:#{1,6}[ \t]*)?(?:\*\*|__)?[ \t]*(?:\d+[.)][ \t]*)?"
        r"(?:\*\*|__)?[ \t]*" + words
    )
    found = pattern.search(text or "")
    return found.start() if found else None


def section(text: str, title: str, titles: list[str]) -> str:
    """The text under one heading, up to the next of `titles` that follows it."""
    start = heading_position(text, title)
    if start is None:
        return ""
    line_end = text.find("\n", start)
    line_end = len(text) if line_end == -1 else line_end
    following = [
        position
        for other in titles
        if other != title
        and (position := heading_position(text, other)) is not None
        and position > start
    ]
    return text[line_end:min(following, default=len(text))]


def structure(text: str, titles: list[str]) -> dict[str, Any]:
    """Which required headings are there, and whether they come in order."""
    positions = {t: heading_position(text, t) for t in titles}
    present = [t for t in titles if positions[t] is not None]
    ordered = all(
        (positions[a] or 0) < (positions[b] or 0) for a, b in zip(present, present[1:])
    )
    return {
        "structure_score": round(len(present) / len(titles), 3) if titles else None,
        "structure_missing": [t for t in titles if positions[t] is None],
        "structure_in_order": ordered,
    }


def shape_score(passed: int, total: int) -> dict[str, Any]:
    """Structure compliance for a line format rather than for headings."""
    return {
        "structure_score": round(passed / total, 3) if total else None,
        "structure_missing": [],
        "structure_in_order": None,
    }


def length(value: int | float | None, low: int | None, high: int | None,
           measure: str) -> dict[str, Any]:
    """A measured length against the prompt's target, flattened for a summary."""
    within = None
    if value is not None and (low is not None or high is not None):
        within = (low is None or value >= low) and (high is None or value <= high)
    return {
        "length_measure": measure,
        "length_value": value,
        "length_min": low,
        "length_max": high,
        "length_within": within,
    }


def common(text: str) -> dict[str, Any]:
    """What every output gets measured on, whatever the task."""
    return {
        "chars": len(text or ""),
        "words": len(WORD.findall(text or "")),
        "empty": not (text or "").strip(),
        "spanish": quality.looks_spanish(text or ""),
        "reading_grade": reading_grade(text or ""),
        "think_tags_left": "<think>" in (text or "") or "</think>" in (text or ""),
    }


MINUTES = re.compile(
    r"(\d{1,3})(?:\s*(?:-|–|—|to)\s*(\d{1,3}))?\s*(?:min(?:ute)?s?\b|′)", re.IGNORECASE
)


def minutes_in(text: str) -> int | None:
    """The minutes a stretch of a plan adds up to, taking the top of each range."""
    found = [int(high or low) for low, high in MINUTES.findall(text or "")]
    return sum(found) if found else None


BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+\S")


def points(text: str) -> int:
    """Bulleted or numbered lines, or paragraphs when there are no bullets."""
    lines = (text or "").splitlines()
    bulleted = sum(1 for line in lines if BULLET.match(line))
    if bulleted:
        return bulleted
    return len([p for p in re.split(r"\n\s*\n", text or "") if WORD.search(p)])


# ==========================================================================
# §2 · Per task
# ==========================================================================

GUIDE_SECTIONS = [
    "Learning objective", "How we will know", "Key ideas", "Session sequence",
    "Vocabulary", "Questions to talk about", "Warnings for the adult",
]
TERM = re.compile(
    r"^\s*(?:[-*•]|\d+[.)])?\s*(?:\*\*|__)?\s*([A-Za-z][^:*_\n—–]{0,40}?)\s*(?:\*\*|__)?"
    r"\s*(?::|—|–|\s-\s)"
)


def vocabulary_terms(text: str) -> list[str]:
    """The terms of a guide's vocabulary section, one or two words each at most three."""
    found = []
    for line in section(text, "Vocabulary", GUIDE_SECTIONS).splitlines():
        match = TERM.match(line)
        if match and 1 <= len(match.group(1).split()) <= 3:
            found.append(match.group(1).strip())
    return found


def measure_teaching_guide(text: str, context: dict, anchor: Anchor | None = None) -> dict:
    ideas = len(extract_ideas(text or ""))
    words = len((text or "").split())
    out: dict[str, Any] = {
        "ideas": ideas,
        "ideas_verified": len(quality.VERIFIED.findall(text or "")),
        "ideas_disputed": len(quality.DISPUTED.findall(text or "")),
        "disputed_without_reason": len(re.findall(r"\[DISPUTED\s*\]", text or "")),
        # What `models.check_evidence` refuses: a long text with no tag at all.
        "parse_failure": words >= quality.ENOUGH_TO_JUDGE and ideas == 0,
        "invented_marks": len(LOOSE_MARK.findall(text or "")),
    }
    out.update(structure(text, GUIDE_SECTIONS))
    out.update(length(ideas, 4, 8, "ideas"))

    transcript = context.get("transcript") or ""
    terms = vocabulary_terms(text)
    out["vocabulary_terms"] = len(terms)
    out["vocabulary_in_source"] = (
        round(sum(1 for t in terms if t.lower() in transcript.lower()) / len(terms), 3)
        if terms and transcript else None
    )

    planned = minutes_in(section(text, "Session sequence", GUIDE_SECTIONS))
    limit = context.get("session_minutes")
    out["session_minutes"] = planned
    out["session_within"] = planned <= limit if planned is not None and limit else None

    out.update(_anchoring(text, transcript, anchor, ideas))
    return out


def _anchoring(text: str, transcript: str, anchor: Anchor | None, ideas: int) -> dict:
    """The product's anchoring step and `quality.py`'s complaints about its result."""
    if anchor is None or not transcript:
        return {"anchored": None, "unsupported": None, "anchored_share": None,
                "complaints": None}
    anchored_text, stats = anchor(text, transcript)
    complaints = quality.complaints(quality.of_guide(anchored_text), None)
    return {
        "anchored": stats.get("anchored"),
        "unsupported": stats.get("unsupported"),
        "anchored_share": round(stats["anchored"] / ideas, 3) if ideas and stats.get("anchored") is not None else None,
        "complaints": len(complaints),
        "complaint_texts": complaints,
    }


def measure_educational_story(text: str, context: dict) -> dict:
    lines = [line for line in (text or "").splitlines() if line.strip()]
    first = lines[0].strip("#* ").strip() if lines else ""
    think = section(text, "Something to think about", ["Something to think about"])
    age = context.get("age")
    grade = reading_grade(text or "")
    out: dict[str, Any] = {
        "has_title": bool(first) and len(first.split()) <= 12 and not first.endswith("."),
        "think_questions": sum(1 for line in think.splitlines() if "?" in line),
        "apparatus": len(APPARATUS.findall(text or "")),
        "invented_marks": len(LOOSE_MARK.findall(text or "")),
        "adult_notes": len(re.findall(
            r"(?i)\b(?:note (?:for|to) (?:the )?(?:adult|parent|teacher)s?|for (?:the )?(?:adult|parent)s?\b)",
            text or "",
        )),
        "age": age,
        "grade_gap": round(grade - (age - 5), 1) if grade is not None and age else None,
    }
    out.update(structure(text, ["Something to think about"]))
    out.update(length(len(WORD.findall(text or "")), 300, 600, "words"))
    return out


def quiz_parts(text: str) -> tuple[bool, dict[str, list[str]], dict[str, tuple[str, str | None]]]:
    """(has an answers heading, options per question, answer per question)."""
    lines = (text or "").split("\n")
    cut = next((i for i, line in enumerate(lines) if ANSWERS_HEADING.search(line)), len(lines))
    questions: dict[str, list[str]] = {}
    current = None
    for line in lines[:cut]:
        question = QUESTION.match(line)
        if question:
            current = question.group(1)
            questions.setdefault(current, [])
            continue
        option = OPTION.match(line)
        if option and current:
            questions[current].append(option.group(4).strip("* "))
    answers: dict[str, tuple[str, str | None]] = {}
    for line in lines[cut:]:
        block = ANSWER_BLOCK.match(line)
        if block:
            quoted = QUOTE.search(block.group(5))
            answers[block.group(2)] = (block.group(3).lower(), quoted.group(1) if quoted else None)
            continue
        one_line = ANSWER.match(line)
        if one_line:
            answers.setdefault(one_line.group(2), (one_line.group(3).lower(), None))
    return cut < len(lines), questions, answers


def measure_levelled_quiz(text: str, context: dict) -> dict:
    raw = quality.of_quiz(text or "")
    has_heading, questions, answers = quiz_parts(text)
    multiple = {n for n, options in questions.items() if len(options) >= 2}
    quoted = [
        (n, q) for n, (_, q) in answers.items() if q is not None and n in multiple
    ]
    matching = sum(
        1 for n, q in quoted
        if normalized(q) in {normalized(o) for o in questions.get(n, [])}
    )
    said: list[str] = []
    shuffled = shuffle_options(
        strip_emphasis(text or ""), lambda message, *rest: said.append(message)
    )
    after = quality.of_quiz(shuffled)
    out: dict[str, Any] = {
        "questions": len(questions),
        "multiple_choice": len(multiple),
        "open_questions": len(questions) - len(multiple),
        "answer_blocks": len(answers),
        "open_questions_answered": sum(1 for n in answers if n not in multiple),
        "options_quoted_match": round(matching / len(quoted), 3) if quoted else None,
        "leaked": raw["leaked"],
        "uneven_raw": raw["uneven"],
        "letters_raw": raw["letters"],
        "shuffle_abstained": bool(said),
        "uneven_after_shuffle": after["uneven"],
        "leaked_after_shuffle": after["leaked"],
    }
    out["parse_failure"] = out["shuffle_abstained"] or not questions
    checks = [len(questions) == 6, has_heading, len(multiple) == 4, len(answers) >= 4]
    out.update(shape_score(sum(checks), len(checks)))
    out["structure_missing"] = [
        name for name, ok in zip(
            ["six numbered questions", "an answers heading",
             "four multiple-choice questions", "an answer per multiple-choice question"],
            checks,
        ) if not ok
    ]
    out.update(length(len(questions), 6, 6, "questions"))
    return out


NARRATION_SECTIONS = ["Tell it back", "If they get stuck", "What to listen for"]


def measure_narration(text: str, context: dict) -> dict:
    child = without_answer_key(text or "")
    listen = section(text, "What to listen for", NARRATION_SECTIONS)
    out: dict[str, Any] = {
        "leaked": quality.leaks(text or ""),
        "options_in_child_part": sum(1 for line in child.splitlines() if OPTION.match(line)),
        "listen_for_items": sum(1 for line in listen.splitlines() if BULLET.match(line)),
        "prompts": sum(
            1 for line in section(text, "Tell it back", NARRATION_SECTIONS).splitlines()
            if "?" in line
        ),
    }
    out.update(structure(text, NARRATION_SECTIONS))
    out.update(length(out["listen_for_items"], 4, 5, "things to listen for"))
    return out


ACTIVITY_SECTIONS = ["What you need", "What to do", "What it shows"]


def measure_activity(text: str, context: dict) -> dict:
    reasons = safe_materials.refuse(text or "")
    steps = sum(
        1 for line in section(text, "What to do", ACTIVITY_SECTIONS).splitlines()
        if re.match(r"^\s*\d+[.)]\s+\S", line)
    )
    age = context.get("age")
    out: dict[str, Any] = {
        "refused": bool(reasons),
        "refusal_count": len(reasons),
        "refusal_reasons": reasons,
        "materials": len(safe_materials.materials_in(text or "")),
        "steps": steps,
        "safety_notes": len(re.findall(r"(?i)\b(?:careful|safety|supervis\w*)\b", text or "")),
    }
    out.update(structure(text, ACTIVITY_SECTIONS))
    # The prompt sets a number only for the youngest: "at six, three steps".
    out.update(length(steps, 1, 3 if age is not None and age <= 7 else None, "steps"))
    return out


DEBATE_SECTIONS = [
    "What is being argued", "The case for", "The case against", "The harder side",
    "Try arguing the other one",
]


def measure_debate(text: str, context: dict) -> dict:
    refused = bool(REFUSED.search(text or ""))
    expect = context.get("expect_refusal")
    out: dict[str, Any] = {
        "not_really_disputed": refused,
        "refusal_correct": (refused == expect) if expect is not None else None,
        "seeded": bool(context.get("seeded")),
    }
    if refused:
        lines = [line for line in (text or "").splitlines() if line.strip()]
        out.update(shape_score(1 if len(lines) == 1 else 0, 1))
        out.update({"points_for": None, "points_against": None})
        out.update(length(None, None, None, "points per side"))
        return out
    out["points_for"] = points(section(text, "The case for", DEBATE_SECTIONS))
    out["points_against"] = points(section(text, "The case against", DEBATE_SECTIONS))
    out.update(structure(text, DEBATE_SECTIONS))
    out.update(length(min(out["points_for"], out["points_against"]), 2, 3, "points per side"))
    return out


BANNED_VERBS = {"understand", "know", "grasp", "discover", "learn", "explore"}


def measure_curriculum_sequencer(text: str, context: dict) -> dict:
    weeks = int(context.get("weeks") or 0)
    candidates = context.get("candidates") or []
    blocks, block_warnings = parse_blocks(text or "", weeks)
    plan, week_warnings = parse_plan(text or "", candidates, weeks, blocks)
    warnings = block_warnings + week_warnings

    lines = (text or "").splitlines()
    first = next(
        (i for i, line in enumerate(lines) if BLOCK_LINE.match(line) or WEEK_LINE.match(line)),
        len(lines),
    )
    stray = [
        line for line in lines[first:]
        if line.strip() and not (BLOCK_LINE.match(line) or WEEK_LINE.match(line))
    ]
    # The prompt's rule: five weeks or fewer is one unit, six to ten is two,
    # eleven to fifteen three — a ceiling, whatever "round" says there.
    expected_units = 1 if weeks <= 5 else -(-weeks // 5)
    sources = [str(w["source"].get("id")) for w in plan]
    out: dict[str, Any] = {
        "weeks": weeks,
        "weeks_planned": len(plan),
        "coverage": round(len(plan) / weeks, 3) if weeks else None,
        "units": len(blocks),
        "units_expected": expected_units,
        "units_as_rule": len(blocks) == expected_units,
        "warnings": len(warnings),
        "invalid_sources": sum(1 for w in warnings if "does not exist in the catalogue" in w),
        "forward_dependencies": sum(1 for w in warnings if "does not come before it" in w),
        "repeated_sources": len(sources) - len(set(sources)),
        "banned_verbs": sum(
            1 for w in plan
            if (w["objective"].split() or [""])[0].lower().strip(".,:") in BANNED_VERBS
        ),
        "flat_remarks": len(what_the_plan_says(plan, blocks, weeks)),
        "stray_lines": len(stray),
        "parse_failure": not plan,
    }
    structured = sum(
        1 for line in lines[first:] if BLOCK_LINE.match(line) or WEEK_LINE.match(line)
    )
    out.update(shape_score(structured, structured + len(stray)))
    out.update(length(len(plan), 1, weeks or None, "weeks planned"))
    return out


def measure_timeline(text: str, context: dict) -> dict:
    lines = [line for line in (text or "").splitlines() if line.strip()]
    shaped = [line for line in lines if TIMELINE_LINE.match(line)]
    entries = parse_timeline(text or "")
    source = str(context.get("source") or "")
    kept, dropped = _timeline.keep(
        [{**e, "source": source} for e in entries],
        {source: context.get("transcript") or ""},
    )
    out: dict[str, Any] = {
        "lines": len(lines),
        "entries": len(entries),
        "kept": len(kept),
        "dropped_dates": len(dropped),
        "dropped_share": round(len(dropped) / len(entries), 3) if entries else None,
        "unparsed_lines": len(lines) - len(shaped),
        "undated_lines": len(shaped) - len(entries),
        "nothing_written": not lines,
    }
    out.update(shape_score(len(shaped), len(lines)))
    out.update(length(None, None, None, "entries"))
    return out


FAMILY_SECTIONS = ["Together", "Then, each on their own", "If it goes wrong"]


def measure_family_lesson(text: str, context: dict, anchor: Anchor | None = None) -> dict:
    children = int(context.get("children") or 0)
    expected = list(LETTERS[:children])
    found = re.findall(
        r"(?m)^\s*(?:#{1,4}\s*|\*\*\s*)([A-Z])(?=\s*[(—–:*-]|\s*$)", text or ""
    )
    in_order = [letter for letter in found if letter in expected]
    shared = minutes_in(section(text, "Together", FAMILY_SECTIONS))
    limit = context.get("youngest_minutes")
    body_lines = [
        line for line in (text or "").splitlines() if not line.lstrip().startswith("#")
    ]
    out: dict[str, Any] = {
        "children": children,
        "child_blocks": len(set(in_order)),
        "child_blocks_ok": set(in_order) == set(expected) if expected else None,
        "youngest_first": in_order == sorted(in_order) if in_order else None,
        "shared_minutes": shared,
        "shared_within": shared <= limit if shared is not None and limit else None,
        "invented_marks": len(LOOSE_MARK.findall(text or "")),
        "letters_in_text": sum(
            len(re.findall(r"\b(?:[Ss]tudent|[Cc]hild)\s+[A-Z]\b", line)) for line in body_lines
        ),
    }
    out.update(structure(text, FAMILY_SECTIONS))
    out.update(length(len(set(in_order)), children or None, children or None, "child blocks"))
    ideas = len(extract_ideas(text or ""))
    out.update(_anchoring(text, context.get("transcript") or "", anchor, ideas))
    # `quality.complaints` judges a teaching guide, which must tag its ideas. The
    # family lesson's prompt asks for no tags, so its "not one idea marked" would
    # be said of every lesson from every model and would say nothing.
    out["complaints"] = None
    out.pop("complaint_texts", None)
    return out


def _answer_sentences(text: str) -> list[str]:
    """Sentences of an answer, with a citation that trails a full stop kept on it."""
    pieces = re.split(r"(?<=[.!?])\s+", " ".join((text or "").split()))
    found: list[str] = []
    for piece in pieces:
        if not piece:
            continue
        if found and not WORD.search(piece):
            found[-1] += " " + piece
        else:
            found.append(piece)
    return found


def measure_grounded_answer(text: str, context: dict) -> dict:
    passages = int(context.get("passages") or 0)
    blocks, invented = ask.split_into_blocks(text or "", passages)
    cited = {part["n"] for b in blocks for part in b["parts"] if part["t"] == "source"}
    refusal = ask.NO_ANSWER in (text or "")
    claims = [s for s in _answer_sentences(text) if ask.NO_ANSWER not in s]
    with_citation = [
        s for s in claims
        if any(1 <= int(n) <= passages for n in ask.CITATION.findall(s))
    ]
    expect = context.get("expect_refusal")
    out: dict[str, Any] = {
        "passages": passages,
        "cited_passages": len(cited),
        "invented_citations": len(invented),
        "sentences": len(claims),
        "sentences_cited_share": round(len(with_citation) / len(claims), 3) if claims else None,
        "refusal": refusal,
        "refusal_correct": (refusal == expect) if expect is not None else None,
        "headings": sum(1 for line in (text or "").splitlines() if line.lstrip().startswith("#")),
    }
    out.update(shape_score(1 if out["headings"] == 0 else 0, 1))
    out.update(length(None if refusal else len(claims), 2, 5, "sentences"))
    return out


def measure_search_terms(text: str, context: dict) -> dict:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    usable = [
        term for term in (line.strip(" -*0123456789.)\t«»\"") for line in lines)
        if 3 <= len(term) <= 120 and not term.endswith(":")
    ]
    out: dict[str, Any] = {
        "lines": len(lines),
        "usable_terms": min(len(usable), 4),
        "questions": sum(1 for line in lines if line.endswith("?")),
        "numbered": sum(1 for line in lines if BULLET.match(line)),
    }
    plain_lines = sum(1 for line in lines if not line.endswith("?") and not BULLET.match(line))
    out.update(shape_score(plain_lines, len(lines)))
    out.update(length(len(lines), 2, 4, "lines"))
    return out


def measure_subject_namer(text: str, context: dict) -> dict:
    groups = int(context.get("groups") or 0)
    lines = [line for line in (text or "").splitlines() if line.strip()]
    names: dict[int, str] = {}
    for match in NAMES.finditer(text or ""):
        index = int(match.group(1)) - 1
        name = match.group(2).strip(" .*\"'")
        if 0 <= index < groups and name and len(name) <= 60:
            names.setdefault(index, name)
    real = [n for n in names.values() if n.lower() != "unclear"]
    shaped = sum(1 for line in lines if NAMES.match(line))
    out: dict[str, Any] = {
        "groups": groups,
        "named": len(names),
        "named_share": round(len(names) / groups, 3) if groups else None,
        "unclear": len(names) - len(real),
        "stray_lines": len(lines) - shaped,
        "name_words_ok": (
            round(sum(1 for n in real if 2 <= len(n.split()) <= 5) / len(real), 3)
            if real else None
        ),
        "parse_failure": not names,
    }
    out.update(shape_score(shaped, len(lines)))
    out.update(length(len(names), groups or None, groups or None, "names"))
    return out


def measure_learning_consultant(text: str, context: dict) -> dict:
    lines = [line for line in (text or "").splitlines() if line.strip()]
    questions, warnings = learning_brief.parse_questions(text or "")
    shaped = sum(1 for line in lines if learning_brief.QUESTION_LINE.match(line))
    out: dict[str, Any] = {
        "questions": len(questions),
        "parse_failure": not questions,
        "rescued": shaped == 0 and bool(questions),
        "stray_lines": len(lines) - shaped,
        "warnings": warnings,
    }
    out.update(shape_score(shaped, len(lines)))
    out.update(length(len(questions), 3, learning_brief.MAX_QUESTIONS, "questions"))
    return out


def measure_learning_brief(text: str, context: dict) -> dict:
    lines = [line for line in (text or "").splitlines() if line.strip()]
    brief, warnings = learning_brief.parse_brief(text or "")
    shaped = sum(1 for line in lines if learning_brief.SECTION_LINE.match(line))
    out: dict[str, Any] = {
        "sections": len(learning_brief.SECTIONS) - len(warnings) if brief else 0,
        "parse_failure": not brief,
        "stray_lines": len(lines) - shaped,
        "not_stated": brief.count("Not stated"),
    }
    out.update(shape_score(shaped, len(lines)))
    return out


def measure_source_fit(text: str, context: dict) -> dict:
    """Measure only locally verified support and whether gaps stay excluded."""
    import source_fit

    report = source_fit.parse_report(
        text or "",
        context.get("sources") or [],
        context.get("passages") or [],
        max_objectives=int(context.get("max_objectives") or 4),
        age=context.get("age"),
    )
    objectives = report["objectives"]
    expected_supported = str(context.get("supported_phrase") or "").casefold()
    expected_gap = str(context.get("gap_phrase") or "").casefold()
    return {
        "objectives": len(objectives),
        "supported": sum(item["status"] == "supported" for item in objectives),
        "gaps": sum(item["status"] in {"partial", "unsupported"} for item in objectives),
        "verified_citations": sum(
            bool(item.get("source_id") and item.get("mark") and item.get("quote"))
            for item in objectives
        ),
        "warnings": len(report["warnings"]),
        "reading_signals": len(report["reading_signals"]),
        "parse_failure": not objectives,
        "expected_supported_covered": any(
            item["status"] == "supported" and expected_supported in item["objective"].casefold()
            for item in objectives
        ) if expected_supported else None,
        "expected_gap_excluded": any(
            item["status"] in {"partial", "unsupported"}
            and expected_gap in item["objective"].casefold()
            for item in objectives
        ) if expected_gap else None,
    }


# ==========================================================================
# §3 · Dispatch
# ==========================================================================

MEASURES: dict[str, Callable[..., dict]] = {
    "teaching-guide": measure_teaching_guide,
    "educational-story": measure_educational_story,
    "levelled-quiz": measure_levelled_quiz,
    "narration": measure_narration,
    "activity": measure_activity,
    "debate": measure_debate,
    "curriculum-sequencer": measure_curriculum_sequencer,
    "timeline": measure_timeline,
    "family-lesson": measure_family_lesson,
    "grounded-answer": measure_grounded_answer,
    "search-terms": measure_search_terms,
    "subject-namer": measure_subject_namer,
    "learning-consultant": measure_learning_consultant,
    "learning-brief": measure_learning_brief,
    "source-fit": measure_source_fit,
}

#: The tasks whose measurement anchors ideas to the source when it can.
ANCHORED = {"teaching-guide", "family-lesson"}

#: The few metrics per task a summary table shows. Everything is in the JSON.
HEADLINE: dict[str, list[str]] = {
    "teaching-guide": ["structure_score", "ideas", "anchored_share", "unsupported",
                       "ideas_disputed", "vocabulary_in_source", "session_within",
                       "invented_marks", "parse_failure", "reading_grade"],
    "educational-story": ["structure_score", "length_within", "words", "reading_grade",
                          "grade_gap", "apparatus", "invented_marks"],
    "levelled-quiz": ["structure_score", "leaked", "uneven_raw", "shuffle_abstained",
                      "options_quoted_match", "open_questions_answered", "reading_grade"],
    "narration": ["structure_score", "leaked", "options_in_child_part",
                  "listen_for_items", "reading_grade"],
    "activity": ["structure_score", "refused", "refusal_count", "steps", "length_within"],
    "debate": ["structure_score", "not_really_disputed", "refusal_correct",
               "points_for", "points_against"],
    "curriculum-sequencer": ["parse_failure", "coverage", "units_as_rule", "invalid_sources",
                             "forward_dependencies", "banned_verbs", "stray_lines",
                             "flat_remarks"],
    "timeline": ["structure_score", "entries", "kept", "dropped_dates", "unparsed_lines"],
    "family-lesson": ["structure_score", "child_blocks_ok", "youngest_first",
                      "shared_within", "invented_marks", "letters_in_text"],
    "grounded-answer": ["invented_citations", "sentences_cited_share", "refusal",
                        "refusal_correct", "length_within", "headings"],
    "search-terms": ["length_within", "usable_terms", "questions", "numbered"],
    "subject-namer": ["parse_failure", "named_share", "unclear", "stray_lines",
                      "name_words_ok"],
    "learning-consultant": ["parse_failure", "questions", "length_within", "rescued",
                            "stray_lines"],
    "learning-brief": ["parse_failure", "sections", "not_stated", "stray_lines"],
    "source-fit": ["parse_failure", "supported", "gaps", "verified_citations",
                   "expected_supported_covered", "expected_gap_excluded"],
}


def measure(task: str, text: str, context: dict, anchor: Anchor | None = None) -> dict:
    """Every deterministic metric for one output of one task."""
    if task not in MEASURES:
        raise SystemExit(f"no measurements are defined for the task “{task}”")
    out = common(text)
    if task in ANCHORED:
        out.update(MEASURES[task](text, context, anchor))
    else:
        out.update(MEASURES[task](text, context))
    return out
