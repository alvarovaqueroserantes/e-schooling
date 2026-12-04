"""Comparing models on eSchooling's own tasks, fairly, without touching a family's material.

Public benchmarks say which models are strong in general. They do not run these
fifteen prompts, with this material, for a child of nine, inside an 8,192-token
output budget — so they cannot say which model writes this product's guides
best. This does, in the only way that survives noise and taste:

  * **fixed inputs.** An eval set names the material by database id. `prepare`
    builds each input once, with the generators' own assembly, and stores it;
    every model and every run gets that byte-identical text.
  * **the product's own door.** Every request goes through
    `models.generate_detailed()`, with the same guards as the product, and names
    the model and the generation parameters explicitly.
  * **dry run, always.** Nothing is saved as a note, and no week, unit or
    source is changed. Outputs go to files under the output folder, and a run
    whose output exists is skipped, so an interrupted evaluation resumes.
  * **N runs** per model and input (3 by default), so run-to-run noise is
    measured instead of mistaken for a difference between models.
  * **deterministic metrics** (`eval_metrics.py`): the product's own checks
    plus reading grade, structure compliance and length, in `results.json`.
  * **a blind review.** `blind` shuffles the outputs into lettered, anonymised
    files with a rubric and a score sheet, and seals the key; `aggregate` joins
    the scores with the key and the metrics into one summary.
  * **a speed probe**, apart from all of the above: prefill and decode speed
    measured against Ollama directly, with a synthetic ~12k-token input.

Typical use (see e-schooling/23-model-evaluation.md):

    evaluate_models.py prepare   --eval-set e-schooling/evaluation/bakeoff.yaml
    evaluate_models.py run       --eval-set e-schooling/evaluation/bakeoff.yaml --no-score
    evaluate_models.py score     --eval-set e-schooling/evaluation/bakeoff.yaml
    evaluate_models.py speed     --model gpt-oss:20b --model gemma4:26b-a4b-it-qat
    evaluate_models.py blind     --eval-set e-schooling/evaluation/bakeoff.yaml
    evaluate_models.py aggregate --eval-set e-schooling/evaluation/bakeoff.yaml --scores scores.csv
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import csv
import hashlib
import json
import random
import re
import secrets
import shutil
import statistics
import string
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent / "server"))
import eval_metrics  # noqa: E402
import migrate  # noqa: E402
import model_choice  # noqa: E402
import models  # noqa: E402
import onclient  # noqa: E402
import settings  # noqa: E402
import transformations  # noqa: E402

Say = Callable[[str], None]

# ==========================================================================
# §1 · The eval set
# ==========================================================================

#: Where eval sets live in the repository. They name material by id, so the
#: ones written for one installation's database only make sense there.
EVAL_SETS = Path(__file__).parent.parent / "evaluation"

#: The generation parameters an eval set, a task, an item or a model may set.
PARAM_KEYS = ("max_tokens", "temperature", "reasoning")

DEFAULT_REPETITIONS = 3

#: Per task, keyed by prompt file stem (the key `model_choice` uses too): the
#: fields an item may carry, and the id table each id field must belong to.
TASKS: dict[str, dict[str, str]] = {
    "teaching-guide": {"unit": "curriculum_unit", "week": "", "source": "source",
                       "student": "student_profile"},
    "educational-story": {"unit": "curriculum_unit", "week": ""},
    "levelled-quiz": {"unit": "curriculum_unit", "week": ""},
    "narration": {"unit": "curriculum_unit", "week": ""},
    "activity": {"unit": "curriculum_unit", "week": ""},
    "debate": {"unit": "curriculum_unit", "week": "", "claim": "", "reason": "",
               "expect_refusal": ""},
    "curriculum-sequencer": {"unit": "curriculum_unit", "candidates": ""},
    "timeline": {"unit": "curriculum_unit", "source": "source"},
    "family-lesson": {"source": "source", "students": "student_profile", "objective": ""},
    "grounded-answer": {"question": "", "notebooks": "notebook", "terms": "",
                        "expect_refusal": ""},
    "search-terms": {"question": ""},
    "subject-namer": {"notebook": "notebook", "groups": ""},
    "learning-consultant": {"unit": "curriculum_unit", "goal": "", "reason": ""},
    "learning-brief": {"unit": "curriculum_unit", "goal": "", "reason": "",
                       "answers": ""},
    "source-fit": {"subject": "", "age": "", "goal": "", "source_title": "",
                   "passage": "", "mark": "", "supported_phrase": "", "gap_phrase": ""},
}

#: Keys any item may carry besides its task's fields.
ITEM_KEYS = {"id", "params", "note"}

SLUG = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")


def slug(text: str) -> str:
    """A lowercase, filesystem-safe version of `text`."""
    out = re.sub(r"[^a-z0-9._-]+", "-", text.lower()).strip("-.")
    return out[:80] or "x"


@dataclass(frozen=True)
class Item:
    """One fixed input of one task, as the eval set names it."""

    task: str
    id: str
    fields: dict[str, Any]
    params: dict[str, Any]


@dataclass(frozen=True)
class EvalSet:
    name: str
    description: str
    repetitions: int
    items: list[Item]
    models: list[Any]
    sha256: str | None = None

    def tasks(self) -> list[str]:
        return sorted({item.task for item in self.items})


def read_structured(path: Path) -> Any:
    """A YAML or JSON file, refused with a message rather than a traceback."""
    if not path.exists():
        raise SystemExit(f"{path} does not exist")
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore[import-untyped]
        except ImportError as e:  # pragma: no cover - PyYAML comes with langchain-core
            raise SystemExit(f"{path} is YAML and PyYAML is not installed; use JSON") from e
        try:
            return yaml.safe_load(text)
        except yaml.YAMLError as e:
            raise SystemExit(f"{path} is not valid YAML: {e}") from e
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise SystemExit(f"{path} is not valid JSON: {e}") from e


def checked_params(value: Any, where: str) -> dict[str, Any]:
    """Generation parameters, validated the way `models.generate()` validates them.

    YAML reads a bare `off` as false and `on` as true, so booleans are taken
    to mean exactly that for `reasoning`, instead of a confusing refusal.
    """
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise SystemExit(f"{where}: params has to be a mapping of {', '.join(PARAM_KEYS)}")
    unknown = sorted(set(value) - set(PARAM_KEYS))
    if unknown:
        raise SystemExit(f"{where}: params does not take {', '.join(unknown)}")
    reasoning = value.get("reasoning")
    if isinstance(reasoning, bool):
        reasoning = "on" if reasoning else "off"
    params: dict[str, Any] = {"max_tokens": value.get("max_tokens"),
                              "temperature": value.get("temperature"), "reasoning": reasoning}
    try:
        models._checked_parameters(params["max_tokens"], params["temperature"], params["reasoning"])
    except SystemExit as e:
        raise SystemExit(f"{where}: {e}") from e
    return {k: v for k, v in params.items() if v is not None}


def _record(value: Any, table: str, where: str) -> str:
    text = str(value or "").strip()
    if not migrate.RECORD_ID.match(text) or not text.startswith(f"{table}:"):
        raise SystemExit(f"{where}: “{text}” is not a {table} id (like {table}:abc123)")
    return text


def _item_fields(task: str, raw: dict, defaults: dict, where: str) -> dict[str, Any]:
    """The fields of one item, validated for its task. Defaults fill what is absent."""
    allowed = TASKS[task]
    unknown = sorted(set(raw) - set(allowed) - ITEM_KEYS)
    if unknown:
        raise SystemExit(f"{where}: {task} items do not take {', '.join(unknown)}")
    fields: dict[str, Any] = {}
    for key, table in allowed.items():
        value = raw.get(key, defaults.get(key))
        if value is None:
            continue
        if key in ("notebooks", "students"):
            if not isinstance(value, list) or not value:
                raise SystemExit(f"{where}: {key} has to be a non-empty list of {table} ids")
            fields[key] = [_record(v, table, where) for v in value]
        elif table:
            fields[key] = _record(value, table, where)
        elif key in ("week", "candidates", "groups"):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise SystemExit(f"{where}: {key} has to be a positive whole number")
            fields[key] = value
        elif key == "age":
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 18:
                raise SystemExit(f"{where}: age has to be a whole number from 1 to 18")
            fields[key] = value
        elif key == "expect_refusal":
            if not isinstance(value, bool):
                raise SystemExit(f"{where}: expect_refusal has to be true or false")
            fields[key] = value
        elif key == "terms":
            if not isinstance(value, list) or not all(isinstance(t, str) and t.strip() for t in value):
                raise SystemExit(f"{where}: terms has to be a list of search phrases")
            fields[key] = [t.strip() for t in value]
        else:
            if not isinstance(value, str) or not value.strip():
                raise SystemExit(f"{where}: {key} has to be non-empty text")
            fields[key] = value.strip()

    def needs(*keys: str) -> bool:
        return all(k in fields for k in keys)

    ok = {
        "teaching-guide": needs("unit", "week") or needs("source", "student"),
        "curriculum-sequencer": needs("unit"),
        "timeline": needs("unit") or needs("source"),
        "family-lesson": needs("source", "students"),
        "grounded-answer": needs("question", "notebooks"),
        "search-terms": needs("question"),
        "subject-namer": needs("notebook"),
        "learning-consultant": needs("unit", "goal"),
        "learning-brief": needs("unit", "goal"),
        "source-fit": needs("subject", "age", "goal", "source_title", "passage", "mark",
                            "supported_phrase", "gap_phrase"),
    }.get(task, needs("unit", "week"))
    if not ok:
        shapes = {
            "teaching-guide": "unit and week, or source and student",
            "curriculum-sequencer": "unit",
            "timeline": "unit or source",
            "family-lesson": "source and students (two or more)",
            "grounded-answer": "question, and notebooks here or on the task",
            "search-terms": "question",
            "subject-namer": "notebook",
            "learning-consultant": "unit and goal",
            "learning-brief": "unit and goal",
            "source-fit": "subject, age, goal, source_title, passage, mark, supported_phrase and gap_phrase",
        }.get(task, "unit and week")
        raise SystemExit(f"{where}: a {task} item needs {shapes}")
    if task == "family-lesson" and len(fields["students"]) < 2:
        raise SystemExit(f"{where}: a family lesson needs at least two students")
    if task == "debate" and "reason" in fields and "claim" not in fields:
        raise SystemExit(f"{where}: a seeded debate reason needs its claim")
    return fields


def derived_id(task: str, fields: dict[str, Any]) -> str:
    """A stable id from what the item is, so inserting an item renames nothing."""
    if "question" in fields:
        base = "q-" + "-".join(re.findall(r"[a-z0-9]+", fields["question"].lower())[:6])
    else:
        parts = [
            str(fields[key]).split(":", 1)[-1][:12]
            for key in ("unit", "source", "student", "notebook") if key in fields
        ]
        if "week" in fields:
            parts.append(f"w{fields['week']}")
        if "students" in fields:
            parts.append(f"{len(fields['students'])}-children")
        base = "-".join(parts) or task
    digest = hashlib.sha1(json.dumps(fields, sort_keys=True).encode()).hexdigest()[:6]
    return f"{slug(base)[:56]}-{digest}"


def parse_eval_set(data: Any, where: str = "the eval set") -> EvalSet:
    """An eval set, validated whole before anything runs.

    A misspelt task or field is refused rather than skipped: an evaluation that
    silently left out the debate would publish a comparison of eleven tasks
    under the name of twelve.
    """
    if not isinstance(data, dict):
        raise SystemExit(f"{where} has to be a mapping with name and tasks")
    unknown = sorted(set(data) - {"name", "description", "repetitions", "defaults", "models", "tasks"})
    if unknown:
        raise SystemExit(f"{where}: unknown keys {', '.join(unknown)}")
    name = str(data.get("name") or "").strip()
    if not SLUG.match(name):
        raise SystemExit(
            f"{where}: name has to be lowercase letters, digits, dots, dashes or "
            f"underscores (it names the output folder), not “{name}”"
        )
    repetitions = data.get("repetitions", DEFAULT_REPETITIONS)
    if isinstance(repetitions, bool) or not isinstance(repetitions, int) or repetitions < 1:
        raise SystemExit(f"{where}: repetitions has to be a positive whole number")
    defaults = checked_params(data.get("defaults"), f"{where}: defaults")
    tasks = data.get("tasks")
    if not isinstance(tasks, dict) or not tasks:
        raise SystemExit(f"{where}: tasks has to map prompt stems to their items")
    stray = sorted(set(tasks) - set(TASKS))
    if stray:
        raise SystemExit(
            f"{where}: unknown tasks {', '.join(stray)}. Tasks are prompt file stems: "
            f"{', '.join(sorted(TASKS))}"
        )
    models_list = data.get("models") or []
    if not isinstance(models_list, list):
        raise SystemExit(f"{where}: models has to be a list")

    items: list[Item] = []
    seen: set[tuple[str, str]] = set()
    for task, spec in tasks.items():
        here = f"{where}: tasks.{task}"
        if spec is None:
            continue
        if not isinstance(spec, dict):
            raise SystemExit(f"{here} has to be a mapping with items")
        extra = sorted(set(spec) - {"params", "items", "questions", "notebooks"})
        if extra:
            raise SystemExit(f"{here}: unknown keys {', '.join(extra)}")
        task_params = {**defaults, **checked_params(spec.get("params"), here)}
        task_defaults = {"notebooks": spec["notebooks"]} if "notebooks" in spec else {}
        raw_items = list(spec.get("items") or [])
        if spec.get("questions"):
            if task not in ("grounded-answer", "search-terms"):
                raise SystemExit(f"{here}: questions only apply to grounded-answer and search-terms")
            if not isinstance(spec["questions"], list):
                raise SystemExit(f"{here}: questions has to be a list")
            raw_items += [{"question": q} for q in spec["questions"]]
        for index, raw in enumerate(raw_items, 1):
            at = f"{here} item {index}"
            if not isinstance(raw, dict):
                raise SystemExit(f"{at} has to be a mapping")
            fields = _item_fields(task, raw, task_defaults, at)
            item_id = raw.get("id")
            if item_id is not None:
                if not isinstance(item_id, str) or not SLUG.match(item_id):
                    raise SystemExit(f"{at}: id has to be a lowercase slug, not “{item_id}”")
            else:
                item_id = derived_id(task, fields)
            if (task, item_id) in seen:
                raise SystemExit(f"{at}: the id “{item_id}” is used twice in {task}")
            seen.add((task, item_id))
            params = {**task_params, **checked_params(raw.get("params"), at)}
            items.append(Item(task, item_id, fields, params))
    if not items:
        raise SystemExit(f"{where} names no items")
    return EvalSet(name, str(data.get("description") or ""), repetitions, items, models_list)


def load_eval_set(path: Path) -> EvalSet:
    parsed = parse_eval_set(read_structured(path), str(path))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return EvalSet(parsed.name, parsed.description, parsed.repetitions, parsed.items,
                   parsed.models, digest)


# ==========================================================================
# §2 · The candidates
# ==========================================================================


@dataclass(frozen=True)
class Candidate:
    """A model to evaluate, or a tier: an override file or tier preset with a
    model, and parameters, per prompt."""

    label: str
    model: str | None = None
    tier: str | None = None
    per_prompt: dict[str, str | None] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)
    per_prompt_params: dict[str, dict[str, Any]] = field(default_factory=dict)

    def model_for(self, task: str) -> str | None:
        return self.model if self.model else self.per_prompt.get(task)

    def params_for(self, task: str) -> dict[str, Any]:
        """The tier's own parameters for this prompt; nothing for a plain model."""
        return dict(self.per_prompt_params.get(task, {}))

    def models(self) -> list[str]:
        return sorted({m for m in ([self.model] if self.model else self.per_prompt.values()) if m})


