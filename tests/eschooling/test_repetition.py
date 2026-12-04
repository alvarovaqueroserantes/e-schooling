"""Whisper's repetition loops, and the speech that has to survive the cut.

Measured on 14 September 2026: 48 of the 117 sources in the DEV database carried
a loop — "So white faces, right?" about 250 times at the end of a transcript,
"objective is the first world of" about 185 times, runs of "consciousness",
"thank you" and "yes" — and roughly a fifth of all the source text was loop.

The cut can do harm in two ways, and both are tested here: leaving the junk in,
and taking speech out. The second is the worse one because it is silent — a
transcript where "no, no, no" quietly became "no, no" looks perfectly plausible —
so the list of things that must come back untouched is as long as the list of
loops.
"""

import re
import sys
import time

import ingest_youtube
import marks
import pytest
import readers
import repetition
import transcribe
from repetition import collapse_segments, collapse_text

#: Ordinary speech, none of it repeated back to back.
SPEECH = [
    "Today we are going to look at how a city was built in the middle of a lake.",
    "The builders drove wooden stakes into the mud and filled the gaps with earth.",
    "On top of those islands they grew maize, beans and squash.",
    "Three long causeways joined the island to the shore.",
    "Fresh water came in through a stone aqueduct from the hills.",
    "The market could hold tens of thousands of people on a busy day.",
    "Canoes carried food, cloth and pottery along the canals.",
    "The great temple stood at the centre of the city.",
    "Every fifty-two years the calendar started a new cycle.",
    "Visitors wrote that the city looked as if it floated on the water.",
    "Floods were a constant danger, so they built a long dike across the lake.",
    "That dike kept the salty water away from the fresh water.",
]


def lesson(count: int, start: float = 0.0) -> list[dict]:
    """`count` segments of ordinary speech, three seconds apart."""
    return [
        {"start": start + 3.0 * i, "text": SPEECH[i % len(SPEECH)]} for i in range(count)
    ]


def looping(phrase: str, copies: int, start: float, sizes=(7, 3, 9, 5)) -> list[dict]:
    """A loop the way Whisper writes one: the same phrase, cut into segments
    that do not line up with it."""
    words = f"{phrase} ".split() * copies
    out = []
    at = 0
    while at < len(words):
        size = sizes[len(out) % len(sizes)]
        out.append({"start": start + 2.0 * len(out), "text": " ".join(words[at : at + size])})
        at += size
    return out


def joined(segments: list[dict]) -> str:
    return " ".join(s["text"] for s in segments)


# ======================================================================
# The loops measured in the database
# ======================================================================


def test_so_white_faces_at_the_end_of_a_long_transcript_keeps_two_copies():
    """The worst one: about 250 copies closing a 57,309-character transcript."""
    speech = lesson(400)
    loop = looping("So white faces, right?", 250, start=1200.0)
    kept, report = collapse_segments(speech + loop)

    assert kept[: len(speech)] == speech, "the speech before the loop was touched"
    assert joined(kept).count("So white faces, right?") == 2
    assert report.top is not None
    assert report.top.phrase == "So white faces, right?"
    assert report.top.copies == 250
    assert report.characters == sum(len(s["text"]) for s in speech + loop) - sum(
        len(s["text"]) for s in kept
    )
    assert report.segments > 0


def test_a_loop_in_the_middle_leaves_what_follows_it_where_it_was():
    """"objective is the first world of", 185 times, with the lesson carrying on
    afterwards. The phrase starts halfway through a segment and the segments do
    not line up with it, which is how Whisper writes a loop."""
    before = lesson(30)
    loop = looping("objective is the first world of", 185, start=90.0)
    loop[0]["text"] = "And the " + loop[0]["text"]
    after = lesson(30, start=500.0)
    kept, report = collapse_segments(before + loop + after)

    assert kept[: len(before)] == before
    assert kept[-len(after):] == after, "the lesson after the loop lost words or seconds"
    assert joined(kept).count("objective is the first world of") == 2
    assert joined(kept[len(before) : -len(after)]).startswith("And the objective is")
    assert report.top.copies == 185


