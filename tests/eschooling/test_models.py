"""The one door out of here, and the two guards standing in it.

There used to be two doors. `generate_guide.execute()` checked the GPU, refused
an input that would not fit the window, and retried a provider that had fallen
over; `ask.run_transformation()` did none of the three. So the weaker path was
the one a family reaches by typing a question — and it is also the path where a
child's name arrives, because an adult writes “why does Nora keep getting
confused about fractions?”.

Two guards live here and they protect different things, which is worth keeping
straight because they look alike enough that somebody will eventually delete one
believing it duplicates the other:

  * **`refuse_if_identifying`** is about what leaves. The material a family owns
    can go to a model; who it is for cannot.
  * **`check_evidence`** is about whether what came back is worth keeping. It
    replaces the window check, and it is stronger: that one caught one *cause*
    of an unanchorable guide, this catches the *failure* whatever caused it.

**The design point that makes the privacy tests real: they assert on the
transport, not on the exception.** A test that only checks `pytest.raises` would
pass just as happily if the request went out and the code raised afterwards —
which is exactly the bug worth preventing. So the transport is replaced by a
recorder and the assertion is that it was never called.

To prove a guard is doing something, comment out the line named in each test's
docstring and watch that test fail on `sent == []` rather than on the exception.
"""

import json
import urllib.error

import generate_guide
import models
import pytest


@pytest.fixture
def sent(monkeypatch):
    """A transport that records instead of sending, and never reaches a model."""
    calls: list[tuple[str, str]] = []

    def recorder(transformation_id: str, text: str) -> str:
        calls.append((transformation_id, text))
        return "the model answered"

    monkeypatch.setattr(models, "_execute", recorder)
    monkeypatch.setattr(models, "identifiers", lambda: ({"Nora", "Bo"}, {"tok-abc123"}))
    # The Ollama-shaped checks are not what these tests are about.
    monkeypatch.setattr(models, "LOCAL", False)
    return calls


# ======================================================================
# The privacy guard
# ======================================================================


def test_the_childs_name_never_leaves_even_when_it_arrives_through_the_material(sent):
    """The case the allow-list cannot see, and the reason the net exists.

    The profile serialiser has never sent a name. But the question box is
    adult-authenticated, so the adult writes the name themselves and it goes
    straight to two transformations. No list of permitted profile fields can
    catch that; only reading the payload can.

    Disable-proof: comment out `refuse_if_identifying(text)` in
    `models.generate()` and this fails on `sent == []` — "the request went
    out" — which is the failure that matters.
    """
    with pytest.raises(SystemExit) as why:
        models.generate("transformation:1", "why does Nora keep getting confused?")

    assert "names a child" in str(why.value)
    assert sent == [], "the request went out before the guard raised"


def test_the_name_is_caught_however_it_is_capitalised(sent):
    with pytest.raises(SystemExit):
        models.generate("transformation:1", "NORA did the reading")
    with pytest.raises(SystemExit):
        models.generate("transformation:1", "ask nora about it")
    assert sent == []


def test_the_access_token_never_leaves_at_all(sent):
    """Checked unconditionally, and for a different reason than the name.

    It is an unauthenticated URL that opens everything that child can see. In a
    third party's logs it is the worst single outcome available here, and unlike
    a name it has no legitimate reason to be anywhere near a prompt.
    """
    with pytest.raises(SystemExit) as why:
        models.generate("transformation:1", "the link is /learn/tok-abc123 ok?")
    assert "access link" in str(why.value)
    assert sent == []


def test_the_material_itself_goes_out_untouched(sent):
    """The other half of the rule, and the half a guard can quietly break.

    A net that refuses too much is not safer, it is a product that does not
    work. The book the family owns is exactly what has to leave.
    """
    material = "The pyramids were built about 2500 BCE, in the Old Kingdom."
    assert models.generate("transformation:1", material) == "the model answered"
    assert sent == [("transformation:1", material)]


