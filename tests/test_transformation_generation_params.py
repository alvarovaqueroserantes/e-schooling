"""Per-request generation parameters on the transformation execute path.

Covers the three layers the parameters cross, and the guard added next to them:

- the API accepts optional max_tokens, temperature and reasoning, validates them,
  forwards only what was set, and reports how the output was produced;
- the graph passes them to the provisioned model, binds the reasoning control
  for one request, keeps stripping <think> blocks, and changes nothing when no
  parameter is given;
- provisioning refuses to silently replace the planned model with the
  large-context model above the token threshold.
"""

import typing
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from esperanto import LanguageModel
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from open_notebook.ai.generation import (
    DEFAULT_MAX_TOKENS,
    REASONING_CHOICES,
    generation_info,
    reasoning_kwargs,
)
from open_notebook.domain.transformation import Transformation
from open_notebook.exceptions import ConfigurationError, InvalidInputError

# ---------------------------------------------------------------- the API


def _client() -> TestClient:
    from api.main import app

    return TestClient(app)


def _transformation() -> Transformation:
    return Transformation(
        id="transformation:123",
        name="summary",
        title="Summary",
        description="Summarize the source",
        prompt="Summarize this",
        apply_default=False,
        model_id="model:stored",
        created=datetime(2026, 1, 1, 12, 0, 0),
        updated=datetime(2026, 1, 1, 12, 0, 0),
    )


def _execute(json: dict, graph_result: dict):
    with (
        patch(
            "api.routers.transformations.Transformation.get",
            new_callable=AsyncMock,
            return_value=_transformation(),
        ),
        patch(
            "api.routers.transformations.Model.get",
            new_callable=AsyncMock,
            return_value=object(),
        ),
        patch(
            "api.routers.transformations.transformation_graph.ainvoke",
            new_callable=AsyncMock,
            return_value=graph_result,
        ) as mock_ainvoke,
    ):
        response = _client().post(
            "/api/transformations/execute",
            json={"transformation_id": "transformation:123", "input_text": "Input", **json},
        )
    return response, mock_ainvoke


def test_a_request_without_parameters_forwards_only_the_model():
    """Nothing new travels unless asked for, so existing callers run as before."""
    response, mock_ainvoke = _execute({}, {"output": "done"})

    assert response.status_code == 200
    assert mock_ainvoke.call_args.kwargs["config"]["configurable"] == {
        "model_id": "model:stored"
    }
    body = response.json()
    assert body["output"] == "done"
    assert body["generation"] is None


def test_parameters_are_forwarded_and_the_generation_is_reported():
    generation = {
        "model_id": "model:stored",
        "model_name": "gemma4:26b-a4b-it-qat",
        "parameters": {"max_tokens": 2048, "temperature": 0.3, "reasoning": "low"},
        "usage": {"input_tokens": 6400, "output_tokens": 1300, "total_tokens": 7700},
        "finish_reason": "stop",
        "timings": {"prompt_eval_seconds": 11.2, "eval_seconds": 58.0},
    }
    response, mock_ainvoke = _execute(
        {"max_tokens": 2048, "temperature": 0.3, "reasoning": "low"},
        {"output": "done", "generation": generation},
    )

    assert response.status_code == 200
    assert mock_ainvoke.call_args.kwargs["config"]["configurable"] == {
        "model_id": "model:stored",
        "max_tokens": 2048,
        "temperature": 0.3,
        "reasoning": "low",
    }
    reported = response.json()["generation"]
    assert reported["model_name"] == "gemma4:26b-a4b-it-qat"
    assert reported["usage"]["output_tokens"] == 1300
    assert reported["timings"]["eval_seconds"] == 58.0
    assert reported["parameters"]["reasoning"] == "low"


@pytest.mark.parametrize(
    "bad",
    [
        {"reasoning": "a little"},
        {"max_tokens": 0},
        {"temperature": 3.5},
    ],
)
def test_invalid_parameters_are_rejected_before_anything_runs(bad):
    response, mock_ainvoke = _execute(bad, {"output": "never"})
    assert response.status_code == 422
    mock_ainvoke.assert_not_awaited()


