"""Routes for the items of an experience."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, Response, UploadFile, status

from app.api.deps import CallerInOrganization, ExperienceId, ItemId
from app.api.paging import MaxPageSize, PageToken
from app.api.responses import (
    BAD_PAGE_TOKEN,
    NO_ITEM,
    NO_LIVE_EXPERIENCE,
    problems,
    success,
)
from app.domain.item import Item, ItemPage
from app.domain.limits import INGEST_LIMITS
from app.domain.operation import Operation
from app.domain.paging import page_size
from app.domain.profile import DocumentProfile
from app.services import items
from app.services.ingest import run_ingest

router = APIRouter(
    prefix="/v1/organizations/{organization}/experiences/{experience}/items",
    tags=["items"],
)


@router.post(
    "",
    summary="Upload a document",
    status_code=status.HTTP_202_ACCEPTED,
    response_description="The operation that reads the file",
    responses=success(
        200,
        Operation,
        "The experience already holds these exact bytes. The operation of the "
        "item that holds them is returned, and nothing new starts.",
    )
    | problems(
        s404=NO_LIVE_EXPERIENCE,
        s413="The file is over 20 MB. Code `TOO_LARGE`.",
        s422=(
            "The file is empty, with the code `EMPTY_FILE`, or the request "
            "is not valid, with the code `INVALID_REQUEST`."
        ),
        s415=(
            "The file is not a PDF, DOCX, Markdown or text file. Code "
            "`UNSUPPORTED_TYPE`."
        ),
    ),
)
async def upload_item(
    principal: CallerInOrganization,
    experience: ExperienceId,
    background: BackgroundTasks,
    response: Response,
    file: Annotated[
        UploadFile,
        File(
            description=(
                "A PDF, DOCX, Markdown or text file, named with its extension: "
                "`.pdf`, `.docx`, `.md`, `.markdown` or `.txt`."
            )
        ),
    ],
    item_date: Annotated[
        date | None,
        Form(
            alias="itemDate",
            description="The date the information refers to, as `YYYY-MM-DD`.",
        ),
    ] = None,
) -> Operation:
    """Upload one file to an experience. The answer is a long-running operation.

    The file may be at most 20 MB, and a PDF at most 100 pages. An empty file
    answers 422 with the code `EMPTY_FILE`.

    The answer comes back at once, and the file is read afterwards. Its
    `metadata.itemId` names the item the file became. Ask for the operation
    until `done` is true: `result` is then the item, or an error.

    Uploading the same bytes to the same experience again returns the
    operation of the item that already holds them, with status 200, and starts
    nothing. If that item's last operation failed, a new operation starts for
    it, and the item takes the name and the date of the new upload.
    """
    # One byte past the limit is enough to know the file is too large.
    data = await file.read(INGEST_LIMITS.max_upload_bytes + 1)
    operation, started = await items.upload_item(
        principal,
        experience,
        filename=file.filename or "",
        data=data,
        item_date=item_date,
        schedule=lambda operation_id: background.add_task(run_ingest, operation_id),
    )
    if not started:
        response.status_code = status.HTTP_200_OK
    return operation


@router.get(
    "",
    summary="List the items of an experience",
    response_description="One page of items, newest first",
    responses=problems(s400=BAD_PAGE_TOKEN, s404=NO_LIVE_EXPERIENCE),
)
async def list_items(
    principal: CallerInOrganization,
    experience: ExperienceId,
    max_page_size: MaxPageSize = 0,
    page_token: PageToken = None,
) -> ItemPage:
    """List the items of one experience, newest first.

    The list has ended when `nextPageToken` is `null`.
    """
    return await items.list_items(
        principal,
        experience,
        page_size=page_size(max_page_size),
        page_token=page_token,
    )


@router.get(
    "/{item}",
    summary="Read an item",
    response_description="The item",
    responses=problems(s404=NO_ITEM),
)
async def get_item(
    principal: CallerInOrganization, experience: ExperienceId, item: ItemId
) -> Item:
    """Read one item. What is known about its document is its profile, a route below it."""
    return await items.get_item(principal, experience, item)


@router.get(
    "/{item}/profile",
    summary="Read an item's profile",
    response_description="What is known about the item's document",
    responses=problems(
        s404=(
            "No such organization, experience or item, or the item has no "
            "profile yet. Code `ORGANIZATION_NOT_FOUND`, `EXPERIENCE_NOT_FOUND`, "
            "`ITEM_NOT_FOUND` or `PROFILE_NOT_FOUND`."
        )
    ),
)
async def get_profile(
    principal: CallerInOrganization, experience: ExperienceId, item: ItemId
) -> DocumentProfile:
    """Read the profile of an item's document: facts read from the file, and what a model judged.

    An item has one profile and it has no id of its own. It exists once the
    item's `state` is `READY`.
    """
    return await items.get_profile(principal, experience, item)


@router.delete(
    "/{item}",
    summary="Delete an item",
    status_code=status.HTTP_204_NO_CONTENT,
    response_description="The item is deleted",
    responses=problems(s404=NO_ITEM),
)
async def delete_item(
    principal: CallerInOrganization, experience: ExperienceId, item: ItemId
) -> Response:
    """Delete an item for good, with its profile, its searchable text and its operations.

    The uploaded file is deleted too, unless another item holds the same bytes.
    """
    await items.delete_item(principal, experience, item)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