def test_a_question_being_embedded_passes_the_same_net(monkeypatch):
    """The search path reaches a provider too, and used to reach it unguarded."""
    reached: list[list[str]] = []
    monkeypatch.setattr(models, "identifiers", lambda: ({"Nora"}, set()))
    monkeypatch.setattr(models, "LOCAL", True)
    monkeypatch.setattr(models, "_embed_local",
                        lambda texts, model: reached.append(texts) or [[0.1]])

    with pytest.raises(SystemExit):
        models.embed(["why does Nora get lost in fractions?"], "bge-m3")
    assert reached == []

    models.embed(["why do people get lost in fractions?"], "bge-m3")
    assert reached == [["why do people get lost in fractions?"]]


def test_a_short_name_does_not_match_inside_another_word(sent):
    """The bug these tests found on their first run, and it was a bad one.

    The fixture has a child called **Bo**. A plain substring search finds “bo”
    inside “a·bo·ut”, so the guard refused *“The pyramids were built about 2500
    BCE”* — ordinary material, in a house that owns it. Shipped, it would have
    refused every guide and read as the platform being broken, which is how a
    guard gets switched off and stops being a guard.

    The fix is word boundaries. A child called Bo is still caught when the text
    actually says Bo.
    """
    assert models.generate("t:1", "built about 2500 BCE") == "the model answered"
    assert models.generate("t:1", "a border, a bottle, bologna") == "the model answered"
    assert len(sent) == 2

    with pytest.raises(SystemExit):
        models.generate("t:1", "Bo read the whole chapter")
    assert len(sent) == 2, "the request went out with the name inside"


def test_a_name_too_short_to_look_for_is_not_looked_for(monkeypatch, sent):
    """A one-letter name matches a standalone “A” in any English sentence.

    The floor lives in the guard as well as in the query, so replacing
    `identifiers()` — which every test here does — cannot quietly remove it.
    """
    monkeypatch.setattr(models, "identifiers", lambda: ({"A"}, set()))
    assert models.generate("t:1", "A pyramid is a tomb, or is it?") == "the model answered"
    assert len(sent) == 1


# ======================================================================
# The allow-list, which is the first layer
# ======================================================================


def test_a_new_column_on_the_childs_row_does_not_reach_the_model(monkeypatch):
    """Fail-closed, and this is the assertion that proves the direction.

    Somebody adds `diagnosis` or `legal_name` to `student_profile` next month.
    Before, the fields were named one by one inside the function, so whether the
    model saw the new one depended on whoever wrote it. Now it is invisible
    until it is added to `SENT` on purpose.

    Disable-proof: add `("diagnosis", "Diagnosis: {}")` to `SENT` in
    `generate_guide.py` and this test fails.
    """
    profile = {
        "age": 9,
        "language": "en-US",
        "name": "Nora",
        "access_token": "tok-abc123",
        "diagnosis": "dyslexia, assessed 2025",
        "legal_name": "Nora Something Real",
    }
    block = generate_guide.profile_block(profile, "History", None)

    assert "Age: 9" in block
    assert "Nora" not in block
    assert "tok-abc123" not in block
    assert "dyslexia" not in block
    assert "Something Real" not in block


def test_the_block_is_what_it_always_was(monkeypatch):
    """Moving to a declared list changed no output. That is the whole claim."""
    profile = {
        "age": 7, "language": "es-ES",
        "description": "reads fluently, gets lost with the abstract",
        "interests": ["dinosaurs", "trains"],
    }
    block = generate_guide.profile_block(profile, "Science", 12)
    assert block.split("\n") == [
        "STUDENT PROFILE",
        "Age: 7",
        "Session length: no more than 20 minutes",
        "Language the guide must be written in: es-ES",
        "What they are like as a student: reads fluently, gets lost with the abstract",
        "They are interested in: dinosaurs, trains",
        "Subject: Science",
        "The whole unit runs 12 weeks",
    ]