def test_the_api_and_the_graph_share_one_reasoning_vocabulary():
    from api.models import TransformationExecuteRequest

    annotation = TransformationExecuteRequest.model_fields["reasoning"].annotation
    literal = next(arg for arg in typing.get_args(annotation) if arg is not type(None))
    assert typing.get_args(literal) == REASONING_CHOICES


# -------------------------------------------------------------- the graph


def _state():
    transformation = MagicMock(title="Summary", prompt="Summarize this")
    return {"source": None, "input_text": "Some input text", "transformation": transformation}


def _call(mock: AsyncMock):
    """The last await of a mock, which has to exist."""
    assert mock.await_args is not None
    return mock.await_args


@contextmanager
def _graph_patches(provision: AsyncMock):
    with (
        patch(
            "open_notebook.graphs.transformation.DefaultPrompts",
            return_value=MagicMock(transformation_instructions=None),
        ),
        patch("open_notebook.graphs.transformation.Prompter") as prompter,
        patch("open_notebook.graphs.transformation.provision_langchain_model", new=provision),
    ):
        prompter.return_value.render.return_value = "rendered prompt"
        yield


@pytest.mark.asyncio
async def test_a_run_without_parameters_keeps_the_old_budget_and_no_temperature():
    from open_notebook.graphs.transformation import run_transformation

    chain = MagicMock()
    chain.ainvoke = AsyncMock(return_value=AIMessage(content="out"))
    provision = AsyncMock(return_value=chain)
    with _graph_patches(provision):
        result = await run_transformation(_state(), config={"configurable": {"model_id": None}})

    kwargs = _call(provision).kwargs
    assert kwargs["max_tokens"] == DEFAULT_MAX_TOKENS == 8192
    assert "temperature" not in kwargs
    chain.bind.assert_not_called()
    assert result["output"] == "out"


@pytest.mark.asyncio
async def test_parameters_reach_the_provisioned_model():
    from open_notebook.graphs.transformation import run_transformation

    chain = MagicMock()
    chain.ainvoke = AsyncMock(return_value=AIMessage(content="out"))
    provision = AsyncMock(return_value=chain)
    configurable = {"model_id": "model:x", "max_tokens": 1024, "temperature": 0.2}
    with _graph_patches(provision):
        result = await run_transformation(_state(), config={"configurable": configurable})

    assert _call(provision).args[1] == "model:x"
    assert _call(provision).kwargs["max_tokens"] == 1024
    assert _call(provision).kwargs["temperature"] == 0.2
    assert result["generation"]["parameters"] == {
        "max_tokens": 1024,
        "temperature": 0.2,
        "reasoning": None,
    }


@pytest.mark.asyncio
async def test_the_reasoning_control_is_bound_to_the_request_for_ollama():
    from langchain_ollama import ChatOllama

    from open_notebook.graphs.transformation import run_transformation

    chat = ChatOllama(model="qwen3.5:9b")
    provision = AsyncMock(return_value=chat)
    answered = AsyncMock(return_value=AIMessage(content="out"))
    with _graph_patches(provision), patch.object(ChatOllama, "ainvoke", new=answered):
        await run_transformation(
            _state(), config={"configurable": {"model_id": "model:q", "reasoning": "off"}}
        )

    assert _call(answered).kwargs["reasoning"] is False


@pytest.mark.asyncio
async def test_think_blocks_are_still_stripped_and_counted():
    from open_notebook.graphs.transformation import run_transformation

    chain = MagicMock()
    chain.ainvoke = AsyncMock(
        return_value=AIMessage(content="<think>plan the guide</think>The guide.")
    )
    provision = AsyncMock(return_value=chain)
    with _graph_patches(provision):
        result = await run_transformation(_state(), config={"configurable": {}})

    assert result["output"] == "The guide."
    assert result["generation"]["thinking_chars_removed"] == len("plan the guide")


