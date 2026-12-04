"""A recording, and the minute it says each thing was said at.

Whisper gives the second every phrase starts at, so unlike every other position
in this project this one is not a convention — it is a measurement. Which is
what makes the failure worth guarding: a mark that is off by ten minutes looks
exactly like a mark that is right, and the whole promise is that the adult can
press it and hear the sentence.

The way it would be off by ten minutes is the chunking. A long recording is cut
into pieces before it is transcribed, because mlx_whisper writes nothing until it
finishes — its progress lines look live and arrive in one burst at the end,
measured before relying on it — so one call is twenty silent minutes for an
audiobook, and twenty minutes a cancelled task cannot get out of. Each piece then
comes back numbered from **its own** zero, and adding the offset back is the
entire correctness of the feature.
"""

import pytest
import transcribe


def test_a_phrase_carries_the_minute_it_was_said_at():
    blocks = transcribe.into_blocks([
        {"start": 0.0, "text": "The Nile flooded every year."},
        {"start": 12.5, "text": "It left black silt on the fields."},
    ])
    assert blocks == [("[0:00]", "The Nile flooded every year. It left black silt on the fields.")]


def test_phrases_are_grouped_rather_than_marked_one_by_one():
    """Whisper returns a segment about every three seconds — 117 of them for
    under seven minutes of speech. A mark that often is noise in the guide, and
    a three-second fragment is a poor thing to match an idea against."""
    every_three_seconds = [
        {"start": float(i * 3), "text": "The Nile flooded every year and left silt."}
        for i in range(60)
    ]
    blocks = transcribe.into_blocks(every_three_seconds)
    assert 1 < len(blocks) < 20, f"{len(blocks)} blocks from 60 phrases"
    assert all(len(text) >= 200 for _, text in blocks[:-1])
    # The mark is the start of the block, not of the last phrase in it.
    assert blocks[0][0] == "[0:00]"


def test_the_second_piece_is_not_numbered_from_its_own_zero():
    """The one bug that would be invisible.

    Each piece is transcribed alone and comes back starting at 0.0. Without the
    offset every mark in an hour-long recording after the first ten minutes
    points at the first ten minutes, and it all looks perfectly plausible.
    """
    filler = "A sentence of roughly fifty characters, give or take a few. "
    piece = [{"start": 0.0, "text": filler * 10}]

    # What `positions()` does between pieces, in the small.
    offset = transcribe.CHUNK_SECONDS
    shifted = [{"start": s["start"] + offset, "text": s["text"]} for s in piece]
    assert transcribe.into_blocks(shifted)[0][0] == "[10:00]"
    assert transcribe.into_blocks(piece)[0][0] == "[0:00]"


def test_a_recording_long_enough_to_be_cut_keeps_climbing(monkeypatch, tmp_path):
    """End to end over the chunking, with the transcription itself stubbed.

    Three pieces, each hearing the same phrase at its own second 5. If the
    offsets are right the marks climb; if they are not, all three say the same
    thing and nothing anywhere would notice.
    """
    monkeypatch.setattr(transcribe, "available", lambda: None)
    monkeypatch.setattr(transcribe, "seconds_of", lambda path: 1800.0)
    pieces = [tmp_path / f"part_{n:04d}.wav" for n in range(3)]
    for piece in pieces:
        piece.write_bytes(b"")
    monkeypatch.setattr(transcribe, "cut", lambda path, workdir: pieces)
    monkeypatch.setattr(
        transcribe, "listen",
        lambda piece, workdir: [{"start": 5.0, "text": "x" * 600}],
    )

    said: list[str] = []
    blocks = transcribe.positions(tmp_path / "lesson.mp3", lambda m, *a: said.append(m))
    assert [mark for mark, _ in blocks] == ["[0:05]", "[10:05]", "[20:05]"]

    # And it says where it is between pieces, which is both the progress line
    # and the point a cancelled task finds out at.
    assert sum("transcribing minute" in m for m in said) == 3
    assert any("minutes of audio" in m for m in said), "the wait was not said up front"