@pytest.mark.parametrize(
    "phrase, copies",
    [("consciousness", 60), ("thank you", 40), ("yes", 30)],
)
def test_one_and_two_word_loops_are_cut_too(phrase, copies):
    """The short loops measured in the database, well past the ten a short
    phrase needs."""
    speech = lesson(5)
    kept, report = collapse_segments(speech + looping(phrase, copies, start=15.0))
    assert kept[: len(speech)] == speech
    text = " ".join(repetition.key(w) for w in joined(kept[len(speech):]).split())
    assert text == " ".join([repetition.key(w) for w in phrase.split()] * 2)
    assert report.top.copies == copies


def test_a_loop_inside_one_segment_keeps_the_words_around_it():
    segment = {
        "start": 42.0,
        "text": "and that is what we call " + "consciousness " * 60 + "and then the bell rang",
    }
    kept, report = collapse_segments([segment])
    assert kept == [
        {"start": 42.0, "text": "and that is what we call consciousness consciousness and then the bell rang"}
    ]
    assert report.segments == 0
    assert report.characters == len(segment["text"]) - len(kept[0]["text"])


def test_case_and_punctuation_do_not_hide_a_loop():
    text = "Thank you. thank you! THANK YOU, " * 8 + "and goodbye."
    cleaned, report = collapse_text(text)
    assert cleaned == "Thank you. thank you! and goodbye."
    assert report.top.keys == ("thank", "you")


# ======================================================================
# Speech that repeats itself on purpose
# ======================================================================


@pytest.mark.parametrize(
    "said",
    [
        "No, no, no, that is not how the pyramids were built.",
        "It was very very hot in the desert.",
        "Location, location, location, as the saying goes.",
        "I have a dream. I have a dream. I have a dream.",
        "Ha ha ha ha ha, that is a good one.",
        "Baby shark, doo doo doo doo doo doo.",
        "Five plus five plus five plus five plus five is twenty-five.",
        "Tick tock tick tock tick tock tick tock, the clock never stops.",
        "One zero one zero one zero one zero is the number in binary.",
        "Zero, zero, zero, zero, zero, zero, seven.",
    ],
)
def test_ordinary_repetition_is_left_exactly_as_it_was(said):
    """Emphasis, rhythm, laughter, a nursery song, a clock and some counting.
    Each one runs a little longer than the last, and none is a loop."""
    kept, report = collapse_segments([{"start": 7.0, "text": said}])
    assert kept == [{"start": 7.0, "text": said}]
    assert not report.changed
    assert collapse_text(said) == (said, repetition.Collapsed())


def test_a_chorus_quoted_twice_is_left_alone():
    chorus = (
        "Row, row, row your boat, gently down the stream. "
        "Merrily, merrily, merrily, merrily, life is but a dream."
    )
    segments = [
        {"start": 0.0, "text": "The song goes like this."},
        {"start": 3.0, "text": chorus},
        {"start": 9.0, "text": chorus},
        {"start": 15.0, "text": "Now everybody sing it with me."},
    ]
    kept, report = collapse_segments(segments)
    assert kept == segments
    assert not report.changed


def test_a_list_of_numbers_is_not_a_loop():
    """Nearly periodic, which is the trap: every fourth word changes."""
    said = ", ".join(f"one hundred and {n}" for n in ("one", "two", "three", "four", "five", "six", "seven"))
    kept, report = collapse_segments([{"start": 0.0, "text": said}])
    assert kept[0]["text"] == said
    assert not report.changed


def test_the_thresholds_sit_exactly_where_they_are_documented():
    """Four copies for a phrase of three words or more, ten for one or two."""
    def cut(phrase: str, copies: int) -> bool:
        return collapse_text(" ".join([phrase] * copies) + " and on we go")[1].changed

    assert not cut("the first world", 3)
    assert cut("the first world", 4)
    assert not cut("thank you", 9)
    assert cut("thank you", 10)
    assert not cut("yes", 9)
    assert cut("yes", 10)
    assert repetition.repeats_needed(1) == repetition.repeats_needed(2) == 10
    assert repetition.repeats_needed(3) == repetition.repeats_needed(12) == 4


