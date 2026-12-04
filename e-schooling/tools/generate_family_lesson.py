"""One sitting, several children, one material.

The ADR 006 machinery already lets two siblings share a notebook — the same
channel, the same books — but as two separate subjects, each with its own
syllabus sequenced against its own child. That is right for what it does, and it
is not what a family does with a content subject: they sit everyone down around
the same thing and change what they expect back.

So this is cheaper than it sounds, and the reason is the whole point of ADR 006:
the material is already shared. What is missing is one guide that holds several
children at once, and a way to record the sitting for all of them.

Two things are done here and nowhere else, both because getting them wrong is
quiet:

  * **the children go in as letters.** A, B, C, with their age and description
    and never their names. It is the same rule `profile_block()` already keeps
    for a single child (document 05), and with several of them there is a second
    reason: two nine-year-old sisters would be indistinguishable by age alone,
    and the adult has to be able to tell which block is which.
  * **the youngest sets the length of the shared part.** `session_minutes()`
    already knows what each age can sit through; the shared stretch takes the
    smallest of them, and it goes in as a number rather than as an instruction to
    work it out.

Usage:
    generate_family_lesson.py --source source:xxx --students a,b --dry-run
"""

from __future__ import annotations

import argparse
import re
import string
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from anchor_citations import anchor, get  # noqa: E402
from generate_guide import execute, fetch_one, save_note, session_minutes  # noqa: E402
from progress import Reporter, print_progress  # noqa: E402

#: How the children are labelled for the model, and back again for the adult.
LETTERS = string.ascii_uppercase

#: A time or a page the model wrote from memory.
#:
#: The prompt forbids these and the model writes them anyway, now and then. They
#: are not caught and rewritten — a wrong one cannot be repaired — they are
#: counted and said out loud, which is the same move the syllabus makes with a
#: plan that parses and says little. The rule the whole project rests on is that
#: the model never cites; a mark here is that rule slipping, and the adult who
#: goes to 4:12 and finds nothing there stops trusting the marks that are right.
LOOSE_MARK = re.compile(
    r"(?<![\w:])\d{1,2}:\d{2}(?::\d{2})?(?![\w:])|\bp(?:age|\.)\s*\d{1,4}\b",
    re.IGNORECASE,
)


def labelled(profiles: list[dict]) -> list[tuple[str, dict]]:
    """The children as A, B, C — youngest first.

    Youngest first because that is the order they leave the table in, and the
    guide is read in the order the session happens.
    """
    return list(zip(LETTERS, sorted(profiles, key=lambda p: p.get("age") or 0)))


def family_block(profiles: list[dict], objective: str | None) -> str:
    """The profiles as the model sees them. No names, on purpose."""
    together = min((p.get("age") or 0) for p in profiles)
    lines = [
        "THE CHILDREN IN THIS SESSION",
        f"There are {len(profiles)} of them, aged "
        f"{', '.join(str(p.get('age')) for p in sorted(profiles, key=lambda p: p.get('age') or 0))}.",
        "",
        f"The shared part must not run over {session_minutes(together)} minutes, "
        f"which is what the youngest of them can sit through.",
        "",
    ]
    for letter, profile in labelled(profiles):
        lines.append(f"STUDENT {letter} — age {profile.get('age')}")
        if profile.get("description"):
            lines.append(f"  What they are like as a student: {profile['description']}")
        if profile.get("interests"):
            lines.append(f"  Interested in: {', '.join(profile['interests'])}")
        lines.append(
            f"  On their own they can work for "
            f"{session_minutes(profile.get('age') or 0)} minutes."
        )
    if objective:
        lines += ["", f"Objective for this session: {objective}"]
    return "\n".join(lines)


def lesson_input(profiles: list[dict], objective: str | None, transcript: str) -> str:
    """What a family lesson sends: the lettered children, then the transcript.

    A function of its own so a comparison between models sends exactly this.
    """
    return f"{family_block(profiles, objective)}\n\n---\nTRANSCRIPT\n\n{transcript}"


def with_names(text: str, profiles: list[dict]) -> str:
    """Puts the children's names back, now the model is done with them.

    The letters exist so no name reaches a model. They are no use to the adult
    reading it, who has to know which block is whose — and with two children the
    same age, the age alone does not say.
    """
    for letter, profile in labelled(profiles):
        name = str(profile.get("name") or "")
        if not name:
            continue
        # Only a letter standing alone as a heading, not any capital that starts
        # one: “## A Day at the Museum” is a heading, not child A. Hence the
        # lookahead for what the prompt asks to follow it with.
        heading = re.compile(
            rf"(?m)^(\s*(?:#{{1,4}}\s*|\*\*\s*)){letter}(?=\s*[(\u2014\u2013:*-]|\s*$)"
        )
        # A function and not a template: a name is data, and `\g` in a
        # replacement string is not.
        def named(match: re.Match[str], person: str = name) -> str:
            return match.group(1) + person

        text = heading.sub(named, text)
        for prose in (f"Student {letter}", f"STUDENT {letter}",
                      f"Child {letter}", f"child {letter}"):
            text = text.replace(prose, name)
    return text


def generate(source_id: str, student_ids: list[str], objective: str | None = None,
             dry_run: bool = False, report: Reporter | None = None) -> dict:
    """Writes the shared guide. It records nothing: that is the adult's action."""
    say = report or print_progress
    if len(student_ids) < 2:
        raise SystemExit("a family lesson needs at least two children")

    profiles = [fetch_one(f"SELECT * FROM {s};") for s in student_ids]
    source = get(f"/api/sources/{source_id}")
    transcript = source.get("full_text") or ""
    if not transcript:
        raise SystemExit("the source has no text")

    transformation = next(
        t for t in get("/api/transformations") if t["name"] == "Family lesson"
    )
    ages = ", ".join(str(p.get("age")) for p in sorted(profiles, key=lambda p: p.get("age") or 0))
    say(f"one sitting for {len(profiles)} children (aged {ages})", 0, 2)

    text = lesson_input(profiles, objective, transcript)
    started = time.time()
    output = execute(transformation["id"], text, report=say)
    if not output:
        raise SystemExit("the transformation returned nothing")

    anchored, stats = anchor(output, transcript)
    say(
        f"  {time.time() - started:.0f}s | ideas {stats['ideas']} | "
        f"anchored {stats['anchored']} | unsupported {stats['unsupported']}",
        1, 2,
    )
    guide = with_names(anchored, profiles)
    invented = LOOSE_MARK.findall(guide)
    if invented:
        say(
            f"  note: {len(invented)} timestamp(s) the model wrote from memory "
            f"and nothing checked — {', '.join(sorted(set(invented))[:4])}",
            1, 2,
        )

    if dry_run:
        say("\n" + guide)
        return {"note_of": None, "children": len(profiles)}

    notebooks = source.get("notebooks") or []
    if not notebooks:
        raise SystemExit("the source belongs to no notebook")
    notebook_id = notebooks[0]["id"] if isinstance(notebooks[0], dict) else notebooks[0]
    note_id = save_note(
        notebook_id,
        f"Family lesson — {source['title'][:52]}",
        guide,
    )
    say(f"  saved as a note: {note_id}", 2, 2)
    return {"note_of": note_id, "children": len(profiles)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--students", required=True, help="student_profile:a,student_profile:b")
    ap.add_argument("--objective")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    students = [s.strip() for s in args.students.split(",") if s.strip()]
    generate(args.source, students, args.objective, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
