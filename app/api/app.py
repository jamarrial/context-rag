"""Build the FastAPI application."""

import tomllib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from fastapi.routing import APIRoute

from app.api import experiences, items, operations, search
from app.api.errors import PROBLEM_MEDIA_TYPE, install_error_handlers
from app.services import lifecycle

PYPROJECT = Path(__file__).resolve().parent.parent.parent / "pyproject.toml"
DESCRIPTION = (
    "Check one instance against one policy. Create an experience, upload its "
    "documents as items, and search within it. Every error is an RFC 9457 "
    "problem-details response with a stable `code`."
)
TAGS = [
    {
        "name": "experiences",
        "description": "One instance to be checked against a policy.",
    },
    {"name": "items", "description": "The uploaded documents of an experience."},
    {"name": "search", "description": "Find passages within one experience."},
    {
        "name": "operations",
        "description": "Follow work that finishes after its request.",
    },
]


def project_version() -> str:
    """Return the version in ``pyproject.toml``."""
    with PYPROJECT.open("rb") as file:
        return str(tomllib.load(file)["project"]["version"])


def _operation_id(route: APIRoute) -> str:
    """Name an operation after its route function, such as ``upload_item``."""
    return route.name


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    await lifecycle.startup()
    yield
    await lifecycle.shutdown()


def _describe_problems(schema: dict[str, Any]) -> None:
    """Give every error response the media type the handlers answer with."""
    for path in schema.get("paths", {}).values():
        for operation in path.values():
            for status, response in operation.get("responses", {}).items():
                content = response.get("content", {})
                if status.startswith(("4", "5")) and "application/json" in content:
                    content[PROBLEM_MEDIA_TYPE] = content.pop("application/json")


def _references(node: object) -> set[str]:
    """Return the name of every schema that ``node`` points to."""
    if isinstance(node, dict):
        found = {
            value.rsplit("/", 1)[-1]
            for key, value in node.items()
            if key == "$ref" and isinstance(value, str)
        }
        return found.union(*(_references(value) for value in node.values()))
    if isinstance(node, list):
        return set().union(*(_references(value) for value in node))
    return set()


def _drop_unused_schemas(schema: dict[str, Any]) -> None:
    """Remove every schema that nothing points to.

    A field that holds one of a fixed set is described as a string, which
    leaves the definition of its enum behind, unused.
    """
    schemas = schema.get("components", {}).get("schemas", {})
    while True:
        used = _references(schema.get("paths", {})) | _references(schemas)
        unused = [name for name in schemas if name not in used]
        if not unused:
            return
        for name in unused:
            del schemas[name]


def create_app() -> FastAPI:
    """Build the application with its routes and error handlers.

    Building it reads no settings, opens no connection and loads no model.
    Those happen when the application starts or on first use.
    """
    app = FastAPI(
        title="Context RAG",
        version=project_version(),
        description=DESCRIPTION,
        openapi_tags=TAGS,
        lifespan=_lifespan,
        generate_unique_id_function=_operation_id,
    )
    # The search route comes first: its path extends the path of one experience.
    for module in (search, experiences, items, operations):
        app.include_router(module.router)
    install_error_handlers(app)

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            schema = get_openapi(
                title=app.title,
                version=app.version,
                description=app.description,
                tags=app.openapi_tags,
                routes=app.routes,
            )
            _describe_problems(schema)
            _drop_unused_schemas(schema)
            app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]
    return app