def test_a_short_phrase_cannot_sneak_past_its_threshold_in_pairs():
    """"tick tock" eight times is also "tick tock tick tock" four times. Counted
    in pairs it would pass the four a long phrase needs; it is judged as the
    two words it really is."""
    said = "tick tock " * 8 + "and the alarm went off"
    assert collapse_text(said) == (said, repetition.Collapsed())


# ======================================================================
# Several loops, whole segments, and the seconds
# ======================================================================


def test_two_loops_in_one_transcript_are_both_cut_and_nothing_else_moves():
    first, middle, last = lesson(10), lesson(10, start=200.0), lesson(10, start=400.0)
    loop_a = looping("So white faces, right?", 20, start=40.0)
    loop_b = looping("yes", 15, start=260.0, sizes=(4, 6, 5))
    kept, report = collapse_segments(first + loop_a + middle + loop_b + last)

    assert len(report.loops) == 2
    text = joined(kept)
    assert text.count("So white faces, right?") == 2
    assert text.count("yes") == 2
    for part in (first, middle, last):
        assert all(segment in kept for segment in part)


def test_a_long_sentence_said_again_and_again_drops_whole_segments():
    """A loop of a sentence longer than twelve words is invisible to the phrase
    pass, and shows up instead as the same segment again and again."""
    outro = "Thank you for watching, and do not forget to subscribe for more history videos every week."
    loop = [{"start": 600.0 + 4 * i, "text": outro} for i in range(8)]
    closing = {"start": 640.0, "text": "Music."}
    kept, report = collapse_segments(lesson(3) + loop + [closing])

    assert kept == lesson(3) + loop[:2] + [closing]
    assert report.segments == 6
    assert report.characters == 6 * len(outro)


def test_identical_segments_count_after_case_and_punctuation():
    segments = [{"start": float(i), "text": t} for i, t in enumerate(
        ["We will be right back after this."] * 2
        + ["we will be right back after this"] * 2
        + ["WE WILL BE RIGHT BACK, AFTER THIS!"]
    )]
    kept, report = collapse_segments(segments)
    assert [s["start"] for s in kept] == [0.0, 1.0]
    assert report.segments == 3


def test_the_segments_that_stay_keep_their_own_seconds():
    """The whole point of cutting segments rather than text: the block marks
    written from them afterwards are still the second each phrase was said at."""
    segments = lesson(4) + looping("So white faces, right?", 30, start=12.0) + lesson(4, start=80.0)
    kept, _ = collapse_segments(segments)
    starts = {s["start"] for s in segments}
    assert all(s["start"] in starts for s in kept)
    assert [s["start"] for s in kept] == sorted(s["start"] for s in kept)
    heard = {s["start"]: s["text"] for s in segments}
    for segment in kept:
        assert segment["text"] in heard[segment["start"]], "words moved to another second"
    assert transcribe.into_blocks(kept)[0][0] == "[0:00]"


def test_whatever_else_a_segment_carries_comes_through():
    """YouTube's captions carry a duration, and it goes back out untouched."""
    segments = [
        {"start": 0.0, "duration": 2.5, "text": "yes " * 12 + "said the class"},
        {"start": 2.5, "duration": 1.0, "text": "Good."},
    ]
    kept, _ = collapse_segments(segments)
    assert kept[0] == {"start": 0.0, "duration": 2.5, "text": "yes yes said the class"}
    assert kept[1] is segments[1]


def test_a_report_says_what_was_cut_in_one_line():
    _, report = collapse_segments(looping("So white faces, right?", 250, start=0.0))
    said = report.describe()
    assert said.startswith("cut ")
    assert '"So white faces, right?" said 250 times' in said
    assert "\n" not in said
    assert repetition.Collapsed().describe() == "no repetition loops"
    assert repetition.quoted("word " * 30).endswith("…")
    assert len(repetition.quoted("word " * 30)) == repetition.QUOTED


# ======================================================================
# After the fact: the sources already stored
# ======================================================================


def video_text(segments: list[dict]) -> str:
    return ingest_youtube.build_text("abcdefghijk", "https://www.youtube.com/watch?v=abcdefghijk", segments)