def test_a_file_with_no_sound_comes_back_empty_rather_than_transcribed(monkeypatch, tmp_path):
    """A video with the audio stripped, or a file that was never a recording.

    Asked with ffprobe before anything else, because the alternative is finding
    out after a model load and a download.
    """
    monkeypatch.setattr(transcribe, "available", lambda: None)
    monkeypatch.setattr(transcribe, "seconds_of", lambda path: None)
    monkeypatch.setattr(transcribe, "cut", lambda *a: (_ for _ in ()).throw(AssertionError("cut anyway")))
    assert transcribe.positions(tmp_path / "silent.mp4") == []


def test_without_the_tools_it_says_which_one_is_missing(monkeypatch, tmp_path):
    """Both are things a person installs, and neither is something this can do
    for them. A traceback would make that a puzzle instead of an instruction.

    `ffmpeg` has no alternative: it is what gets the audio out of the file, and
    that happens here wherever the transcription goes. Everything else does: now
    that there are three paths, one is enough.
    """
    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "")
    monkeypatch.setattr(transcribe, "_cpu_available", lambda: False)
    monkeypatch.setattr(transcribe.shutil, "which", lambda name: None)
    assert "ffmpeg" in (transcribe.available() or "")
    monkeypatch.setattr(
        transcribe.shutil, "which", lambda name: "/x" if name == "ffmpeg" else None
    )
    assert "mlx-whisper" in (transcribe.available() or "")
    monkeypatch.setattr(transcribe.shutil, "which", lambda name: "/x")
    assert transcribe.available() is None


def test_the_formats_it_takes_are_the_formats_it_is_offered():
    """The upload cap, the reader's dispatch and the browser's file picker all
    read from this one list. A format in the picker and not here is a file a
    family waits for and gets nothing from."""
    assert ".mp3" in transcribe.HEARABLE and ".m4b" in transcribe.HEARABLE
    # Video counts: a recorded class is usually a video file, and only its sound
    # is wanted.
    assert transcribe.HEARABLE[".mp4"].startswith("video/")
    assert transcribe.HEARABLE[".mp3"].startswith("audio/")
    assert ".pdf" not in transcribe.HEARABLE and ".docx" not in transcribe.HEARABLE


# ======================================================================
# Transcribing away from this machine — P6
# ======================================================================


def test_with_no_path_at_all_it_complains(monkeypatch):
    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "")
    monkeypatch.setattr(transcribe, "_cpu_available", lambda: False)
    monkeypatch.setattr(transcribe.shutil, "which",
                        lambda p: "/usr/bin/ffmpeg" if p == "ffmpeg" else None)
    assert "mlx-whisper" in (transcribe.available() or "")


def test_with_an_endpoint_it_does_not_ask_for_something_that_cannot_be_installed(monkeypatch):
    """`mlx_whisper` is Apple Silicon only: off a Mac it is not missing, it cannot be there.

    Asking somebody to install something impossible is the kind of complaint that
    stops anyone from reading the rest of the report.
    """
    monkeypatch.setattr(transcribe, "_cpu_available", lambda: False)
    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "https://api.example/v1")
    monkeypatch.setattr(transcribe.shutil, "which",
                        lambda p: "/usr/bin/ffmpeg" if p == "ffmpeg" else None)
    assert transcribe.available() is None


def test_ffmpeg_is_always_still_needed(monkeypatch):
    """It is what gets the audio out of the file, and that happens here wherever
    the transcription goes."""
    monkeypatch.setattr(transcribe, "_cpu_available", lambda: False)
    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "https://api.example/v1")
    monkeypatch.setattr(transcribe.shutil, "which", lambda p: None)
    assert "ffmpeg" in (transcribe.available() or "")


