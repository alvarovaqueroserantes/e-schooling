"""Whisper's repetition loops, cut before they become a source.

Whisper has one failure that everybody who uses it meets sooner or later. At a
silence, under music or at the very end of a recording it starts saying one
phrase again and again, and because each thirty-second window is decoded with
the text of the one before as its prompt, the loop feeds itself and can run for
minutes.

Measured on 14 September 2026 rather than supposed: 48 of the 117 sources in the
DEV database carried one. "So white faces, right?" about 250 times at the end of
a 57,309-character transcript, "objective is the first world of" about 185
times, and runs of "consciousness", "thank you" and "yes". Roughly a fifth of all
the source text was loop. It is not harmless padding: the generators read a
20,000-character excerpt, the chunks are embedded and searched, and the blind
reviewers of a model comparison flagged it in the inputs.

**What counts as a loop.** A phrase of one to twelve words said back to back,
inside one segment or across consecutive ones, at least:

  * **four times** when the phrase has three words or more. People say a thing
    twice for emphasis and three times for rhythm ("no, no, no"; the rule of
    three). A phrase that long said a fourth time in a row is past any figure of
    speech, and it is exactly the shape of a loop;
  * **ten times** when it has one or two. Short ones run longer on purpose:
    laughter, the "doo doo doo doo doo doo" of a nursery song, a clock's "tick
    tock", counting by adding "five plus five plus five". None of those reaches
    ten, and the loops that matter run to dozens or hundreds of copies.

A loop keeps its first two copies, so the text still shows that something was
said more than once, and loses the rest. Everything that is not part of a loop
comes back exactly as it was. A run shorter than the threshold is left alone: it
wastes a few dozen characters, which is not worth the risk of cutting speech.

**On the segments, before they become text.** A segment that keeps a single word
keeps its own start, so every mark written from it afterwards is still the second
it was said at. `collapse_text()` does the same after the fact, for the sources
already stored, reading past the position marks between the blocks.

**Linear.** Each phrase length is one pass over the words, so a 60,000-character
transcript is twelve passes over some ten thousand words.
"""

from __future__ import annotations

import re
import sys
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import marks  # noqa: E402

#: The longest phrase looked for, in words. The loops measured here were one to
#: six words long; twelve leaves room without looking for whole paragraphs.
LONGEST = 12

#: Copies of a looped phrase that stay.
KEEP = 2

#: Back-to-back copies that make a loop, for a phrase of three words or more.
PHRASE_REPEATS = 4

#: The same for a phrase of one or two words, which speech repeats more often.
WORD_REPEATS = 10

#: How much of a phrase a report quotes.
QUOTED = 40

TOKEN = re.compile(r"\S+")


@dataclass
class Loop:
    """One phrase said again and again, as it was found."""

    #: The first copy, as it was written.
    phrase: str
    #: How many copies came back to back.
    copies: int
    #: The phrase as it is compared, word by word.
    keys: tuple[str, ...] = ()
    #: The position mark it starts under, when there is one.
    at: str = ""


@dataclass
class Collapsed:
    """What a collapse took out, so whoever called it can say so."""

    loops: list[Loop] = field(default_factory=list)
    #: Characters taken out.
    characters: int = 0
    #: Whole segments, or whole blocks of a stored text, taken out.
    segments: int = 0

    @property
    def changed(self) -> bool:
        return bool(self.characters or self.segments)

    @property
    def top(self) -> Loop | None:
        """The loop that cost the most text."""
        return max(
            self.loops,
            key=lambda loop: (loop.copies - KEEP) * len(loop.phrase),
            default=None,
        )

    def describe(self) -> str:
        """What was cut, in one line of a progress report."""
        if not self.changed:
            return "no repetition loops"
        count = len(self.loops)
        what = "a repetition loop" if count == 1 else f"{count} repetition loops"
        top = self.top
        said = f': "{quoted(top.phrase)}" said {top.copies} times' if top else ""
        return f"cut {self.characters:,} characters of {what}{said}"


@dataclass(frozen=True, slots=True)
class _Word:
    #: The segment, or the block of a stored text, the word is in.
    piece: int
    start: int
    end: int
    key: str


def repeats_needed(words: int) -> int:
    """How many copies in a row make a loop of a phrase this many words long."""
    return WORD_REPEATS if words <= 2 else PHRASE_REPEATS


def key(token: str) -> str:
    """A word as it is compared, without case or punctuation.

    `Right?`, `right` and `RIGHT!` are the same word said again. A symbol on its
    own, like a music note, is kept as itself; punctuation on its own, like a
    dash between two copies, is not a word and comes back empty.
    """
    text = unicodedata.normalize("NFKC", token).casefold()
    letters = "".join(c for c in text if c.isalnum())
    if letters:
        return letters
    return "".join(c for c in text if not unicodedata.category(c).startswith("P"))


