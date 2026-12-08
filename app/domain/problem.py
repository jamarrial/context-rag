"""The shape of every error the API returns: RFC 9457 problem details."""

from pydantic import Field

from app.domain.base import ApiModel


class FieldProblem(ApiModel):
    """One part of a request that is not valid."""

    field: str
    """Where the fault is, such as `body.experienceType` or `query.maxPageSize`."""

    message: str
    """What is wrong with it."""


class Problem(ApiModel):
    """An error, in the form of RFC 9457 problem details."""

    type: str = "about:blank"
    """A URI that names the kind of problem. Always `about:blank`: use `code` to tell problems apart."""

    title: str
    """A short name for the HTTP status, such as `Not Found`."""

    status: int = Field(ge=400, le=599)
    """The HTTP status code of the response."""

    detail: str
    """One sentence on what went wrong, for a person."""

    code: str
    """A stable name for the reason, for a program to branch on, such as `experience_not_found`."""

    errors: list[FieldProblem] | None = None
    """Each invalid part of the request. Present only when `code` is `INVALID_REQUEST`."""