def test_it_cuts_to_flac_when_the_audio_has_to_be_uploaded(monkeypatch, tmp_path):
    """Lossless, on purpose.

    Ten minutes at 16 kHz is about 19 MB of WAV, and FLAC halves that without
    losing a sample. A lossy format would upload faster and silently change what
    gets transcribed, which is exactly the kind of hidden variable this project
    spends its time removing.
    """
    commands = []
    monkeypatch.setattr(transcribe.subprocess, "run",
                        lambda cmd, **k: commands.append(cmd) or type("R", (), {})())

    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "https://api.example/v1")
    transcribe.cut(tmp_path / "x.mp4", tmp_path)
    assert any("part_%04d.flac" in str(a) for a in commands[-1])

    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "")
    transcribe.cut(tmp_path / "x.mp4", tmp_path)
    assert any("part_%04d.wav" in str(a) for a in commands[-1])


def test_a_transcript_without_timings_is_refused(monkeypatch, tmp_path):
    """The guard that protects the one thing this product promises.

    Without timings there is no position marker, and without a marker no
    citation can be checked. A transcript like that looks perfect — the text is
    all there — and leaves the material without a single verifiable reference,
    which is exactly the silent failure the abstention rule exists to prevent.
    """
    import io as _io
    import json as _json

    piece = tmp_path / "part_0000.flac"
    piece.write_bytes(b"not real audio")
    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "https://api.example/v1")
    monkeypatch.setattr(
        transcribe.urllib.request, "urlopen",
        lambda req, timeout=0: _io.BytesIO(_json.dumps({"text": "all of the text"}).encode()),
    )
    with pytest.raises(SystemExit) as why:
        transcribe.listen(piece, tmp_path)
    assert "without timings" in str(why.value)
    assert "verbose_json" in str(why.value)


def test_with_timings_it_reads_the_same_as_locally(monkeypatch, tmp_path):
    """The same output shape down both paths: `{start, text}`.

    It is what lets the rest of the file — the blocks, the marks — neither know
    nor care where the transcription happened.
    """
    import io as _io
    import json as _json

    piece = tmp_path / "part_0000.flac"
    piece.write_bytes(b"not real audio")
    response = {"segments": [
        {"start": 0.0, "text": " The pyramids were not tombs."},
        {"start": 4.5, "text": "  "},
        {"start": 6.2, "text": "That is what the source says."},
    ]}
    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "https://api.example/v1")
    monkeypatch.setattr(
        transcribe.urllib.request, "urlopen",
        lambda req, timeout=0: _io.BytesIO(_json.dumps(response).encode()),
    )
    assert transcribe.listen(piece, tmp_path) == [
        {"start": 0.0, "text": "The pyramids were not tombs."},
        {"start": 6.2, "text": "That is what the source says."},
    ]


# ======================================================================
# The third path: on the CPU, here, with no account and no Mac
# ======================================================================


def test_the_fastest_is_preferred_but_any_one_is_enough(monkeypatch):
    """Three paths, and `available()` only requires that there be one.

    All three exist because each one leaves somebody out: the hosted one needs a
    key, MLX needs a Mac, and the CPU needs patience. Measured: ~200x real time
    hosted, ~25x MLX, ~3x the CPU.
    """
    monkeypatch.setattr(transcribe.shutil, "which",
                        lambda p: "/usr/bin/ffmpeg" if p == "ffmpeg" else None)

    # Only the hosted one.
    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "https://api.example/v1")
    monkeypatch.setattr(transcribe, "_cpu_available", lambda: False)
    assert transcribe.available() is None

    # Only the CPU.
    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "")
    monkeypatch.setattr(transcribe, "_cpu_available", lambda: True)
    assert transcribe.available() is None


def test_with_none_of_the_three_all_three_are_named(monkeypatch):
    """The message is the only place anybody is going to look, and which one
    works depends on the machine: naming them all is the only honest answer."""
    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "")
    monkeypatch.setattr(transcribe, "_cpu_available", lambda: False)
    monkeypatch.setattr(transcribe.shutil, "which",
                        lambda p: "/usr/bin/ffmpeg" if p == "ffmpeg" else None)
    said = transcribe.available() or ""
    assert "--extra transcribe" in said
    assert "mlx-whisper" in said
    assert "ESCHOOLING_TRANSCRIBE_URL" in said


