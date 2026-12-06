"""The error responses routes declare, so the API description lists them."""

from typing import Any

from pydantic import BaseModel

from app.domain.problem import Problem

type Responses = dict[int | str, dict[str, Any]]


def problems(**described: str) -> Responses:
    """Declare error responses by status, each with what it means on this route.

    Args:
        **described: A description for each status, keyed as ``s404`` for 404.
            Every route also gets 422 for a request that is not valid and
            500 for a failure of the application.

    Returns:
        A mapping for a route's ``responses`` argument.
    """
    responses: Responses = {
        422: {
            "model": Problem,
            "description": "The request is not valid. Code `invalid_request`.",
        },
        500: {
            "model": Problem,
            "description": "The application failed. Code `internal_error`.",
        },
    }
    for key, description in described.items():
        responses[int(key.removeprefix("s"))] = {
            "model": Problem,
            "description": description,
        }
    return responses


def success(status: int, model: type[BaseModel], description: str) -> Responses:
    """Declare one more success response, beside the one the route returns by default.

    Args:
        status: The HTTP status of the response.
        model: The model of its body.
        description: What the status means on this route.

    Returns:
        A mapping to join with ``problems`` for a route's ``responses`` argument.
    """
    return {status: {"model": model, "description": description}}


NO_ORG = "No such organization."
NO_EXPERIENCE = "No such organization, or no such experience in it."
NO_ITEM = "No such organization, experience or item."
