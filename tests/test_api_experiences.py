from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db.engine import get_engine
from app.services import experiences
from tests.fakes import second_organization

pytestmark = pytest.mark.anyio

BASE = "/v1/organizations/default/experiences"
PROBLEM = "application/problem+json"
LOAN = {"experienceType": "loan_application"}


async def create(client: AsyncClient) -> str:
    response = await client.post(BASE, json=LOAN)
    assert response.status_code == 201
    return str(response.json()["id"])


async def test_an_experience_is_created_read_and_listed(client: AsyncClient) -> None:
    created = await client.post(BASE, json=LOAN)
    body = created.json()

    read = await client.get(f"{BASE}/{body['id']}")
    listed = await client.get(BASE)

    assert created.status_code == 201
    assert set(body) == {"id", "experienceType", "deleted", "createTime", "deleteTime"}
    assert (body["experienceType"], body["deleted"], body["deleteTime"]) == (
        "loan_application",
        False,
        None,
    )
    assert read.json() == body
    assert listed.json() == {"results": [body], "nextPageToken": None}


async def test_a_request_is_read_in_camel_case_only(client: AsyncClient) -> None:
    snake = await client.post(BASE, json={"experience_type": "loan_application"})
    both = await client.post(
        BASE, json={"experienceType": "loan_application", "experience_type": "x y"}
    )

    assert snake.status_code == 422
    assert snake.json()["code"] == "INVALID_REQUEST"
    assert snake.json()["errors"][0]["field"] == "body.experienceType"
    assert both.status_code == 201
    assert both.json()["experienceType"] == "loan_application"


async def test_a_list_pages_with_the_token_it_returns(client: AsyncClient) -> None:
    ids = [await create(client) for _ in range(3)]

    first = (await client.get(BASE, params={"maxPageSize": 2})).json()
    second = (
        await client.get(
            BASE, params={"maxPageSize": 2, "pageToken": first["nextPageToken"]}
        )
    ).json()

    listed = [row["id"] for row in [*first["results"], *second["results"]]]
    assert listed == ids[::-1]
    assert second["nextPageToken"] is None


async def test_a_page_size_is_a_maximum_that_is_clamped_not_refused(
    client: AsyncClient,
) -> None:
    for _ in range(3):
        await create(client)

    huge = await client.get(BASE, params={"maxPageSize": 100_000})
    zero = await client.get(BASE, params={"maxPageSize": 0})
    negative = await client.get(BASE, params={"maxPageSize": -1})
    snake = await client.get(BASE, params={"max_page_size": 1, "page_size": 1})

    assert (huge.status_code, len(huge.json()["results"])) == (200, 3)
    assert (zero.status_code, len(zero.json()["results"])) == (200, 3)
    assert negative.status_code == 422
    assert negative.json()["errors"][0]["field"] == "query.maxPageSize"
    assert len(snake.json()["results"]) == 3


async def test_deleting_returns_the_experience_and_it_can_be_read_listed_and_restored(
    client: AsyncClient,
) -> None:
    experience_id = await create(client)

    deleted = await client.delete(f"{BASE}/{experience_id}")
    read = await client.get(f"{BASE}/{experience_id}")
    hidden = await client.get(BASE)
    shown = await client.get(BASE, params={"includeDeleted": "true"})
    restored = await client.post(f"{BASE}/{experience_id}:undelete")
    after = await client.get(BASE)

    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert deleted.json()["deleteTime"] is not None
    assert read.json() == deleted.json()
    assert hidden.json()["results"] == []
    assert [row["id"] for row in shown.json()["results"]] == [experience_id]
    assert restored.status_code == 200
    assert (restored.json()["deleted"], restored.json()["deleteTime"]) == (False, None)
    assert [row["id"] for row in after.json()["results"]] == [experience_id]


async def test_a_second_delete_and_an_undelete_of_a_live_experience_answer_412(
    client: AsyncClient,
) -> None:
    experience_id = await create(client)

    live = await client.post(f"{BASE}/{experience_id}:undelete")
    await client.delete(f"{BASE}/{experience_id}")
    again = await client.delete(f"{BASE}/{experience_id}")

    assert (live.status_code, live.json()["code"]) == (412, "EXPERIENCE_NOT_DELETED")
    assert (again.status_code, again.json()["code"]) == (
        412,
        "EXPERIENCE_ALREADY_DELETED",
    )
    assert again.headers["content-type"] == PROBLEM


async def test_the_routes_under_a_deleted_experience_answer_404(
    client: AsyncClient,
) -> None:
    experience_id = await create(client)
    await client.delete(f"{BASE}/{experience_id}")

    for response in (
        await client.get(f"{BASE}/{experience_id}/items"),
        await client.post(
            f"{BASE}/{experience_id}/items", files={"file": ("a.txt", b"hello")}
        ),
        await client.post(f"{BASE}/{experience_id}:search", json={"query": "hello"}),
    ):
        assert response.status_code == 404
        assert response.json()["code"] == "EXPERIENCE_NOT_FOUND"


async def test_an_error_is_a_problem_details_document(client: AsyncClient) -> None:
    response = await client.get(f"{BASE}/{uuid4()}")

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == {
        "type": "about:blank",
        "title": "Not Found",
        "status": 404,
        "detail": "No such experience.",
        "code": "EXPERIENCE_NOT_FOUND",
    }


async def test_a_request_that_is_not_valid_lists_each_fault(
    client: AsyncClient,
) -> None:
    bad_body = await client.post(BASE, json={"experienceType": "Loan Application"})
    bad_id = await client.get(f"{BASE}/not-a-uuid")

    for response in (bad_body, bad_id):
        assert response.status_code == 422
        assert response.headers["content-type"] == PROBLEM
        assert response.json()["code"] == "INVALID_REQUEST"
    assert bad_body.json()["errors"][0]["field"] == "body.experienceType"
    assert bad_id.json()["errors"][0]["field"] == "path.experience"


async def test_a_page_token_this_api_did_not_return_answers_400(
    client: AsyncClient,
) -> None:
    response = await client.get(BASE, params={"pageToken": "nonsense"})

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_PAGE_TOKEN"


async def test_any_organization_but_the_callers_answers_404(
    client: AsyncClient,
) -> None:
    other = await second_organization()
    async with get_engine().connect() as connection:
        other_slug = await connection.scalar(
            text("SELECT slug FROM organization WHERE id = :id"), {"id": other.org_id}
        )

    for slug in ("other", other_slug):
        response = await client.get(f"/v1/organizations/{slug}/experiences")

        assert response.status_code == 404
        assert response.json()["code"] == "ORGANIZATION_NOT_FOUND"


async def test_an_unknown_route_and_a_wrong_method_are_problems(
    client: AsyncClient,
) -> None:
    unknown = await client.get("/v1/nothing-here")
    wrong_method = await client.put(BASE, json={})

    assert (unknown.status_code, unknown.json()["code"]) == (404, "NOT_FOUND")
    assert (wrong_method.status_code, wrong_method.json()["code"]) == (
        405,
        "METHOD_NOT_ALLOWED",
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
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "secret" not in response.text
