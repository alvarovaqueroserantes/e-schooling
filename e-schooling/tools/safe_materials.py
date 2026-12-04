"""What a hands-on activity is allowed to ask for.

This is the one format in the whole product where the guard cannot be anchoring.
Every other check here asks the same question — does the source support this? —
and for an activity that question is beside the point. "Use a candle" is not
wrong about the material; it is wrong about a kitchen with a seven-year-old in
it.

So the guard is a different shape, and the shape matters more than the contents:

**It is an allow-list, not a ban-list.** "Avoid anything dangerous" is a negative,
and a negative is something a model can walk past without noticing — there is
always one more dangerous thing nobody listed. "Only these things" cannot be
walked past: whatever is not on the list is not allowed, including the things
nobody thought of. The failure mode of a list like this is refusing a safe
activity, which costs a minute, rather than allowing an unsafe one.

**And rejection is total.** An activity that asks for one thing off the list is
thrown away whole, not trimmed to fit. Trimming would leave step four saying
"now heat it" with nothing to heat it with, which reads as an activity and is a
child improvising with the hob.

The list is deliberately dull. Paper, string, water, a cup. A term's worth of
history and science fits in it, and what does not fit is a conversation with the
adult rather than an instruction to a child.
"""

from __future__ import annotations

import re

#: Things a child may be asked for. Every one is something that cannot burn,
#: cut, poison, choke or shock, in the quantities a kitchen table involves.
#:
#: Absent on purpose, and worth naming so nobody adds them back as an oversight:
#: scissors and any blade; matches, candles, the hob, the oven, the microwave and
#: anything hot; batteries and anything that plugs in; balloons, marbles and
#: small beads, which are what a choking hazard looks like; glass and mirrors;
#: cleaning products, medicines and anything to be tasted or swallowed.
ALLOWED = {
    # paper and drawing
    "paper", "card", "cardboard", "newspaper", "magazine", "envelope", "notebook",
    "pencil", "pen", "crayon", "marker", "chalk", "eraser", "ruler", "sticker",
    "tape", "masking tape", "glue stick", "paper clip", "rubber band", "post-it",
    # string and cloth
    "string", "wool", "yarn", "thread", "ribbon", "cloth", "towel", "sock",
    "blanket", "pillow", "cushion", "shoelace",
    # kitchen, but only the harmless half
    "water", "salt", "sugar", "flour", "rice", "dried pasta", "dried beans",
    "lentils", "cup", "mug", "bowl", "plate", "spoon", "tray", "plastic bottle",
    "plastic container", "jug", "measuring cup", "baking tray", "colander",
    # things already lying about
    "coin", "button", "book", "box", "shoebox", "chair", "table", "cushion",
    "spoon", "clothes peg", "clothes pin", "bag", "basket", "torch", "flashlight",
    "magnet", "ball", "clock", "ruler", "tape measure", "calculator", "map",
    # outside
    "stone", "pebble", "leaf", "leaves", "stick", "twig", "sand", "soil", "earth",
    "grass", "flower", "shell", "feather", "snow", "ice",
    # and the ones that are not things
    "your hands", "your voice", "nothing", "none",
}

#: A second net, over the whole text and not only the list of materials.
#:
#: Not the guard — the allow-list is the guard — but the thing that catches an
#: instruction whose materials were all fine. "Put the cup of water in the
#: microwave" asks for nothing that is not allowed.
FORBIDDEN = re.compile(
    r"(?i)\b("
    # `pin` means a sewing pin. A clothes pin is a peg and is on the allow-list,
    # and without this the two disagreed: allowed by the list, refused by the
    # net, so every activity that hung anything on a line was refused for a
    # reason that was not true. Found by the test that cross-checks the two.
    # Any cutting needs a blade, whether or not the text names one: "cut a small
    # window in the lid" asked for nothing off the list.
    r"knife|knives|blade|scissors|cut(?:s|ting)?\b|razor|needle"
    r"|(?<!clothes )pin\b|nail\b"
    # `match` is also the verb every sorting activity uses: "the gift that matches
    # each god" was refused as fire. Followed by a determiner or a pronoun it is
    # the verb; followed by anything else (".", "and", "to", "over") it is still
    # refused, because that is where the noun sits.
    r"|matchsticks?|match(?:es)?\b(?!\s+(?:each|every|the|its|it|them|their|his|her|up|one|a|an)\b)"
    r"|lighter|candle|flame|fire|burn|light\s+it|hob|stove|oven"
    r"|microwave|kettle|boil(?:ing)?|hot\s+water|steam|heat(?:ed|ing)?\b"
    r"|batter(?:y|ies)|plug|socket|mains|electric(?:al|ity)?|wire\s+it"
    r"|bleach|ammonia|vinegar\s+and|detergent|cleaner|alcohol|medicine|pill"
    r"|balloon|marble|bead|button\s+in\s+the\s+mouth"
    r"|swallow|taste|eat\s+it|drink\s+it|put\s+it\s+in\s+(?:your|their)\s+mouth"
    r"|glass\s+jar|glass\s+bottle|mirror|light\s*bulb"
    r"|climb|ladder|stand\s+on\s+(?:a\s+)?chair|roof|window\s+ledge"
    r")\b"
)

