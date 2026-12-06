"""The one place a language model is called from.

A caller names a job, by its alias in the model catalog, and the type it wants
back. No other package imports Pydantic AI or a provider's library.
"""

import os
from dataclasses import dataclass

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.exceptions import AgentRunError, UnexpectedModelBehavior, UserError
from pydantic_ai.models import Model
from pydantic_ai.models.fallback import FallbackModel

from app.llm.catalog import load_catalog
from app.tracing.setup import span

# Pydantic AI prints a banner on the first run of a process unless this is set.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")


class ModelCallError(Exception):
    """A model call gave no usable answer. ``code`` says which way it failed."""

    def __init__(self, code: str, detail: str) -> None:
        """Record why the call failed.

        Args:
            code: ``invalid_output`` when every answer failed validation, or
                ``provider_error`` when no provider could be reached or
                accepted the request.
            detail: One sentence for a log. It holds no part of the prompt.
        """
        super().__init__(detail)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class ModelAnswer[T: BaseModel]:
    """A validated answer and the model that gave it."""

    output: T
    model_name: str


async def run_typed[T: BaseModel](
    alias: str,
    *,
    output_type: type[T],
    instructions: str,
    prompt: str,
    output_retries: int,
    timeout_s: float,
    model: Model | None = None,
) -> ModelAnswer[T]:
    """Ask the model behind a catalog alias for one typed answer.

    The alias's candidates are tried in order. An answer that fails
    validation is sent back to the model, up to ``output_retries`` times.

    Args:
        alias: A job name in ``app/llm/models.toml``.
        output_type: The model the answer must validate as.
        instructions: What the model is told to do. Text from an uploaded
            document never goes here.
        prompt: The material to work on.
        output_retries: How many times an invalid answer is sent back.
        timeout_s: How long the whole call may take.
        model: A model to use in place of the catalog's. For tests.

    Returns:
        The validated answer and the name of the model that gave it.

    Raises:
        KeyError: The catalog has no such alias.
        ModelCallError: No valid answer came back.
    """
    candidates = load_catalog().candidates(alias)
    chosen: Model | str
    if model is not None:
        chosen = model
    elif len(candidates) == 1:
        chosen = candidates[0]
    else:
        chosen = FallbackModel(*candidates)
    agent = Agent(output_type=output_type, instructions=instructions)
    with span("gateway_call") as call:
        call.set_inputs({"alias": alias, "candidates": candidates, "prompt": prompt})
        try:
            result = await agent.run(
                prompt,
                model=chosen,
                retries={"output": output_retries},
                timeout=timeout_s,
            )
        except UnexpectedModelBehavior as error:
            raise ModelCallError(
                "invalid_output",
                f"The model behind `{alias}` gave no valid answer: {error}",
            ) from error
        except (AgentRunError, UserError, ExceptionGroup, TimeoutError) as error:
            raise ModelCallError(
                "provider_error",
                f"The call for `{alias}` failed ({type(error).__name__}).",
            ) from error
        output: T = result.output
        call.set_outputs(output.model_dump(mode="json"))
    return ModelAnswer(output=output, model_name=result.response.model_name or "")