def test_a_profile_with_nothing_optional_still_names_a_language():
    block = generate_guide.profile_block({"age": 12}, None, None)
    assert "Language the guide must be written in: en-US" in block
    assert "Session length: no more than 45 minutes" in block


# ======================================================================
# The abstention guard
# ======================================================================

NO_TAGS = " ".join(
    "The Great Pyramid is a very old building and people argue about it".split()
) * 20

WITH_TAGS = (
    NO_TAGS + "\n\nThe pyramid was a temple, not a tomb. [VERIFIED]\n"
)


def test_a_guide_with_no_reliability_tag_at_all_is_refused(monkeypatch, sent):
    """The failure that ran for days, now caught wherever it comes from.

    The old guard refused an input too long for the window, because Ollama
    answers a too-long prompt by dropping the instructions and returning a
    plausible text in an invented format with no tags — so nothing anchors and
    the guide arrives citing nothing. But truncation is only one way to get
    there. A model that formats differently lands in the same place, and so
    does a provider that leaves its reasoning in the content.

    Disable-proof: comment out the `check_evidence(out)` call in
    `models.generate()` and this test fails.
    """
    monkeypatch.setattr(models, "_execute", lambda t, x: NO_TAGS)
    with pytest.raises(SystemExit) as why:
        models.generate("t:1", "material", expects_evidence=True)
    assert "no reliability tags" in str(why.value)


def test_a_guide_that_anchors_is_kept(monkeypatch, sent):
    monkeypatch.setattr(models, "_execute", lambda t, x: WITH_TAGS)
    assert models.generate("t:1", "material", expects_evidence=True) == WITH_TAGS


def test_a_story_is_not_asked_for_evidence(monkeypatch, sent):
    """On purpose, and this is why the check is a parameter and not a default.

    A story, a quiz and a narration carry no tags deliberately — “a story with
    [12:04] every two sentences is not a story”. Defaulting the guard on would
    refuse three of the four things this platform makes.
    """
    monkeypatch.setattr(models, "_execute", lambda t, x: NO_TAGS)
    assert models.generate("t:1", "material") == NO_TAGS


def test_something_too_short_to_judge_is_not_judged(monkeypatch, sent):
    """“It has no ideas” says nothing about a heading and two lines."""
    monkeypatch.setattr(models, "_execute", lambda t, x: "Week 3. Coming soon.")
    assert models.generate("t:1", "x", expects_evidence=True) == "Week 3. Coming soon."


# ======================================================================
# The size ceiling — a different guard, for money
# ======================================================================


def test_a_runaway_input_is_refused_before_it_is_billed(sent):
    """Guards spend, not evidence. Said out loud so neither gets deleted.

    Nothing here builds an input this big — the generators cap their excerpt at
    20,000 characters — so this only fires on a loop feeding on its own output,
    which is the shape of a bill nobody meant to run up.
    """
    with pytest.raises(SystemExit) as why:
        models.generate("t:1", "x" * (models.MAX_INPUT_CHARS + 1))
    assert "ceiling" in str(why.value)
    assert sent == []


# ======================================================================
# Retrying, which used to get 429 wrong
# ======================================================================


def _http(code: int, retry_after: str | None = None) -> urllib.error.HTTPError:
    headers = {"Retry-After": retry_after} if retry_after else {}
    return urllib.error.HTTPError("http://x", code, "no", headers, None)  # type: ignore[arg-type]


def test_a_rate_limit_is_retried_and_the_header_is_obeyed():
    """The one the old loop treated as fatal.

    It only knew 502/503/504 — Ollama restarting itself. A hosted endpoint
    answers 429 and usually says when to come back, and throwing away the rest
    of a twelve-week batch over a four-second pause is not a failure anyone
    should have to watch.
    """
    assert models._wait_for(_http(429, "4"), 1) == 4.0
    # Without a header, a sane backoff rather than the 20s tuned to a restart.
    assert models._wait_for(_http(429), 1) == 5.0
    assert models._wait_for(_http(429), 2) == 10.0