def test_the_cpu_only_steps_in_when_there_is_no_mlx(monkeypatch, tmp_path):
    """On a Mac with MLX, MLX is used: it is eight times faster and already there."""
    called = []
    monkeypatch.setattr(transcribe, "TRANSCRIBE_URL", "")
    monkeypatch.setattr(transcribe, "_cpu_available", lambda: True)
    monkeypatch.setattr(transcribe, "_listen_cpu", lambda p: called.append("cpu") or [])
    monkeypatch.setattr(transcribe.subprocess, "run",
                        lambda *a, **k: called.append("mlx") or type("R", (), {"stderr": "", "stdout": ""})())

    monkeypatch.setattr(transcribe.shutil, "which", lambda p: "/usr/bin/mlx_whisper")
    try:
        transcribe.listen(tmp_path / "p.wav", tmp_path)
    except Exception:  # noqa: BLE001 - the fake mlx writes no json; all that matters is who was called
        pass
    assert called == ["mlx"]

    called.clear()
    monkeypatch.setattr(transcribe.shutil, "which", lambda p: None)
    transcribe.listen(tmp_path / "p.wav", tmp_path)
    assert called == ["cpu"]


def test_the_cpu_returns_the_same_shape_as_the_other_two(monkeypatch, tmp_path):
    """`{start, text}`, with no empty phrases.

    It is what lets the rest of the file — the blocks, the marks — not know where
    the transcription happened. If one path returned something else, the material
    would come out without marks one way and with them the other, and nothing
    would say so.
    """
    class Fake:
        def __init__(self, start, text): self.start, self.text = start, text

    class Model:
        def transcribe(self, path, **options):
            return [Fake(0.0, " The pyramids."), Fake(3.0, "   "), Fake(5.5, "They were not tombs.")], None

    monkeypatch.setattr(transcribe, "_cpu_model", Model())
    assert transcribe._listen_cpu(tmp_path / "p.wav") == [
        {"start": 0.0, "text": "The pyramids."},
        {"start": 5.5, "text": "They were not tombs."},
    ]


def test_it_uses_the_graphics_card_if_there_is_one_and_the_cpu_if_not(monkeypatch, tmp_path):
    """`auto` without asking anybody, which is the right answer by default.

    And the compute types are not interchangeable: `int8` on a processor because
    it halves the memory with no measurable penalty, `float16` on a graphics card
    because there memory is plentiful and precision comes free.
    """
    requested = {}

    class Model:
        def __init__(self, name, device, compute_type):
            requested.update(device=device, compute=compute_type)
        def transcribe(self, path, **options):
            return [], None

    import faster_whisper
    monkeypatch.setattr(faster_whisper, "WhisperModel", Model)
    monkeypatch.setattr(transcribe, "LOCAL_DEVICE", "auto")
    monkeypatch.setattr(transcribe, "LOCAL_COMPUTE", "")

    monkeypatch.setattr(transcribe, "_cuda", lambda: True)
    monkeypatch.setattr(transcribe, "_cpu_model", None)
    transcribe._listen_cpu(tmp_path / "p.wav")
    assert requested == {"device": "cuda", "compute": "float16"}

    monkeypatch.setattr(transcribe, "_cuda", lambda: False)
    monkeypatch.setattr(transcribe, "_cpu_model", None)
    transcribe._listen_cpu(tmp_path / "p.wav")
    assert requested == {"device": "cpu", "compute": "int8"}


