from uuid import uuid4

import pytest

from app.domain.errors import NotFoundError, PreconditionFailedError, RefusedError
from app.domain.experience import ExperienceCreate
from app.domain.principal import FIXED_ORG_ID, FIXED_PRINCIPAL
from app.services import experiences
from tests.fakes import count, second_organization

pytestmark = pytest.mark.anyio

LOAN = ExperienceCreate(experienceType="loan_application")


async def listed(**options: bool) -> list[object]:
    page = await experiences.list_experiences(
        FIXED_PRINCIPAL, page_size=10, page_token=None, **options
    )
    return [experience.id for experience in page.results]


async def test_an_experience_is_created_for_the_caller_and_read_back(db: None) -> None:
    created = await experiences.create_experience(FIXED_PRINCIPAL, LOAN)

    read = await experiences.get_experience(FIXED_PRINCIPAL, created.id)

    assert read == created
    assert (read.deleted, read.delete_time) == (False, None)
    assert read.experience_type == "loan_application"
    assert await count("experience", org_id=FIXED_ORG_ID) == 1


@pytest.mark.parametrize("bad", ["", "Loan Application", "loan/application", "x" * 101])
def test_an_experience_type_is_a_short_lowercase_name(bad: str) -> None:
    with pytest.raises(ValueError, match="experienceType"):
        ExperienceCreate(experienceType=bad)


def test_a_request_names_its_fields_in_camel_case_only() -> None:
    with pytest.raises(ValueError, match="experienceType"):
        ExperienceCreate.model_validate({"experience_type": "loan_application"})


async def test_a_list_is_paged_newest_first(db: None) -> None:
    created = [
        await experiences.create_experience(FIXED_PRINCIPAL, LOAN) for _ in range(3)
    ]

    first = await experiences.list_experiences(
        FIXED_PRINCIPAL, page_size=2, page_token=None
    )
    second = await experiences.list_experiences(
        FIXED_PRINCIPAL, page_size=2, page_token=first.next_page_token
    )

    found = [*first.results, *second.results]
    assert [experience.id for experience in found] == [
        experience.id for experience in reversed(created)
    ]
    assert first.next_page_token is not None
    assert second.next_page_token is None


async def test_a_page_token_this_api_did_not_return_is_refused(db: None) -> None:
    with pytest.raises(RefusedError) as raised:
        await experiences.list_experiences(
            FIXED_PRINCIPAL, page_size=2, page_token="not-a-token"
        )

    assert raised.value.code == "INVALID_PAGE_TOKEN"


async def test_a_deleted_experience_is_returned_hidden_from_lists_and_restorable(
    db: None,
) -> None:
    created = await experiences.create_experience(FIXED_PRINCIPAL, LOAN)

    deleted = await experiences.delete_experience(FIXED_PRINCIPAL, created.id)
    read = await experiences.get_experience(FIXED_PRINCIPAL, created.id)
    hidden = await listed()
    shown = await listed(include_deleted=True)
    restored = await experiences.undelete_experience(FIXED_PRINCIPAL, created.id)

    assert deleted.id == created.id
    assert deleted.deleted is True
    assert deleted.delete_time is not None
    assert read == deleted
    assert hidden == []
    assert shown == [created.id]
    assert (restored.deleted, restored.delete_time) == (False, None)
    assert await listed() == [created.id]


async def test_deleting_twice_and_restoring_what_is_not_deleted_are_refused(
    db: None,
) -> None:
    created = await experiences.create_experience(FIXED_PRINCIPAL, LOAN)

    with pytest.raises(PreconditionFailedError) as not_deleted:
        await experiences.undelete_experience(FIXED_PRINCIPAL, created.id)
    await experiences.delete_experience(FIXED_PRINCIPAL, created.id)
    with pytest.raises(PreconditionFailedError) as already:
        await experiences.delete_experience(FIXED_PRINCIPAL, created.id)

    assert not_deleted.value.code == "EXPERIENCE_NOT_DELETED"
    assert already.value.code == "EXPERIENCE_ALREADY_DELETED"
    assert await count("experience", id=created.id) == 1


async def test_another_organizations_experience_cannot_be_read_or_changed(
    db: None,
) -> None:
    other = await second_organization()
    theirs = await experiences.create_experience(other, LOAN)

    for call in (
        experiences.get_experience,
        experiences.delete_experience,
        experiences.undelete_experience,
    ):
        with pytest.raises(NotFoundError):
            await call(FIXED_PRINCIPAL, theirs.id)
    assert await listed(include_deleted=True) == []
    assert (await experiences.get_experience(other, theirs.id)).id == theirs.id


async def test_an_experience_that_does_not_exist_is_not_found(db: None) -> None:
    with pytest.raises(NotFoundError) as raised:
        await experiences.get_experience(FIXED_PRINCIPAL, uuid4())

    assert raised.value.code == "EXPERIENCE_NOT_FOUND"


async def test_the_organization_is_looked_up_by_its_slug(db: None) -> None:
    assert await experiences.organization_id("default") == FIXED_ORG_ID
    assert await experiences.organization_id("other") is None
