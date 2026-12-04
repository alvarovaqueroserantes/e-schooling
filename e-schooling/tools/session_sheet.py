"""The sheet you take to the table.

The teaching guide already contains everything needed to run the session. What it
also contains is the part that makes it a document and not a sheet: the key
ideas, each with its reliability tag and its citation with the minute. That
apparatus is the reason the guide can be trusted, and it is exactly what you do
not want in your hand while a nine-year-old waits.

So this is not a new document, it is the same one with the reading matter taken
out — the objective, the steps with their times, the words, the questions and the
warnings, on one page, printable, with no screen.

**It calls nothing.** Like the course map, everything it prints was already
written. What it does instead is read a model's prose, which is this project's
one reliably fragile move, so the whole design is about failing loudly:

  * sections are found by **name and never by number**. The numbering is not
    reliable — one stored guide numbers a section 4 twice — and a sheet built on
    the count would silently print the wrong section under the right heading.
  * a section that is not found is **said**, not left blank. A blank on a sheet
    reads as "there was nothing to say", which is a different claim from "this
    could not be read" and the wrong one.

There is a third place that has to know what the guide's sections are called:
`app.py`, which strips the adult-only ones from the child's page. They are kept
apart deliberately — that one is a safety guard where a miss leaks the answers to
a child, and this one is a convenience where a miss prints a line saying so — but
if the prompt renames a section, this file is the one that will say so first.
"""

from __future__ import annotations

import html
import re

#: A heading in the shapes the model writes them: `## Vocabulary`,
#: `**5. Vocabulary**`, `5) Vocabulary`. The number is captured and thrown away.
HEADING = re.compile(
    r"^\s*(?:#{1,4}\s*|\*\*\s*)?(?:\d{1,2}[.)]\s*)?([A-Za-zÁÉÍÓÚÜÑáéíóúüñ][^*#\n]{2,60}?)"  # english-guard: allow
    r"\s*\**\s*$"
)

#: What to put on the sheet, in the order it is used at the table, and the names
#: each section goes by. Spanish stays for the material generated before the
#: product turned English-native, which is still in the database.
WANTED: list[tuple[str, str, tuple[str, ...]]] = [
    ("objective", "Objective", ("learning objective", "objective", "objetivo")),  # english-guard: allow
    ("sequence", "Lesson plan", ("session sequence", "secuencia de la sesi")),  # english-guard: allow
    ("vocabulary", "Key words", ("vocabulary", "vocabulario")),  # english-guard: allow
    ("questions", "Questions to discuss", ("questions", "preguntas")),  # english-guard: allow
    ("warnings", "Things to watch for", ("warnings", "advertencias")),  # english-guard: allow
]

#: The verification apparatus: reliability tags and citations. They are why the
#: guide can be trusted and they are not what you hold while a child waits.
APPARATUS = re.compile(
    r"\[(?:VERIFIED|DISPUTED[^\]]*|UNSUPPORTED[^\]]*"
    r"|VERIFICABLE|DISCUTIDO[^\]]*|SIN RESPALDO[^\]]*)\]"
)


def sections(guide: str) -> dict[str, str]:
    """The guide split by its headings, keyed by the heading's own words."""
    found: dict[str, list[str]] = {}
    current: str | None = None
    for line in (guide or "").split("\n"):
        match = HEADING.match(line)
        # A heading is a short line on its own. A sentence that happens to fit
        # the shape is not one, which is why the body has to be empty of it.
        if match and (line.strip().startswith(("#", "**")) or line.strip().endswith("**")):
            current = match.group(1).strip().lower()
            found[current] = []
            continue
        if current is not None:
            found[current].append(line)
    return {name: "\n".join(body).strip() for name, body in found.items()}


def pick(found: dict[str, str], names: tuple[str, ...]) -> str | None:
    """The first section whose heading starts with one of these names."""
    for name in names:
        for heading, body in found.items():
            if heading.startswith(name):
                return body or ""
    return None


def clean(text: str) -> str:
    """The apparatus out, the content in. Blockquotes are the evidence, not it."""
    kept = [
        APPARATUS.sub("", line).rstrip()
        for line in text.split("\n")
        if not line.lstrip().startswith(">")
    ]
    while kept and not kept[-1].strip():
        kept.pop()
    return "\n".join(kept)