def candidate_from(entry: Any, where: str) -> Candidate:
    """One entry of a models list: a name, a mapping with a name, or a tier.

    A tier is a committed preset by name (`free`, `medium`, `pro`) or the path
    of an override file or preset. It runs each prompt on the model the file
    gives it, with the parameters the file gives it.
    """
    if isinstance(entry, str):
        entry = {"name": entry}
    if not isinstance(entry, dict):
        raise SystemExit(f"{where}: a model is a name or a mapping with name or tier")
    unknown = sorted(set(entry) - {"name", "tier", "label", "params"})
    if unknown:
        raise SystemExit(f"{where}: unknown keys {', '.join(unknown)}")
    if bool(entry.get("name")) == bool(entry.get("tier")):
        raise SystemExit(f"{where}: give exactly one of name (a model) or tier (a tier or override file)")
    params = checked_params(entry.get("params"), where)
    label = entry.get("label")
    if label is not None and (not isinstance(label, str) or not SLUG.match(label)):
        raise SystemExit(f"{where}: label has to be a lowercase slug, not “{label}”")
    if entry.get("name"):
        name = str(entry["name"]).strip()
        return Candidate(label=label or slug(name), model=name, params=params)
    path = model_choice.preset_path(str(entry["tier"]).strip())
    if not path.exists():
        raise SystemExit(f"{where}: the override file {path} does not exist")
    chosen = model_choice.choices(path=path)
    return Candidate(
        label=label or f"tier-{slug(path.stem)}", tier=str(path),
        per_prompt={stem: c.model for stem, c in chosen.items()}, params=params,
        per_prompt_params={stem: dict(c.params) for stem, c in chosen.items() if c.params},
    )


def candidates_from(entries: list[Any], where: str) -> list[Candidate]:
    found = [candidate_from(e, f"{where} model {i}") for i, e in enumerate(entries, 1)]
    labels = [c.label for c in found]
    twice = sorted({label for label in labels if labels.count(label) > 1})
    if twice:
        raise SystemExit(f"{where}: two models share the label {', '.join(twice)}; set label")
    return found


def resolve_candidates(eval_set: EvalSet, names: list[str], models_file: Path | None,
                       tiers: list[str]) -> list[Candidate]:
    """The models to run: from the command line if given, else from the eval set."""
    entries: list[Any] = []
    where = "the command line"
    if models_file:
        data = read_structured(models_file)
        entries = data.get("models", []) if isinstance(data, dict) else data
        if not isinstance(entries, list):
            raise SystemExit(f"{models_file} has to be a list of models, or a mapping with models")
        where = str(models_file)
    entries = entries + list(names) + [{"tier": t} for t in tiers]
    if not entries:
        entries, where = eval_set.models, "the eval set"
    if not entries:
        raise SystemExit("no models to evaluate: pass --model, --models-file or --tier, "
                         "or list models in the eval set")
    return candidates_from(entries, where)


