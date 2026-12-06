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
        "/v1/orgs/default/experiences", json={"experience_type": "loan_application"}
    )
    return f"/v1/orgs/default/experiences/{response.json()['id']}"


async def test_an_upload_is_accepted_read_in_the_background_and_searchable(
    client: AsyncClient,
) -> None:
    base = await new_experience(client)

    accepted = await client.post(
        f"{base}/items", files={"file": LEASE}, data={"item_date": "2026-01-01"}
    )
    upload = accepted.json()
    operation = await client.get(f"/v1/operations/{upload['operation']['id']}")
    item = await client.get(f"{base}/items/{upload['item']['id']}")
    found = await client.post(f"{base}:search", json={"query": "monthly rent"})

    assert accepted.status_code == 202
    assert upload["item"]["status"] == "pending"
    assert upload["item"]["title"] == "lease.md"
    assert upload["item"]["item_date"] == "2026-01-01"
    assert upload["operation"]["status"] == "pending"
    assert operation.json()["status"] == "succeeded"
    assert operation.json()["item_id"] == upload["item"]["id"]
    assert item.json()["status"] == "ready"
    assert item.json()["profile"]["title"] == "Lease Agreement"
    assert item.json()["profile"]["layer"] == "instance"
    assert found.json()["hits"][0]["item_id"] == upload["item"]["id"]


async def test_the_same_file_again_answers_200_and_starts_nothing(
    client: AsyncClient, profiler: FakeProfiler
) -> None:
    base = await new_experience(client)
    first = await client.post(f"{base}/items", files={"file": LEASE})

    again = await client.post(f"{base}/items", files={"file": LEASE})

    assert (first.status_code, again.status_code) == (202, 200)
    assert again.json()["item"]["id"] == first.json()["item"]["id"]
    assert again.json()["operation"]["id"] == first.json()["operation"]["id"]
    assert again.json()["operation"]["status"] == "succeeded"
    assert len(profiler.texts) == 1


async def test_a_file_type_that_is_not_accepted_answers_415(
    client: AsyncClient,
) -> None:
    base = await new_experience(client)

    response = await client.post(
        f"{base}/items", files={"file": ("sheet.xlsx", b"PK\x03\x04")}
    )

    assert response.status_code == 415
    assert response.json()["code"] == "unsupported_type"
    assert await count("instance_item") == 0


async def test_a_file_over_the_limit_answers_413(client: AsyncClient) -> None:
    base = await new_experience(client)
    too_large = b"x" * (INGEST_LIMITS.max_upload_bytes + 1)

    response = await client.post(
        f"{base}/items", files={"file": ("big.txt", too_large)}
    )

    assert response.status_code == 413
    assert response.json()["code"] == "too_large"
    assert await count("instance_item") == 0


async def test_an_empty_file_or_no_file_answers_422(client: AsyncClient) -> None:
    base = await new_experience(client)

    empty = await client.post(f"{base}/items", files={"file": ("empty.txt", b"")})
    missing = await client.post(f"{base}/items", data={"item_date": "2026-01-01"})
    bad_date = await client.post(
        f"{base}/items", files={"file": LEASE}, data={"item_date": "yesterday"}
    )

    assert (empty.status_code, empty.json()["code"]) == (422, "empty_file")
    assert (missing.status_code, missing.json()["code"]) == (422, "invalid_request")
    assert missing.json()["errors"][0]["field"] == "body.file"
    assert bad_date.json()["errors"][0]["field"] == "body.item_date"


async def test_an_unreadable_file_ends_as_a_failed_operation_with_a_code(
    client: AsyncClient,
) -> None:
    base = await new_experience(client)

    accepted = await client.post(
        f"{base}/items", files={"file": ("stub.pdf", b"%PDF-1.4 not really")}
    )
    upload = accepted.json()
    operation = await client.get(f"/v1/operations/{upload['operation']['id']}")
    item = await client.get(f"{base}/items/{upload['item']['id']}")

    assert accepted.status_code == 202
    assert operation.json()["status"] == "failed"
    assert operation.json()["error"]["code"] == "unreadable"
    assert item.json()["status"] == "failed"
    assert item.json()["profile"] is None


async def test_items_are_listed_and_deleted(client: AsyncClient) -> None:
    base = await new_experience(client)
    first = (await client.post(f"{base}/items", files={"file": LEASE})).json()
    second = (
        await client.post(f"{base}/items", files={"file": ("bill.txt", samples.TEXT)})
    ).json()

    listed = (await client.get(f"{base}/items", params={"page_size": 1})).json()
    deleted = await client.delete(f"{base}/items/{first['item']['id']}")
    after = (await client.get(f"{base}/items")).json()
    gone = await client.get(f"{base}/items/{first['item']['id']}")

    assert [item["id"] for item in listed["items"]] == [second["item"]["id"]]
    assert listed["next_page_token"]
    assert deleted.status_code == 204
    assert [item["id"] for item in after["items"]] == [second["item"]["id"]]
    assert (gone.status_code, gone.json()["code"]) == (404, "item_not_found")
    assert await count("instance_chunk", item_id=first["item"]["id"]) == 0


async def test_an_item_or_operation_that_does_not_exist_answers_404(
    client: AsyncClient,
) -> None:
    base = await new_experience(client)

    item = await client.get(f"{base}/items/{uuid4()}")
    operation = await client.get(f"/v1/operations/{uuid4()}")

    assert (item.status_code, item.json()["code"]) == (404, "item_not_found")
    assert (operation.status_code, operation.json()["code"]) == (
        404,
        "operation_not_found",
    )
