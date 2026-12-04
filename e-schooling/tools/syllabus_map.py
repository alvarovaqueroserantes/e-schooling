"""The shape of a course on one page.

The question a family asks that nothing here answered is "what are we actually
covering, and how does it hang together?". The syllabus screen answers it as a
list, which is the one shape that hides structure: eight rows look the same
whether they are two units of four or eight unrelated weeks.

Everything this draws already exists. Units and their central idea, which weeks
build on which, what is approved — all of it is in the database as of phase 4,
and none of it was ever shown together. So this is a drawing problem and not a
model one: **nothing here calls anything.** It cannot invent, because it has
nowhere to invent from.

SVG and not Mermaid, which document 17 offered as the alternative. Three reasons,
in order of weight:

  * the frontend never receives something it has to interpret (ADR 002), and a
    Mermaid string is exactly that — it would need a renderer in the browser, and
    a renderer is a parser;
  * it prints. A good number of these families work on paper, and an SVG goes to
    a printer with nothing in between;
  * no new dependency, on a laptop already sharing its GPU between a 16 GB model
    and the embeddings.

Every piece of text drawn here was written by a model into a database field.
`safe()` is what stands between that and the page, and it is the one thing in
this file worth being careful about.
"""

from __future__ import annotations

import textwrap

#: Paper, ink and the two greens, matching the product. Written here rather than
#: passed in: the map is printed as often as it is looked at, and a colour that
#: depends on the reader's theme prints differently every time.
PAPER = "#fbfaf7"
INK = "#2b2b2b"
FOREST = "#1e4d3b"
LEAF = "#3a7059"
MUTED = "#5a6b66"
LINE = "#e3e0d8"
TINT = "#edf3f0"
CLAY = "#a2563c"

WIDTH = 820
MARGIN = 40
BAND = 26            # the unit's coloured spine down the left
ROW = 74             # one week
GAP = 18             # between units
WRAP = 62            # characters of objective per line


