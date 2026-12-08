from uuid import uuid4

import pytest
from httpx import AsyncClient

from app.domain.limits import INGEST_LIMITS
from tests.fakes import FakeProfiler, count
from tests.fixtures import samples

pytestmark = pytest.mark.anyio

LEASE = ("lease.md", samples.MARKDOWN.encode(), "text/markdown")


async def new_experience(client: AsyncClient) -> str:
    response = await client.post(
        "/v1/organizations/default/experiences",
        json={"experienceType": "loan_application"},
    )
    return f"/v1/organizations/default/experiences/{response.json()['id']}"


async def test_an_upload_returns_an_operation_that_ends_with_the_item(
    client: AsyncClient,
) -> None:
    base = await new_experience(client)

    accepted = await client.post(
        f"{base}/items", files={"file": LEASE}, data={"itemDate": "2026-01-01"}
    )
    started = accepted.json()
    finished = (await client.get(f"/v1/operations/{started['id']}")).json()
    item_id = started["metadata"]["itemId"]
    item = (await client.get(f"{base}/items/{item_id}")).json()
    found = await client.post(f"{base}:search", json={"query": "monthly rent"})

    assert accepted.status_code == 202
    assert set(started) == {"id", "done", "result", "metadata"}
    assert (started["done"], started["result"]) == (False, None)
    assert set(started["metadata"]) == {
        "type",
        "itemId",
        "state",
        "createTime",
        "startTime",
        "endTime",
    }
    assert (started["metadata"]["type"], started["metadata"]["state"]) == (
        "INGEST",
        "PENDING",
    )
    assert finished["done"] is True
    assert finished["metadata"]["state"] == "SUCCEEDED"
    assert finished["result"] == item
    assert set(item) == {
        "id",
        "experienceId",
        "type",
        "title",
        "mediaType",
        "sizeBytes",
        "contentHash",
        "itemDate",
        "state",
        "reviewRequired",
        "createTime",
    }
    assert (item["state"], item["type"], item["title"]) == (
        "READY",
        "DOCUMENT",
        "lease.md",
    )
    assert item["itemDate"] == "2026-01-01"
    assert found.json()["results"][0]["itemId"] == item_id


async def test_the_profile_is_its_own_route_under_the_item(client: AsyncClient) -> None:
    base = await new_experience(client)
    started = (await client.post(f"{base}/items", files={"file": LEASE})).json()
    item_id = started["metadata"]["itemId"]

    profile = await client.get(f"{base}/items/{item_id}/profile")
    missing = await client.get(f"{base}/items/{uuid4()}/profile")

    body = profile.json()
    assert profile.status_code == 200
    assert (body["title"], body["titleSource"], body["layer"]) == (
        "Lease Agreement",
        "PARSE",
        "INSTANCE",
    )
    assert body["schemaVersion"] == 2
    assert body["documentKind"] == "OTHER"
    assert {"textCharacterCount", "sentCharacterCount", "keyFieldsDropped"} <= set(body)
    assert body["sections"][0]["reference"].startswith("#/texts/")
    assert (missing.status_code, missing.json()["code"]) == (404, "ITEM_NOT_FOUND")


async def test_a_profile_that_does_not_exist_yet_answers_404(
    client: AsyncClient,
) -> None:
    base = await new_experience(client)
    failed = (
        await client.post(
            f"{base}/items", files={"file": ("stub.pdf", b"%PDF-1.4 not really")}
        )
    ).json()

    response = await client.get(f"{base}/items/{failed['metadata']['itemId']}/profile")

    assert (response.status_code, response.json()["code"]) == (404, "PROFILE_NOT_FOUND")


async def test_the_same_file_again_answers_200_with_the_finished_operation(
    client: AsyncClient, profiler: FakeProfiler
) -> None:
    base = await new_experience(client)
    first = await client.post(f"{base}/items", files={"file": LEASE})

    again = await client.post(f"{base}/items", files={"file": LEASE})

    assert (first.status_code, again.status_code) == (202, 200)
    assert again.json()["id"] == first.json()["id"]
    assert again.json()["done"] is True
    assert again.json()["result"]["id"] == first.json()["metadata"]["itemId"]
    assert len(profiler.texts) == 1


