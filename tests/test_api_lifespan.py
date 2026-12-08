import pytest

from app.domain.experience import ExperienceCreate
from app.domain.operation import OperationError
from app.domain.principal import FIXED_PRINCIPAL
from app.services import experiences, items, lifecycle, operations

pytestmark = pytest.mark.anyio


async def test_starting_the_application_fails_what_a_restart_interrupted(
    db: None, fakes: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from main import app

    traced: list[bool] = []
    monkeypatch.setattr(lifecycle, "setup_tracing", lambda: traced.append(True))
    experience = await experiences.create_experience(
        FIXED_PRINCIPAL, ExperienceCreate(experienceType="loan_application")
    )
    started, _ = await items.upload_item(
        FIXED_PRINCIPAL, experience.id, filename="note.txt", data=b"A note."
    )

    async with app.router.lifespan_context(app):
        operation = await operations.get_operation(FIXED_PRINCIPAL, started.id)

    assert traced == [True]
    assert operation.metadata.state == "FAILED"
    assert isinstance(operation.result, OperationError)
    assert operation.result.code == "INTERRUPTED"