def safe(text: object) -> str:
    """Text into XML, with nothing left that could stop being text.

    Everything drawn here — objectives, unit titles, the subject's own name —
    was written by a model into a database field and is dropped into markup.
    This is the only thing between the two. It escapes the five and not just the
    three that element content strictly needs: the same strings are used inside
    attributes, and remembering which a given call site is would be a thing to
    get wrong later.
    """
    return (
        str(text if text is not None else "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def lines_of(text: str, width: int = WRAP, most: int = 2) -> list[str]:
    """An objective wrapped to fit, cut at a word rather than through one.

    Cut at all, because a map whose boxes grow to fit the longest objective is
    not a map. The full text is on the syllabus screen, which is a click away and
    is where somebody reads rather than glances.
    """
    wrapped = textwrap.wrap(str(text or ""), width=width) or [""]
    if len(wrapped) <= most:
        return wrapped
    kept = wrapped[:most]
    kept[-1] = kept[-1][: width - 1].rstrip() + "…"
    return kept


def draw(name: str, weeks: list[dict], units: list[dict] | None = None) -> str:
    """The whole course as one SVG.

    `weeks` are the syllabus rows as the BFF already shapes them: `number`,
    `objective`, `approved`, `builds_on`, and `unit` when there is one. `units`
    are the blocks, in order. A syllabus made before units existed passes none
    and comes out as the flat sequence it is — which is most of them.
    """
    units = units or []
    ordered = sorted(weeks, key=lambda w: int(w.get("number") or 0))
    by_unit: dict[int | None, list[dict]] = {}
    for week in ordered:
        unit = week.get("unit")
        by_unit.setdefault(unit.get("position") if unit else None, []).append(week)

    # Units in order, then whatever no unit claimed. A week nobody grouped is
    # still a week of the course, and dropping it would make the map lie by
    # omission — which is worse than the list it replaces, because a list cannot
    # hide a row and a picture can.
    sections: list[tuple[dict | None, list[dict]]] = [
        (unit, by_unit[unit["position"]])
        for unit in sorted(units, key=lambda u: u.get("position") or 0)
        if by_unit.get(unit["position"])
    ]
    if by_unit.get(None):
        sections.append((None, by_unit[None]))

    parts: list[str] = []
    spines: list[str] = []
    where: dict[int, float] = {}     # week number → the y of its middle
    y = MARGIN + 54

    for unit, inside in sections:
        top = y
        if unit:
            parts.append(
                f'<text x="{MARGIN + BAND + 14}" y="{y}" class="unit">'
                f'{safe(unit.get("position"))}. {safe(unit.get("title"))}</text>'
            )
            y += 20
            if unit.get("idea"):
                for line in lines_of(unit["idea"], width=76, most=2):
                    parts.append(
                        f'<text x="{MARGIN + BAND + 14}" y="{y}" class="idea">'
                        f"{safe(line)}</text>"
                    )
                    y += 15
            y += 10

        for week in inside:
            number = int(week.get("number") or 0)
            where[number] = y + ROW / 2 - 12
            parts.append(_week_box(week, y))
            y += ROW
        # The unit's spine, held back until here because only now is its height
        # known, and drawn under everything else.
        if unit:
            spines.append(
                f'<rect x="{MARGIN}" y="{top - 16}" width="{BAND}" '
                f'height="{y - top + 6}" rx="6" class="spine"/>'
            )
        y += GAP

    height = y + MARGIN
    legend = (
        f'<text x="{MARGIN}" y="{MARGIN + 22}" class="title">{safe(name)}</text>'
        f'<text x="{MARGIN}" y="{MARGIN + 42}" class="idea">'
        f"{len(ordered)} weeks · {sum(1 for w in ordered if w.get('approved'))} approved"
        f"{f' · {len(units)} units' if units else ''}</text>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
        f'width="{WIDTH}" height="{height}" role="img" '
        f'aria-label="{safe(name)}, {len(ordered)} weeks">'
        f"{_style()}"
        f'<rect width="{WIDTH}" height="{height}" fill="{PAPER}"/>'
        f"{legend}{''.join(spines)}{''.join(parts)}{_arcs(ordered, where)}</svg>"
    )


def _week_box(week: dict, y: float) -> str:
    number = int(week.get("number") or 0)
    left = MARGIN + BAND + 14
    width = WIDTH - left - MARGIN - 34     # room for the dependency gutter
    state = "done" if week.get("approved") else "pending"
    out = [
        f'<rect x="{left}" y="{y - 16}" width="{width}" height="{ROW - 14}" '
        f'rx="8" class="week {state}"/>',
        f'<text x="{left + 14}" y="{y + 6}" class="number">{number}</text>',
    ]
    at = y
    for line in lines_of(week.get("objective") or ""):
        out.append(
            f'<text x="{left + 44}" y="{at}" class="objective">{safe(line)}</text>'
        )
        at += 16
    if not week.get("approved"):
        # In words and not only in colour: anyone who cannot tell tint from
        # white has to be able to read which is which.
        out.append(
            f'<text x="{left + width - 12}" y="{y}" class="mark">not approved</text>'
        )
    return "".join(out)


def _arcs(weeks: list[dict], where: dict[int, float]) -> str:
    """What builds on what, as arcs down the right-hand gutter.

    Only where both ends are on the page. A dependency on a week that is not in
    this syllabus is not drawn, because a line going nowhere reads as a mistake
    in the course rather than in the data.
    """
    out = []
    x = WIDTH - MARGIN - 16
    for week in weeks:
        number = int(week.get("number") or 0)
        for earlier in week.get("builds_on") or []:
            if int(earlier) not in where or number not in where:
                continue
            top, bottom = where[int(earlier)], where[number]
            bend = x + 12 + min(26, abs(bottom - top) / 6)
            out.append(
                f'<path d="M {x} {top} C {bend} {top}, {bend} {bottom}, '
                f'{x} {bottom}" class="arc"/>'
            )
            out.append(f'<circle cx="{x}" cy="{bottom}" r="2.5" class="arcend"/>')
    return "".join(out)


def _style() -> str:
    return (
        "<style>"
        f"text{{font-family:ui-serif,Georgia,'Times New Roman',serif;fill:{INK}}}"
        f".title{{font-size:22px;fill:{FOREST}}}"
        f".unit{{font-size:16px;fill:{FOREST}}}"
        f".idea{{font-size:12px;fill:{MUTED};font-family:-apple-system,system-ui,sans-serif}}"
        f".objective{{font-size:12.5px;font-family:-apple-system,system-ui,sans-serif}}"
        f".number{{font-size:17px;fill:{LEAF};text-anchor:start}}"
        f".mark{{font-size:10px;fill:{CLAY};text-anchor:end;"
        "font-family:-apple-system,system-ui,sans-serif}"
        f".week{{fill:#ffffff;stroke:{LINE}}}"
        f".week.done{{fill:{TINT};stroke:{LINE}}}"
        f".spine{{fill:{LEAF};opacity:.18}}"
        f".arc{{fill:none;stroke:{LEAF};stroke-width:1.2;opacity:.55}}"
        f".arcend{{fill:{LEAF};opacity:.7}}"
        "</style>"
    )