@pytest.mark.asyncio
async def test_invalid_parameters_are_refused_inside_the_graph_too():
    from open_notebook.graphs.transformation import run_transformation

    provision = AsyncMock()
    with _graph_patches(provision):
        with pytest.raises(InvalidInputError):
            await run_transformation(_state(), config={"configurable": {"max_tokens": 0}})
    provision.assert_not_awaited()


def test_usage_model_name_and_timings_are_read_from_the_response():
    response = AIMessage(
        content="answer",
        usage_metadata={
            "input_tokens": 10,
            "output_tokens": 5,
            "total_tokens": 15,
            "output_token_details": {"reasoning": 3},
        },
        response_metadata={
            "model_name": "gpt-oss:20b",
            "done_reason": "length",
            "prompt_eval_duration": 2_000_000_000,
            "eval_duration": 1_500_000_000,
        },
        additional_kwargs={"reasoning_content": "abcd"},
    )
    info = generation_info(response, "answer")
    assert info == {
        "model_name": "gpt-oss:20b",
        "finish_reason": "length",
        "timings": {"prompt_eval_seconds": 2.0, "eval_seconds": 1.5},
        "usage": {
            "input_tokens": 10,
            "output_tokens": 5,
            "total_tokens": 15,
            "reasoning_tokens": 3,
        },
        "reasoning_chars": 4,
    }


# ------------------------------------------------- the reasoning mapping


def test_no_reasoning_control_binds_nothing_for_any_model():
    assert reasoning_kwargs(object(), None) == {}


def test_ollama_takes_a_switch_or_a_level():
    from langchain_ollama import ChatOllama

    chat = ChatOllama(model="gpt-oss:20b")
    assert reasoning_kwargs(chat, "off") == {"reasoning": False}
    assert reasoning_kwargs(chat, "on") == {"reasoning": True}
    assert reasoning_kwargs(chat, "low") == {"reasoning": "low"}


def test_openai_style_providers_take_an_effort_level():
    from langchain_groq import ChatGroq
    from langchain_openai import ChatOpenAI

    openai = ChatOpenAI(model="gpt-5.6-sol", api_key="sk-test")
    assert reasoning_kwargs(openai, "off") == {"reasoning_effort": "none"}
    assert reasoning_kwargs(openai, "high") == {"reasoning_effort": "high"}
    with pytest.raises(ConfigurationError):
        reasoning_kwargs(openai, "on")

    groq = ChatGroq(model_name="openai/gpt-oss-20b", api_key="gsk-test")
    assert reasoning_kwargs(groq, "low") == {"reasoning_effort": "low"}


def test_a_provider_without_a_mapping_is_refused_not_ignored():
    class ChatSomewhereElse:
        pass

    with pytest.raises(ConfigurationError):
        reasoning_kwargs(ChatSomewhereElse(), "off")


def test_an_unknown_reasoning_value_is_invalid_input():
    with pytest.raises(InvalidInputError):
        reasoning_kwargs(object(), "a little")


# ---------------------------------------- the large-context switch guard


def _language_model():
    model = MagicMock(spec=LanguageModel)
    model.to_langchain.return_value = "chat-model"
    return model


def _ids(model_type):
    return {"large_context": "model:large", "transformation": "model:default"}.get(model_type)


@pytest.mark.asyncio
async def test_a_large_input_is_refused_rather_than_moved_to_another_model(monkeypatch):
    from open_notebook.ai import provision

    monkeypatch.delenv(provision.ALLOW_LARGE_CONTEXT_SWITCH_ENV, raising=False)
    manager = provision.model_manager
    with (
        patch.object(provision, "token_count", return_value=200_000),
        patch.object(manager, "get_default_model_id", new=AsyncMock(side_effect=_ids)),
        patch.object(manager, "get_default_model", new=AsyncMock()) as default_model,
        patch.object(manager, "get_model", new=AsyncMock()) as explicit_model,
    ):
        with pytest.raises(ConfigurationError) as refused:
            await provision.provision_langchain_model("x", "model:explicit", "transformation")

    assert "model:large" in str(refused.value)
    assert "model:explicit" in str(refused.value)
    default_model.assert_not_awaited()
    explicit_model.assert_not_awaited()


