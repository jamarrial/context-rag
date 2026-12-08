from typing import Annotated

import pytest
from pydantic import Field

from app.domain.base import AS_STRING, ApiModel, ApiRequest
from app.domain.states import ItemState


class Citation(ApiModel):
    """A quoted passage and where it sits in its source document."""

    quote: str
    """The exact words relied on."""

    page: int = Field(ge=1)
    """Page number, counted from 1."""

    label: str = Field(default="", description="Set in Field.")
    """Written under the field."""


def test_the_string_under_a_field_becomes_its_schema_description() -> None:
    properties = Citation.model_json_schema()["properties"]

    assert properties["quote"]["description"] == "The exact words relied on."
    assert properties["page"]["description"] == "Page number, counted from 1."
    assert properties["page"]["minimum"] == 1


def test_a_description_given_to_field_wins() -> None:
    properties = Citation.model_json_schema()["properties"]

    assert properties["label"]["description"] == "Set in Field."


class Row:
    """Stands in for a table row: attributes under Python's names."""

    def __init__(self) -> None:
        self.size_bytes = 3
        self.create_time = "2026-12-07T09:00:00Z"


class Stored(ApiModel):
    size_bytes: int
    """The size, in bytes."""

    create_time: str
    """When it was created."""


class Asked(ApiRequest):
    max_results: int = 5
    """The most to return."""


def test_a_field_is_snake_case_in_python_and_camel_case_in_json() -> None:
    stored = Stored(size_bytes=3, create_time="now")

    assert stored.model_dump(by_alias=True) == {"sizeBytes": 3, "createTime": "now"}
    assert stored.model_dump() == {"size_bytes": 3, "create_time": "now"}
    assert set(Stored.model_json_schema()["properties"]) == {"sizeBytes", "createTime"}


def test_a_model_is_built_from_a_row_by_its_python_names() -> None:
    stored = Stored.model_validate(Row(), from_attributes=True)

    assert (stored.size_bytes, stored.create_time) == (3, "2026-12-07T09:00:00Z")


def test_a_request_model_reads_camel_case_and_ignores_the_python_name() -> None:
    assert Asked.model_validate({"maxResults": 2}).max_results == 2
    assert Asked.model_validate({"max_results": 2}).max_results == 5


def test_a_fixed_set_is_a_plain_string_in_the_schema_and_still_checked() -> None:
    class Kept(ApiModel):
        state: Annotated[ItemState, AS_STRING]
        """`PENDING`, `READY` or `FAILED`."""

    assert Kept.model_json_schema()["properties"]["state"] == {
        "type": "string",
        "description": "`PENDING`, `READY` or `FAILED`.",
    }
    assert Kept(state=ItemState.READY).state == "READY"
    with pytest.raises(ValueError, match="state"):
        Kept.model_validate({"state": "ready"})
