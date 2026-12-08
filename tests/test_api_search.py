from uuid import uuid4

import pytest
from httpx import AsyncClient

from tests.fixtures import samples

pytestmark = pytest.mark.anyio


async def experience_with_files(client: AsyncClient) -> str:
    created = await client.post(
        "/v1/organizations/default/experiences",
        json={"experienceType": "loan_application"},
    )
    base = f"/v1/organizations/default/experiences/{created.json()['id']}"
    for name, data in (("lease.md", samples.MARKDOWN), ("bill.txt", samples.TEXT)):
        await client.post(f"{base}/items", files={"file": (name, data.encode())})
    return base


async def test_a_search_returns_results_with_scores_and_a_locator(
    client: AsyncClient,
) -> None:
    base = await experience_with_files(client)

    response = await client.post(
        f"{base}:search", json={"query": "What is the monthly rent?", "maxResults": 2}
    )

    results = response.json()["results"]
    assert response.status_code == 200
    assert len(results) == 2
    assert set(results[0]) == {
        "chunkId",
        "itemId",
        "itemTitle",
        "text",
        "locator",
        "rerankScore",
        "fusedScore",
        "vectorRank",
        "keywordRank",
    }
    assert "1,450 dollars" in results[0]["text"]
    assert results[0]["itemTitle"] == "lease.md"
    assert results[0]["locator"]["headings"] == ["Lease Agreement", "Rent"]
    assert results[0]["locator"]["items"][0]["reference"] == "#/texts/3"


async def test_a_search_request_is_validated(client: AsyncClient) -> None:
    base = await experience_with_files(client)

    empty = await client.post(f"{base}:search", json={"query": ""})
    too_many = await client.post(
        f"{base}:search", json={"query": "rent", "maxResults": 99}
    )
    snake = await client.post(
        f"{base}:search", json={"query": "rent", "max_results": 1}
    )

    null = await client.post(
        f"{base}:search", json={"query": "rent", "maxResults": None}
    )

    for response, field in ((empty, "body.query"), (too_many, "body.maxResults")):
        assert response.status_code == 422
        assert response.json()["code"] == "INVALID_REQUEST"
        assert response.json()["errors"][0]["field"] == field
    assert len(snake.json()["results"]) > 1
    assert null.json() == snake.json()


async def test_only_the_experience_in_the_route_is_searched(
    client: AsyncClient,
) -> None:
    searched = await experience_with_files(client)
    other = await experience_with_files(client)

    here = (await client.post(f"{searched}:search", json={"query": "rent bill"})).json()
    there = (await client.post(f"{other}:search", json={"query": "rent bill"})).json()

    assert here["results"]
    assert {hit["itemId"] for hit in here["results"]}.isdisjoint(
        {hit["itemId"] for hit in there["results"]}
    )


async def test_an_unknown_experience_cannot_be_searched(client: AsyncClient) -> None:
    response = await client.post(
        f"/v1/organizations/default/experiences/{uuid4()}:search",
        json={"query": "rent"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "EXPERIENCE_NOT_FOUND"