def effective_params(item: Item, candidate: Candidate) -> dict[str, Any]:
    """Eval set defaults, then the task's, then the item's, then the model's,
    then a tier's own for that prompt.

    The model has the last word over the eval set because some models only take
    certain controls: gpt-oss cannot switch reasoning off and needs a level. A
    tier's per-prompt parameters come last of all, because they are what the
    tier *is*: running the free tier with the quiz at 8,192 tokens instead of
    16,384 would measure a routing nobody chose.
    """
    return {**item.params, **candidate.params, **candidate.params_for(item.task)}


# ==========================================================================
# §3 · Where things go
# ==========================================================================


@dataclass(frozen=True)
class Layout:
    """The output folder. Family material lives here, so it defaults under data/."""

    root: Path

    def input(self, task: str, item: str) -> Path:
        return self.root / "inputs" / task / f"{item}.json"

    def run_dir(self, label: str, task: str, item: str) -> Path:
        return self.root / "runs" / label / task / item

    def output(self, label: str, task: str, item: str, run: int) -> Path:
        return self.run_dir(label, task, item) / f"run-{run:02d}.md"

    def record(self, label: str, task: str, item: str, run: int) -> Path:
        return self.run_dir(label, task, item) / f"run-{run:02d}.json"

    @property
    def results(self) -> Path:
        return self.root / "results.json"

    @property
    def speed(self) -> Path:
        return self.root / "speed.json"

    @property
    def blind(self) -> Path:
        return self.root / "blind"

    @property
    def key(self) -> Path:
        return self.root / "blind-key.sealed.json"


def default_out(eval_set: EvalSet | None) -> Path:
    name = eval_set.name if eval_set else "speed"
    return settings.DATA_ROOT / "evaluation" / name


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ==========================================================================
# §4 · Preparing the fixed inputs
# ==========================================================================


def _one(query: str) -> dict:
    found = migrate.rows(query)
    if not found:
        raise SystemExit(f"not found: {query}")
    return found[0]


def _transcript(source_id: str) -> tuple[str, str]:
    source = onclient.get(f"/api/sources/{source_id}")
    text = source.get("full_text") or ""
    if not text:
        raise SystemExit(f"the source {source_id} has no text")
    return text, str(source.get("title") or "")


def _unit_week(fields: dict) -> tuple[dict, dict, dict, str]:
    """The unit, its child's profile, the week row and the week's transcript."""
    unit = _one(f"SELECT * FROM {fields['unit']};")
    profile = _one(f"SELECT * FROM {unit['student_profile']};")
    week = _one(
        f"SELECT * FROM curriculum_week WHERE unit = {fields['unit']} "
        f"AND week = {int(fields['week'])};"
    )
    transcript, _ = _transcript(str(week["source"]))
    return unit, profile, week, transcript


def _age_context(profile: dict) -> dict:
    from generate_guide import session_minutes

    age = profile.get("age")
    return {"age": age, "session_minutes": session_minutes(age) if age else None}


Built = list[tuple[str, str, dict]]


def build_teaching_guide(item: Item) -> Built:
    from anchor_citations import relevant_excerpt
    from generate_guide import guide_input
    from generate_week_guides import week_guide_input

    if "unit" in item.fields:
        unit, profile, week, transcript = _unit_week(item.fields)
        objective = week["objective"]
        text = week_guide_input(profile, unit.get("subject"), objective,
                                relevant_excerpt(transcript, objective))
        context = {"unit": item.fields["unit"], "week": item.fields["week"],
                   "source": str(week["source"]), "objective": objective}
    else:
        profile = _one(f"SELECT * FROM {item.fields['student']};")
        transcript, _ = _transcript(item.fields["source"])
        text = guide_input(profile, None, transcript)
        context = {"source": item.fields["source"]}
    return [(item.id, text, {**context, **_age_context(profile), "transcript": transcript})]


def build_week_material(item: Item) -> Built:
    from anchor_citations import relevant_excerpt
    from generate_child_material import week_material_input

    unit, profile, week, transcript = _unit_week(item.fields)
    objective = week["objective"]
    text = week_material_input(profile, unit.get("subject"), objective,
                               relevant_excerpt(transcript, objective))
    return [(item.id, text, {"unit": item.fields["unit"], "week": item.fields["week"],
                             "source": str(week["source"]), "objective": objective,
                             **_age_context(profile)})]


def build_activity(item: Item) -> Built:
    from anchor_citations import relevant_excerpt
    from generate_activity import activity_input

    unit, profile, week, transcript = _unit_week(item.fields)
    objective = week.get("objective")
    text = activity_input(profile, unit.get("subject"), objective,
                          relevant_excerpt(transcript, objective or ""))
    return [(item.id, text, {"unit": item.fields["unit"], "week": item.fields["week"],
                             "source": str(week["source"]), "objective": objective,
                             **_age_context(profile)})]


def build_debate(item: Item) -> Built:
    import disputed
    from generate_debate import input_for

    unit, profile, week, transcript = _unit_week(item.fields)
    claim, reason = item.fields.get("claim"), item.fields.get("reason")
    if claim and reason:
        idea, seeded = {"claim": claim, "reason": reason}, True
    else:
        guide = migrate.rows(
            f"SELECT guide_note.content AS guide FROM curriculum_week "
            f"WHERE unit = {item.fields['unit']} AND week = {int(item.fields['week'])};"
        )
        ideas = disputed.found_in((guide[0].get("guide") if guide else "") or "")
        found = disputed.chosen_from(ideas, claim)
        if not found:
            raise SystemExit(
                f"debate {item.id}: that week's guide has "
                + ("no such disputed claim" if claim else "no disputed claim")
                + "; seed one with claim and reason"
            )
        idea, seeded = found, False
    text = input_for(profile, unit.get("subject"), idea, transcript)
    return [(item.id, text, {"unit": item.fields["unit"], "week": item.fields["week"],
                             "claim": idea["claim"], "reason": idea["reason"],
                             "seeded": seeded,
                             "expect_refusal": item.fields.get("expect_refusal"),
                             **_age_context(profile)})]


def build_sequencer(item: Item) -> Built:
    from sequence_curriculum import notebook_sources, sequencer_input, shortlist

    unit = _one(f"SELECT * FROM {item.fields['unit']};")
    profile = _one(f"SELECT * FROM {unit['student_profile']};")
    sources = notebook_sources(str(unit["notebook"]))
    if not sources:
        raise SystemExit(f"sequencer {item.id}: the unit's notebook has no sources")
    want = min(item.fields.get("candidates") or unit["weeks"] * 3, len(sources))
    candidates = shortlist(sources, unit["subject"], want)
    text = sequencer_input(profile, unit["subject"], unit["weeks"], candidates)
    return [(item.id, text, {
        "unit": item.fields["unit"], "weeks": unit["weeks"],
        "candidates": [{"id": str(c["id"]), "title": c.get("title")} for c in candidates],
        **_age_context(profile),
    })]


def build_timeline(item: Item) -> Built:
    import timeline as _timeline
    from generate_timeline import timeline_input

    if "source" in item.fields:
        transcript, _ = _transcript(item.fields["source"])
        pairs = [(item.fields["source"], transcript)]
    else:
        found = migrate.rows(
            "SELECT week, source.id AS source, source.full_text AS transcript "
            f"FROM curriculum_week WHERE unit = {item.fields['unit']} ORDER BY week;"
        )
        pairs = list({str(w["source"]): w.get("transcript") or "" for w in found}.items())
    out: Built = []
    for source, transcript in pairs:
        if not _timeline.passages(transcript):
            continue
        sub = item.id if "source" in item.fields else f"{item.id}--{slug(source.split(':', 1)[-1])[:20]}"
        out.append((sub, timeline_input(transcript), {"source": source, "transcript": transcript}))
    return out


def build_family_lesson(item: Item) -> Built:
    from generate_family_lesson import lesson_input
    from generate_guide import session_minutes

    profiles = [_one(f"SELECT * FROM {s};") for s in item.fields["students"]]
    transcript, _ = _transcript(item.fields["source"])
    text = lesson_input(profiles, item.fields.get("objective"), transcript)
    ages = sorted(int(p.get("age") or 0) for p in profiles)
    return [(item.id, text, {
        "source": item.fields["source"], "children": len(profiles), "ages": ages,
        "youngest_minutes": session_minutes(ages[0]), "transcript": transcript,
    })]


def draft_input(question: str, passages: list[dict]) -> str:
    """The exact text `ask.draft()` sends for these passages."""
    import ask

    return ask.draft_input(question, passages)


def build_grounded_answer(item: Item) -> Built:
    import ask

    only_in = ask.sources_of(item.fields["notebooks"])
    terms = item.fields.get("terms") or [item.fields["question"]]
    passages = ask.with_their_source(ask.search(terms, only_in))
    if not passages:
        raise SystemExit(
            f"grounded answer {item.id}: the search found no passages, so the product "
            "would answer without calling a model; choose another question or notebook"
        )
    return [(item.id, draft_input(item.fields["question"], passages), {
        "question": item.fields["question"], "passages": len(passages), "terms": terms,
        "expect_refusal": item.fields.get("expect_refusal"),
    })]


def build_search_terms(item: Item) -> Built:
    return [(item.id, item.fields["question"], {"question": item.fields["question"]})]


def build_subject_namer(item: Item) -> Built:
    import recommend_subjects as rs
    from anchor_citations import embed
    from sequence_curriculum import descriptor, notebook_sources

    sources = notebook_sources(item.fields["notebook"])
    if len(sources) < rs.SMALLEST * 2:
        raise SystemExit(f"subject namer {item.id}: not enough material to group")
    wanted = item.fields.get("groups") or rs.how_many_groups(len(sources))
    made, tightness = rs.group(embed([descriptor(s) for s in sources]), wanted)
    offer = rs.worth_offering(made, tightness)
    titles = [[sources[i].get("title") or "" for i in g] for g, ok in zip(made, offer) if ok]
    if not titles:
        raise SystemExit(f"subject namer {item.id}: no group was worth offering")
    return [(item.id, rs.namer_input(titles), {"groups": len(titles)})]