def test_a_stored_video_loses_its_loop_and_keeps_every_other_byte():
    stored = video_text(
        lesson(20) + looping("So white faces, right?", 120, start=60.0) + lesson(20, start=400.0)
    )
    cleaned, report = collapse_text(stored)
    assert cleaned.count("So white faces, right?") == 2

    loop_words = {"So", "white", "faces,", "right?"}

    def speech(text: str) -> list[str]:
        return [w for w in text.split() if w not in loop_words and not marks.MARK.fullmatch(w)]

    assert speech(cleaned) == speech(stored), "a word that was not loop went missing"
    lines = cleaned.split("\n")
    for line in stored.split("\n"):
        if not loop_words & set(line.split()):
            assert line in lines, "a block with no loop in it changed"
    left = iter(marks.MARK.findall(stored))
    assert all(mark in left for mark in marks.MARK.findall(cleaned)), "marks out of order"
    assert not re.search(r"\[\d+:\d{2}\][ \t]*(\n|$)", cleaned), "a mark was left over nothing"
    assert report.segments > 0


def test_the_block_where_a_loop_ends_keeps_its_mark_over_what_follows():
    """Cut text must not slide under an earlier minute: the words after a loop
    are cited at the minute they were said at."""
    stored = (
        "Video: https://www.youtube.com/watch?v=abcdefghijk\n\n"
        "[0:00] The Nile flooded. So white faces, right? So white faces, right? So white faces, right?\n\n"
        "[0:31] So white faces, right? So white faces, right? So white faces, right? So white faces, right?\n\n"
        "[0:52] So white faces, right? And then the farmers planted wheat.\n"
    )
    cleaned, report = collapse_text(stored)
    assert cleaned == (
        "Video: https://www.youtube.com/watch?v=abcdefghijk\n\n"
        "[0:00] The Nile flooded. So white faces, right? So white faces, right?\n\n"
        "[0:52] And then the farmers planted wheat.\n"
    )
    assert report.segments == 1
    assert report.top.at == "[0:00]"


def test_a_stored_recording_with_marks_on_their_own_lines():
    """Recordings are stored the way documents are: each mark on its own line."""
    segments = lesson(12) + looping("thank you", 60, start=36.0, sizes=(2,)) + lesson(12, start=200.0)
    stored = "Recording: lesson.mp3\n\n" + readers.with_marks(transcribe.into_blocks(segments))

    cleaned, report = collapse_text(stored)
    assert cleaned.lower().count("thank you") == 2
    assert cleaned.startswith("Recording: lesson.mp3\n\n[0:00]\n")
    assert SPEECH[11] in cleaned and cleaned.endswith(stored[-40:])
    assert report.changed


def test_a_loop_that_closes_the_text_takes_its_blocks_and_nothing_before():
    stored = (
        "Recording: lesson.mp3\n\n[0:00]\nThe end of the lesson. "
        + "yes " * 12 + "\n[0:31]\n" + "yes " * 6 + "\n[0:52]\nyes yes"
    )
    cleaned, report = collapse_text(stored)
    # It ends the way the original ended: right after the last word.
    assert cleaned == "Recording: lesson.mp3\n\n[0:00]\nThe end of the lesson. yes yes"
    assert report.segments == 2


def test_cleaning_twice_changes_nothing_the_second_time():
    stored = video_text(lesson(10) + looping("objective is the first world of", 185, start=30.0))
    once, _ = collapse_text(stored)
    twice, report = collapse_text(once)
    assert twice == once
    assert not report.changed


def test_what_ingestion_now_stores_is_already_clean_by_the_same_measure():
    """The tool that cleans the database must find nothing in a source loaded
    after this change, or it would be rewriting its own work."""
    segments = (
        lesson(15)
        + looping("So white faces, right?", 250, start=45.0)
        + lesson(15, start=700.0)
        + looping("yes", 40, start=800.0, sizes=(3, 11))
    )
    stored = video_text(collapse_segments(segments)[0])
    assert not collapse_text(stored)[1].changed


def test_a_document_without_marks_or_origin_is_read_as_one_block():
    text = "Some notes about the river and the fields, and the silt it left."
    assert collapse_text(text) == (text, repetition.Collapsed())
    looped = "Some notes. " + "we go round " * 10 + "done."
    assert collapse_text(looped)[0] == "Some notes. we go round we go round done."


