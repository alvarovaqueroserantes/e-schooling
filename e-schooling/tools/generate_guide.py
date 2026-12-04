"""Generates a teaching guide adapted to one particular student.

This is the hook phase 3 asks for: the phase 2 Transformation stops having a
fixed age written into the prompt and starts receiving the student's profile.

The profile cannot go in the Transformation's prompt, because that text is fixed
and shared: there would be one copy per child. It goes in the input text, ahead
of the transcript, and `POST /api/transformations/execute` processes it with the
project's own model provisioning. Zero changes to the core.

The student's name is NEVER included. Document 05 asks to minimise the child's
data reaching an AI provider, and adapting a guide needs the age and the
description, not the name.

Usage:
    generate_guide.py --source source:xxx --student student_profile:xxx
    generate_guide.py --unit curriculum_unit:xxx --source source:xxx
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import models  # noqa: E402
import onclient  # noqa: E402
from anchor_citations import anchor, get  # noqa: E402
from migrate import rows  # noqa: E402


def fetch_one(query: str) -> dict:
    found_items = rows(query)
    if not found_items:
        raise SystemExit(f"not found: {query}")
    return found_items[0]


def session_minutes(age: int) -> int:
    """How long a session can honestly be at this age.

    The guide prompt used to say "no more than 45 minutes for this age" for every
    age there is, which is a lesson written for a twelve-year-old and handed to a
    six-year-old. The bands are the ones home educators actually work to: short
    lessons early, and length earned rather than assumed.

    Stated as a number in the profile instead of left for the model to infer,
    because inferring it is exactly the kind of quiet judgement that comes out
    differently every run.
    """
    if age <= 8:
        return 20
    if age <= 11:
        return 30
    return 45


#: The only fields of a child's row a model is ever shown, and the sentence
#: each one becomes. **An allow-list, not a ban-list**, for the reason ADR 018
#: gives about materials: there is always one more thing nobody thought to ban.
#:
#: What this buys is a direction of failure. Before, the fields were named one
#: by one in the body of the function, so the question “does the model see the
#: new column?” was answered by whoever wrote the column. Now a column added to
#: `student_profile` next month — `notes`, `diagnosis`, `legal_name` — is
#: **invisible until somebody adds it here on purpose**. Silence, not leakage.
#:
#: `name` is absent and always has been. `access_token` is absent and must
#: stay absent: it is the child's unauthenticated key to their whole view.
#:
#: Open question, deliberately left as it is rather than changed quietly:
#: `description` and `interests` are the adult's free-text characterisation of
#: one specific child (“reads fluently, gets lost with the abstract”). Under a
#: strict reading of "the child does not leave" they identify; under a
#: practical one, the whole point of adapting the material depends on them.
#: Today they are sent, which is what this code has always done. Whichever way
#: that question is settled, it is settled here, in one tuple.
SENT: tuple[tuple[str, str], ...] = (
    ("age", "Age: {}"),
    ("language", "Language the guide must be written in: {}"),
    ("description", "What they are like as a student: {}"),
    ("interests", "They are interested in: {}"),
)


def profile_block(profile: dict, subject: str | None, weeks: int | None) -> str:
    """The profile as the model sees it. Without a name, on purpose.

    Built by walking `SENT` rather than by naming fields here, so that what
    reaches a model is a declared list somebody has to edit, not whatever
    happens to be on the row.
    """
    lines = ["STUDENT PROFILE"]
    for field, shape in SENT:
        value = profile.get(field)
        if field == "language":
            value = value or "en-US"
        if value in (None, "", [], {}):
            continue
        if isinstance(value, (list, tuple)):
            value = ", ".join(str(v) for v in value)
        lines.append(shape.format(value))
        if field == "age":
            lines.append(
                f"Session length: no more than {session_minutes(profile['age'])} minutes"
            )
    # Not from the child's row: the subject and the unit's length are the
    # adult's plan, so they are arguments rather than fields.
    if subject:
        lines.append(f"Subject: {subject}")
    if weeks:
        lines.append(f"The whole unit runs {weeks} weeks")
    return "\n".join(lines)


def guide_input(profile: dict, subject: str | None, transcript: str) -> str:
    """What a single-source guide sends: the profile, then the whole transcript.

    Without the unit's length: that is the sequencer's business, and in a
    single-session guide it makes the model generate a whole course plan.

    A function of its own so a comparison between models sends exactly this.
    """
    return f"{profile_block(profile, subject, None)}\n\n---\nTRANSCRIPT\n\n{transcript}"


def execute(transformation_id: str, text: str, tries: int = 3,
            report=None, expects_evidence: bool = False) -> str:
    """Runs a transformation. A thin wrapper over `models.generate()`.

    Kept as a name because nine files import it, and moving nine call sites to
    prove a point is nine chances to get one wrong. What it used to hold — the
    GPU check, the window refusal, the retry — now lives in `models.py`, where
    the question path can reach it too. That path had none of the three.

    The history below is kept because it is why each of those guards exists,
    and a guard whose reason is lost is a guard somebody deletes.

    ---

    **It refuses an input that will not fit the model's window.** Ollama does
    not error on one — it drops the front of the prompt and answers anyway, and
    the front is where the instructions are. What comes back is a plausible
    text in an invented format with no reliability tags, so nothing can be
    anchored and the guide arrives with no citations at all. It failed exactly
    that way for days while `Modelfile.eschooling` sat there declaring a
    window that esperanto overrode on every request.

    Refusing is the same rule as everywhere else in this project: a
    transformation that cannot verify its result abstains rather than
    continuing. The difference is that here it can be known *in advance*, which
    is better than discovering it from a guide that quotes nothing.

    **And it makes sure the model is on the GPU before asking.** That fault has
    turned up three times in a single working session and never announces
    itself: the model falls back to the CPU, everything takes about eight times
    longer or answers 502, and from outside it just looks like a slow platform.
    Measured, restarting Ollama costs thirteen seconds and puts it back at 100%.

    Ollama restarts itself now and then and comes back degraded; the API then
    answers 502. Without a retry, a transient failure halfway through a batch
    takes the remaining generations with it. It has happened several times, so it
    waits and tries again instead of giving up.

    `report` is the task's progress channel, and passing it does two things that
    turned out to be the same thing. It puts "the provider is down, waiting 20
    seconds" on the screen, where before a minute of silence looked identical to
    a hung task — and it makes the wait a **cancellation checkpoint**, because
    stopping a task is cooperative and happens at a report.

    Without it, asking to stop during a retry means waiting out the whole
    sequence. Measured: a real stop sat at "stopping" for over five minutes
    because the provider had gone down and nothing in here was reporting.
    """
    return models.generate(
        transformation_id, text,
        tries=tries, report=report, expects_evidence=expects_evidence,
    )


def save_note(notebook_id: str, title: str, content: str) -> str:
    return onclient.post(
        "/api/notes",
        {
            "title": title,
            "content": content,
            "note_type": "ai",
            "notebook_id": notebook_id,
        },
        timeout=120,
    )["id"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--student", help="student_profile:xxx")
    ap.add_argument("--unit", help="curriculum_unit:xxx; student and subject come from here")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if not args.student and not args.unit:
        ap.error("pass --student or --unit")

    subject = None
    if args.unit:
        unit = fetch_one(f"SELECT * FROM {args.unit};")
        subject = unit.get("subject")
        student_id = str(unit["student_profile"])
    else:
        student_id = args.student
    profile = fetch_one(f"SELECT * FROM {student_id};")

    source = get(f"/api/sources/{args.source}")
    transcript = source.get("full_text") or ""
    if not transcript:
        raise SystemExit("the source has no text")

    transformation = next(
        t for t in get("/api/transformations") if t["name"] == "Teaching guide"
    )

    text = guide_input(profile, subject, transcript)
    print(f"generating for a student aged {profile['age']} on “{source['title'][:44]}”...")
    started = time.time()
    output = execute(transformation["id"], text, expects_evidence=True)
    if not output:
        raise SystemExit("the transformation returned nothing")

    anchored, stats = anchor(output, transcript)
    print(
        f"  {time.time() - started:.0f}s | ideas {stats['ideas']} | "
        f"anchored {stats['anchored']} | unsupported {stats['unsupported']}"
    )

    if args.dry_run:
        # Whole, not the first screenful: a dry run exists to be read, and the
        # part worth checking — the session sequence — is halfway down.
        print("\n" + anchored)
        return 0

    notebooks = source.get("notebooks") or []
    notebook_id = notebooks[0]["id"] if isinstance(notebooks[0], dict) else notebooks[0]
    note_id = save_note(
        notebook_id,
        f"Teaching guide (age {profile['age']}) — {source['title'][:52]}",
        anchored,
    )
    print(f"  saved as a note: {note_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
