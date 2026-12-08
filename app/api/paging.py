"""The two query parameters every list route takes."""

from typing import Annotated

from fastapi import Query

MaxPageSize = Annotated[
    int,
    Query(
        alias="maxPageSize",
        ge=0,
        description=(
            "The most results to return on one page. A page may hold fewer. "
            "Leave it out, or send 0, for 20. A number over 100 is read as 100."
        ),
    ),
]
PageToken = Annotated[
    str | None,
    Query(
        alias="pageToken",
        max_length=1024,
        description=(
            "The `nextPageToken` of the previous page. Leave it out for the "
            "first page. A token stops working an hour after it was made, and "
            "when the application restarts."
        ),
    ),
]
