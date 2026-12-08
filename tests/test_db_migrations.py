from uuid import uuid4

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.db import models  # noqa: F401  (registers every table on the metadata)
from app.db.base import Base
from ops._shared import ROOT

BEFORE = "9b844faaf864"
NAMES = "c4d1e7a90b35"
ORGANIZATION = "00000000-0000-4000-8000-000000000001"
USER = "00000000-0000-4000-8000-000000000002"


def config(url: str) -> Config:
    made = Config(str(ROOT / "alembic.ini"))
    made.attributes["database_url"] = url
    made.attributes["configure_logger"] = False
    return made


def rows(engine: Engine, query: str) -> list[tuple[object, ...]]:
    with engine.connect() as connection:
        return [tuple(row) for row in connection.execute(text(query))]


def test_the_models_and_the_migrations_describe_the_same_tables(
    migrated_database: str,
) -> None:
    engine = create_engine(migrated_database)
    with engine.connect() as connection:
        differences = compare_metadata(
            MigrationContext.configure(connection), Base.metadata
        )
    engine.dispose()

    assert differences == []


def test_the_renaming_migration_keeps_rows_rewrites_values_and_reverses(
    migrated_database: str,
) -> None:
    engine = create_engine(migrated_database)
    live, gone, item, operation = (str(uuid4()) for _ in range(4))
    try:
        command.downgrade(config(migrated_database), BEFORE)
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO experience (id, org_id, owner_user_id, experience_type, "
                    "status, created_at, deleted_at) VALUES "
                    "(:live, :org, :user, 'loan', 'active', '2026-12-01T10:00:00Z', NULL), "
                    "(:gone, :org, :user, 'loan', 'deleted', '2026-12-02T10:00:00Z', "
                    "'2026-12-03T10:00:00Z')"
                ),
                {"live": live, "gone": gone, "org": ORGANIZATION, "user": USER},
            )
            connection.execute(
                text(
                    "INSERT INTO instance_item (id, experience_id, org_id, kind, title, "
                    "source_uri, content_hash, media_type, size_bytes, status, "
                    "needs_review, created_at) VALUES (:item, :live, :org, 'document', "
                    "'a.md', 'blob:x', :hash, 'text/markdown', 3, 'ready', false, "
                    "'2026-12-04T10:00:00Z')"
                ),
                {"item": item, "live": live, "org": ORGANIZATION, "hash": "a" * 64},
            )
            connection.execute(
                text(
                    "INSERT INTO operation (id, org_id, kind, status, item_id, error_code, "
                    "error_detail, created_at, started_at, finished_at) VALUES "
                    "(:operation, :org, 'ingest', 'failed', :item, 'unreadable', "
                    "'It broke.', '2026-12-04T10:00:00Z', '2026-12-04T10:00:01Z', "
                    "'2026-12-04T10:00:02Z')"
                ),
                {"operation": operation, "org": ORGANIZATION, "item": item},
            )

        command.upgrade(config(migrated_database), NAMES)
        experiences = rows(
            engine,
            "SELECT deleted, delete_time IS NOT NULL, extract(day FROM create_time) "
            "FROM experience ORDER BY create_time",
        )
        items = rows(
            engine,
            "SELECT type, state, extract(day FROM create_time) FROM instance_item",
        )
        operations = rows(
            engine,
            "SELECT type, state, error_code, error_message, "
            "extract(second FROM start_time), extract(second FROM end_time) FROM operation",
        )

        command.downgrade(config(migrated_database), BEFORE)
        back = rows(
            engine,
            "SELECT e.status, e.deleted_at IS NOT NULL FROM experience e ORDER BY created_at",
        )
        back_item = rows(engine, "SELECT kind, status FROM instance_item")
        back_operation = rows(
            engine, "SELECT kind, status, error_code, error_detail FROM operation"
        )
    finally:
        command.upgrade(config(migrated_database), "head")
        with engine.begin() as connection:
            connection.execute(text("TRUNCATE experience, operation CASCADE"))
        engine.dispose()

    assert experiences == [(False, False, 1), (True, True, 2)]
    assert items == [("DOCUMENT", "READY", 4)]
    assert operations == [("INGEST", "FAILED", "UNREADABLE", "It broke.", 1, 2)]
    assert back == [("active", False), ("deleted", True)]
    assert back_item == [("document", "ready")]
    assert back_operation == [("ingest", "failed", "unreadable", "It broke.")]
