"""The two query parameters every list route takes."""

from typing import Annotated

from fastapi import Query

PageSize = Annotated[
    int,
    Query(ge=1, le=100, description="How many to return on one page."),
]
PageToken = Annotated[
    str | None,
    Query(
        description=(
            "The `next_page_token` of the previous page. Leave it out for the "
            "first page."
        )
    ),
]