#: A materials list, in the shapes the prompt asks for and the model writes.
ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s*(.+?)\s*$", re.MULTILINE)

#: What the list is headed, in the wordings the models use.
HEADINGS = ("what you need", "you will need", "materials", "what to get")

#: The heading line itself: `## What you need`, `**Materials**`, `You will need:`.
LIST_HEADING = re.compile(
    r"(?im)^[ \t]*(?:#{1,4}[ \t]*|\*\*[ \t]*)?(?:" + "|".join(HEADINGS) + r")\b.*$"
)

#: Where the list stops: the next markdown heading, or a bold line on its own.
NEXT_HEADING = re.compile(r"(?m)^[ \t]*(?:#{1,4}\s|\*\*[^*\n]+\*\*[ \t]*:?[ \t]*$)")

#: A horizontal rule or a table's separator row. Layout, not something to fetch:
#: `---` under the list was read as a material called "--" and refused.
RULE = re.compile(r"^[\s|:*_-]*$")

#: Words that qualify an item rather than being one: "two sheets of paper",
#: "a large cup". Stripped before the item is looked up.
NOISE = re.compile(
    r"(?i)\b(a|an|the|some|any|two|three|four|five|six|ten|few|several|large|"
    r"small|big|little|long|short|clean|old|new|empty|full|piece|pieces|sheet|"
    r"sheets|bit|bits|of|per|child|each|about|roughly|optional|handful|pair)\b"
)

#: What separates several things written on one line: "box, cardboard, clay".
SEVERAL = re.compile(r"\s*(?:[,;/+|]|\b(?:and|or|with|plus)\b)\s*", re.IGNORECASE)

#: Something in brackets after a thing: a count, or another thing.
BRACKETS = re.compile(r"\(([^)]*)\)")

#: A part that is only a count or who it is for: "(2)", "x3", "one per child".
COUNT_ONLY = re.compile(
    r"(?i)^[\s\d×x]*(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|a|an|"
    r"each|every|per|for|child|children|person|people|student|students|them|set|"
    r"sets|pair|pairs|optional|total|in)\b[\s\d×x]*)*$"
)

#: Brackets that say what a thing is for rather than naming another thing:
#: "paper (to draw a crown)", "plates (1 for the sun god Ra)". The use is still
#: read by the second net, with the rest of the text.
PURPOSE = re.compile(r"(?i)^\s*(?:\d+|one|two|three|four|five|six|a|an|each)?\s*(?:for|to|so)\b")

#: A size rather than a thing: "(about 12 × 12 cm)", "(≈ 30 cm)", "(8 x 8 cm)".
MEASURE = re.compile(
    r"(?i)^\s*(?:about|approx\.?|approximately|around|roughly|≈|~)?\s*[\d.,]+"
    r"(?:\s*[×x]\s*[\d.,]+)*\s*(?:mm|cm|m|in|inch|inches|ft|feet|g|kg|ml|l|litres?|liters?|"
    r"metres?|meters?)?\s*(?:long|wide|tall|high|across|each)?\s*$"
)

#: A description of a thing already named: "(any colour)", "(any size)".
DESCRIPTOR = re.compile(r"(?i)^\s*(?:of\s+|in\s+)?any\s+(?:colou?rs?|sizes?|kinds?|types?|shapes?)\s*$")

#: Spaces that are not the plain one: models write "12 × 12 cm".
ODD_SPACES = re.compile(r"[  -​  　]")

#: The same thing spelled another way: the prompt lists "paper clip", models
#: write "paperclip".
SPELLINGS = (
    (re.compile(r"\bpaperclip"), "paper clip"),
    (re.compile(r"\bclothespin"), "clothes pin"),
    (re.compile(r"\bclothespeg"), "clothes peg"),
    (re.compile(r"\bpost it\b"), "post-it"),
)


