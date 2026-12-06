import pytest
from fastapi import FastAPI
from httpx import AsyncClient

pytestmark = pytest.mark.anyio


def test_main_serves_the_application() -> None:
    from main import app

    assert isinstance(app, FastAPI)
    assert app.title == "Context RAG"


async def test_a_v1_route_answers(client: AsyncClient) -> None:
    response = await client.get("/v1/orgs/default/experiences")

    assert response.status_code == 200
    assert response.json() == {"experiences": [], "next_page_token": None}


async def test_the_template_routes_are_gone(client: AsyncClient) -> None:
    for path in ("/", "/hello/world"):
        response = await client.get(path)

        assert response.status_code == 404
        assert response.json()["code"] == "not_found"
