from pydantic import Field

from app.domain.base import ApiModel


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