async def test_a_file_type_that_is_not_accepted_answers_415(
    client: AsyncClient,
) -> None:
    base = await new_experience(client)

    response = await client.post(
        f"{base}/items", files={"file": ("sheet.xlsx", b"PK\x03\x04")}
    )

    assert response.status_code == 415
    assert response.json()["code"] == "UNSUPPORTED_TYPE"
    assert await count("instance_item") == 0


async def test_a_file_over_the_limit_answers_413(client: AsyncClient) -> None:
    base = await new_experience(client)
    too_large = b"x" * (INGEST_LIMITS.max_upload_bytes + 1)

    response = await client.post(
        f"{base}/items", files={"file": ("big.txt", too_large)}
    )

    assert response.status_code == 413
    assert response.json()["code"] == "TOO_LARGE"
    assert await count("instance_item") == 0


async def test_an_empty_file_or_no_file_answers_422(client: AsyncClient) -> None:
    base = await new_experience(client)

    empty = await client.post(f"{base}/items", files={"file": ("empty.txt", b"")})
    missing = await client.post(f"{base}/items", data={"itemDate": "2026-01-01"})
    bad_date = await client.post(
        f"{base}/items", files={"file": LEASE}, data={"itemDate": "yesterday"}
    )

    assert (empty.status_code, empty.json()["code"]) == (422, "EMPTY_FILE")
    assert (missing.status_code, missing.json()["code"]) == (422, "INVALID_REQUEST")
    assert missing.json()["errors"][0]["field"] == "body.file"
    assert bad_date.json()["errors"][0]["field"] == "body.itemDate"


async def test_an_unreadable_file_ends_as_an_operation_whose_result_is_an_error(
    client: AsyncClient,
) -> None:
    base = await new_experience(client)

    accepted = await client.post(
        f"{base}/items", files={"file": ("stub.pdf", b"%PDF-1.4 not really")}
    )
    started = accepted.json()
    finished = (await client.get(f"/v1/operations/{started['id']}")).json()
    item = (await client.get(f"{base}/items/{started['metadata']['itemId']}")).json()

    assert accepted.status_code == 202
    assert finished["done"] is True
    assert finished["metadata"]["state"] == "FAILED"
    assert set(finished["result"]) == {"code", "message", "details"}
    assert finished["result"]["code"] == "UNREADABLE"
    assert item["state"] == "FAILED"


async def test_items_are_listed_and_deleted(client: AsyncClient) -> None:
    base = await new_experience(client)
    first = (await client.post(f"{base}/items", files={"file": LEASE})).json()
    second = (
        await client.post(f"{base}/items", files={"file": ("bill.txt", samples.TEXT)})
    ).json()
    first_id, second_id = first["metadata"]["itemId"], second["metadata"]["itemId"]

    listed = (await client.get(f"{base}/items", params={"maxPageSize": 1})).json()
    deleted = await client.delete(f"{base}/items/{first_id}")
    after = (await client.get(f"{base}/items")).json()
    gone = await client.get(f"{base}/items/{first_id}")

    assert [item["id"] for item in listed["results"]] == [second_id]
    assert listed["nextPageToken"]
    assert (deleted.status_code, deleted.content) == (204, b"")
    assert [item["id"] for item in after["results"]] == [second_id]
    assert (gone.status_code, gone.json()["code"]) == (404, "ITEM_NOT_FOUND")
    assert await count("instance_chunk", item_id=first_id) == 0


async def test_an_item_or_operation_that_does_not_exist_answers_404(
    client: AsyncClient,
) -> None:
    base = await new_experience(client)

    item = await client.get(f"{base}/items/{uuid4()}")
    operation = await client.get(f"/v1/operations/{uuid4()}")

    assert (item.status_code, item.json()["code"]) == (404, "ITEM_NOT_FOUND")
    assert (operation.status_code, operation.json()["code"]) == (
        404,
        "OPERATION_NOT_FOUND",
    )
