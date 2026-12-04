"""When things happened, in the order they happened.

Document 17 asks for a timeline "for history", and it is the one format here
where the interesting failure is not vagueness but **confident precision**. A
model asked for a timeline will produce dates. Some of them will be right, some
will be off by a century, and nothing about the output distinguishes the two —
a wrong date reads exactly like a right one, and it is printed next to a child.

So the split is:

  * **the model may phrase; it may not date.** Every entry's date has to appear,
    literally, in the source it came from. Dates are exact strings — "2500 BCE"
    is there or it is not — so this is a comparison and not a judgement, and it
    is the whole guard.
  * **only dated passages are shown to it.** The model is handed the windows of
    the transcript that contain a date, not the transcript. It cannot write an
    entry about an undated passage because it never sees one.

An entry whose date is not in the source is dropped and counted. The count is
printed on the timeline itself: "3 entries left out because their date is not in
the material" is a fact about the run, and hiding it would make the remaining
ones look more complete than they are.

Nothing here draws a scale. Two thousand years and one decade on the same axis
puts every ancient entry in a single pixel, and a timeline nobody can read is
worse than a list. It is a list — in order, with the gap between entries said in
words where it is large.
"""

from __future__ import annotations

import html
import re

#: The date shapes a transcript actually uses. Measured against this
#: installation's sources rather than imagined: `2500 BCE`, `1400 CE`, `216 BC`,
#: `the 3rd century`, `the 1920s`.
DATE = re.compile(
    # The comma is in there because the docstring below promises "2,500 B.C."
    # works and, written without it, it did not. A comment that describes what
    # the code was meant to do is worse than no comment.
    r"\b(?P<year>\d{1,3}(?:,\d{3})*|\d{1,4})\s*(?P<era>BCE|BC|B\.C\.|AD|CE|A\.D\.)"
    r"|\bthe\s+(?P<c>\d{1,2})(?:st|nd|rd|th)\s+century(?:\s+(?P<cera>BCE|BC|AD|CE))?\b"
    r"|\bthe\s+(?P<decade>\d{4})s\b",
    re.IGNORECASE,
)

#: Position marks and the video header, which are ours and not the speaker's.
NOT_SPEECH = [
    (re.compile(r"^(?:Video|Document):.*$", re.MULTILINE), ""),
    (re.compile(r"\[(?:\d{1,2}:\d{2}(?::\d{2})?|p\.\s*\d{1,5})\]"), " "),
]

#: How much of the transcript around a date the model gets to see.
WINDOW = 500


def spoken(transcript: str) -> str:
    text = transcript or ""
    for pattern, instead in NOT_SPEECH:
        text = pattern.sub(instead, text)
    return text


def when(text: str) -> int | None:
    """A date as a year, negative before the common era. None if it is not one.

    Used only to put entries in order. A century becomes its midpoint, which is
    wrong by fifty years and right about which side of everything else it goes.
    """
    found = DATE.search(text or "")
    if not found:
        return None
    era = (found.group("era") or found.group("cera") or "").upper().replace(".", "")
    before = era in ("BC", "BCE")
    if found.group("year"):
        year = int(found.group("year").replace(",", ""))
        return -year if before else year
    if found.group("c"):
        # The 3rd century BCE runs 300-201 BCE; its middle is about 250.
        middle = int(found.group("c")) * 100 - 50
        return -middle if before else middle
    if found.group("decade"):
        return int(found.group("decade")) + 5
    return None


def normalised(text: str) -> str:
    """A date reduced to what has to match: the number and which side of zero.

    "2500 BCE", "2500 BC" and "2,500 B.C." are the same date said three ways, and
    a check that treated them as three would throw away entries that are right.
    What it must *not* do is treat 2500 BCE and 2500 CE as the same, which is why
    the era survives the reduction.
    """
    value = when(text)
    return "" if value is None else str(value)


def in_source(date: str, transcript: str) -> bool:
    """Whether the source actually says this date.

    The guard the whole format rests on. Literal, not fuzzy: a date is a short
    exact string, and "close enough" is how a century goes missing.
    """
    wanted = normalised(date)
    if not wanted:
        return False
    return any(
        normalised(m.group(0)) == wanted for m in DATE.finditer(spoken(transcript))
    )