def test_a_nonsense_retry_after_cannot_park_a_task_for_an_hour():
    assert models._wait_for(_http(429, "99999"), 1) == models.MAX_WAIT
    assert models._wait_for(_http(429, "soon"), 1) == 5.0


def test_the_old_ollama_codes_still_back_off_the_way_they_did():
    assert models._wait_for(_http(502), 1) == 20.0
    assert models._wait_for(_http(503), 2) == 40.0


def test_a_bad_request_is_not_retried():
    """Asking again with the same body gets the same 400, three times slower."""
    assert models._wait_for(_http(400), 1) is None
    assert models._wait_for(_http(401), 1) is None
    assert models._wait_for(_http(404), 1) is None


def test_it_gives_up_after_the_last_try(monkeypatch, sent):
    tries: list[int] = []

    def always_busy(t, x):
        tries.append(1)
        raise _http(503)

    monkeypatch.setattr(models, "_execute", always_busy)
    monkeypatch.setattr(models.time, "sleep", lambda s: None)
    with pytest.raises(urllib.error.HTTPError):
        models.generate("t:1", "material", tries=3)
    assert len(tries) == 3


# ======================================================================
# Local and hosted differ in exactly two things
# ======================================================================


def test_the_ollama_checks_only_run_when_the_provider_is_local(monkeypatch):
    """A GPU check against a hosted endpoint is not wrong, it is meaningless.

    And `context_window.fits()` would refuse against a window it read from a
    credential row that no longer describes the provider.
    """
    monkeypatch.setattr(models, "_execute", lambda t, x: "answered")
    monkeypatch.setattr(models, "identifiers", lambda: (set(), set()))
    monkeypatch.setattr(models, "LOCAL", False)

    import gpu
    monkeypatch.setattr(gpu, "make_sure", lambda **k: pytest.fail("it looked at the GPU"))
    assert models.generate("t:1", "material") == "answered"


def test_where_embeddings_go_is_its_own_decision(monkeypatch):
    """Tying it to the generation provider was a mistake, and it showed up against Groq.

    **Groq serves no embedding model at all**, and it has no reason to:
    generating and embedding are different jobs with different providers. The
    combination “the model in one place and the vectors in another, or at home”
    is the normal one.

    So `EMBED_URL` decides, not `PROVIDER`: with a hosted provider and no
    embeddings endpoint, the vectors still go to Ollama.
    """
    went: list[str] = []
    monkeypatch.setattr(models, "identifiers", lambda: (set(), set()))
    monkeypatch.setattr(models, "LOCAL", False)          # hosted generation
    monkeypatch.setattr(models, "EMBED_URL", "")         # embeddings with no endpoint
    monkeypatch.setattr(models, "_embed_local",
                        lambda t, m: went.append("local") or [[0.1]])
    monkeypatch.setattr(models, "_embed_hosted",
                        lambda t, m: went.append("hosted") or [[0.2]])

    models.embed(["something"], "bge-m3")
    assert went == ["local"], "it went to the hosted provider with no endpoint"

    monkeypatch.setattr(models, "EMBED_URL", "https://api.example/v1/openai")
    models.embed(["something"], "BAAI/bge-m3")
    assert went == ["local", "hosted"]


def test_with_no_ollama_and_no_endpoint_it_names_both_ways_out(monkeypatch):
    """The message is the only place anybody is going to look.

    Inside a container there is no Ollama, so “not answering” is normal and not
    a failure. What is useful is naming both ways to fix it, because which one
    works depends on the machine.
    """
    import urllib.error

    monkeypatch.setattr(models, "identifiers", lambda: (set(), set()))
    monkeypatch.setattr(models, "EMBED_URL", "")

    def nothing_there(t, m):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(models, "_embed_local", nothing_there)
    with pytest.raises(SystemExit) as why:
        models.embed(["something"], "bge-m3")
    said = str(why.value)
    assert "ESCHOOLING_EMBED_URL" in said
    assert "ollama pull bge-m3" in said
    assert "1.2 GB" in said


