"""Find teachable objectives in a family's goal and verify them against sources.

The existing title-and-opening-text ranker chooses candidates only.
This module searches their marked full text, asks the Source fit transformation
to assess concrete objectives, and accepts support only when the returned
source, local mark, and exact excerpt can all be found in the original text.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from typing import Any

import anchor_citations
from migrate import RECORD_ID

STATUSES = {"supported", "partial", "unsupported"}
READING_LEVELS = {"likely_accessible", "may_need_support", "unknown"}
MAX_CANDIDATE_SOURCES = 20
MAX_PASSAGES = 32
PASSAGES_PER_SOURCE = 2
FAMILY_NOTES_HEADING = re.compile(
    r"(?:^#\s+|\[§\s*)Family-authored notes about\s+[\"“](.+?)[\"”](?:\]|$)",
    re.IGNORECASE | re.MULTILINE,
)
FAMILY_NOTE_FIELD = re.compile(
    r"^\*\*(Book title|Author|Edition):\*\*\s*(.*?)\s*$",
    re.IGNORECASE | re.MULTILINE,
)

OBJECTIVE_LINE = re.compile(
    r"^\s*OBJECTIVE\s*\|\s*(\d{1,3})\s*\|\s*([^|\r\n]{1,300})\s*$",
    re.IGNORECASE | re.MULTILINE,
)
FIT_LINE = re.compile(
    r"^\s*FIT\s*\|\s*(\d{1,3})\s*\|\s*(supported|partial|unsupported)"
    r"\s*\|\s*(P\d{1,3}|-)\s*\|\s*(\[[^\]\r\n]+\]|-|—)"
    r"\s*\|\s*([^|\r\n]*)\s*\|\s*([^\r\n]+)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
READING_LINE = re.compile(
    r"^\s*READING\s*\|\s*SOURCE\s+(\d{1,3})\s*\|\s*"
    r"(likely_accessible|may_need_support|unknown)\s*\|\s*([^\r\n]+)\s*$",
    re.IGNORECASE | re.MULTILINE,
)


def _field(source: dict, keys: tuple[str, ...]) -> str:
    metadata = source.get("metadata")
    metadata = metadata if isinstance(metadata, dict) else {}
    for key in keys:
        value = source.get(key) or metadata.get(key)
        if isinstance(value, (str, int)) and str(value).strip():
            return re.sub(r"\s+", " ", str(value)).strip()[:160]
    return "Unknown"


def source_title(source: dict) -> str:
    """Use the book title while keeping family-authored notes unmistakable."""
    heading = FAMILY_NOTES_HEADING.search(source.get("full_text") or "")
    if heading:
        return f"Family-authored notes about {heading.group(1).strip()[:140]}"
    return str(source.get("title") or "Untitled source")[:160]


def is_family_notes(source: dict) -> bool:
    return bool(FAMILY_NOTES_HEADING.search(source.get("full_text") or ""))


def provenance(source: dict) -> dict[str, str]:
    """Metadata as supplied by the source, without estimating missing values."""
    result = {
        "author": _field(source, ("author", "creator", "author_name")),
        "publisher": _field(source, ("publisher", "publisher_name")),
        "date": _field(
            source,
            ("published_at", "publication_date", "published", "date", "year"),
        ),
    }
    text = source.get("full_text") or ""
    if FAMILY_NOTES_HEADING.search(text):
        note_fields = {
            key.lower(): value.strip() or "Unknown"
            for key, value in FAMILY_NOTE_FIELD.findall(text)
        }
        if result["author"] == "Unknown":
            result["author"] = note_fields.get("author", "Unknown")
        result["edition"] = note_fields.get("edition", "Unknown")
        result["book_title"] = note_fields.get("book title", "Unknown")
    return result


def retrieve_passages(
    sources: list[dict],
    focus: str,
    *,
    max_passages: int = MAX_PASSAGES,
    per_source: int = PASSAGES_PER_SOURCE,
) -> list[dict]:
    """Retrieve marked passages from full source text, with source diversity.

    The ranker never sees only the descriptor: every passage comes from the
    actual marked full text. Round-robin selection retains evidence from more
    than one candidate source without emitting similarity scores as confidence.
    """
    sources = sources[:MAX_CANDIDATE_SOURCES]
    found: list[dict] = []
    for source_number, source in enumerate(sources, 1):
        source_id = str(source.get("id") or "")
        if not RECORD_ID.fullmatch(source_id):
            continue
        for mark, text in anchor_citations.split_blocks(source.get("full_text") or ""):
            if text:
                found.append({
                    "source_number": source_number,
                    "source_id": source_id,
                    "title": str(source.get("title") or "Untitled source")[:160],
                    "mark": mark,
                    "text": text[:700],
                })
    if not found:
        return []

    query = anchor_citations.embed([focus])[0]
    vectors: list[list[float]] = []
    for start in range(0, len(found), 96):
        vectors.extend(
            anchor_citations.embed(
                [passage["text"] for passage in found[start : start + 96]]
            )
        )

    by_source: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for index, vector in enumerate(vectors):
        score = anchor_citations.cosine(query, vector)
        by_source[found[index]["source_number"]].append((score, index))
    for ranked in by_source.values():
        ranked.sort(reverse=True)

    selected: list[dict] = []
    for rank in range(per_source):
        for source_number in sorted(by_source):
            ranked = by_source[source_number]
            if rank < len(ranked) and len(selected) < max_passages:
                _, index = ranked[rank]
                selected.append(found[index])
        if len(selected) >= max_passages:
            break

    return [
        {**passage, "passage_id": f"P{index}"}
        for index, passage in enumerate(selected, 1)
    ]


def transformation_input(
    subject: str,
    age: int | None,
    brief: dict | None,
    sources: list[dict],
    passages: list[dict],
    weeks: int,
) -> str:
    """The family's intended outcome and candidate evidence, with no child name."""
    target = ((brief or {}).get("brief") or "").strip()
    if not target:
        target = "\n".join(
            part
            for part in (
                f"Goal: {((brief or {}).get('goal') or '').strip()}",
                f"Why it matters: {((brief or {}).get('reason') or '').strip()}",
            )
            if part.split(": ", 1)[-1]
        ) or "No separate learning brief; use the subject name as the intended topic."

    source_lines = []
    for number, source in enumerate(sources[:MAX_CANDIDATE_SOURCES], 1):
        details = provenance(source)
        source_lines.append(
            f"SOURCE {number} | {source_title(source)}"
            f" | Author: {details['author']} | Publisher: {details['publisher']}"
            f" | Date: {details['date']}"
        )
    passage_lines = [
        f"{p['passage_id']} | SOURCE {p['source_number']} | MARK {p['mark']} | {p['text']}"
        for p in passages
    ]
    return (
        f"SUBJECT: {subject}\n"
        f"CHILD AGE: {age if age is not None else 'unknown'}\n"
        f"FAMILY GOAL AND BRIEF:\n{target[:5000]}\n"
        f"PLAN LENGTH: up to {max(1, min(weeks, 52))} teachable objectives\n\n"
        "---\nAVAILABLE SOURCES\n"
        + ("\n".join(source_lines) or "None")
        + "\n\n---\nRETRIEVED PASSAGES FROM FULL SOURCE TEXT\n"
        + ("\n".join(passage_lines) or "None")
    )


