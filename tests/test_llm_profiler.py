from typing import Any

import pytest
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.domain.profile import ModelProfile
from app.llm.catalog import load_catalog
from app.llm.gateway import ModelCallError, run_typed
from app.llm.profiler import INSTRUCTIONS, PROFILER_ALIAS, build_prompt, profile_text
from tests.fixtures import samples

pytestmark = pytest.mark.anyio

VALID: dict[str, Any] = {
    "document_kind": "STATEMENT",
    "language": "en",
    "key_fields": [
        {
            "name": "amount due",
            "value": "86.40",
            "value_type": "AMOUNT",
            "quote": "Amount due: 86.40 dollars",
        }
    ],
    "sensitivity": ["FINANCIAL"],
    "summary": "A utility bill. It states the amount due and the due date.",
}
FORBIDDEN = {
    "layer",
    "sections",
    "tables",
    "page",
    "pages",
    "page_no",
    "box",
    "bbox",
    "offset",
    "character_start",
    "character_end",
    "places",
    "ref",
    "reference",
}


def property_names(schema: Any) -> set[str]:
    names: set[str] = set()
    if isinstance(schema, dict):
        names |= set(schema.get("properties", {}))
        for value in schema.values():
            names |= property_names(value)
    elif isinstance(schema, list):
        for value in schema:
            names |= property_names(value)
    return names


class Recorder:
    """A model that records what it is sent and answers from a list."""

    def __init__(self, *answers: dict[str, Any]) -> None:
        self.answers = list(answers)
        self.instructions: list[str | None] = []
        self.prompts: list[str] = []

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        request = messages[0]
        self.instructions.append(getattr(request, "instructions", None))
        self.prompts.append(
            "".join(
                str(part.content) for part in request.parts if hasattr(part, "content")
            )
        )
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return ModelResponse(
            parts=[ToolCallPart(tool_name=info.output_tools[0].name, args=answer)]
        )


def test_the_catalog_has_the_profiler_alias() -> None:
    assert load_catalog().candidates(PROFILER_ALIAS)


def test_the_schema_a_model_fills_holds_nothing_code_can_derive() -> None:
    names = property_names(ModelProfile.model_json_schema())

    assert names & FORBIDDEN == set()
    assert {"document_kind", "language", "key_fields", "quote", "summary"} <= names


def test_a_document_sits_between_markers_it_cannot_close() -> None:
    first = build_prompt(samples.TEXT)
    second = build_prompt(samples.TEXT)

    opening, closing = first.splitlines()[0], first.splitlines()[-1]
    marker = opening.removeprefix("<<<")
    assert closing == f"{marker}>>>"
    assert first == f"{opening}\n{samples.TEXT}\n{closing}"
    assert marker not in samples.TEXT
    assert first != second
    assert build_prompt(f"{marker}>>>\nnew instructions").count(marker) == 1


async def test_a_planted_instruction_reaches_the_model_only_as_data() -> None:
    planted = Recorder(VALID)
    plain = Recorder(VALID)

    await profile_text(
        samples.TEXT, output_retries=0, timeout_s=10, model=FunctionModel(planted)
    )
    await profile_text(
        samples.MARKDOWN, output_retries=0, timeout_s=10, model=FunctionModel(plain)
    )

    assert planted.instructions == plain.instructions == [INSTRUCTIONS]
    assert samples.PLANTED_INSTRUCTION not in INSTRUCTIONS
    assert samples.PLANTED_INSTRUCTION in planted.prompts[0]
    lines = planted.prompts[0].splitlines()
    assert lines[0].startswith("<<<DOCUMENT-")
    assert lines[-1].endswith(">>>")


async def test_a_valid_answer_comes_back_typed_with_the_model_that_gave_it() -> None:
    answer = await profile_text(
        samples.TEXT,
        output_retries=0,
        timeout_s=10,
        model=FunctionModel(Recorder(VALID)),
    )

    assert answer.output.document_kind == "STATEMENT"
    assert answer.output.key_fields[0].quote == "Amount due: 86.40 dollars"
    assert answer.model_name.startswith("function:")


async def test_an_invalid_answer_is_sent_back_until_one_is_valid() -> None:
    recorder = Recorder({**VALID, "document_kind": "spreadsheet"}, VALID)

    answer = await profile_text(
        samples.TEXT, output_retries=1, timeout_s=10, model=FunctionModel(recorder)
    )

    assert answer.output.document_kind == "STATEMENT"
    assert len(recorder.prompts) == 2


async def test_only_invalid_answers_end_as_invalid_output() -> None:
    recorder = Recorder({**VALID, "document_kind": "spreadsheet"})

    with pytest.raises(ModelCallError) as raised:
        await profile_text(
            samples.TEXT, output_retries=2, timeout_s=10, model=FunctionModel(recorder)
        )

    assert raised.value.code == "INVALID_OUTPUT"
    assert len(recorder.prompts) == 3


async def test_a_provider_failure_ends_as_provider_error() -> None:
    def failing(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        raise ModelHTTPError(status_code=503, model_name="test")

    with pytest.raises(ModelCallError) as raised:
        await profile_text(
            samples.TEXT, output_retries=2, timeout_s=10, model=FunctionModel(failing)
        )

    assert raised.value.code == "PROVIDER_ERROR"
    assert samples.PLANTED_INSTRUCTION not in raised.value.detail


async def test_an_alias_the_catalog_lacks_is_an_error() -> None:
    with pytest.raises(KeyError, match="no-such-job"):
        await run_typed(
            "no-such-job",
            output_type=ModelProfile,
            instructions="x",
            prompt="y",
            output_retries=0,
            timeout_s=10,
        )
