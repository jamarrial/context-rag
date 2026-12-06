from uuid import uuid4

import pytest
from httpx import AsyncClient

from tests.fixtures import samples

pytestmark = pytest.mark.anyio


async def experience_with_files(client: AsyncClient) -> str:
    created = await client.post(
        "/v1/orgs/default/experiences", json={"experience_type": "loan_application"}
    )
    base = f"/v1/orgs/default/experiences/{created.json()['id']}"
    for name, data in (("lease.md", samples.MARKDOWN), ("bill.txt", samples.TEXT)):
        await client.post(f"{base}/items", files={"file": (name, data.encode())})
    return base


async def test_a_search_returns_hits_with_scores_and_a_locator(
    client: AsyncClient,
) -> None:
    base = await experience_with_files(client)

    response = await client.post(
        f"{base}:search", json={"query": "What is the monthly rent?", "top_k": 2}
    )

    hits = response.json()["hits"]
    assert response.status_code == 200
    assert len(hits) == 2
    assert set(hits[0]) == {
        "chunk_id",
        "item_id",
        "item_title",
        "text",
        "locator",
        "rerank_score",
        "fused_score",
        "vector_rank",
        "keyword_rank",
    }
    assert "1,450 dollars" in hits[0]["text"]
    assert hits[0]["item_title"] == "lease.md"
    assert hits[0]["locator"]["headings"] == ["Lease Agreement", "Rent"]
    assert hits[0]["locator"]["items"][0]["ref"] == "#/texts/3"


async def test_a_search_request_is_validated(client: AsyncClient) -> None:
    base = await experience_with_files(client)

    empty = await client.post(f"{base}:search", json={"query": ""})
    too_many = await client.post(f"{base}:search", json={"query": "rent", "top_k": 99})

    for response, field in ((empty, "body.query"), (too_many, "body.top_k")):
        assert response.status_code == 422
        assert response.json()["code"] == "invalid_request"
        assert response.json()["errors"][0]["field"] == field


async def test_only_the_experience_in_the_route_is_searched(
    client: AsyncClient,
) -> None:
    searched = await experience_with_files(client)
    other = await experience_with_files(client)

    here = (await client.post(f"{searched}:search", json={"query": "rent bill"})).json()
    there = (await client.post(f"{other}:search", json={"query": "rent bill"})).json()

    assert here["hits"]
    assert {hit["item_id"] for hit in here["hits"]}.isdisjoint(
        {hit["item_id"] for hit in there["hits"]}
    )


async def test_an_unknown_experience_cannot_be_searched(client: AsyncClient) -> None:
    response = await client.post(
        f"/v1/orgs/default/experiences/{uuid4()}:search", json={"query": "rent"}
    )

    assert response.status_code == 404
    assert response.json()["code"] == "experience_not_found"