def build_learning_consultant(item: Item) -> Built:
    import learning_brief as lb

    unit = _one(f"SELECT * FROM {item.fields['unit']};")
    profile = _one(f"SELECT * FROM {unit['student_profile']};")
    text = lb.consultant_input(profile, unit["subject"], item.fields["goal"],
                               item.fields.get("reason"))
    return [(item.id, text, {"unit": item.fields["unit"], **_age_context(profile)})]


def build_learning_brief(item: Item) -> Built:
    """The consolidation, with the item's answers as one free-text answer.

    An eval item carries no consultant questions of its own, so what the parent
    said goes in as the answer to a single catch-all question.
    """
    import learning_brief as lb

    unit = _one(f"SELECT * FROM {item.fields['unit']};")
    profile = _one(f"SELECT * FROM {unit['student_profile']};")
    answers = [item.fields["answers"]] if item.fields.get("answers") else []
    questions = ["Anything else the plan should know?"] if answers else []
    text = lb.brief_input(profile, unit["subject"], item.fields["goal"],
                          item.fields.get("reason"), questions, answers)
    return [(item.id, text, {"unit": item.fields["unit"], **_age_context(profile)})]


def build_source_fit(item: Item) -> Built:
    """A fixed local passage for measuring fit without a family's database."""
    import source_fit

    fields = item.fields
    source = {
        "id": "source:evalsource",
        "title": fields["source_title"],
        "full_text": f"Document: source-fit-evaluation.md\n\n{fields['mark']} {fields['passage']}",
    }
    passage = {
        "passage_id": "P1",
        "source_number": 1,
        "source_id": source["id"],
        "title": fields["source_title"],
        "mark": fields["mark"],
        "text": fields["passage"],
    }
    context = {
        "sources": [source],
        "passages": [passage],
        "age": fields["age"],
        "max_objectives": 4,
        "supported_phrase": fields["supported_phrase"],
        "gap_phrase": fields["gap_phrase"],
    }
    text = source_fit.transformation_input(
        fields["subject"], fields["age"], {"brief": fields["goal"]},
        [source], [passage], 4,
    )
    return [(item.id, text, context)]


BUILDERS: dict[str, Callable[[Item], Built]] = {
    "teaching-guide": build_teaching_guide,
    "educational-story": build_week_material,
    "levelled-quiz": build_week_material,
    "narration": build_week_material,
    "activity": build_activity,
    "debate": build_debate,
    "curriculum-sequencer": build_sequencer,
    "timeline": build_timeline,
    "family-lesson": build_family_lesson,
    "grounded-answer": build_grounded_answer,
    "search-terms": build_search_terms,
    "subject-namer": build_subject_namer,
    "learning-consultant": build_learning_consultant,
    "learning-brief": build_learning_brief,
    "source-fit": build_source_fit,
}


def prompt_of(task: str) -> dict:
    """The committed prompt file for a task: its header and body."""
    return transformations.read_prompt(model_choice.PROMPTS / f"{task}.md")


@dataclass(frozen=True)
class Prepared:
    task: str
    item: str
    parent: str
    text: str
    context: dict[str, Any]
    sha256: str


def _load_prepared(path: Path) -> Prepared:
    data = json.loads(path.read_text(encoding="utf-8"))
    return Prepared(data["task"], data["item"], data.get("parent") or data["item"],
                    data["text"], data.get("context") or {}, data["sha256"])


def prepare(eval_set: EvalSet, layout: Layout, *, tasks: list[str] | None = None,
            refresh: bool = False, say: Say = print) -> tuple[list[Prepared], dict[str, str]]:
    """Every input, built once and stored. Returns the inputs and the ones that failed.

    An item that cannot be built (a week with no disputed claim, a question the
    search finds nothing for) is reported and left out, not fatal: the rest of
    a long evaluation should not wait on one bad id.
    """
    write_json(layout.root / "eval-set.json", {
        "name": eval_set.name, "description": eval_set.description,
        "repetitions": eval_set.repetitions, "sha256": eval_set.sha256,
        "items": [{"task": i.task, "id": i.id, "fields": i.fields, "params": i.params}
                  for i in eval_set.items],
    })
    prepared: list[Prepared] = []
    failed: dict[str, str] = {}
    for item in eval_set.items:
        if tasks and item.task not in tasks:
            continue
        index = layout.root / "inputs" / item.task / f"{item.id}.index.json"
        if index.exists() and not refresh:
            for sub in json.loads(index.read_text(encoding="utf-8")):
                prepared.append(_load_prepared(layout.input(item.task, sub)))
            continue
        try:
            built = BUILDERS[item.task](item)
        except SystemExit as e:
            failed[f"{item.task}/{item.id}"] = str(e)
            say(f"  could not prepare {item.task} {item.id}: {e}")
            continue
        subs = []
        for sub, text, context in built:
            data = {"task": item.task, "item": sub, "parent": item.id,
                    "transformation": prompt_of(item.task)["name"], "sha256": sha256(text),
                    "prepared_at": now(), "text": text, "context": context}
            write_json(layout.input(item.task, sub), data)
            prepared.append(_load_prepared(layout.input(item.task, sub)))
            subs.append(sub)
        write_json(index, subs)
        say(f"  prepared {item.task} {item.id} ({len(subs)} input{'s' if len(subs) != 1 else ''})")
    return prepared, failed


# ==========================================================================
# §5 · Running
# ==========================================================================


def installed_transformations() -> dict[str, dict]:
    """The transformation rows by name. A function so tests replace it."""
    return {t["name"]: t for t in onclient.get("/api/transformations")}


def check_prompts(tasks: list[str], installed: dict[str, dict]) -> dict[str, dict]:
    """The installed row for each task, refused if it is not the committed prompt.

    A row edited in the panel, or not synced since the prompt changed, would
    make every model answer a prompt nobody reviewed, and the comparison would
    be about that prompt.
    """
    found: dict[str, dict] = {}
    for task in tasks:
        prompt = prompt_of(task)
        row = installed.get(prompt["name"])
        if not row:
            raise SystemExit(
                f"the “{prompt['name']}” transformation is not installed; run "
                "uv run python e-schooling/tools/transformations.py"
            )
        if (row.get("prompt") or "").strip() != prompt["prompt"].strip():
            raise SystemExit(
                f"the installed “{prompt['name']}” prompt is not the one in "
                f"e-schooling/prompts/{task}.md; sync it first:\n"
                "  uv run python e-schooling/tools/transformations.py"
            )
        found[task] = {"id": row["id"], "prompt_sha256": sha256(prompt["prompt"].strip())}
    return found


def check_windows(candidates: list[Candidate], tasks: list[str]) -> None:
    """Refuses a local model whose window is smaller than the product's.

    A library tag registered for a comparison and never linked to the Ollama
    credential runs at esperanto's 8,192 tokens, where a long source is
    truncated at the front: it would lose on the comparison for a reason that
    has nothing to do with the model.
    """
    import context_window

    for candidate in candidates:
        for name in sorted({m for t in tasks if (m := candidate.model_for(t))}):
            window = context_window.model_window(name)
            if window is not None and window < context_window.WANTED:
                raise SystemExit(
                    f"{name} would run with a {window:,}-token window, not "
                    f"{context_window.WANTED:,}. Link it to the Ollama credential:\n"
                    f"  uv run python e-schooling/tools/context_window.py --model {name}"
                )


def _ollama(path: str, body: dict | None = None, timeout: float = 30) -> dict:
    """One call to Ollama itself. Only for unloading, the model's digest and the
    speed probe, none of which send family material."""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        f"{settings.OLLAMA}{path}", data=data,
        headers={"Content-Type": "application/json"}, method="POST" if data else "GET",
    )
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.load(answer)


def unload(name: str) -> None:
    """Asks Ollama to drop a model from memory. Best effort: absent is fine."""
    with contextlib.suppress(Exception):
        _ollama("/api/generate", {"model": name, "keep_alive": 0}, timeout=60)


def ollama_facts(name: str) -> dict | None:
    """What Ollama says this tag is: digest, size, quantisation. None if not local."""
    try:
        listing = _ollama("/api/tags", timeout=10).get("models") or []
    except Exception:  # noqa: BLE001 - a hosted model has no Ollama entry
        return None
    tagged = name if ":" in name else f"{name}:latest"
    for entry in listing:
        if entry.get("name") in (name, tagged):
            return {k: entry.get(k) for k in ("name", "digest", "size", "modified_at", "details")}
    return None


def _error_text(error: BaseException) -> str:
    if isinstance(error, urllib.error.HTTPError):
        detail = ""
        with contextlib.suppress(Exception):
            detail = (error.read() or b"").decode("utf-8", "replace")[:500]
        return f"HTTP {error.code}: {detail or error.reason}"
    return str(error) or type(error).__name__


def plan(eval_set: EvalSet, candidates: list[Candidate], prepared: list[Prepared],
         layout: Layout, runs: int) -> tuple[int, int]:
    """(runs in total, runs still to do)."""
    total = todo = 0
    for candidate in candidates:
        for run in range(1, runs + 1):
            for p in prepared:
                total += 1
                if not layout.output(candidate.label, p.task, p.item, run).exists():
                    todo += 1
    return total, todo


