import re
from enum import StrEnum
from typing import Any, Literal, get_args, get_origin

import pytest

from app.api.app import create_app
from app.domain.base import ApiModel
from app.domain.states import listed

DOCUMENT = create_app().openapi()
SCHEMAS: dict[str, Any] = DOCUMENT["components"]["schemas"]
# Names the API used before it followed the book. None may come back.
OLD_NAMES = {
    "createdAt",
    "startedAt",
    "finishedAt",
    "deletedAt",
    "kind",
    "docKind",
    "ref",
    "topK",
    "pageSize",
    "org",
    "exp",
    "op",
    "hits",
    "textCharsTotal",
    "textCharsSent",
    "charStart",
    "charEnd",
}


def api_models() -> list[type[ApiModel]]:
    found: list[type[ApiModel]] = []
    queue = list(ApiModel.__subclasses__())
    while queue:
        model = queue.pop()
        found.append(model)
        queue.extend(model.__subclasses__())
    return [model for model in found if model.__module__.startswith("app.domain")]


def names() -> list[tuple[str, str]]:
    """Every name a caller sees: properties of schemas, and parameters of routes."""
    found = [
        (f"{schema}.{name}", name)
        for schema, body in SCHEMAS.items()
        for name in body.get("properties", {})
    ]
    for path, operations in DOCUMENT["paths"].items():
        for method, operation in operations.items():
            found += [
                (f"{method.upper()} {path} {parameter['name']}", parameter["name"])
                for parameter in operation.get("parameters", [])
            ]
    return found


def descriptions() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []

    def walk(where: str, node: Any) -> None:
        if isinstance(node, dict):
            text = node.get("description")
            if isinstance(text, str):
                found.append((where, text))
            for key, value in node.items():
                walk(f"{where}/{key}", value)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(f"{where}/{index}", value)

    walk("", DOCUMENT)
    return found


def python_field_names() -> set[str]:
    return {
        name for model in api_models() for name in model.model_fields if "_" in name
    } | {
        "max_page_size",
        "page_token",
        "next_page_token",
        "include_deleted",
        "item_date",
    }


def test_every_name_a_caller_sees_is_camel_case() -> None:
    assert [where for where, name in names() if "_" in name] == []


def test_no_name_from_before_the_book_is_left() -> None:
    assert [where for where, name in names() if name in OLD_NAMES] == []
    assert [where for where, name in names() if name == "status"] == ["Problem.status"]


def test_no_path_abbreviates() -> None:
    paths = list(DOCUMENT["paths"])

    assert all(path.startswith("/v1/") for path in paths)
    assert [
        path for path in paths if re.search(r"/orgs/|\{org\}|\{exp\}|\{op\}", path)
    ] == []
    assert any(path.startswith("/v1/organizations/{organization}/") for path in paths)


def test_no_field_is_an_enum_type() -> None:
    def enums(where: str, node: Any) -> list[str]:
        if isinstance(node, dict):
            here = [where] if "enum" in node or "const" in node else []
            return here + [
                found
                for key, value in node.items()
                for found in enums(f"{where}/{key}", value)
            ]
        if isinstance(node, list):
            return [
                found
                for index, value in enumerate(node)
                for found in enums(f"{where}/{index}", value)
            ]
        return []

    assert enums("", DOCUMENT) == []


def test_no_description_names_a_field_in_snake_case() -> None:
    old = python_field_names()
    found = [
        (where, token)
        for where, text in descriptions()
        for token in re.findall(r"`([a-z]+(?:_[a-z]+)+)`", text)
        if token in old
    ]

    assert found == []


def enum_fields() -> list[tuple[type[ApiModel], str, type[StrEnum]]]:
    def members(annotation: Any) -> type[StrEnum] | None:
        if isinstance(annotation, type) and issubclass(annotation, StrEnum):
            return annotation
        for inner in get_args(annotation):
            found = members(inner)
            if found is not None:
                return found
        return None

    return [
        (model, name, found)
        for model in api_models()
        for name, field in model.model_fields.items()
        if (found := members(field.annotation)) is not None
    ]


def test_some_fields_are_backed_by_an_enum() -> None:
    backed = {(model.__name__, name) for model, name, _ in enum_fields()}

    assert {("Item", "state"), ("Item", "type"), ("OperationError", "code")} <= backed
    assert ("DocumentProfile", "document_kind") in backed


@pytest.mark.parametrize(
    ("model", "name", "members"),
    enum_fields(),
    ids=lambda value: getattr(value, "__name__", str(value)),
)
def test_a_field_backed_by_an_enum_lists_every_value_in_its_description(
    model: type[ApiModel], name: str, members: type[StrEnum]
) -> None:
    description = model.model_fields[name].description or ""

    assert all(member.value == member.value.upper() for member in members)
    missing = [
        member.value for member in members if f"`{member.value}`" not in description
    ]
    assert missing == [], f"{model.__name__}.{name} should list {listed(members)}"


def literal_fields() -> list[tuple[type[ApiModel], str, tuple[str, ...]]]:
    def values(annotation: Any) -> tuple[str, ...]:
        if get_origin(annotation) is Literal:
            return tuple(get_args(annotation))
        for inner in get_args(annotation):
            found = values(inner)
            if found:
                return found
        return ()

    return [
        (model, name, found)
        for model in api_models()
        for name, field in model.model_fields.items()
        if (found := values(field.annotation))
    ]


@pytest.mark.parametrize(
    ("model", "name", "allowed"),
    literal_fields(),
    ids=lambda value: getattr(value, "__name__", str(value)),
)
def test_a_field_with_fixed_values_lists_each_in_its_description(
    model: type[ApiModel], name: str, allowed: tuple[str, ...]
) -> None:
    description = model.model_fields[name].description or ""

    assert all(value == value.upper() for value in allowed)
    assert [value for value in allowed if f"`{value}`" not in description] == []


def test_a_list_answers_results_and_a_next_page_token() -> None:
    for name in ("ExperiencePage", "ItemPage"):
        assert set(SCHEMAS[name]["properties"]) == {"results", "nextPageToken"}


def test_an_operation_has_the_four_fields_of_the_book() -> None:
    assert set(SCHEMAS["Operation"]["properties"]) == {
        "id",
        "done",
        "result",
        "metadata",
    }
    assert set(SCHEMAS["OperationError"]["properties"]) == {
        "code",
        "message",
        "details",
    }
