import asyncio
from dataclasses import dataclass
from typing import NotRequired

import mlflow
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.fallback import FallbackModel
from typing_extensions import TypedDict

from app.llm.catalog import load_catalog
from app.settings import settings

mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
mlflow.set_experiment("setup-check")
mlflow.langchain.autolog(run_tracer_inline=True)
mlflow.pydantic_ai.autolog()


class Verdict(BaseModel):
    satisfied: bool
    reason: str


# No model here. Each run supplies its own.
agent = Agent(output_type=Verdict)


class State(TypedDict):
    question: str
    # Absent until the evaluate node has run.
    satisfied: NotRequired[bool]
    answered_by: NotRequired[str]


@dataclass
class RunModels:
    """The models this run may use, resolved once before the graph starts."""

    evaluator: list[str]


async def evaluate(state: State, runtime: Runtime[RunModels]) -> dict[str, object]:
    candidates = runtime.context.evaluator
    model = candidates[0] if len(candidates) == 1 else FallbackModel(*candidates)
    with mlflow.start_span(name="gateway_call") as span:
        span.set_inputs({"question": state["question"], "candidates": candidates})
        result = await agent.run(state["question"], model=model)
        span.set_outputs(result.output.model_dump())
    return {
        "satisfied": result.output.satisfied,
        "answered_by": result.response.model_name,
    }


builder = StateGraph(State, context_schema=RunModels)
builder.add_node("evaluate", evaluate)
builder.add_edge(START, "evaluate")
builder.add_edge("evaluate", END)
graph = builder.compile()


async def main() -> None:
    run_models = RunModels(evaluator=load_catalog().candidates("evaluator"))
    result = await graph.ainvoke(
        {"question": "A document is dated 20 days ago. Is it within 60 days?"},
        context=run_models,
    )
    print(result)


asyncio.run(main())
