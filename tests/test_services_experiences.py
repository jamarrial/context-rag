from uuid import uuid4

import pytest

from app.domain.errors import NotFoundError, RefusedError
from app.domain.experience import ExperienceCreate
from app.domain.principal import FIXED_ORG_ID, FIXED_PRINCIPAL
from app.services import experiences
from tests.fakes import count, second_organization

pytestmark = pytest.mark.anyio

LOAN = ExperienceCreate(experience_type="loan_application")


async def test_an_experience_is_created_for_the_caller_and_read_back(db: None) -> None:
    created = await experiences.create_experience(FIXED_PRINCIPAL, LOAN)

    read = await experiences.get_experience(FIXED_PRINCIPAL, created.id)

    assert read == created
    assert read.status == "active"
    assert read.experience_type == "loan_application"
    assert await count("experience", org_id=FIXED_ORG_ID) == 1


@pytest.mark.parametrize("bad", ["", "Loan Application", "loan/application", "x" * 101])
def test_an_experience_type_is_a_short_lowercase_name(bad: str) -> None:
    with pytest.raises(ValueError, match="experience_type"):
        ExperienceCreate(experience_type=bad)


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

    listed = [*first.experiences, *second.experiences]
    assert [experience.id for experience in listed] == [
        experience.id for experience in reversed(created)
    ]
    assert first.next_page_token is not None
    assert second.next_page_token is None


async def test_a_page_token_this_api_did_not_return_is_refused(db: None) -> None:
    with pytest.raises(RefusedError) as raised:
        await experiences.list_experiences(
            FIXED_PRINCIPAL, page_size=2, page_token="not-a-token"
        )

    assert raised.value.code == "invalid_page_token"


async def test_a_deleted_experience_is_gone_for_callers_and_stays_stored(
    db: None,
) -> None:
    created = await experiences.create_experience(FIXED_PRINCIPAL, LOAN)

    await experiences.delete_experience(FIXED_PRINCIPAL, created.id)

    page = await experiences.list_experiences(
        FIXED_PRINCIPAL, page_size=10, page_token=None
    )
    assert page.experiences == []
    with pytest.raises(NotFoundError):
        await experiences.get_experience(FIXED_PRINCIPAL, created.id)
    with pytest.raises(NotFoundError):
        await experiences.delete_experience(FIXED_PRINCIPAL, created.id)
    assert await count("experience", id=created.id) == 1


async def test_another_organizations_experience_cannot_be_read(db: None) -> None:
    other = await second_organization()
    theirs = await experiences.create_experience(other, LOAN)

    with pytest.raises(NotFoundError):
        await experiences.get_experience(FIXED_PRINCIPAL, theirs.id)
    page = await experiences.list_experiences(
        FIXED_PRINCIPAL, page_size=10, page_token=None
    )
    assert page.experiences == []
    assert (await experiences.get_experience(other, theirs.id)).id == theirs.id


async def test_an_experience_that_does_not_exist_is_not_found(db: None) -> None:
    with pytest.raises(NotFoundError) as raised:
        await experiences.get_experience(FIXED_PRINCIPAL, uuid4())

    assert raised.value.code == "experience_not_found"


async def test_the_organization_is_looked_up_by_its_slug(db: None) -> None:
    assert await experiences.organization_id("default") == FIXED_ORG_ID
    assert await experiences.organization_id("other") is None
