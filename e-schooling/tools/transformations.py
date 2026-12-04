"""Installs eSchooling's own transformations into the database.

It exists because until now they lived **only in the database**, created by hand.
That meant two bad things: a fresh install had no way of getting them, and the
prompts — the most expensive artefact in the whole project, five versions before
the teaching guide stopped inventing its citations — were not versioned anywhere.

Now they live in `e-schooling/prompts/*.md`, with their metadata header, and this
syncs them. It is idempotent: if a transformation with that name already exists
it is updated, and if not it is created.

Usage:
    uv run python e-schooling/tools/transformations.py
    uv run python e-schooling/tools/transformations.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import model_choice  # noqa: E402
import onclient  # noqa: E402

PROMPTS = model_choice.PROMPTS

# The transformations were renamed to English when the product became
# English-native. Without this, a sync against an install that already has them
# would create six new ones and leave the six old ones sitting there: the code
# looks them up by name, so it would find the new ones while the stale ones kept
# showing up in the inherited panel, sharing a purpose and drifting apart.
#
# Matching by old name is only needed once. After the rename the new name is
# found directly and this map never fires again.
RENAMED_FROM = {
    "Search terms": "Consulta de busqueda",
    "Educational story": "Cuento educativo",
    "Teaching guide": "Guia docente",
    "Levelled quiz": "Quiz nivelado",
    "Grounded answer": "Respuesta con fuentes",
    "Curriculum sequencer": "Secuenciador de curriculo",
}


def models_by_name() -> dict[str, str]:
    """The registered models, from name to id.

    Each install generates its own id, so the prompt file carries the name —
    `gemma4:26b-a4b-it-qat` — and it is resolved here. Storing the id in the
    repository would only work on this machine. Which name applies on this
    machine, header or local override, is `model_choice.py`'s answer.
    """
    listing = onclient.get("/api/models")
    registered = listing if isinstance(listing, list) else listing.get("models", [])
    return {m["name"]: str(m["id"]) for m in registered if m.get("name")}


def read_prompt(path: Path) -> dict:
    """A prompt file: header between `---` and the body underneath."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise SystemExit(f"{path.name}: the header between --- is missing")
    _, header, body = text.split("---\n", 2)

    data = {}
    for line in header.strip().split("\n"):
        key, _, value = line.partition(":")
        data[key.strip()] = json.loads(value.strip())

    missing = {"name", "title", "description"} - set(data)
    if missing:
        raise SystemExit(f"{path.name}: fields missing from the header: {sorted(missing)}")

    data["prompt"] = body.strip()
    if not data["prompt"]:
        raise SystemExit(f"{path.name}: the prompt is empty")
    return data


def sync(dry_run: bool = False) -> int:
    files = sorted(PROMPTS.glob("*.md"))
    if not files:
        raise SystemExit(f"no prompts in {PROMPTS}")

    # Resolved before the API is touched, so a broken override file stops the
    # sync before anything has been written.
    chosen = model_choice.choices(PROMPTS)
    existing = {t["name"]: t for t in onclient.get("/api/transformations")}
    registered = models_by_name()
    created_count = updated_count = unchanged_count = 0

    for path in files:
        data = read_prompt(path)
        # The header is only the committed default; the model that is installed
        # is the one `model_choice` resolves for this machine.
        data.pop("model", None)
        choice = chosen[path.stem]
        if choice.model:
            if choice.model not in registered:
                # It is not installed halfway: a transformation tuned for one
                # particular model, running on another, gives worse results in
                # silence. It is exactly the failure that costs days to find.
                print(
                    f"  SKIPPED    {data['name']}: it asks for the “{choice.model}” model "
                    f"({choice.source}) and it is not registered. Register it in the "
                    "technical panel and run this again."
                )
                continue
            data["model_id"] = registered[choice.model]
        current = existing.get(data["name"])
        if not current:
            old_name = RENAMED_FROM.get(data["name"])
            current = existing.get(old_name) if old_name else None
        if dry_run:
            state = "exists" if current else "missing"
            print(f"  {state:8} {data['name']:30} {path.name}")
            continue

        if not current:
            onclient.post("/api/transformations", data)
            created_count += 1
            print(f"  created      {data['name']}")
            continue

        # It only writes if something changed: that way the command can always
        # be run without dirtying the modification dates.
        changed = {
            k: v for k, v in data.items() if (current.get(k) or "") != (v or "")
        }
        if not changed:
            unchanged_count += 1
            continue
        onclient.put(f"/api/transformations/{current['id']}", {**current, **data})
        updated_count += 1
        print(f"  updated {data['name']} ({', '.join(sorted(changed))})")

    if not dry_run:
        print(f"\ncreated {created_count} · updated {updated_count} · unchanged {unchanged_count}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="only says what it would do")
    args = ap.parse_args()
    return sync(dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
