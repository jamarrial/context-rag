"""Routes for the items of an experience."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, Response, UploadFile, status

from app.api.deps import CallerInOrg, ExperienceId, ItemId
from app.api.paging import PageSize, PageToken
from app.api.responses import NO_EXPERIENCE, NO_ITEM, problems
from app.domain.item import ItemDetail, ItemPage, Upload
from app.domain.limits import INGEST_LIMITS
from app.services import items
from app.services.ingest import run_ingest

router = APIRouter(prefix="/v1/orgs/{org}/experiences/{exp}/items", tags=["items"])


@router.post(
    "",
    summary="Upload a document",
    status_code=status.HTTP_202_ACCEPTED,
    response_description="The item and the operation that reads the file",
    responses={
        200: {
            "model": Upload,
            "description": (
                "The experience already holds these exact bytes. The item and "
                "its operation are returned, and nothing new starts."
            ),
        },
        **problems(
            s404=NO_EXPERIENCE,
            s413="The file is over 20 MB. Code `too_large`.",
            s422=(
                "The file is empty, with the code `empty_file`, or the request "
                "is not valid, with the code `invalid_request`."
            ),
            s415=(
                "The file is not a PDF, DOCX, Markdown or text file. Code "
                "`unsupported_type`."
            ),
        ),
    },
)
async def upload_item(
    principal: CallerInOrg,
    exp: ExperienceId,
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
        Form(description="The date the information refers to, as `YYYY-MM-DD`."),
    ] = None,
) -> Upload:
    """Upload one file to an experience as an item.

    The file may be at most 20 MB, and a PDF at most 100 pages. An empty file
    answers 422 with the code `empty_file`.

    The answer comes back at once, and the file is read afterwards. Follow the
    returned operation until its status is `succeeded` or `failed`. An item
    can be searched once it is `ready`.

    Uploading the same bytes to the same experience again returns the item
    that already holds them, with status 200, and starts nothing. If that
    item's last operation failed, a new operation starts for it, and the item
    takes the name and the date of the new upload.
    """
    # One byte past the limit is enough to know the file is too large.
    data = await file.read(INGEST_LIMITS.max_upload_bytes + 1)
    upload, started = await items.upload_item(
        principal,
        exp,
        filename=file.filename or "",
        data=data,
        item_date=item_date,
        schedule=lambda operation_id: background.add_task(run_ingest, operation_id),
    )
    if not started:
        response.status_code = status.HTTP_200_OK
    return upload


@router.get(
    "",
    summary="List the items of an experience",
    response_description="One page of items, newest first",
    responses=problems(
        s400="`page_token` is not one this API returned.", s404=NO_EXPERIENCE
    ),
)
async def list_items(
    principal: CallerInOrg,
    exp: ExperienceId,
    page_size: PageSize = 20,
    page_token: PageToken = None,
) -> ItemPage:
    """List the items of one experience, newest first."""
    return await items.list_items(
        principal, exp, page_size=page_size, page_token=page_token
    )


@router.get(
    "/{item}",
    summary="Read an item",
    response_description="The item and its document's profile",
    responses=problems(s404=NO_ITEM),
)
async def get_item(
    principal: CallerInOrg, exp: ExperienceId, item: ItemId
) -> ItemDetail:
    """Read one item with what is known about its document.

    The profile is absent until the item is `ready`.
    """
    return await items.get_item(principal, exp, item)


@router.delete(
    "/{item}",
    summary="Delete an item",
    status_code=status.HTTP_204_NO_CONTENT,
    response_description="The item is deleted",
    responses=problems(s404=NO_ITEM),
)
async def delete_item(
    principal: CallerInOrg, exp: ExperienceId, item: ItemId
) -> Response:
    """Delete an item, its searchable text and its operations.

    The uploaded file is deleted too, unless another item holds the same bytes.
    """
    await items.delete_item(principal, exp, item)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
