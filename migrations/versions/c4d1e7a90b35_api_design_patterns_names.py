"""Rename columns to the API's names, and write fixed values in upper case.

Revision ID: c4d1e7a90b35
Revises: 9b844faaf864
Create Date: 2026-12-07 09:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4d1e7a90b35"
down_revision: str | Sequence[str] | None = "9b844faaf864"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES_WITH_A_CREATION_TIME = (
    "organization",
    "app_user",
    "experience",
    "instance_item",
    "operation",
)
ITEM_TYPES = "'DOCUMENT', 'TABLE'"
ITEM_STATES = "'PENDING', 'READY', 'FAILED'"
OPERATION_TYPES = "'INGEST'"
OPERATION_STATES = "'PENDING', 'RUNNING', 'SUCCEEDED', 'FAILED'"


def _check(table: str, column: str, allowed: str) -> None:
    op.create_check_constraint(
        op.f(f"ck_{table}_{column}"), table, f"{column} IN ({allowed})"
    )


def upgrade() -> None:
    """Rename the columns in place and rewrite the stored values."""
    for table in TABLES_WITH_A_CREATION_TIME:
        op.alter_column(table, "created_at", new_column_name="create_time")

    # An experience is deleted or not: a boolean replaces its two-valued status.
    op.add_column(
        "experience",
        sa.Column("deleted", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.execute("UPDATE experience SET deleted = (status = 'deleted')")
    op.drop_constraint(op.f("ck_experience_status"), "experience", type_="check")
    op.drop_column("experience", "status")
    op.alter_column("experience", "deleted_at", new_column_name="delete_time")

    op.drop_constraint(op.f("ck_instance_item_kind"), "instance_item", type_="check")
    op.drop_constraint(op.f("ck_instance_item_status"), "instance_item", type_="check")
    op.alter_column("instance_item", "kind", new_column_name="type")
    op.alter_column("instance_item", "status", new_column_name="state")
    op.execute("UPDATE instance_item SET type = upper(type), state = upper(state)")
    _check("instance_item", "type", ITEM_TYPES)
    _check("instance_item", "state", ITEM_STATES)

    op.drop_constraint(op.f("ck_operation_kind"), "operation", type_="check")
    op.drop_constraint(op.f("ck_operation_status"), "operation", type_="check")
    op.alter_column("operation", "kind", new_column_name="type")
    op.alter_column("operation", "status", new_column_name="state")
    op.alter_column("operation", "started_at", new_column_name="start_time")
    op.alter_column("operation", "finished_at", new_column_name="end_time")
    op.alter_column("operation", "error_detail", new_column_name="error_message")
    op.execute(
        "UPDATE operation SET type = upper(type), state = upper(state), "
        "error_code = upper(error_code)"
    )
    _check("operation", "type", OPERATION_TYPES)
    _check("operation", "state", OPERATION_STATES)


def downgrade() -> None:
    """Give the columns and the stored values their earlier names and case."""
    op.drop_constraint(op.f("ck_operation_state"), "operation", type_="check")
    op.drop_constraint(op.f("ck_operation_type"), "operation", type_="check")
    op.execute(
        "UPDATE operation SET type = lower(type), state = lower(state), "
        "error_code = lower(error_code)"
    )
    op.alter_column("operation", "error_message", new_column_name="error_detail")
    op.alter_column("operation", "end_time", new_column_name="finished_at")
    op.alter_column("operation", "start_time", new_column_name="started_at")
    op.alter_column("operation", "state", new_column_name="status")
    op.alter_column("operation", "type", new_column_name="kind")
    op.create_check_constraint(
        op.f("ck_operation_kind"), "operation", "kind IN ('ingest')"
    )
    op.create_check_constraint(
        op.f("ck_operation_status"),
        "operation",
        "status IN ('pending', 'running', 'succeeded', 'failed')",
    )

    op.drop_constraint(op.f("ck_instance_item_state"), "instance_item", type_="check")
    op.drop_constraint(op.f("ck_instance_item_type"), "instance_item", type_="check")
    op.execute("UPDATE instance_item SET type = lower(type), state = lower(state)")
    op.alter_column("instance_item", "state", new_column_name="status")
    op.alter_column("instance_item", "type", new_column_name="kind")
    op.create_check_constraint(
        op.f("ck_instance_item_kind"), "instance_item", "kind IN ('document', 'table')"
    )
    op.create_check_constraint(
        op.f("ck_instance_item_status"),
        "instance_item",
        "status IN ('pending', 'ready', 'failed')",
    )

    op.alter_column("experience", "delete_time", new_column_name="deleted_at")
    op.add_column(
        "experience",
        sa.Column(
            "status", sa.String(length=20), server_default="active", nullable=False
        ),
    )
    op.execute("UPDATE experience SET status = 'deleted' WHERE deleted")
    op.alter_column("experience", "status", server_default=None)
    op.create_check_constraint(
        op.f("ck_experience_status"), "experience", "status IN ('active', 'deleted')"
    )
    op.drop_column("experience", "deleted")

    for table in TABLES_WITH_A_CREATION_TIME:
        op.alter_column(table, "create_time", new_column_name="created_at")
