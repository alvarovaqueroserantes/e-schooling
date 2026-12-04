"""The repetition loops already stored, taken out of the transcripts and their chunks.

`repetition.py` cuts Whisper's loops before a transcript becomes a source. This is
for the transcripts that became sources before it existed: 48 of the 117 sources
in the DEV database on 14 September 2026, roughly a fifth of all the source text.

Rewriting a source cannot be undone except by restoring a backup, and the whole
tool is built around that:

  * **by default it only says.** Each affected transcript, its size before and
    after, and the phrase that loops — never the text itself. Nothing changes
    without `--apply`.
  * **it will not apply without a backup that has been restored**, made in the
    last day. `backup.py` makes one and restores it to check it in the same
    command, so the price is about half a minute.
  * **only transcripts**: sources whose origin line says `Video:` or
    `Recording:`. A document that repeats itself does so because its author
    wrote it that way, not because a decoder got stuck.
  * **the chunks first, the text last.** The search chunks of a source get the
    same cut, are embedded again the way `reindex.py` embeds — the same loop,
    batches and refusals — and the ones that were nothing but loop are deleted.
    Only then is `full_text` rewritten. If anything fails halfway, the text
    still has its loop, so running the tool again finds that source and
    finishes it.
  * **idempotent**: a clean text has nothing left to cut, so a second `--apply`
    finds nothing and writes nothing.

Usage:
    uv run python e-schooling/tools/clean_transcripts.py
    uv run python e-schooling/tools/clean_transcripts.py --apply
    uv run python e-schooling/tools/clean_transcripts.py --apply --source source:abc
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import backup  # noqa: E402
import marks  # noqa: E402
import reindex  # noqa: E402
import repetition  # noqa: E402
from migrate import record_id, rows, sql  # noqa: E402

#: The origins a transcript is stored under.
TRANSCRIPTS = {"video", "recording"}

#: How old the latest checked backup may be. A day, and not the month
#: `doctor.py` allows: a restore throws away everything done since the backup
#: was made, so the one to fall back on has to be recent.
BACKUP_HOURS = 24

BACKUP_COMMAND = "uv run python e-schooling/tools/backup.py"
APPLY_COMMAND = "uv run python e-schooling/tools/clean_transcripts.py --apply"


@dataclass
class Finding:
    """One transcript with loops, and the text it would become."""

    source: str
    before: int
    text: str
    collapsed: repetition.Collapsed

    @property
    def after(self) -> int:
        return len(self.text)


def backup_problem(where: Path, now: datetime | None = None) -> str | None:
    """Why a rewrite must not run yet, or `None` when there is a backup to go back to.

    The test `doctor.py` applies to the latest backup — it has to have been
    restored once, or it is only a big file — on a much shorter clock.
    """
    latest = backup.latest(where)
    if not latest:
        return f"there is no backup in {where}"
    manifest = json.loads((latest / "manifest.json").read_text())
    made = str(manifest.get("made") or "")
    if not manifest.get("checked"):
        return f"the latest backup ({made[:16].replace('T', ' ')}) has not been checked"
    try:
        age = (now or datetime.now(timezone.utc)) - datetime.fromisoformat(made)
    except (TypeError, ValueError):
        return "the latest backup does not say when it was made"
    if age > timedelta(hours=BACKUP_HOURS):
        return f"the latest backup is {age.total_seconds() / 3600:.0f} hours old"
    return None


def load(only: str | None = None) -> list[dict]:
    """The sources to look at, with their text: all of them, or just one."""
    if only:
        return rows(f"SELECT id, full_text FROM {record_id(only)};")
    return rows("SELECT id, full_text FROM source;")


def survey(sources: list[dict]) -> tuple[list[Finding], dict]:
    """Which transcripts have loops, and what each would lose. Writes nothing."""
    found: list[Finding] = []
    counts = {"transcripts": 0, "others": 0, "characters": 0}
    for source in sources:
        text = source.get("full_text") or ""
        if (marks.origin(text) or {}).get("kind") not in TRANSCRIPTS:
            counts["others"] += 1
            continue
        counts["transcripts"] += 1
        counts["characters"] += len(text)
        cleaned, collapsed = repetition.collapse_text(text)
        if collapsed.changed:
            found.append(Finding(str(source["id"]), len(text), cleaned, collapsed))
    return found, counts


def plan_chunks(
    chunks: list[dict], collapsed: repetition.Collapsed
) -> tuple[list[dict], list[str]]:
    """Which chunks of a source to rewrite, with their new text, and which to delete.

    A chunk is a slice of the text, so it gets the cut the text gets. A chunk
    that is nothing but copies of one of the source's loops has nothing left
    worth finding, and goes. A chunk the cut does not reach is not touched at
    all, vector included.
    """
    rewrite: list[dict] = []
    drop: list[str] = []
    for chunk in chunks:
        content = chunk.get("content") or ""
        if repetition.nothing_but(content, collapsed.loops):
            drop.append(str(chunk["id"]))
            continue
        cleaned, cut = repetition.collapse_text(content)
        if cut.changed:
            rewrite.append({"id": str(chunk["id"]), "content": cleaned})
    return rewrite, drop


def clean(finding: Finding) -> dict:
    """Rewrites one transcript: its chunks first, its text last."""
    source = record_id(finding.source)
    chunks = rows(f"SELECT id, content FROM source_embedding WHERE source = {source};")
    rewrite, drop = plan_chunks(chunks, finding.collapsed)
    # Every identifier checked before the first write, so a bad one stops the
    # source untouched rather than half done.
    for chunk_id in [c["id"] for c in rewrite] + drop:
        record_id(chunk_id)
    if rewrite:
        reindex.re_embed(rewrite, lambda *a, **k: None, with_content=True)
    for chunk_id in drop:
        sql(f"DELETE {chunk_id};")
    sql(f'UPDATE {source} SET full_text = "{reindex.escaped(finding.text)}";')
    return {"rewritten": len(rewrite), "dropped": len(drop)}


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Cut Whisper repetition loops out of the transcripts already stored."
    )
    ap.add_argument("--apply", action="store_true",
                    help="rewrite the affected transcripts (without it, only report)")
    ap.add_argument("--source", help="only this source, for example source:abc123")
    ap.add_argument("--backups", help=f"where backup.py keeps its backups (default {backup.BACKUPS})")
    args = ap.parse_args(argv)

    if args.source:
        try:
            if not record_id(args.source).startswith("source:"):
                raise ValueError(f"not a source: {args.source[:60]!r}")
        except ValueError as e:
            print(e)
            return 1

    if args.apply:
        problem = backup_problem(Path(args.backups) if args.backups else backup.BACKUPS)
        if problem:
            print(f"Refusing to rewrite anything: {problem}.")
            print("A rewritten transcript can only be put back by restoring a backup, so this")
            print(f"needs one made in the last {BACKUP_HOURS} hours and restored once to check it:")
            print(f"  {BACKUP_COMMAND}")
            return 1

    found, counts = survey(load(args.source))
    for finding in found:
        top = finding.collapsed.top
        phrase = f'"{repetition.quoted(top.phrase)}" x{top.copies}' if top else ""
        print(
            f"  {finding.source:32} {finding.before:>9,} -> {finding.after:>9,} chars "
            f"{finding.after - finding.before:>+9,}  {phrase}"
        )

    lost = sum(f.before - f.after for f in found)
    share = f" ({lost / counts['characters']:.1%})" if counts["characters"] else ""
    print(
        f"\n{len(found)} of {_plural(counts['transcripts'], 'transcript', 'transcripts')} "
        f"with repetition loops: {lost:,} of {counts['characters']:,} characters{share}."
    )
    if counts["others"] == 1:
        print("1 other source is not a transcript and was left alone.")
    elif counts["others"]:
        print(f"{counts['others']} other sources are not transcripts and were left alone.")

    if not found:
        return 0
    if not args.apply:
        print("\nNothing was changed. To rewrite them, make a checked backup and apply:")
        print(f"  {BACKUP_COMMAND}")
        print(f"  {APPLY_COMMAND}")
        return 0

    print()
    for number, finding in enumerate(found, 1):
        done = clean(finding)
        print(
            f"  [{number}/{len(found)}] {finding.source}: {finding.before:,} -> "
            f"{finding.after:,} chars, {_plural(done['rewritten'], 'chunk', 'chunks')} "
            f"embedded again, {done['dropped']} deleted"
        )

    # Checked against the database, not against what this run believes it did.
    left, _ = survey(load(args.source))
    widths = reindex.widths()
    if left:
        print(f"\nWARNING: {_plural(len(left), 'transcript still has', 'transcripts still have')} "
              "loops. Run it again.")
    if len(widths) > 1:
        print(f"\nWARNING: the index mixes {', '.join(f'{n} at {w}' for w, n in sorted(widths.items()))}; "
              "search is broken until it is one width: uv run python e-schooling/tools/reindex.py")
    if left or len(widths) > 1:
        return 1
    print(f"\nDone: {_plural(len(found), 'transcript', 'transcripts')} rewritten, "
          "none left with loops, the index one width.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