def _normalise(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _quote(value: str) -> str:
    return value.strip().strip('"“”').strip()


def _passage_is_real(source: dict, passage: dict, mark: str, quote: str) -> bool:
    source_id = str(source.get("id") or "")
    if (
        source_id != passage.get("source_id")
        or not RECORD_ID.fullmatch(source_id)
        or mark != passage.get("mark")
        or not quote
        or not 20 <= len(_normalise(quote)) <= 180
    ):
        return False
    excerpt = _normalise(quote)
    raw = source.get("full_text") or ""
    return any(
        found_mark == mark and excerpt in _normalise(body)
        for found_mark, body in anchor_citations.split_blocks(raw)
    )


def parse_report(
    output: str,
    sources: list[dict],
    passages: list[dict],
    *,
    max_objectives: int,
    age: int | None,
) -> dict[str, Any]:
    """Parse and ground the model report; unverified evidence cannot be supported."""
    warnings: list[str] = []
    objectives: dict[int, str] = {}
    for match in OBJECTIVE_LINE.finditer(output):
        number, objective = int(match.group(1)), match.group(2).strip(" *")
        if number in objectives:
            warnings.append(f"objective {number} repeated; keeping the first")
        elif objective:
            objectives[number] = objective[:300]

    if len(objectives) > max_objectives:
        ordered = sorted(objectives)[:max_objectives]
        warnings.append(
            f"{len(objectives)} objectives returned; keeping the first {max_objectives}"
        )
        objectives = {number: objectives[number] for number in ordered}

    passages_by_id = {p["passage_id"]: p for p in passages}
    fit_lines: dict[int, tuple[str, str, str, str, str]] = {}
    for match in FIT_LINE.finditer(output):
        number = int(match.group(1))
        if number in fit_lines:
            warnings.append(f"fit for objective {number} repeated; keeping the first")
            continue
        fit_lines[number] = (
            match.group(2).lower(),
            match.group(3),
            match.group(4),
            _quote(match.group(5)),
            match.group(6).strip()[:500],
        )

    evaluated: list[dict] = []
    for number, objective in sorted(objectives.items()):
        status, passage_id, mark, quote, explanation = fit_lines.get(
            number,
            ("unsupported", "-", "-", "", "No source fit result was returned."),
        )
        status = status if status in STATUSES else "unsupported"
        passage = passages_by_id.get(passage_id)
        source_number = int(passage["source_number"]) if passage else 0
        source = (
            sources[source_number - 1]
            if 1 <= source_number <= len(sources)
            else None
        )
        valid = bool(
            source and passage and _passage_is_real(source, passage, mark, quote)
        )
        if status in {"supported", "partial"} and not valid:
            warnings.append(
                f"objective {number} was marked {status}, but its source, mark, "
                "or exact quote could not be verified"
            )
            status = "unsupported"
            explanation = "The proposed citation could not be verified against the source."
            passage = None
            source = None
        evaluated.append({
            "id": number,
            "objective": objective,
            "status": status,
            "source_index": source_number if valid else None,
            "source_id": str(source["id"]) if valid and source else None,
            "source_title": source_title(source)
            if valid and source else None,
            "mark": mark if valid else None,
            "quote": quote if valid else None,
            "explanation": explanation or "The available passages do not sufficiently support this objective.",
        })

    for number in fit_lines:
        if number not in objectives:
            warnings.append(f"fit refers to missing objective {number}; ignored")

    reading: dict[int, dict[str, str]] = {}
    for match in READING_LINE.finditer(output):
        number = int(match.group(1))
        if not 1 <= number <= min(len(sources), MAX_CANDIDATE_SOURCES):
            warnings.append(f"reading signal names unknown source {number}; ignored")
            continue
        if number in reading:
            continue
        level = match.group(2).lower()
        if level not in READING_LEVELS:
            level = "unknown"
        reading[number] = {
            "level": level,
            "explanation": match.group(3).strip()[:300],
        }

    reading_signals = []
    for number, source in enumerate(sources[:MAX_CANDIDATE_SOURCES], 1):
        signal = reading.get(number) or {
            "level": "unknown",
            "explanation": "There is not enough information in the selected passages.",
        }
        reading_signals.append(
            f"Source {source_title(source)[:100]}: "
            f"{signal['level'].replace('_', ' ')} for age "
            f"{age if age is not None else 'unknown'} — {signal['explanation']}"
        )

    for item in evaluated:
        signal = reading.get(item.get("source_index") or -1) or {
            "level": "unknown",
            "explanation": "There is not enough information in the selected passages.",
        }
        item["reading_level"] = signal["level"]
        item["reading_explanation"] = signal["explanation"]

    return {
        "objectives": evaluated,
        "reading_signals": reading_signals,
        "warnings": warnings,
    }


def supported_objectives(report: dict[str, Any]) -> list[dict]:
    """Objectives eligible for sequencing; partial and unsupported never pass."""
    return [item for item in report["objectives"] if item["status"] == "supported"]


def gaps(report: dict[str, Any]) -> list[str]:
    """Human-readable reasons why an objective was left out of the plan."""
    return [
        f"{item['objective']} — {item['status']}: {item['explanation']}"
        for item in report["objectives"]
        if item["status"] in {"partial", "unsupported"}
    ]


def sequencer_block(objectives: list[dict]) -> str:
    """Only verified objectives and their supporting source enter sequencing."""
    return "\n".join(
        f"GOAL {item['id']} | SOURCE {item['source_index']} | {item['objective']}"
        f"\n  EVIDENCE {item['mark']} | {item['quote']}"
        for item in objectives
    )
