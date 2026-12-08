"""Turn every error into an RFC 9457 problem-details response."""

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.domain.errors import (
    DomainError,
    NotFoundError,
    PreconditionFailedError,
    TooLargeError,
    UnsupportedTypeError,
)
from app.domain.problem import FieldProblem, Problem

PROBLEM_MEDIA_TYPE = "application/problem+json"
logger = logging.getLogger(__name__)

# A refusal is 422 unless its code is listed here.
STATUS_BY_CODE = {"INVALID_PAGE_TOKEN": HTTPStatus.BAD_REQUEST}
HTTP_CODES = {
    HTTPStatus.NOT_FOUND: "NOT_FOUND",
    HTTPStatus.METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
}


def problem_response(
    status: HTTPStatus,
    *,
    code: str,
    detail: str,
    errors: list[FieldProblem] | None = None,
) -> JSONResponse:
    """Build a problem-details response.

    Args:
        status: The HTTP status.
        code: The stable, machine-readable reason.
        detail: One sentence for a person.
        errors: The invalid parts of the request, for a validation failure.
    """
    problem = Problem(
        title=status.phrase,
        status=status.value,
        detail=detail,
        code=code,
        errors=errors,
    )
    return JSONResponse(
        problem.model_dump(mode="json", exclude_none=True),
        status_code=status.value,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def _status_of(error: DomainError) -> HTTPStatus:
    if isinstance(error, NotFoundError):
        return HTTPStatus.NOT_FOUND
    if isinstance(error, PreconditionFailedError):
        return HTTPStatus.PRECONDITION_FAILED
    if isinstance(error, TooLargeError):
        return HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    if isinstance(error, UnsupportedTypeError):
        return HTTPStatus.UNSUPPORTED_MEDIA_TYPE
    return STATUS_BY_CODE.get(error.code, HTTPStatus.UNPROCESSABLE_ENTITY)


async def _domain_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, DomainError)
    return problem_response(_status_of(error), code=error.code, detail=error.detail)


async def _validation_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestValidationError)
    errors = [
        FieldProblem(
            field=".".join(str(part) for part in fault["loc"]), message=fault["msg"]
        )
        for fault in error.errors()
    ]
    return problem_response(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        code="INVALID_REQUEST",
        detail="The request is not valid. `errors` lists each fault.",
        errors=errors,
    )


async def _http_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)
    status = HTTPStatus(error.status_code)
    return problem_response(
        status,
        code=HTTP_CODES.get(status, f"HTTP_{status.value}"),
        detail=str(error.detail),
    )


async def _unexpected_error(request: Request, error: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return problem_response(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        code="INTERNAL_ERROR",
        detail="The request could not be completed.",
    )


def install_error_handlers(app: FastAPI) -> None:
    """Make every error ``app`` returns a problem-details response."""
    app.add_exception_handler(DomainError, _domain_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