def quoted(phrase: str, limit: int = QUOTED) -> str:
    """A phrase short enough for one line of a report."""
    flat = " ".join(phrase.split())
    return flat if len(flat) <= limit else flat[: limit - 1].rstrip() + "…"


def _words_in(text: str, piece: int, start: int = 0, end: int | None = None) -> list[_Word]:
    found = []
    for match in TOKEN.finditer(text, start, len(text) if end is None else end):
        word = key(match.group())
        if word:
            found.append(_Word(piece, match.start(), match.end(), word))
    return found


def _period(phrase: Sequence) -> int:
    """The length of the shortest phrase this one is made of, said whole."""
    size = len(phrase)
    for shorter in range(1, size):
        if size % shorter == 0 and all(
            phrase[i] == phrase[i + shorter] for i in range(size - shorter)
        ):
            return shorter
    return size


def _loops(keys: list[str]) -> list[tuple[int, int, int]]:
    """Every loop in a run of words, as (first word, phrase length, copies).

    For each length, one pass: a stretch where every word equals the word that
    many places further on is that phrase said back to back. A phrase that is
    itself a shorter one said twice ("thank you thank you") is left to the pass
    for the shorter one, so it is judged by that length's threshold and not
    slipped past it by being counted in pairs.
    """
    ids: dict[str, int] = {}
    seq = [ids.setdefault(k, len(ids)) for k in keys]
    total = len(seq)
    found = []
    for size in range(1, LONGEST + 1):
        needed = repeats_needed(size)
        if total < size * needed:
            continue
        at = 0
        last = total - size
        while at < last:
            if seq[at] != seq[at + size]:
                at += 1
                continue
            first = at
            while at < last and seq[at] == seq[at + size]:
                at += 1
            copies = (at - first + size) // size
            if copies >= needed and _period(seq[first : first + size]) == size:
                found.append((first, size, copies))
    return found


def _find(words: list[_Word]) -> tuple[bytearray, list[tuple[int, int, int]]]:
    """Which words go, and the loops they belong to.

    Only whole copies past the ones kept: a stretch that ends halfway through
    its phrase keeps that half, because it may just as well be the next sentence
    starting with the same word.
    """
    loops = _loops([w.key for w in words])
    gone = bytearray(len(words))
    for first, size, copies in loops:
        begin, end = first + KEEP * size, first + copies * size
        gone[begin:end] = b"\x01" * (end - begin)
    return gone, loops


def _members(words: list[_Word]) -> dict[int, list[int]]:
    """The words of each piece, as positions in `words`."""
    out: dict[int, list[int]] = {}
    for at, word in enumerate(words):
        out.setdefault(word.piece, []).append(at)
    return out


def _cuts(words: list[_Word], members: list[int], gone: bytearray) -> list[tuple[int, int]]:
    """Where to cut inside a piece that loses some of its words, but not all.

    A run of lost words takes the space after it when a kept word follows, and
    the space before it when it reaches the end — so the words that stay keep
    one space between them, and the piece keeps whatever it ended with.
    """
    cuts = []
    at = 0
    while at < len(members):
        if not gone[members[at]]:
            at += 1
            continue
        first = at
        while at < len(members) and gone[members[at]]:
            at += 1
        if at < len(members):
            cuts.append((words[members[first]].start, words[members[at]].start))
        else:
            cuts.append((words[members[first - 1]].end, words[members[at - 1]].end))
    return cuts


def _apply(text: str, cuts: list[tuple[int, int]]) -> str:
    out = []
    at = 0
    for start, end in sorted(cuts):
        if end <= at:
            continue
        if start > at:
            out.append(text[at:start])
        at = end
    out.append(text[at:])
    return "".join(out)


def _found(
    words: list[_Word], loops: list[tuple[int, int, int]], text_of, at_of
) -> list[Loop]:
    return [
        Loop(
            phrase=" ".join(text_of(w)[w.start : w.end] for w in words[first : first + size]),
            copies=copies,
            keys=tuple(w.key for w in words[first : first + size]),
            at=at_of(words[first].piece),
        )
        for first, size, copies in loops
    ]


