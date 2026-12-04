from typing import Any, Dict

from ai_prompter import Prompter
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from typing_extensions import NotRequired, TypedDict

from open_notebook.ai.generation import (
    DEFAULT_MAX_TOKENS,
    generation_info,
    reasoning_kwargs,
)
from open_notebook.ai.provision import provision_langchain_model
from open_notebook.domain.notebook import Source
from open_notebook.domain.transformation import DefaultPrompts, Transformation
from open_notebook.exceptions import InvalidInputError, OpenNotebookError
from open_notebook.utils import clean_thinking_content
from open_notebook.utils.error_classifier import classify_error
from open_notebook.utils.text_utils import extract_text_content


class TransformationState(TypedDict):
    input_text: str
    source: Source
    transformation: Transformation
    output: str
    # How the output was produced (model, parameters, usage), when known.
    generation: NotRequired[dict]


def requested_parameters(configurable: Dict[str, Any]) -> Dict[str, Any]:
    """The generation parameters for this run, from the graph's configurable.

    `max_tokens`, `temperature` and `reasoning` are all optional. Absent, the run
    is exactly what it always was: DEFAULT_MAX_TOKENS, the temperature the
    provisioned model already has, and no reasoning override.
    """
    max_tokens = configurable.get("max_tokens")
    if max_tokens is None:
        max_tokens = DEFAULT_MAX_TOKENS
    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
        raise InvalidInputError(f"max_tokens has to be a positive integer, not {max_tokens!r}")
    temperature = configurable.get("temperature")
    if temperature is not None and (
        isinstance(temperature, bool)
        or not isinstance(temperature, (int, float))
        or not 0 <= temperature <= 2
    ):
        raise InvalidInputError(
            f"temperature has to be a number between 0 and 2, not {temperature!r}"
        )
    return {
        "max_tokens": max_tokens,
        "temperature": temperature,
        "reasoning": configurable.get("reasoning"),
    }


async def run_transformation(state: dict, config: RunnableConfig) -> dict:
    source_obj = state.get("source")
    source: Source = source_obj if isinstance(source_obj, Source) else None  # type: ignore[assignment]
    content = state.get("input_text")
    assert source or content, "No content to transform"
    transformation: Transformation = state["transformation"]
    configurable = config.get("configurable", {}) or {}

    try:
        if not content:
            content = source.full_text
        # transformation.prompt is user-controlled free text. Never compile it as
        # Jinja template *source* (Prompter(template_text=...)) - pass it as a
        # plain render variable into a fixed, developer-authored template instead.
        # See docs/7-DEVELOPMENT/security.md (GHSA-f35w-wx37-26q7).
        instructions = transformation.prompt
        default_prompts: DefaultPrompts = DefaultPrompts(transformation_instructions=None)
        if default_prompts.transformation_instructions:
            instructions = f"{default_prompts.transformation_instructions}\n\n{instructions}"

        system_prompt = Prompter(prompt_template="transformation/execute").render(
            data={**state, "instructions": instructions}
        )
        content_str = str(content) if content else ""
        payload = [SystemMessage(content=system_prompt), HumanMessage(content=content_str)]

        parameters = requested_parameters(configurable)
        model_kwargs: Dict[str, Any] = {"max_tokens": parameters["max_tokens"]}
        if parameters["temperature"] is not None:
            model_kwargs["temperature"] = parameters["temperature"]
        selection: Dict[str, Any] = {}
        chain = await provision_langchain_model(
            str(payload),
            configurable.get("model_id"),
            "transformation",
            selection=selection,
            **model_kwargs,
        )
        # Bound to this request only; nothing is bound when no reasoning control
        # was asked for, so the provider's default applies as before.
        bound = reasoning_kwargs(chain, parameters["reasoning"])
        if bound:
            chain = chain.bind(**bound)  # type: ignore[assignment]

        response = await chain.ainvoke(payload)

        # Clean thinking content from the response
        response_content = extract_text_content(response.content)
        cleaned_content = clean_thinking_content(response_content)

        if source:
            await source.add_insight(transformation.title, cleaned_content)

        result: Dict[str, Any] = {"output": cleaned_content}
        info = generation_info(response, response_content)
        asked = {k: v for k, v in configurable.items() if k in parameters and v is not None}
        if selection or info or asked:
            result["generation"] = {
                **info,
                "model_id": selection.get("model_id"),
                "prompt_tokens_estimate": selection.get("tokens"),
                "switched_to_large_context": selection.get("switched"),
                "parameters": parameters,
            }
        return result
    except OpenNotebookError:
        raise
    except Exception as e:
        error_class, user_message = classify_error(e)
        raise error_class(user_message) from e


agent_state = StateGraph(TransformationState)
agent_state.add_node("agent", run_transformation)  # type: ignore[type-var]
agent_state.add_edge(START, "agent")
agent_state.add_edge("agent", END)
graph = agent_state.compile()