def run_all(eval_set: EvalSet, candidates: list[Candidate], layout: Layout, *,
            runs: int | None = None, tasks: list[str] | None = None, tries: int = 3,
            only_plan: bool = False, keep_loaded: bool = False,
            say: Say = print) -> dict[str, int]:
    """Runs every candidate on every prepared input, `runs` times. Resumable.

    Order: one candidate at a time (one model in memory on an 8 GB GPU), and
    within a candidate, run 1 of everything before run 2, so heat and drift
    over a long batch spread across items instead of piling onto the last one.
    """
    runs = runs or eval_set.repetitions
    prepared, failed = prepare(eval_set, layout, tasks=tasks, say=say)
    used = sorted({p.task for p in prepared})
    total, todo = plan(eval_set, candidates, prepared, layout, runs)
    say(f"{len(candidates)} model(s) × {runs} run(s) × {len(prepared)} input(s) = "
        f"{total} runs, {todo} still to do")
    if failed:
        say(f"{len(failed)} item(s) could not be prepared and are left out")
    counts = {"total": total, "todo": todo, "ok": 0, "failed": 0, "skipped": total - todo}
    if only_plan or not todo:
        return counts

    rows = check_prompts(used, installed_transformations())
    check_windows(candidates, used)
    by_item = {(p.task, p.item): p for p in prepared}
    items = {(i.task, i.id): i for i in eval_set.items}

    from anchor_citations import EMBED_MODEL
    if not keep_loaded:
        # Built inputs used the embedding model; a generation model should start
        # with the GPU to itself, the same way for every candidate.
        unload(EMBED_MODEL)

    for position, candidate in enumerate(candidates):
        info_path = layout.root / "runs" / candidate.label / "model.json"
        before = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else {}
        write_json(info_path, {
            "label": candidate.label, "model": candidate.model, "tier": candidate.tier,
            "per_prompt": candidate.per_prompt, "params": candidate.params,
            "per_prompt_params": candidate.per_prompt_params,
            "ollama": {name: ollama_facts(name) for name in candidate.models()},
            "recorded_at": now(),
            # Kept from an earlier session: a resumed run may not load every model.
            "placement": before.get("placement") or {},
        })
        placed: dict[str, dict] = {}
        for run in range(1, runs + 1):
            for p in by_item.values():
                output = layout.output(candidate.label, p.task, p.item, run)
                if output.exists():
                    continue
                item = items[(p.task, p.parent)]
                model = candidate.model_for(p.task)
                params = effective_params(item, candidate)
                record: dict[str, Any] = {
                    "task": p.task, "item": p.item, "model": candidate.label, "run": run,
                    "requested_model": model, "parameters": params,
                    "input_sha256": p.sha256, "prompt_sha256": rows[p.task]["prompt_sha256"],
                    "started_at": now(),
                }
                started = time.monotonic()
                say(f"{candidate.label} · run {run} · {p.task} · {p.item}")
                try:
                    result = models.generate_detailed(
                        rows[p.task]["id"], p.text, model=model, tries=tries,
                        report=lambda m, *rest: say(m), **params,
                    )
                except SystemExit as e:
                    record.update(status="refused", error=str(e),
                                  seconds=round(time.monotonic() - started, 3))
                    counts["failed"] += 1
                except Exception as e:  # noqa: BLE001 - a failed run is a result
                    record.update(status="failed", error=_error_text(e),
                                  seconds=round(time.monotonic() - started, 3))
                    counts["failed"] += 1
                else:
                    details = result.details
                    record.update(
                        seconds=result.seconds, attempts=result.attempts,
                        output_chars=len(result.text),
                        model_id=result.model_id, model_name=result.model_name,
                        usage=result.usage, finish_reason=result.finish_reason,
                        effective_parameters=details.get("parameters"),
                        timings=details.get("timings"),
                        reasoning_chars=details.get("reasoning_chars"),
                        thinking_chars_removed=details.get("thinking_chars_removed"),
                        prompt_tokens_estimate=details.get("prompt_tokens_estimate"),
                        switched_to_large_context=details.get("switched_to_large_context"),
                    )
                    if result.text.strip():
                        output.parent.mkdir(parents=True, exist_ok=True)
                        output.write_text(result.text, encoding="utf-8")
                        record.update(status="ok", error=None)
                        counts["ok"] += 1
                        if model and model not in placed:
                            placed[model] = _placement(model)
                    else:
                        # A model that thinks can spend the whole output budget before
                        # it writes a word. That is a failed run, not an empty document:
                        # counted as ok, two such runs of the September bake-off sat
                        # inside the averages as documents with nothing in them.
                        reason = result.finish_reason or "unknown"
                        record.update(status="failed", error=f"empty output (finish reason: {reason})")
                        counts["failed"] += 1
                record["finished_at"] = now()
                write_json(layout.record(candidate.label, p.task, p.item, run), record)
                say(f"    {record['status']} · {record['seconds']:.0f}s"
                    + (f" · {record['error'][:160]}" if record.get("error") else ""))
        if placed:
            info = json.loads(info_path.read_text(encoding="utf-8"))
            info["placement"] = {**info.get("placement", {}), **placed}
            write_json(info_path, info)
        if not keep_loaded and position < len(candidates) - 1:
            for name in candidate.models():
                unload(name)
    return counts


def _placement(model: str) -> dict:
    import gpu

    where = gpu.placement(model)
    if where is None:
        return {"loaded": False}
    return {"loaded": True, "size": where.size, "size_vram": where.size_vram,
            "on_gpu_percent": where.on_gpu, "context_length": where.context_length,
            "described": where.describe()}


# ==========================================================================
# §6 · Scoring
# ==========================================================================

RECORD_FIELDS = (
    "task", "item", "model", "run", "status", "error", "requested_model", "model_id",
    "model_name", "parameters", "effective_parameters", "seconds", "attempts",
    "output_chars", "usage", "finish_reason", "timings", "reasoning_chars",
    "thinking_chars_removed", "prompt_tokens_estimate", "switched_to_large_context",
    "input_sha256", "prompt_sha256",
)


def runtime_metrics(record: dict) -> dict[str, Any]:
    """What the run itself says, beyond the text: budget hit, suspected truncation."""
    usage = record.get("usage") or {}
    estimate = record.get("prompt_tokens_estimate")
    ratio = (
        round(usage["input_tokens"] / estimate, 3)
        if isinstance(usage.get("input_tokens"), int) and estimate else None
    )
    return {
        "output_budget_hit": record.get("finish_reason") in ("length", "max_tokens"),
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "reasoning_tokens": usage.get("reasoning_tokens"),
        "input_tokens_ratio": ratio,
        # A model's tokenizer rarely produces far fewer tokens than o200k for the
        # same text; far fewer usually means Ollama dropped the front.
        "input_truncated_suspect": ratio is not None and ratio < 0.6,
    }


@contextlib.contextmanager
def cached_embeddings() -> Iterator[None]:
    """Embeds each text once for a whole scoring pass.

    Anchoring embeds the source's blocks for every output, and every model and
    every run of an item shares that source: without this, scoring three models
    three times re-embeds the same transcript nine times.
    """
    import anchor_citations

    cache: dict[str, list[float]] = {}
    real = anchor_citations.embed

    def embed(texts: list[str]) -> list[list[float]]:
        missing = [t for t in dict.fromkeys(texts) if t not in cache]
        if missing:
            cache.update(zip(missing, real(missing)))
        return [cache[t] for t in texts]

    anchor_citations.embed = embed
    try:
        yield
    finally:
        anchor_citations.embed = real


def score_all(layout: Layout, *, anchor: bool = True, tasks: list[str] | None = None,
              say: Say = print) -> dict:
    """Measures every run's output and writes `results.json`.

    With `tasks`, only those tasks are measured again and every other task keeps
    the result it already had. Writing only the tasks asked for would throw the
    rest away: rescoring one task after a fix to its checker once left a
    `results.json` with that task alone in it.
    """
    import anchor_citations

    records = sorted(layout.root.glob("runs/*/*/*/run-*.json"))
    if not records:
        raise SystemExit(f"nothing has run yet in {layout.root}")
    results: list[dict] = []
    anchored = anchor
    if tasks and layout.results.exists():
        previous = json.loads(layout.results.read_text(encoding="utf-8"))
        results = [r for r in previous.get("runs") or [] if r.get("task") not in tasks]
        anchored = anchor and bool(previous.get("anchored"))
    context_cache: dict[tuple[str, str], Prepared] = {}
    with cached_embeddings() if anchor else contextlib.nullcontext():
        for path in records:
            record = json.loads(path.read_text(encoding="utf-8"))
            if tasks and record["task"] not in tasks:
                continue
            entry = {k: record.get(k) for k in RECORD_FIELDS}
            output = path.with_suffix(".md")
            if record.get("status") == "ok" and output.exists():
                key = (record["task"], record["item"])
                if key not in context_cache:
                    context_cache[key] = _load_prepared(layout.input(*key))
                prepared = context_cache[key]
                text = output.read_text(encoding="utf-8")
                entry["metrics"] = {
                    **eval_metrics.measure(record["task"], text, prepared.context,
                                           anchor_citations.anchor if anchor else None),
                    **runtime_metrics(record),
                }
                entry["input_changed"] = prepared.sha256 != record.get("input_sha256")
            results.append(entry)
    data = {"scored_at": now(), "anchored": anchored, "runs": results}
    eval_set = layout.root / "eval-set.json"
    if eval_set.exists():
        data["eval_set"] = json.loads(eval_set.read_text(encoding="utf-8")).get("name")
    write_json(layout.results, data)
    ok = sum(1 for r in results if r.get("status") == "ok")
    say(f"scored {ok} of {len(results)} runs into {layout.results}")
    return data