def as_html(text: str) -> str:
    """Enough Markdown for a sheet, and no more.

    Escaped first and always. Everything here was written by a model, and the
    reason this converts by hand rather than reaching for a library is the same
    one `app.py` gives: what comes in has a known shape, and nothing a model
    writes may become markup.
    """
    out: list[str] = []
    rows: list[str] = []
    items: list[str] = []

    def flush() -> None:
        if items:
            out.append("<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
            items.clear()
        if rows:
            out.append("<table>" + "".join(rows) + "</table>")
            rows.clear()

    for raw in text.split("\n"):
        line = html.escape(raw.strip())
        if not line:
            flush()
            continue
        # `**bold**` and `*italic*`, after escaping, so a model cannot open a tag.
        line = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", line)
        line = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", line)
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue          # the rule under a table header
            tag = "th" if not rows else "td"
            rows.append("<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in cells) + "</tr>")
            continue
        if re.match(r"^[-*]\s+", line) or re.match(r"^\d+[.)]\s+", line):
            items.append(re.sub(r"^(?:[-*]|\d+[.)])\s+", "", line))
            continue
        flush()
        out.append(f"<p>{line}</p>")
    flush()
    return "".join(out)


def build(guide: str, *, subject: str, week: int, child: str,
          material: str | None = None) -> tuple[str, list[str]]:
    """The sheet, and the list of what could not be found in the guide.

    Both are returned. The caller prints the second on the sheet itself, because
    a gap the reader cannot see is a gap they will discover at the table.
    """
    found = sections(guide)
    missing: list[str] = []
    blocks: list[str] = []
    for key, heading, names in WANTED:
        body = pick(found, names)
        if body is None:
            # Warnings are the one section a guide legitimately comes without:
            # a source with nothing disputable in it has nothing to warn about.
            if key != "warnings":
                missing.append(heading)
            continue
        body = clean(body)
        if not body.strip():
            continue
        blocks.append(f"<section><h2>{html.escape(heading)}</h2>{as_html(body)}</section>")

    head = (
        f"<header><h1>{html.escape(subject)} — week {int(week)}</h1>"
        f"<p class='who'>{html.escape(child)}"
        + (f" · {html.escape(material)}" if material else "")
        + "</p></header>"
    )
    warn = (
        "<p class='missing'>Not found in the guide: "
        + html.escape(", ".join(missing))
        + ". Open the guide on screen for those.</p>"
        if missing
        else ""
    )
    return f"{_page(head + warn + ''.join(blocks))}", missing


def _page(body: str) -> str:
    """One page, printed. No external anything, for the same reason as the child
    view: loading a font from a CDN would tell a third party about the lesson."""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Session sheet</title>
<style>
 :root {{ --ink:#2b2b2b; --forest:#1e4d3b; --muted:#5a6b66; --line:#e3e0d8;
          --tint:#edf3f0; --clay:#a2563c; }}
 * {{ box-sizing:border-box; }}
 body {{ font-family:-apple-system,system-ui,sans-serif; color:var(--ink);
         line-height:1.55; max-width:44rem; margin:0 auto; padding:2rem 1.5rem;
         background:#fff; }}
 h1,h2 {{ font-family:ui-serif,Georgia,serif; color:var(--forest);
          line-height:1.2; }}
 h1 {{ font-size:1.5rem; margin:0; }}
 h2 {{ font-size:1.05rem; margin:1.6rem 0 .4rem; }}
 .who {{ color:var(--muted); margin:.2rem 0 0; font-size:.9rem; }}
 header {{ border-bottom:1px solid var(--line); padding-bottom:.8rem; }}
 p {{ margin:.4rem 0; }}
 ul {{ margin:.4rem 0; padding-left:1.2rem; }}
 li {{ margin:.25rem 0; }}
 table {{ border-collapse:collapse; width:100%; margin:.5rem 0; font-size:.92rem; }}
 th,td {{ border:1px solid var(--line); padding:.4rem .55rem; text-align:left;
          vertical-align:top; }}
 th {{ background:var(--tint); }}
 .missing {{ color:var(--clay); font-size:.9rem; }}
 /* The whole point is the paper. No shadows, no tint that eats a cartridge. */
 @media print {{
   body {{ padding:0; max-width:none; font-size:10.5pt; }}
   th {{ background:none; }}
   h2 {{ margin-top:1rem; }}
   section {{ break-inside:avoid; }}
 }}
</style></head><body>{body}</body></html>"""
