from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db.engine import get_engine
from app.services import experiences
from tests.fakes import second_organization

pytestmark = pytest.mark.anyio

BASE = "/v1/orgs/default/experiences"
PROBLEM = "application/problem+json"


async def create(client: AsyncClient) -> str:
    response = await client.post(BASE, json={"experience_type": "loan_application"})
    assert response.status_code == 201
    return str(response.json()["id"])


async def test_an_experience_is_created_read_and_listed(client: AsyncClient) -> None:
    created = await client.post(BASE, json={"experience_type": "loan_application"})
    body = created.json()

    read = await client.get(f"{BASE}/{body['id']}")
    listed = await client.get(BASE)

    assert created.status_code == 201
    assert set(body) == {"id", "experience_type", "status", "created_at"}
    assert (body["experience_type"], body["status"]) == ("loan_application", "active")
    assert read.json() == body
    assert listed.json() == {"experiences": [body], "next_page_token": None}


async def test_a_list_pages_with_the_token_it_returns(client: AsyncClient) -> None:
    ids = [await create(client) for _ in range(3)]

    first = (await client.get(BASE, params={"page_size": 2})).json()
    second = (
        await client.get(
            BASE, params={"page_size": 2, "page_token": first["next_page_token"]}
        )
    ).json()

    listed = [row["id"] for row in [*first["experiences"], *second["experiences"]]]
    assert listed == ids[::-1]
    assert second["next_page_token"] is None


async def test_a_deleted_experience_answers_404_everywhere(client: AsyncClient) -> None:
    experience_id = await create(client)

    deleted = await client.delete(f"{BASE}/{experience_id}")

    assert deleted.status_code == 204
    assert deleted.content == b""
    assert (await client.get(BASE)).json()["experiences"] == []
    for response in (
        await client.get(f"{BASE}/{experience_id}"),
        await client.delete(f"{BASE}/{experience_id}"),
        await client.get(f"{BASE}/{experience_id}/items"),
        await client.post(
            f"{BASE}/{experience_id}/items", files={"file": ("a.txt", b"hello")}
        ),
        await client.post(f"{BASE}/{experience_id}:search", json={"query": "hello"}),
    ):
        assert response.status_code == 404
        assert response.json()["code"] == "experience_not_found"


async def test_an_error_is_a_problem_details_document(client: AsyncClient) -> None:
    response = await client.get(f"{BASE}/{uuid4()}")

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == {
        "type": "about:blank",
        "title": "Not Found",
        "status": 404,
        "detail": "No such experience.",
        "code": "experience_not_found",
    }


async def test_a_request_that_is_not_valid_lists_each_fault(
    client: AsyncClient,
) -> None:
    bad_body = await client.post(BASE, json={"experience_type": "Loan Application"})
    bad_id = await client.get(f"{BASE}/not-a-uuid")
    bad_size = await client.get(BASE, params={"page_size": 0})

    for response in (bad_body, bad_id, bad_size):
        assert response.status_code == 422
        assert response.headers["content-type"] == PROBLEM
        assert response.json()["code"] == "invalid_request"
    assert bad_body.json()["errors"][0]["field"] == "body.experience_type"
    assert bad_id.json()["errors"][0]["field"] == "path.exp"
    assert bad_size.json()["errors"][0]["field"] == "query.page_size"


async def test_a_page_token_this_api_did_not_return_answers_400(
    client: AsyncClient,
) -> None:
    response = await client.get(BASE, params={"page_token": "nonsense"})

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_page_token"


async def test_any_organization_but_the_callers_answers_404(
    client: AsyncClient,
) -> None:
    other = await second_organization()
    async with get_engine().connect() as connection:
        other_slug = await connection.scalar(
            text("SELECT slug FROM organization WHERE id = :id"), {"id": other.org_id}
        )

    for slug in ("other", other_slug):
        response = await client.get(f"/v1/orgs/{slug}/experiences")

        assert response.status_code == 404
        assert response.json()["code"] == "organization_not_found"


async def test_the_organizations_slug_is_read_from_its_row(client: AsyncClient) -> None:
    rename = text("UPDATE organization SET slug = :new WHERE slug = :old")
    async with get_engine().begin() as connection:
        await connection.execute(rename, {"new": "acme", "old": "default"})
    try:
        renamed = await client.get("/v1/orgs/acme/experiences")
        old = await client.get(BASE)
    finally:
        async with get_engine().begin() as connection:
            await connection.execute(rename, {"new": "default", "old": "acme"})

    assert renamed.status_code == 200
    assert old.status_code == 404


async def test_an_unknown_route_and_a_wrong_method_are_problems(
    client: AsyncClient,
) -> None:
    unknown = await client.get("/v1/nothing-here")
    wrong_method = await client.put(BASE, json={})

    assert (unknown.status_code, unknown.json()["code"]) == (404, "not_found")
    assert (wrong_method.status_code, wrong_method.json()["code"]) == (
        405,
        "method_not_allowed",
    )
    assert unknown.headers["content-type"] == PROBLEM


async def test_an_unexpected_failure_is_a_500_problem_that_says_nothing_inside(
    db: None, fakes: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from main import app

    async def broken(*args: object, **kwargs: object) -> None:
        raise RuntimeError("secret detail from inside")

    monkeypatch.setattr(experiences, "list_experiences", broken)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        response = await http.get(BASE)

    assert response.status_code == 500
    assert response.headers["content-type"] == PROBLEM
    assert response.json()["code"] == "internal_error"
    assert "secret" not in response.text