# ======================================================================
# Naming a model and setting generation parameters, for comparing models
# ======================================================================
#
# Nothing in the product passes these. The evaluator does, and it has to go
# through the same door and the same guards: a comparison that took a side
# door would be measuring a path the product does not use.

GEMMA = {"id": "model:gemma", "name": "gemma4:26b-a4b-it-qat", "type": "language"}


@pytest.fixture
def api(monkeypatch):
    """The inherited API, recorded: every body posted, and a rich answer back."""
    bodies: list[dict] = []
    answer = {
        "output": "the model answered",
        "transformation_id": "transformation:1",
        "model_id": "model:gemma",
        "generation": {
            "model_id": "model:gemma",
            "model_name": "gemma4:26b-a4b-it-qat",
            "parameters": {"max_tokens": 2048, "temperature": 0.2, "reasoning": "off"},
            "usage": {"input_tokens": 6400, "output_tokens": 1300, "total_tokens": 7700},
            "finish_reason": "stop",
            "timings": {"prompt_eval_seconds": 11.0, "eval_seconds": 58.5},
        },
    }

    def post(path, body, **kwargs):
        bodies.append({"path": path, **body})
        return answer

    monkeypatch.setattr(models.onclient, "post", post)
    monkeypatch.setattr(models, "registered_models", lambda: [GEMMA])
    monkeypatch.setattr(models, "identifiers", lambda: ({"Nora"}, set()))
    monkeypatch.setattr(models, "LOCAL", False)
    return bodies


def test_without_parameters_the_body_is_exactly_what_it_always_was(api):
    """The acceptance test for the whole change: a product call sends nothing new."""
    assert models.generate("transformation:1", "material") == "the model answered"
    assert api == [{
        "path": "/api/transformations/execute",
        "transformation_id": "transformation:1",
        "input_text": "material",
    }]


def test_a_named_model_and_its_parameters_are_sent_and_what_ran_is_reported(api):
    result = models.generate_detailed(
        "transformation:1", "material",
        model="gemma4:26b-a4b-it-qat", max_tokens=2048, temperature=0.2, reasoning="off",
    )
    assert api[0]["model_id"] == "model:gemma"
    assert (api[0]["max_tokens"], api[0]["temperature"], api[0]["reasoning"]) == (2048, 0.2, "off")

    assert result.text == "the model answered"
    assert result.model == "gemma4:26b-a4b-it-qat"
    assert result.model_id == "model:gemma"
    assert result.model_name == "gemma4:26b-a4b-it-qat"
    assert result.parameters == {"max_tokens": 2048, "temperature": 0.2, "reasoning": "off"}
    assert result.usage == {"input_tokens": 6400, "output_tokens": 1300, "total_tokens": 7700}
    assert result.finish_reason == "stop"
    assert result.details["timings"]["eval_seconds"] == 58.5
    assert result.attempts == 1 and result.seconds >= 0


def test_only_the_parameters_that_were_set_travel(api):
    models.generate_detailed("transformation:1", "material", reasoning="low")
    assert api[0]["reasoning"] == "low"
    assert "max_tokens" not in api[0] and "temperature" not in api[0] and "model_id" not in api[0]


def test_an_answer_that_is_only_text_is_still_an_answer(sent):
    """What every stub written before the richer answer returns."""
    result = models.generate_detailed("transformation:1", "material")
    assert result.text == "the model answered"
    assert result.usage == {} and result.model_name is None


def test_a_model_nobody_registered_is_refused_before_anything_is_sent(api):
    """Falling back to the transformation's own model would record the run
    against a model it never used."""
    with pytest.raises(SystemExit) as why:
        models.generate("transformation:1", "material", model="qwen3.5:9b")
    assert "qwen3.5:9b" in str(why.value)
    assert api == []