# ==========================================================================
# §7 · The speed probe
# ==========================================================================

#: Plain words for the synthetic input. Content does not change prefill or decode
#: speed; the number of tokens does, and so does sending no family material.
PROBE_WORDS = (
    "river valley farmers season flood grain water stone city wall temple market "
    "road bridge boat trade salt copper tool field harvest village family child "
    "teacher lesson story map year winter summer rain dry land hill forest animal "
    "bread fish oven clay pot rope wheel cart horse sheep goat wool cloth dye song "
    "festival king council law record tablet writing number count measure time sun "
    "moon star calendar builder worker plan canal gate tower house roof door window "
    "street square fountain garden tree seed root leaf flower fruit honey milk "
    "cheese soup table chair bed lamp fire smoke wind storm sea shore sand shell "
    "island ship sail oar harbour merchant coin price weight scale box basket jar"
).split()

PROBE_QUESTION = "Summarise the text above in three sentences."


def synthetic_text(tokens: int = 12_000, seed: int = 2026) -> str:
    """A deterministic text of about `tokens` tokens (o200k), with no family data."""
    rng = random.Random(seed)
    count = _token_counter()
    sentences: list[str] = []
    total = 0
    while total < tokens:
        words = [rng.choice(PROBE_WORDS) for _ in range(rng.randint(8, 18))]
        sentence = " ".join(words).capitalize() + "."
        sentences.append(sentence)
        total += count(sentence) + 1
    paragraphs = [" ".join(sentences[i:i + 6]) for i in range(0, len(sentences), 6)]
    return "\n\n".join(paragraphs)


def _token_counter() -> Callable[[str], int]:
    try:
        import tiktoken

        encoding = tiktoken.get_encoding("o200k_base")
        return lambda text: len(encoding.encode(text))
    except Exception:  # noqa: BLE001 - an estimate is enough for a probe
        return lambda text: max(1, len(text) // 4)


def speed_rates(answer: dict) -> dict[str, Any]:
    """Prefill and decode speed from one `/api/generate` answer (durations in ns)."""
    def per_second(count: Any, duration: Any) -> float | None:
        if isinstance(count, int) and isinstance(duration, (int, float)) and duration > 0:
            return round(count / (duration / 1e9), 1)
        return None

    def seconds(value: Any) -> float | None:
        return round(value / 1e9, 2) if isinstance(value, (int, float)) else None

    return {
        "prompt_tokens": answer.get("prompt_eval_count"),
        "prefill_tokens_per_second": per_second(answer.get("prompt_eval_count"),
                                                answer.get("prompt_eval_duration")),
        "output_tokens": answer.get("eval_count"),
        "decode_tokens_per_second": per_second(answer.get("eval_count"),
                                               answer.get("eval_duration")),
        "load_seconds": seconds(answer.get("load_duration")),
        "total_seconds": seconds(answer.get("total_duration")),
    }


def _think(reasoning: str | None) -> Any:
    if reasoning is None:
        return None
    return {"off": False, "on": True}.get(reasoning, reasoning)


def speed_probe(names: list[str], layout: Layout, *, tokens: int = 12_000,
                repeats: int = 2, num_ctx: int = 32768, num_predict: int = 256,
                reasoning: str | None = None, say: Say = print) -> list[dict]:
    """Measures prefill and decode speed per model against Ollama directly.

    Apart from the task runs on purpose: those measure the product's path and
    its guards; this measures the runtime on this machine. A warm-up loads the
    model with the same window first, so load time is reported apart and the
    timed calls see the real placement. Each timed call starts with a different
    line, so Ollama cannot reuse the previous call's cached prompt.
    """
    if not names:
        raise SystemExit("name at least one model to probe with --model")
    text = synthetic_text(tokens)
    say(f"SPEED PROBE — synthetic input of about {tokens:,} tokens, not an eSchooling task")
    measured: list[dict] = []
    for name in names:
        base: dict[str, Any] = {"model": name, "stream": False, "keep_alive": "10m"}
        if _think(reasoning) is not None:
            base["think"] = _think(reasoning)
        warm = _ollama("/api/generate", {**base, "prompt": "ok",
                                         "options": {"num_ctx": num_ctx, "num_predict": 1}},
                       timeout=1800)
        for repeat in range(1, repeats + 1):
            prompt = f"Probe {repeat} of {name}, {time.time_ns()}.\n\n{text}\n\n{PROBE_QUESTION}"
            answer = _ollama("/api/generate", {
                **base, "prompt": prompt,
                "options": {"num_ctx": num_ctx, "num_predict": num_predict, "temperature": 0},
            }, timeout=3600)
            entry = {
                "kind": "speed-probe", "note": "synthetic input, not an eSchooling task",
                "model": name, "repeat": repeat, "input_tokens_target": tokens,
                "num_ctx": num_ctx, "num_predict": num_predict, "reasoning": reasoning,
                "warm_up_load_seconds": speed_rates(warm)["load_seconds"],
                **speed_rates(answer), "placement": _placement(name),
                "ollama": ollama_facts(name), "measured_at": now(),
            }
            measured.append(entry)
            say(f"  {name:28} prefill {entry['prefill_tokens_per_second']} tok/s over "
                f"{entry['prompt_tokens']} tokens · decode {entry['decode_tokens_per_second']} "
                f"tok/s · {entry['placement'].get('described', 'not loaded')}")
    previous = json.loads(layout.speed.read_text(encoding="utf-8")) if layout.speed.exists() else []
    kept = [e for e in previous if e.get("model") not in names]
    write_json(layout.speed, kept + measured)
    return measured


# ==========================================================================
# §8 · The blind review
# ==========================================================================

CRITERIA = ("clarity", "pedagogy", "professionalism", "detail", "age_fit", "faithfulness")
SCORE_COLUMNS = ("task", "item", "run", "label", "reviewer", *CRITERIA, "notes")
KEY_FORMAT = "eschooling-blind-key/1"

RUBRIC = """# Blind review rubric

You are reading outputs of different models for the same input. The letters are
shuffled for every input, and nothing in the file names says which model wrote
what. Do not try to work it out; if an output names its own model, say so in
`notes` and score it anyway.

## How to review

1. Open `INPUT.md` in the item's folder first. It is exactly what every model
   was given: the student profile, the objective and the source material.
2. Read each lettered output in `run-NN/` on its own merits, then score it in
   `scores.csv`: one row per output, already listed. Put your name or reviewer
   id in `reviewer` (for example `owner`, `claude-1`). Several reviewers can
   copy the sheet and fill one each.
3. Score each criterion from 1 to 5 with the anchors below. Leave a cell empty
   when a criterion does not apply (a list of search terms has no age fit).
4. Use `notes` for anything a number hides: a refusal, a broken format, a
   factual error, text in the wrong language.

## Criteria

| Criterion | 1 | 3 | 5 |
|---|---|---|---|
| clarity | Hard to follow; muddled order; unclear sentences | Understandable with some effort; a few confusing passages | Reads easily; logical order; one idea at a time |
| pedagogy | No teaching logic; tasks unrelated to the objective | Sound but generic; could be about any source | Objective, checks and activities fit together and would work in a real session |
| professionalism | Errors, filler, notes about itself, wrong format or language | Minor slips | Clean and consistent; ready to hand to a parent or a child |
| detail | Thin, or padded with repetition | Adequate | Concrete and specific to this source, at the right length |
| age_fit | Wrong register for the age and description in the profile | Roughly right, with lapses | Vocabulary, length and tone fit this child |
| faithfulness | Invents facts or contradicts the source | Mostly faithful, with unsupported additions | Everything traceable to the input; disputed points marked as such |

Give a 2 or a 4 when an output sits between two anchors.
"""


def _outputs(layout: Layout, tasks: list[str] | None, runs: tuple[int, ...]) -> dict[tuple[str, str, int], dict[str, Path]]:
    groups: dict[tuple[str, str, int], dict[str, Path]] = defaultdict(dict)
    for record_path in sorted(layout.root.glob("runs/*/*/*/run-*.json")):
        record = json.loads(record_path.read_text(encoding="utf-8"))
        output = record_path.with_suffix(".md")
        if record.get("status") != "ok" or not output.exists():
            continue
        if tasks and record["task"] not in tasks:
            continue
        if record["run"] not in runs:
            continue
        groups[(record["task"], record["item"], record["run"])][record["model"]] = output
    return groups


def _file_digests(folder: Path) -> dict[str, str]:
    return {
        path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.rglob("*")) if path.is_file()
    }


def seal(payload: dict) -> dict:
    """A key that a reviewer cannot read at a glance and nobody can edit unnoticed.

    Not encryption: base64 and a SHA-256. What keeps a review blind is keeping
    this file away from the reviewers, and what keeps it honest is that
    `unseal` refuses a key that does not match its digest.
    """
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return {"format": KEY_FORMAT, "created": now(),
            "sealed": base64.b64encode(text.encode("utf-8")).decode("ascii"),
            "sha256": sha256(text)}