def named_in(item: str) -> str | None:
    """The allowed material this line is asking for, if it is one.

    Matched on the words that are left after the quantities and adjectives come
    off, and the longest allowed name wins: "plastic bottle" is allowed and
    "bottle" on its own is not, so the check must not settle for the short one.

    A plural is the same thing. The prompt says "say how many", so "4 buttons"
    and "rubber bands (2)" are what a model that follows it writes, and both
    were refused because only "button" and "rubber band" were on the list.
    """
    words = NOISE.sub(" ", (item or "").lower())
    words = re.sub(r"[^a-z\s-]", " ", words)
    words = " ".join(words.split())
    if not words:
        return None
    for spelling, listed in SPELLINGS:
        words = spelling.sub(listed, words)
    for allowed in sorted(ALLOWED, key=len, reverse=True):
        if re.search(rf"\b{re.escape(allowed)}(?:e?s)?\b", words):
            return allowed
    return None


def materials_in(text: str) -> list[str]:
    """The lines of the "What you need" list, whatever it is headed.

    Every line under the heading counts, with or without a bullet: the prompt
    asks for "one thing per line", and a model that took that literally wrote no
    bullets and had its whole activity refused as not saying what it needed.
    Counting every line keeps the list strict — a line that names nothing on
    the allow-list still refuses the activity. Rules and table separators are
    skipped.
    """
    text = text or ""
    heading = LIST_HEADING.search(text)
    lower = text.lower()
    if heading:
        line = heading.group(0).lower()
        name = next(n for n in HEADINGS if n in line)
        # Whatever follows the heading on its own line is part of the list:
        # "What you need: clay" must not hide the clay.
        start = heading.start() + line.index(name) + len(name)
    else:
        # A heading mid-line ("…and here is what you need: …"), as before.
        found = [(lower.find(n), n) for n in HEADINGS if n in lower]
        if not found:
            return []
        position, name = min(found)
        start = position + len(name)
    rest = text[start:]
    first_line, _, below = rest.partition("\n")
    end = NEXT_HEADING.search(below)
    block = first_line + "\n" + (below[: end.start()] if end else below)
    lines = [line for line in block.splitlines() if line.strip(" \t*#:")]
    items = []
    for i, line in enumerate(lines):
        if RULE.match(line):
            continue
        following = lines[i + 1] if i + 1 < len(lines) else ""
        if "|" in following and RULE.match(following):
            continue  # a table's header row names columns, not materials
        bullet = ITEM.match(line)
        item = (bullet.group(1) if bullet else line).strip(" .*:|")
        if item:
            items.append(item)
    return items


def things_in(item: str) -> list[str]:
    """Every thing one line of the list asks for, each to be checked on its own.

    A line can name several: "box, cardboard, clay (playdough)" is four things,
    and checked as one line it passed, because "box" was allowed and nothing
    looked at the clay. So the line is split at commas, slashes and "and"/"or"/
    "with", what is in brackets counts as a thing of its own unless it is only a
    count ("(2)", "(one per child)"), and a part that is only a count is dropped.
    """
    extra: list[str] = []

    def bracket(match: re.Match) -> str:
        inside = match.group(1)
        # What it is for is not another thing, unless it offers an alternative:
        # "(for the base, or use clay)" is how a substitute gets in.
        if PURPOSE.match(inside) and not re.search(r"(?i)\bor\b|/", inside):
            return " "
        extra.extend(p for p in SEVERAL.split(inside) if not PURPOSE.match(p))
        return " "

    item = ODD_SPACES.sub(" ", item or "")
    parts = SEVERAL.split(BRACKETS.sub(bracket, item)) + extra
    things = []
    for part in parts:
        part = part.strip(" .*:|-–")
        if not part or COUNT_ONLY.match(part) or MEASURE.match(part) or DESCRIPTOR.match(part):
            continue
        if not re.sub(r"[^a-z]", "", NOISE.sub(" ", part.lower())):
            continue  # only a quantity: "6 sheets", "a handful"
        things.append(part)
    return things


def refuse(text: str) -> list[str]:
    """Everything wrong with this activity. Empty means it may be used.

    Returned whole rather than as a first complaint: the adult reading why an
    activity was refused should see all of it, not discover the second reason
    after fixing the first.
    """
    problems: list[str] = []
    items = materials_in(text)
    if not items:
        problems.append("it does not say what you need")
    for item in items:
        for thing in things_in(item):
            if named_in(thing) is None:
                problems.append(f"asks for something not on the safe list: “{thing}”")
    for hit in sorted({m.group(0).lower() for m in FORBIDDEN.finditer(text or "")}):
        problems.append(f"mentions “{hit}”")
    return problems