def test_two_rows_with_one_name_are_not_guessed_between():
    rows = [
        {"id": "model:groq", "name": "openai/gpt-oss-20b", "type": "language"},
        {"id": "model:deepinfra", "name": "openai/gpt-oss-20b", "type": "language"},
    ]
    with pytest.raises(SystemExit) as why:
        models.model_id_for("openai/gpt-oss-20b", rows)
    assert "model:deepinfra" in str(why.value) and "model:groq" in str(why.value)


def test_names_ids_and_untagged_names_all_resolve():
    rows = [
        {"id": "model:bge", "name": "bge-m3:latest", "type": "embedding"},
        {"id": "model:llama", "name": "llama3.1:latest", "type": "language"},
        GEMMA,
    ]
    assert models.model_id_for("model:anything", rows) == "model:anything"
    assert models.model_id_for("gemma4:26b-a4b-it-qat", rows) == "model:gemma"
    assert models.model_id_for("llama3.1", rows) == "model:llama"
    with pytest.raises(SystemExit):
        models.model_id_for("bge-m3", rows)  # an embedding model cannot write a guide


@pytest.mark.parametrize(
    "bad",
    [{"max_tokens": 0}, {"max_tokens": 1.5}, {"temperature": -1}, {"reasoning": "a bit"}],
)
def test_parameters_out_of_range_are_refused_before_sending(api, bad):
    with pytest.raises(SystemExit):
        models.generate("transformation:1", "material", **bad)
    assert api == []


def test_the_privacy_guard_stands_in_front_of_a_named_model_too(api):
    with pytest.raises(SystemExit):
        models.generate("transformation:1", "why does Nora struggle?", model="gemma4:26b-a4b-it-qat")
    assert api == []


def test_locally_the_guards_measure_the_model_that_is_about_to_run(api, monkeypatch):
    """The GPU split and the window are asked of the named model, not of
    whatever the credential or a hard-coded name says."""
    import context_window
    import gpu

    asked: dict[str, object] = {}

    def make_sure(model=None, say=None):
        asked["gpu"] = model
        return True

    def fits(text, room=None, model=None, max_tokens=None):
        asked["window"] = model
        return False, 20_000, 8192

    monkeypatch.setattr(models, "LOCAL", True)
    monkeypatch.setattr(gpu, "make_sure", make_sure)
    monkeypatch.setattr(context_window, "fits", fits)
    with pytest.raises(SystemExit) as why:
        models.generate("transformation:1", "material", model="gemma4:26b-a4b-it-qat")
    assert asked == {"gpu": "gemma4:26b-a4b-it-qat", "window": "gemma4:26b-a4b-it-qat"}
    assert "context_window.py --model gemma4:26b-a4b-it-qat" in str(why.value)
    assert api == []


def test_locally_a_transformation_is_measured_on_its_own_model(sent, monkeypatch):
    import context_window
    import gpu

    windows: list[object] = []
    monkeypatch.setattr(models, "LOCAL", True)
    monkeypatch.setattr(gpu, "make_sure", lambda model=None, say=None: True)
    monkeypatch.setattr(context_window, "model_of", lambda transformation: "model:gemma")
    monkeypatch.setattr(
        context_window, "fits",
        lambda text, room=None, model=None, max_tokens=None: windows.append(model) or (True, 10, 32768),
    )
    assert models.generate("transformation:1", "material") == "the model answered"
    assert windows == ["model:gemma"]


# ======================================================================
# The task's own parameters (ADR 037)
# ======================================================================
#
# A tier gives each prompt its parameters: reasoning on and 16,384 tokens for
# the quiz, off and 8,192 for a timeline. They reach the request only for a
# product call, and only while the transformation runs on the model they were
# chosen for.