def test_a_chunk_that_is_nothing_but_loop_is_recognised_as_such():
    """How the cleanup tool tells a chunk to delete from a chunk to rewrite."""
    _, report = collapse_text("Intro. " + "So white faces, right? " * 20)
    assert repetition.nothing_but("faces, right? So white faces, right? [12:31] So white", report.loops)
    assert repetition.nothing_but("So white faces, right? So white faces, right?", report.loops)
    assert not repetition.nothing_but("So white faces, right? And then the farmers", report.loops)
    assert not repetition.nothing_but("Video: https://youtu.be/abcdefghijk\n\n", report.loops)
    assert not repetition.nothing_but("", report.loops)


# ======================================================================
# Size
# ======================================================================


def test_sixty_thousand_characters_take_well_under_a_second_or_two():
    """Near-linear: one pass over the words per phrase length."""
    segments = (
        lesson(750)
        + looping("So white faces, right?", 250, start=2300.0)
        + lesson(100, start=2900.0)
        + looping("objective is the first world of", 185, start=3300.0)
        + looping("yes", 300, start=3700.0)
    )
    stored = video_text(segments)
    assert len(stored) > 60_000

    started = time.perf_counter()
    kept, by_segments = collapse_segments(segments)
    cleaned, by_text = collapse_text(stored)
    elapsed = time.perf_counter() - started
    assert elapsed < 2.0, f"{elapsed:.2f}s for {len(stored):,} characters, twice"
    assert by_segments.changed and by_text.changed
    assert cleaned.count("So white faces, right?") == 2


def test_a_text_that_is_one_long_loop_is_no_slower():
    """The worst case for the scan: every phrase length matches everywhere."""
    started = time.perf_counter()
    cleaned, report = collapse_text("yes " * 15_000)
    assert time.perf_counter() - started < 2.0
    assert cleaned == "yes yes "
    assert report.top.copies == 15_000


# ======================================================================
# At ingestion: the two video loaders
# ======================================================================


def test_the_youtube_loader_cuts_the_loop_before_creating_the_source(monkeypatch):
    import ingest_youtube

    created = []
    monkeypatch.setattr(ingest_youtube, "existing_urls", lambda notebook: set())
    monkeypatch.setattr(ingest_youtube, "fetch_title", lambda vid: "The lake city")
    monkeypatch.setattr(
        ingest_youtube,
        "fetch_segments",
        lambda vid: lesson(10) + looping("thank you", 80, start=30.0, sizes=(2, 4)),
    )
    monkeypatch.setattr(
        ingest_youtube, "create_source",
        lambda notebook, title, content: created.append(content) or "source:new",
    )
    said: list[str] = []
    result = ingest_youtube.ingest(
        ["https://www.youtube.com/watch?v=abcdefghijk"], "notebook:x", delay=0,
        report=lambda m, *a, **k: said.append(m),
    )
    assert result.ok and len(created) == 1
    assert created[0].lower().count("thank you") == 2
    assert SPEECH[9] in created[0]
    assert any("repetition loop" in m for m in said)


def test_the_whisper_video_loader_cuts_the_loop_before_creating_the_source(
    monkeypatch, tmp_path, capsys
):
    import ingest_whisper

    urls = tmp_path / "urls.txt"
    urls.write_text("https://www.youtube.com/watch?v=abcdefghijk\n", encoding="utf-8")
    created = []
    monkeypatch.setattr(ingest_whisper, "existing_urls", lambda notebook: set())
    monkeypatch.setattr(
        ingest_whisper, "download_audio", lambda url, workdir: (workdir / "a.m4a", "The lake city")
    )
    monkeypatch.setattr(
        ingest_whisper, "transcribe",
        lambda audio, workdir: lesson(10) + looping("So white faces, right?", 250, start=30.0),
    )
    monkeypatch.setattr(
        ingest_whisper, "create_source",
        lambda notebook, title, content: created.append(content) or "source:new",
    )
    monkeypatch.setattr(sys, "argv", ["ingest_whisper.py", str(urls), "--notebook", "notebook:x"])

    assert ingest_whisper.main() == 0
    assert len(created) == 1
    assert created[0].count("So white faces, right?") == 2
    assert "repetition loop" in capsys.readouterr().out