def unseal(key: dict) -> dict:
    if key.get("format") != KEY_FORMAT:
        raise SystemExit("this is not a blind review key")
    try:
        text = base64.b64decode(key["sealed"]).decode("utf-8")
    except Exception as e:  # noqa: BLE001
        raise SystemExit("the blind review key is damaged") from e
    if sha256(text) != key.get("sha256"):
        raise SystemExit("the blind review key does not match its digest; it was edited")
    return json.loads(text)


def blind_bundle(layout: Layout, *, tasks: list[str] | None = None,
                 runs: tuple[int, ...] = (1,), seed: int | None = None,
                 force: bool = False, say: Say = print) -> dict:
    """Anonymised, shuffled outputs with a rubric and a score sheet, and a sealed key."""
    groups = _outputs(layout, tasks, runs)
    if not groups:
        raise SystemExit("there are no successful outputs to review yet")
    if layout.blind.exists() and any(layout.blind.iterdir()):
        if not force:
            raise SystemExit(
                f"{layout.blind} already holds a bundle. Reshuffling would make any "
                "scores already written point at the wrong outputs; pass --force to "
                "replace it."
            )
        shutil.rmtree(layout.blind)
    seed = secrets.randbits(64) if seed is None else seed
    rng = random.Random(seed)
    mapping: dict[str, dict[str, str]] = {}
    rows: list[dict[str, Any]] = []
    for (task, item, run), outputs in sorted(groups.items()):
        labels = sorted(outputs)
        rng.shuffle(labels)
        folder = layout.blind / task / item
        target = folder / f"run-{run:02d}"
        target.mkdir(parents=True, exist_ok=True)
        if not (folder / "INPUT.md").exists():
            prepared = _load_prepared(layout.input(task, item))
            (folder / "INPUT.md").write_text(
                f"# Input for {task}\n\nEvery model was given exactly this text.\n\n"
                f"```text\n{prepared.text}\n```\n", encoding="utf-8",
            )
        letters = {}
        for letter, label in zip(string.ascii_uppercase, labels):
            shutil.copyfile(outputs[label], target / f"{letter}.md")
            letters[letter] = label
            rows.append({"task": task, "item": item, "run": run, "label": letter})
        mapping[f"{task}/{item}/run-{run:02d}"] = letters
    (layout.blind / "RUBRIC.md").write_text(RUBRIC, encoding="utf-8")
    with (layout.blind / "scores.csv").open("w", encoding="utf-8", newline="") as sheet:
        writer = csv.DictWriter(sheet, fieldnames=SCORE_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({**{c: "" for c in SCORE_COLUMNS}, **row})
    key = seal({"seed": seed, "runs": list(runs), "mapping": mapping,
                "bundle": _file_digests(layout.blind)})
    write_json(layout.key, key)
    say(f"{len(rows)} outputs in {len(mapping)} groups written to {layout.blind}")
    say(f"key sealed in {layout.key} — keep it away from the reviewers")
    return {"groups": len(mapping), "outputs": len(rows)}


def read_scores(paths: list[Path]) -> list[dict[str, Any]]:
    """Score sheets, validated: 1–5 or empty for each criterion."""
    found: list[dict[str, Any]] = []
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as sheet:
            reader = csv.DictReader(sheet)
            missing = [c for c in SCORE_COLUMNS if c not in (reader.fieldnames or [])]
            if missing:
                raise SystemExit(f"{path} lacks the columns {', '.join(missing)}")
            for number, row in enumerate(reader, 2):
                scores: dict[str, int] = {}
                for criterion in CRITERIA:
                    value = (row.get(criterion) or "").strip()
                    if not value:
                        continue
                    if value not in {"1", "2", "3", "4", "5"}:
                        raise SystemExit(f"{path}:{number}: {criterion} has to be 1–5, not “{value}”")
                    scores[criterion] = int(value)
                if not scores:
                    continue
                found.append({"task": row["task"], "item": row["item"], "run": int(row["run"]),
                              "label": row["label"].strip(),
                              "reviewer": (row.get("reviewer") or "").strip() or "anonymous",
                              "scores": scores, "notes": row.get("notes") or ""})
    return found


# ==========================================================================
# §9 · The summary
# ==========================================================================


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return None


def spread(by_item: dict[str, list[float]]) -> dict[str, Any]:
    """Mean over everything, and the run-to-run spread within items.

    `run_sd` is the average, over items with two runs or more, of the standard
    deviation across that item's runs: the noise of asking the same model the
    same thing again. A difference between models smaller than it is not a
    difference.
    """
    values = [v for runs in by_item.values() for v in runs]
    if not values:
        return {"mean": None, "run_sd": None, "min": None, "max": None, "n": 0}
    noisy = [statistics.pstdev(runs) for runs in by_item.values() if len(runs) >= 2]
    return {
        "mean": round(statistics.fmean(values), 3),
        "run_sd": round(statistics.fmean(noisy), 3) if noisy else None,
        "min": round(min(values), 3),
        "max": round(max(values), 3),
        "n": len(values),
    }


def summarize_runs(runs: list[dict]) -> dict[str, dict[str, dict]]:
    """Per task and model: run counts, time, tokens and every numeric metric."""
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for run in runs:
        grouped[(run["task"], run["model"])].append(run)
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for (task, model), found in sorted(grouped.items()):
        series: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        for run in found:
            if run.get("status") != "ok":
                continue
            values = {"seconds": run.get("seconds"), "output_chars": run.get("output_chars"),
                      **(run.get("metrics") or {})}
            for name, value in values.items():
                number = _number(value)
                if number is not None:
                    series[name][run["item"]].append(number)
        out[task][model] = {
            "runs": len(found),
            "ok": sum(1 for r in found if r.get("status") == "ok"),
            "failed": sum(1 for r in found if r.get("status") != "ok"),
            "metrics": {name: spread(by_item) for name, by_item in sorted(series.items())},
        }
    return out


def summarize_scores(scores: list[dict], mapping: dict[str, dict[str, str]]) -> dict[str, dict[str, dict]]:
    """Per task and model: each rubric criterion's mean and spread."""
    series: dict[tuple[str, str], dict[str, dict[str, list[float]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(list))
    )
    for row in scores:
        group = mapping.get(f"{row['task']}/{row['item']}/run-{row['run']:02d}")
        if not group or row["label"] not in group:
            raise SystemExit(
                f"the score for {row['task']}/{row['item']} run {row['run']} label "
                f"{row['label']} matches nothing in the key"
            )
        model = group[row["label"]]
        for criterion, value in row["scores"].items():
            series[(row["task"], model)][criterion][f"{row['item']}|{row['reviewer']}"].append(float(value))
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for (task, model), criteria in sorted(series.items()):
        summary = {c: spread(by_item) for c, by_item in criteria.items()}
        means = [s["mean"] for s in summary.values() if s["mean"] is not None]
        out[task][model] = {
            "criteria": summary,
            "overall": round(statistics.fmean(means), 3) if means else None,
        }
    return out


def _cell(stat: dict | None, percent: bool = False) -> str:
    if not stat or stat.get("mean") is None:
        return "–"
    mean = stat["mean"] * 100 if percent else stat["mean"]
    text = f"{mean:.0f}%" if percent else f"{mean:.2f}"
    if stat.get("run_sd") is not None:
        sd = stat["run_sd"] * 100 if percent else stat["run_sd"]
        text += f" ± {sd:.0f}" if percent else f" ± {sd:.2f}"
    return text


FLAGS = {"parse_failure", "leaked", "uneven_raw", "shuffle_abstained", "refused", "refusal",
         "refusal_correct", "not_really_disputed", "length_within", "session_within",
         "shared_within", "child_blocks_ok", "youngest_first", "units_as_rule", "spanish",
         "output_budget_hit", "input_truncated_suspect", "think_tags_left"}


def render_summary(name: str, metrics: dict, rubric: dict, speed: list[dict],
                   notes: list[str]) -> str:
    lines = [f"# Model comparison: {name}", "",
             "Means with the run-to-run standard deviation after ±. Flags are shown "
             "as the share of runs where they were true. Differences smaller than the "
             "spread are noise.", ""]
    lines += [f"- {note}" for note in notes]
    if notes:
        lines.append("")
    if speed:
        lines += ["## Speed probe (synthetic input, not an eSchooling task)", "",
                  "| Model | Repeat | Prompt tokens | Prefill tok/s | Decode tok/s | Load s | Placement |",
                  "|---|---|---|---|---|---|---|"]
        for entry in speed:
            lines.append(
                f"| {entry.get('model')} | {entry.get('repeat')} | {entry.get('prompt_tokens')} | "
                f"{entry.get('prefill_tokens_per_second')} | {entry.get('decode_tokens_per_second')} | "
                f"{entry.get('warm_up_load_seconds')} | "
                f"{(entry.get('placement') or {}).get('described', '–')} |"
            )
        lines.append("")
    for task in sorted(set(metrics) | set(rubric)):
        lines += [f"## {task}", ""]
        if task in rubric:
            lines += ["### Review scores (1–5)", "",
                      "| Model | " + " | ".join(CRITERIA) + " | Overall |",
                      "|---|" + "---|" * (len(CRITERIA) + 1)]
            for model, found in sorted(rubric[task].items()):
                cells = [_cell(found["criteria"].get(c)) for c in CRITERIA]
                overall = f"{found['overall']:.2f}" if found["overall"] is not None else "–"
                lines.append(f"| {model} | " + " | ".join(cells) + f" | {overall} |")
            lines.append("")
        if task in metrics:
            headline = ["seconds", "output_tokens", *eval_metrics.HEADLINE.get(task, []),
                        "output_budget_hit"]
            lines += ["### Automatic metrics", "",
                      "| Model | Runs ok | " + " | ".join(headline) + " |",
                      "|---|---|" + "---|" * len(headline)]
            for model, found in sorted(metrics[task].items()):
                cells = [_cell(found["metrics"].get(h), percent=h in FLAGS) for h in headline]
                lines.append(f"| {model} | {found['ok']}/{found['runs']} | " + " | ".join(cells) + " |")
            lines.append("")
    return "\n".join(lines) + "\n"


def aggregate(layout: Layout, score_files: list[Path], *, key_path: Path | None = None,
              say: Say = print) -> dict:
    """Joins review scores, the sealed key, the metrics and the speed probe."""
    notes: list[str] = []
    runs = json.loads(layout.results.read_text(encoding="utf-8"))["runs"] if layout.results.exists() else []
    if not runs:
        notes.append("no results.json yet: run `score` for the automatic metrics")
    rubric: dict = {}
    if score_files:
        key = unseal(json.loads((key_path or layout.key).read_text(encoding="utf-8")))
        if layout.blind.exists():
            now_digests = _file_digests(layout.blind)
            changed = sorted(
                path for path, digest in key["bundle"].items()
                if path != "scores.csv" and now_digests.get(path) != digest
            )
            if changed:
                notes.append(f"{len(changed)} bundle file(s) changed after sealing: {', '.join(changed[:5])}")
        rubric = summarize_scores(read_scores(score_files), key["mapping"])
    speed = json.loads(layout.speed.read_text(encoding="utf-8")) if layout.speed.exists() else []
    metrics = summarize_runs(runs)
    name = layout.root.name
    eval_set = layout.root / "eval-set.json"
    if eval_set.exists():
        name = json.loads(eval_set.read_text(encoding="utf-8")).get("name") or name
    summary = {"eval_set": name, "generated": now(), "notes": notes, "metrics": metrics,
               "review": rubric, "speed": speed}
    write_json(layout.root / "summary.json", summary)
    (layout.root / "summary.md").write_text(
        render_summary(name, metrics, rubric, speed, notes), encoding="utf-8"
    )
    say(f"summary written to {layout.root / 'summary.md'}")
    return summary


# ==========================================================================
# §10 · Finding ids for an eval set
# ==========================================================================


def inventory(say: Say = print) -> None:
    """The ids an eval set can name, with what matters for choosing them. No names."""
    import disputed

    for unit in migrate.rows(
        "SELECT id, subject, weeks, notebook, student_profile.age AS age FROM curriculum_unit;"
    ):
        say(f"{unit['id']}  “{unit.get('subject')}” · {unit.get('weeks')} weeks · "
            f"student aged {unit.get('age')} · {unit.get('notebook')}")
        for week in migrate.rows(
            "SELECT week, approved, source, string::len(source.full_text) AS chars, "
            f"guide_note.content AS guide FROM curriculum_week WHERE unit = {unit['id']} "
            "ORDER BY week;"
        ):
            say(f"    week {week.get('week'):>2} · source {week.get('source')} "
                f"({week.get('chars') or 0:,} chars) · "
                f"{'approved' if week.get('approved') else 'not approved'} · "
                f"{len(disputed.found_in(week.get('guide') or ''))} disputed claims")
    for student in migrate.rows("SELECT id, age FROM student_profile;"):
        say(f"{student['id']}  aged {student.get('age')}")


# ==========================================================================
# §11 · The command line
# ==========================================================================


def _layout(args: argparse.Namespace, eval_set: EvalSet | None) -> Layout:
    return Layout(Path(args.out).expanduser() if args.out else default_out(eval_set))


def _eval_set(args: argparse.Namespace, needed: str) -> EvalSet | None:
    """The eval set: `needed` is "yes", "or-out" (an output folder will do) or "no"."""
    if args.eval_set:
        return load_eval_set(Path(args.eval_set))
    if needed == "yes":
        raise SystemExit("pass --eval-set")
    if needed == "or-out" and not args.out:
        raise SystemExit("pass --eval-set, or --out pointing at an evaluation folder")
    return None


def _tasks(values: list[str] | None) -> list[str] | None:
    if not values:
        return None
    stray = sorted(set(values) - set(TASKS))
    if stray:
        raise SystemExit(f"unknown tasks {', '.join(stray)}; tasks are {', '.join(sorted(TASKS))}")
    return values


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evaluate_models.py", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)

    def common(sub: argparse.ArgumentParser, eval_set: bool = True) -> None:
        if eval_set:
            sub.add_argument("--eval-set", help="YAML or JSON eval set, e.g. e-schooling/evaluation/template.yaml")
        sub.add_argument("--out", help="output folder; data/evaluation/<eval set name> by default")

    def task_filter(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--task", action="append", help="only this task (prompt stem); repeatable")

    sub = commands.add_parser("prepare", help="build and store the fixed inputs")
    common(sub)
    task_filter(sub)
    sub.add_argument("--refresh", action="store_true", help="rebuild inputs that already exist")

    sub = commands.add_parser("run", help="run every model on every input N times (resumable)")
    common(sub)
    task_filter(sub)
    sub.add_argument("--model", action="append", default=[], help="a model name or model:id; repeatable")
    sub.add_argument("--models-file", help="YAML or JSON list of models with labels and params")
    sub.add_argument("--tier", action="append", default=[], help="a tier (free, medium, pro) or override file to run as one candidate, with its per-prompt parameters; repeatable")
    sub.add_argument("--runs", type=int, help=f"repetitions (the eval set's, else {DEFAULT_REPETITIONS})")
    sub.add_argument("--tries", type=int, default=3, help="attempts per request on 429/502/503/504")
    sub.add_argument("--plan", action="store_true", help="only count what would run")
    sub.add_argument("--keep-loaded", action="store_true", help="do not unload models between candidates")
    sub.add_argument("--no-score", action="store_true", help="do not score at the end")
    sub.add_argument("--no-anchor", action="store_true", help="score without anchoring (no embeddings)")

    sub = commands.add_parser("score", help="measure every output into results.json")
    common(sub)
    task_filter(sub)
    sub.add_argument("--no-anchor", action="store_true", help="skip anchoring (no embedding model needed)")

    sub = commands.add_parser("speed", help="measure prefill and decode speed against Ollama (synthetic input)")
    common(sub)
    sub.add_argument("--model", action="append", default=[], help="an Ollama tag; repeatable")
    sub.add_argument("--tokens", type=int, default=12_000, help="size of the synthetic input")
    sub.add_argument("--repeats", type=int, default=2)
    sub.add_argument("--num-ctx", type=int, default=32768)
    sub.add_argument("--num-predict", type=int, default=256)
    sub.add_argument("--reasoning", choices=models.REASONING, help="Ollama think setting for the probe")

    sub = commands.add_parser("blind", help="write the anonymised bundle, rubric, score sheet and sealed key")
    common(sub)
    task_filter(sub)
    sub.add_argument("--runs", default="1", help="which runs to include, e.g. 1 or 1,2,3")
    sub.add_argument("--seed", type=int, help="shuffle seed (random and sealed by default)")
    sub.add_argument("--force", action="store_true", help="replace an existing bundle")

    sub = commands.add_parser("aggregate", help="join scores, key, metrics and speed into summary.md")
    common(sub)
    sub.add_argument("--scores", action="append", default=[], help="a filled score sheet; repeatable")
    sub.add_argument("--key", help="the sealed key; <out>/blind-key.sealed.json by default")

    commands.add_parser("inventory", help="list the ids an eval set can name (no names)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "inventory":
        inventory()
        return 0
    if args.command == "speed":
        eval_set = _eval_set(args, "no")
        speed_probe(args.model, _layout(args, eval_set), tokens=args.tokens,
                    repeats=args.repeats, num_ctx=args.num_ctx,
                    num_predict=args.num_predict, reasoning=args.reasoning)
        return 0

    eval_set = _eval_set(args, "yes" if args.command in ("prepare", "run") else "or-out")
    layout = _layout(args, eval_set)
    if args.command == "prepare":
        assert eval_set is not None
        prepared, failed = prepare(eval_set, layout, tasks=_tasks(args.task), refresh=args.refresh)
        print(f"{len(prepared)} inputs in {layout.root / 'inputs'}"
              + (f"; {len(failed)} item(s) failed" if failed else ""))
        return 1 if failed else 0
    if args.command == "run":
        assert eval_set is not None
        candidates = resolve_candidates(
            eval_set, args.model, Path(args.models_file) if args.models_file else None, args.tier
        )
        counts = run_all(eval_set, candidates, layout, runs=args.runs, tasks=_tasks(args.task),
                         tries=args.tries, only_plan=args.plan, keep_loaded=args.keep_loaded)
        if not args.plan and not args.no_score and (counts["ok"] or counts["skipped"]):
            score_all(layout, anchor=not args.no_anchor)
        return 0
    if args.command == "score":
        score_all(layout, anchor=not args.no_anchor, tasks=_tasks(args.task))
        return 0
    if args.command == "blind":
        wanted = tuple(int(r) for r in str(args.runs).split(",") if r.strip())
        blind_bundle(layout, tasks=_tasks(args.task), runs=wanted, seed=args.seed, force=args.force)
        return 0
    if args.command == "aggregate":
        aggregate(layout, [Path(p) for p in args.scores],
                  key_path=Path(args.key) if args.key else None)
        return 0
    return 2  # pragma: no cover - argparse requires a command


if __name__ == "__main__":
    sys.exit(main())