@pytest.fixture
def tiered(tmp_path, monkeypatch):
    """An override file giving the quiz its own parameters, a recorded transport,
    and an installed transformation whose model the test decides."""
    import model_choice

    overrides = tmp_path / "model-overrides.local.json"
    overrides.write_text(json.dumps({
        "default": GEMMA["name"],
        "params": {"reasoning": "off", "max_tokens": 8192},
        "prompts": {"levelled-quiz": {"params": {"reasoning": "on", "max_tokens": 16384}}},
    }), encoding="utf-8")
    monkeypatch.setenv(model_choice.ENV_VAR, str(overrides))

    state: dict = {"installed": {"name": "Levelled quiz", "model": GEMMA["name"]},
                   "looked_up": 0, "requests": [], "said": []}

    def installed(transformation_id):
        state["looked_up"] += 1
        return state["installed"]

    def execute(transformation_id, text, **request):
        state["requests"].append(request)
        return "the model answered"

    monkeypatch.setattr(models, "installed_transformation", installed)
    monkeypatch.setattr(models, "_execute", execute)
    monkeypatch.setattr(models, "identifiers", lambda: (set(), set()))
    monkeypatch.setattr(models, "registered_models", lambda: [GEMMA])
    monkeypatch.setattr(models, "LOCAL", False)
    monkeypatch.setattr(models, "_last_said", {})
    state["report"] = lambda message, *rest: state["said"].append(message)
    state["overrides"] = overrides
    return state


def test_a_product_call_sends_the_parameters_its_prompt_was_given(tiered):
    assert models.generate("transformation:quiz", "material", report=tiered["report"]) == "the model answered"
    assert tiered["requests"] == [{"reasoning": "on", "max_tokens": 16384}]
    assert tiered["said"] == []


def test_the_record_says_which_parameters_were_asked_for(tiered):
    result = models.generate_detailed("transformation:quiz", "material")
    assert result.parameters == {"max_tokens": 16384, "temperature": None, "reasoning": "on"}


def test_untagged_and_tagged_names_are_the_same_model(tiered):
    tiered["overrides"].write_text(json.dumps({
        "default": "llama3.1", "params": {"max_tokens": 4096},
    }), encoding="utf-8")
    tiered["installed"] = {"name": "Levelled quiz", "model": "llama3.1:latest"}
    models.generate("transformation:quiz", "material")
    assert tiered["requests"] == [{"max_tokens": 4096}]


def test_on_another_model_no_parameter_is_sent_and_the_fix_is_said_once(tiered):
    """A tier switched without reinstalling: the quiz still runs on gpt-oss.

    Sixteen thousand tokens and reasoning on were chosen for gemma4. Sent to
    whatever is really installed they are a guess, so nothing is sent — and the
    command that fixes it is said, once for a batch, not once per document.
    """
    tiered["installed"] = {"name": "Levelled quiz", "model": "gpt-oss-eschooling:latest"}
    for _ in range(3):
        models.generate("transformation:quiz", "material", report=tiered["report"])
    assert tiered["requests"] == [{}, {}, {}]
    assert len(tiered["said"]) == 1
    assert "gpt-oss-eschooling:latest" in tiered["said"][0]
    assert "transformations.py" in tiered["said"][0]


def test_a_transformation_installed_on_no_model_gets_no_parameters(tiered):
    tiered["installed"] = {"name": "Levelled quiz", "model": None}
    models.generate("transformation:quiz", "material", report=tiered["report"])
    assert tiered["requests"] == [{}]
    assert "no model" in tiered["said"][0]


def test_a_transformation_that_is_not_one_of_the_prompts_is_left_alone(tiered):
    tiered["installed"] = {"name": "Summary", "model": "llama3.1:8b"}
    models.generate("transformation:inherited", "material", report=tiered["report"])
    assert tiered["requests"] == [{}] and tiered["said"] == []


def test_explicit_arguments_win_and_the_model_choice_is_not_even_asked(tiered):
    """The evaluator names its model and parameters; this machine's tier stays out of it."""
    models.generate_detailed("transformation:quiz", "material", model=GEMMA["name"], reasoning="off")
    models.generate_detailed("transformation:quiz", "material", max_tokens=2048)
    assert tiered["requests"] == [
        {"reasoning": "off", "model_id": "model:gemma"},
        {"max_tokens": 2048},
    ]
    assert tiered["looked_up"] == 0