def test_it_can_be_forced_by_hand(monkeypatch, tmp_path):
    """In case the detection gets it right and the machine does not: a graphics
    card shared with something else is better left alone."""
    requested = {}

    class Model:
        def __init__(self, name, device, compute_type):
            requested.update(device=device, compute=compute_type)
        def transcribe(self, path, **options):
            return [], None

    import faster_whisper
    monkeypatch.setattr(faster_whisper, "WhisperModel", Model)
    monkeypatch.setattr(transcribe, "_cuda", lambda: True)
    monkeypatch.setattr(transcribe, "LOCAL_DEVICE", "cpu")
    monkeypatch.setattr(transcribe, "LOCAL_COMPUTE", "")
    monkeypatch.setattr(transcribe, "_cpu_model", None)
    transcribe._listen_cpu(tmp_path / "p.wav")
    assert requested["device"] == "cpu", "it ignored being told not to use the GPU"


def test_without_cuda_the_answer_is_no_and_not_an_error(monkeypatch):
    """Inside a container without the devices passed through there is a graphics
    card and there is no CUDA. That is not a failure: it is the answer, and it
    has to be possible to give it."""
    import ctranslate2
    monkeypatch.setattr(ctranslate2, "get_cuda_device_count",
                        lambda: (_ for _ in ()).throw(RuntimeError("no driver")))
    assert transcribe._cuda() is False


# ======================================================================
# Repetition loops: fought at the source, and cut after every path
# ======================================================================


def test_the_cpu_is_asked_not_to_loop_in_the_first_place(monkeypatch, tmp_path):
    """The one path where the call to Whisper is ours to make.

    Without the previous window's text as its prompt, a loop cannot feed the
    next thirty seconds; with the silences filtered out first, there is less of
    what starts one. The cut afterwards stays, because neither option is a
    promise.
    """
    asked = {}

    class Model:
        def transcribe(self, path, **options):
            asked.update(options)
            return [], None

    monkeypatch.setattr(transcribe, "_cpu_model", Model())
    transcribe._listen_cpu(tmp_path / "p.wav")
    assert asked["condition_on_previous_text"] is False
    assert asked["vad_filter"] is True


def test_the_options_are_ones_the_installed_faster_whisper_takes():
    """A misspelled option is a TypeError on every recording, and the family
    would be the first to find it."""
    import inspect

    import faster_whisper

    accepted = inspect.signature(faster_whisper.WhisperModel.transcribe).parameters
    assert set(transcribe.LOOP_OPTIONS) <= set(accepted)


def test_a_loop_is_cut_from_a_recording_even_across_the_ten_minute_cut(monkeypatch, tmp_path):
    """All three paths come back through `listen()`, so the cut is made once,
    after it, over the whole recording: a loop does not stop because ffmpeg cut
    the audio in the middle of it."""
    monkeypatch.setattr(transcribe, "available", lambda: None)
    monkeypatch.setattr(transcribe, "seconds_of", lambda path: 1200.0)
    pieces = [tmp_path / f"part_{n:04d}.wav" for n in range(2)]
    for piece in pieces:
        piece.write_bytes(b"")
    monkeypatch.setattr(transcribe, "cut", lambda path, workdir: pieces)
    loop = "So white faces, right?"
    heard = {
        pieces[0].name: [{"start": 1.0, "text": "The Nile flooded every year and left black silt."}]
        + [{"start": 590.0 + i * 0.5, "text": loop} for i in range(20)],
        pieces[1].name: [{"start": i * 0.5, "text": loop} for i in range(20)]
        + [{"start": 30.0, "text": "Then the farmers planted their wheat in the silt."}],
    }
    monkeypatch.setattr(transcribe, "listen", lambda piece, workdir: heard[piece.name])

    said: list[str] = []
    blocks = transcribe.positions(tmp_path / "lesson.mp3", lambda m, *a: said.append(m))
    text = " ".join(body for _, body in blocks)
    assert text.count(loop) == 2, "the loop survived the cut between pieces"
    assert "The Nile flooded every year" in text
    assert "Then the farmers planted their wheat" in text
    assert any("repetition loop" in m for m in said), "the cut was not reported"