@pytest.mark.asyncio
async def test_the_default_model_is_protected_from_the_switch_as_well(monkeypatch):
    from open_notebook.ai import provision

    monkeypatch.delenv(provision.ALLOW_LARGE_CONTEXT_SWITCH_ENV, raising=False)
    manager = provision.model_manager
    with (
        patch.object(provision, "token_count", return_value=200_000),
        patch.object(manager, "get_default_model_id", new=AsyncMock(side_effect=_ids)),
        patch.object(manager, "get_default_model", new=AsyncMock()) as default_model,
    ):
        with pytest.raises(ConfigurationError):
            await provision.provision_langchain_model("x", None, "transformation")
    default_model.assert_not_awaited()


@pytest.mark.asyncio
async def test_the_switch_happens_when_explicitly_allowed_and_says_so(monkeypatch):
    from open_notebook.ai import provision

    monkeypatch.delenv(provision.ALLOW_LARGE_CONTEXT_SWITCH_ENV, raising=False)
    manager = provision.model_manager
    selection: dict = {}
    with (
        patch.object(provision, "token_count", return_value=200_000),
        patch.object(manager, "get_default_model_id", new=AsyncMock(side_effect=_ids)),
        patch.object(
            manager, "get_default_model", new=AsyncMock(return_value=_language_model())
        ) as default_model,
    ):
        chat = await provision.provision_langchain_model(
            "x",
            "model:explicit",
            "transformation",
            allow_large_context_switch=True,
            selection=selection,
        )

    assert chat == "chat-model"
    assert _call(default_model).args[0] == "large_context"
    assert selection == {
        "model_id": "model:large",
        "reason": "large_context (content has 200000 tokens)",
        "tokens": 200_000,
        "switched": True,
    }


@pytest.mark.asyncio
async def test_the_environment_variable_allows_the_switch(monkeypatch):
    from open_notebook.ai import provision

    monkeypatch.setenv(provision.ALLOW_LARGE_CONTEXT_SWITCH_ENV, "true")
    manager = provision.model_manager
    with (
        patch.object(provision, "token_count", return_value=200_000),
        patch.object(manager, "get_default_model_id", new=AsyncMock(side_effect=_ids)),
        patch.object(
            manager, "get_default_model", new=AsyncMock(return_value=_language_model())
        ),
    ):
        chat = await provision.provision_langchain_model("x", "model:explicit", "transformation")
    assert chat == "chat-model"


@pytest.mark.asyncio
async def test_no_refusal_when_the_large_context_model_is_the_planned_one(monkeypatch):
    from open_notebook.ai import provision

    monkeypatch.delenv(provision.ALLOW_LARGE_CONTEXT_SWITCH_ENV, raising=False)
    manager = provision.model_manager
    selection: dict = {}
    with (
        patch.object(provision, "token_count", return_value=200_000),
        patch.object(manager, "get_default_model_id", new=AsyncMock(side_effect=_ids)),
        patch.object(
            manager, "get_default_model", new=AsyncMock(return_value=_language_model())
        ),
    ):
        await provision.provision_langchain_model(
            "x", "model:large", "transformation", selection=selection
        )
    assert selection["switched"] is False
    assert selection["model_id"] == "model:large"


@pytest.mark.asyncio
async def test_below_the_threshold_the_requested_model_runs_and_is_reported():
    from open_notebook.ai import provision

    manager = provision.model_manager
    selection: dict = {}
    with (
        patch.object(provision, "token_count", return_value=6_400),
        patch.object(
            manager, "get_model", new=AsyncMock(return_value=_language_model())
        ) as explicit_model,
    ):
        await provision.provision_langchain_model(
            "x", "model:explicit", "transformation", selection=selection, max_tokens=1024
        )
    assert _call(explicit_model).args == ("model:explicit",)
    assert _call(explicit_model).kwargs == {"max_tokens": 1024}
    assert selection == {
        "model_id": "model:explicit",
        "reason": "explicit model_id=model:explicit",
        "tokens": 6_400,
        "switched": False,
    }