def test_with_no_parameters_anywhere_nothing_is_looked_up(tiered):
    """No override file (a fresh clone) or one without params: no database read."""
    tiered["overrides"].write_text(json.dumps({"default": GEMMA["name"]}), encoding="utf-8")
    models.generate("transformation:quiz", "material")
    tiered["overrides"].unlink()
    models.generate("transformation:quiz", "material")
    assert tiered["requests"] == [{}, {}]
    assert tiered["looked_up"] == 0


def test_an_override_file_nobody_can_read_sends_no_parameters_and_says_so(tiered):
    tiered["overrides"].write_text("{not json", encoding="utf-8")
    models.generate("transformation:quiz", "material", report=tiered["report"])
    assert tiered["requests"] == [{}]
    assert "cannot be read" in tiered["said"][0]


# ----------------------------------------- the window holds the output budget


@pytest.fixture
def window_for_the_quiz(tiered, monkeypatch):
    """Locally, a window with room for the input and 8,000 tokens more: enough
    for the 4,096 always held back, not for the quiz's 16,384."""
    import context_window
    import gpu

    text = "The Nile flooded every year and left black silt on the fields. " * 400
    needed = context_window.fits(text, room=10**9)[1]
    monkeypatch.setattr(models, "LOCAL", True)
    monkeypatch.setattr(gpu, "make_sure", lambda model=None, say=None: True)
    monkeypatch.setattr(context_window, "model_of", lambda transformation: "model:gemma")
    monkeypatch.setattr(context_window, "window", lambda model=None: needed + 8000)
    tiered["text"] = text
    tiered["needed"] = needed
    return tiered


def test_the_reserve_is_the_output_budget_the_tier_gives_the_task(window_for_the_quiz):
    """An input that leaves 8,000 tokens is fine for 4,096 and not for 16,384.

    With the quiz's tier parameters it is refused before anything is sent, and
    the message says how much the input needs and how much the budget holds.
    """
    w = window_for_the_quiz
    with pytest.raises(SystemExit) as why:
        models.generate("transformation:quiz", w["text"])
    message = str(why.value)
    assert f"needs about {w['needed']:,} tokens" in message
    assert "reserves 16,384 more (max_tokens 16,384)" in message
    assert w["requests"] == []


def test_without_the_tier_parameters_the_same_input_is_sent(window_for_the_quiz):
    w = window_for_the_quiz
    w["overrides"].write_text(json.dumps({"default": GEMMA["name"]}), encoding="utf-8")
    assert models.generate("transformation:quiz", w["text"]) == "the model answered"
    assert w["requests"] == [{}]


def test_an_explicit_max_tokens_is_the_reserve_too(window_for_the_quiz):
    """The evaluator names its budget; the window guard holds that one back."""
    w = window_for_the_quiz
    with pytest.raises(SystemExit) as why:
        models.generate_detailed("transformation:quiz", w["text"], model=GEMMA["name"], max_tokens=16384)
    assert "reserves 16,384 more" in str(why.value)
    assert w["requests"] == []

    models.generate_detailed("transformation:quiz", w["text"], model=GEMMA["name"], max_tokens=2048)
    assert w["requests"] == [{"max_tokens": 2048, "model_id": "model:gemma"}]


def test_a_budget_under_the_floor_still_holds_back_the_floor(window_for_the_quiz, monkeypatch):
    import context_window

    w = window_for_the_quiz
    monkeypatch.setattr(context_window, "window", lambda model=None: w["needed"] + 3000)
    with pytest.raises(SystemExit) as why:
        models.generate_detailed("transformation:quiz", w["text"], model=GEMMA["name"], max_tokens=1024)
    assert "reserves 4,096 more (the least held back)" in str(why.value)