def passages(transcript: str, window: int = WINDOW) -> list[str]:
    """The stretches of the source that contain a date, and only those.

    What the model is shown. It cannot write an entry about an undated passage
    because it is never given one.
    """
    text = spoken(transcript)
    out: list[str] = []
    last = -1
    for found in DATE.finditer(text):
        start = max(0, found.start() - window // 2)
        end = min(len(text), found.end() + window // 2)
        if start <= last:                       # overlapping windows join up
            out[-1] = " ".join((out[-1] + text[last:end]).split())
        else:
            out.append(" ".join(text[start:end].split()))
        last = end
    return out


def keep(entries: list[dict], sources: dict[str, str]) -> tuple[list[dict], list[dict]]:
    """The entries whose date the source really says, and the ones dropped.

    Both are returned. The count of the second goes on the timeline: hiding it
    would make what survived look more complete than it is.
    """
    kept, dropped = [], []
    for entry in entries:
        transcript = sources.get(str(entry.get("source") or ""), "")
        if entry.get("date") and entry.get("what") and in_source(entry["date"], transcript):
            kept.append({**entry, "year": when(entry["date"])})
        else:
            dropped.append(entry)
    kept.sort(key=lambda e: (e["year"] if e["year"] is not None else 0, e["date"]))
    return kept, dropped


def gap_between(earlier: int | None, later: int | None) -> str | None:
    """How long passed, in words, when it is long enough to be worth saying.

    A timeline with no scale hides the difference between a decade and a
    millennium. Saying it beats drawing it: on any axis that fits four thousand
    years, everything ancient lands in the same pixel.
    """
    if earlier is None or later is None:
        return None
    years = later - earlier
    if years < 100:
        return None
    if years >= 1000:
        return f"about {years // 1000:,} thousand years later"
    return f"about {years // 100 * 100} years later"


def draw(entries: list[dict], *, subject: str, dropped: int = 0) -> str:
    """The timeline as a page that prints. A list in order, not a scale."""
    rows = []
    previous: int | None = None
    for entry in entries:
        gap = gap_between(previous, entry.get("year"))
        if gap:
            rows.append(f"<li class='gap'>{html.escape(gap)}</li>")
        source = (
            f"<span class='src'>{html.escape(str(entry['title']))}</span>"
            if entry.get("title")
            else ""
        )
        rows.append(
            "<li class='entry'>"
            f"<span class='when'>{html.escape(str(entry['date']))}</span>"
            f"<span class='what'>{html.escape(str(entry['what']))}{source}</span>"
            "</li>"
        )
        previous = entry.get("year")

    # What the page does and does not vouch for. A printed timeline looks
    # authoritative, and this one is: every date on it is one the source says.
    # The words around the date are another matter — they carry whatever the
    # transcript got wrong, and this material calls Khufu "Curfew" and Cannae
    # "Canaan". Better said on the page than discovered by a child.
    footer = (
        "<p class='note small'>Every date here is one the material says; nothing "
        "is dated by the model. The wording follows the source, mis-hearings and "
        "all — check a name before it goes in a notebook.</p>"
        if entries
        else ""
    )
    note = ""
    if dropped:
        note = (
            f"<p class='note'>{dropped} entr{'y' if dropped == 1 else 'ies'} left "
            "out: the date was not in the material. Nothing here is dated by the "
            "model — every date below is one the source says.</p>"
        )
    if not entries:
        note += "<p class='note'>No dated events in this material.</p>"
    return _page(
        f"<header><h1>{html.escape(subject)}</h1>"
        f"<p class='who'>{len(entries)} dated events, in order</p></header>"
        f"{note}<ol class='line'>{''.join(rows)}</ol>{footer}"
    )


def _page(body: str) -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Timeline</title>
<style>
 :root {{ --ink:#2b2b2b; --forest:#1e4d3b; --leaf:#3a7059; --muted:#5a6b66;
          --line:#e3e0d8; --clay:#a2563c; }}
 * {{ box-sizing:border-box; }}
 body {{ font-family:-apple-system,system-ui,sans-serif; color:var(--ink);
         line-height:1.55; max-width:44rem; margin:0 auto; padding:2rem 1.5rem;
         background:#fff; }}
 h1 {{ font-family:ui-serif,Georgia,serif; color:var(--forest); font-size:1.5rem;
       margin:0; }}
 .who {{ color:var(--muted); margin:.25rem 0 0; font-size:.9rem; }}
 .note {{ color:var(--clay); font-size:.88rem; margin:1rem 0 0; max-width:34rem; }}
 .note.small {{ color:var(--muted); font-size:.8rem; margin-top:1.6rem;
                border-top:1px solid var(--line); padding-top:.8rem; }}
 .line {{ list-style:none; margin:1.6rem 0 0; padding:0 0 0 1.4rem;
          border-left:2px solid var(--line); }}
 .entry {{ position:relative; margin:0 0 1.1rem; display:flex; gap:1rem;
           align-items:baseline; }}
 .entry::before {{ content:""; position:absolute; left:-1.85rem; top:.55rem;
                   width:.55rem; height:.55rem; border-radius:50%;
                   background:var(--leaf); }}
 .when {{ font-family:ui-serif,Georgia,serif; color:var(--forest);
          white-space:nowrap; min-width:6.5rem; }}
 .what {{ flex:1; }}
 .src {{ display:block; color:var(--muted); font-size:.8rem; margin-top:.15rem; }}
 /* The gap is said, not drawn: on an axis that fits four thousand years every
    ancient entry lands in the same pixel. */
 .gap {{ color:var(--muted); font-size:.82rem; font-style:italic;
         margin:0 0 1.1rem -.2rem; }}
 @media print {{
   body {{ padding:0; max-width:none; font-size:10.5pt; }}
   .entry {{ break-inside:avoid; }}
 }}
</style></head><body>{body}</body></html>"""