def collapse_segments(segments: list[dict]) -> tuple[list[dict], Collapsed]:
    """The segments without their repetition loops, and what was taken out.

    Each segment is `{start, text}`, the shape all three transcription paths and
    the YouTube captions arrive in; anything else on it is kept. A segment that
    loses some of its words keeps its start, and one that loses all of them is
    dropped — so the segments that remain still say the second they were said
    at.

    Two passes. The first drops whole segments that repeat the one before them
    word for word, which is how a loop of a long sentence looks and which the
    word pass, looking for phrases of up to twelve words, would not see. The
    second finds phrases said back to back, inside a segment or across several.
    """
    report = Collapsed()
    texts = [str(segment.get("text") or "") for segment in segments]
    words_of = [_words_in(text, piece) for piece, text in enumerate(texts)]
    phrases = [tuple(w.key for w in words) for words in words_of]

    def at_of(piece: int) -> str:
        try:
            return marks.of_time(int(float(segments[piece].get("start") or 0)))
        except (TypeError, ValueError):
            return ""

    dropped: set[int] = set()
    at = 0
    while at < len(segments):
        end = at + 1
        while end < len(segments) and phrases[at] and phrases[end] == phrases[at]:
            end += 1
        phrase = phrases[at]
        if phrase and end - at > KEEP:
            period = _period(phrase)
            copies = (end - at) * (len(phrase) // period)
            if copies >= repeats_needed(period):
                dropped.update(range(at + KEEP, end))
                shortest = words_of[at][:period]
                report.loops.append(
                    Loop(
                        phrase=" ".join(texts[at][w.start : w.end] for w in shortest),
                        copies=copies,
                        keys=phrase[:period],
                        at=at_of(at),
                    )
                )
        at = end

    staying = [piece for piece in range(len(segments)) if piece not in dropped]
    words = [word for piece in staying for word in words_of[piece]]
    gone, loops = _find(words)
    report.loops += _found(words, loops, lambda w: texts[w.piece], at_of)
    members = _members(words)

    out = []
    for piece in staying:
        mine = members.get(piece, [])
        lost = sum(gone[m] for m in mine)
        if not lost:
            out.append(segments[piece])
        elif lost < len(mine):
            out.append({**segments[piece], "text": _apply(texts[piece], _cuts(words, mine, gone))})

    report.segments = len(segments) - len(out)
    report.characters = sum(len(t) for t in texts) - sum(
        len(str(s.get("text") or "")) for s in out
    )
    return out, report


def _separator_start(text: str, at: int) -> int:
    """Where the whitespace right before `at` begins."""
    while at > 0 and text[at - 1].isspace():
        at -= 1
    return at


def _text_words(text: str) -> tuple[list[_Word], list[re.Match[str]]]:
    """A stored text's words, piece by piece, and the marks between the pieces.

    Piece 0 is whatever comes before the first mark; piece k is the block after
    the k-th mark. The origin line is not read at all: it is an address, and it
    is never part of a loop.
    """
    first_line = text.split("\n", 1)[0]
    begin = len(first_line) if marks.ORIGIN.match(first_line.strip()) else 0
    found = list(marks.MARK.finditer(text, begin))
    starts = [begin] + [m.end() for m in found]
    ends = [m.start() for m in found] + [len(text)]
    words: list[_Word] = []
    for piece, (lo, hi) in enumerate(zip(starts, ends)):
        words += _words_in(text, piece, lo, hi)
    return words, found


def collapse_text(text: str) -> tuple[str, Collapsed]:
    """A stored source without its repetition loops: `collapse_segments`, after the fact.

    For the sources already in the database, whose segments are long gone: they
    were grouped into blocks of about 500 characters, each under its mark. The
    marks are read past rather than compared — a loop does not stop because a
    mark was written in the middle of it — and a block left with nothing in it
    goes together with its mark, since a mark over nothing points at nothing.
    A block where the loop ends keeps its own mark over the words that follow,
    so they are still cited at the minute they were said.

    Everything that is not part of a loop comes back byte for byte: the origin
    line, the other blocks and the spacing between them.
    """
    report = Collapsed()
    words, found = _text_words(text)
    gone, loops = _find(words)
    if not loops:
        return text, report
    report.loops = _found(
        words, loops, lambda w: text, lambda piece: found[piece - 1].group() if piece else ""
    )

    cuts: list[tuple[int, int]] = []
    for piece, mine in _members(words).items():
        lost = sum(gone[m] for m in mine)
        if not lost:
            continue
        if lost < len(mine):
            cuts += _cuts(words, mine, gone)
            continue
        report.segments += 1
        if piece == 0:
            cuts.append((words[mine[0]].start, words[mine[-1]].end))
            continue
        begin = _separator_start(text, found[piece - 1].start())
        if piece < len(found):
            cuts.append((begin, _separator_start(text, found[piece].start())))
        else:
            cuts.append((begin, words[mine[-1]].end))

    cleaned = _apply(text, cuts)
    report.characters = len(text) - len(cleaned)
    return cleaned, report


def nothing_but(text: str, loops: list[Loop]) -> bool:
    """Whether every word of a text is a copy of one of these loops.

    A chunk cut from the middle of a loop is exactly that: the same phrase again,
    perhaps starting halfway through it, and nothing else. It has no words of
    its own to keep, only junk to embed.
    """
    keys = [w.key for w in _text_words(text)[0]]
    if not keys:
        return False
    for loop in loops:
        size = len(loop.keys)
        for shift in range(size):
            if all(k == loop.keys[(shift + i) % size] for i, k in enumerate(keys)):
                return True
    return False
