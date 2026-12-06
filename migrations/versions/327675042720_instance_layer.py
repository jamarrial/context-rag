"""Create the instance-layer tables and the one organization and user.

Revision ID: 327675042720
Revises: cd6a80c63469
Create Date: 2026-12-05 22:05:48.911409

"""

from collections.abc import Sequence
from uuid import UUID

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "327675042720"
down_revision: str | Sequence[str] | None = "cd6a80c63469"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORG_ID = UUID("00000000-0000-4000-8000-000000000001")
USER_ID = UUID("00000000-0000-4000-8000-000000000002")


def upgrade() -> None:
    """Create six tables, then the seeded organization and user."""
    op.create_table(
        "organization",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=63), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization")),
        sa.UniqueConstraint("slug", name=op.f("uq_organization_slug")),
    )
    op.create_table(
        "app_user",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organization.id"],
            name=op.f("fk_app_user_org_id_organization"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_app_user")),
    )
    op.create_index(op.f("ix_app_user_org_id"), "app_user", ["org_id"], unique=False)
    op.create_table(
        "experience",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("experience_type", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('active', 'deleted')", name=op.f("ck_experience_status")
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organization.id"],
            name=op.f("fk_experience_org_id_organization"),
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["app_user.id"],
            name=op.f("fk_experience_owner_user_id_app_user"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_experience")),
    )
    op.create_index(
        op.f("ix_experience_org_id"), "experience", ["org_id"], unique=False
    )
    op.create_table(
        "instance_item",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("experience_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("source_uri", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("media_type", sa.String(length=200), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("item_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("profile", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "profile_raw", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column("profile_schema_version", sa.Integer(), nullable=True),
        sa.Column("needs_review", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('document', 'table')", name=op.f("ck_instance_item_kind")
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'ready', 'failed')",
            name=op.f("ck_instance_item_status"),
        ),
        sa.ForeignKeyConstraint(
            ["experience_id"],
            ["experience.id"],
            name=op.f("fk_instance_item_experience_id_experience"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organization.id"],
            name=op.f("fk_instance_item_org_id_organization"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_instance_item")),
        sa.UniqueConstraint(
            "experience_id",
            "content_hash",
            name=op.f("uq_instance_item_experience_id_content_hash"),
        ),
    )
    op.create_index(
        op.f("ix_instance_item_experience_id"),
        "instance_item",
        ["experience_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instance_item_org_id"), "instance_item", ["org_id"], unique=False
    )
    op.create_table(
        "instance_chunk",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("experience_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("locator", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedded_text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding", VECTOR(dim=1024), nullable=False),
        sa.Column("embedding_model", sa.String(length=200), nullable=False),
        sa.Column(
            "chunker_settings", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("profile_schema_version", sa.Integer(), nullable=True),
        sa.Column(
            "text_search",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('english', embedded_text)", persisted=True),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["experience_id"],
            ["experience.id"],
            name=op.f("fk_instance_chunk_experience_id_experience"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["instance_item.id"],
            name=op.f("fk_instance_chunk_item_id_instance_item"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organization.id"],
            name=op.f("fk_instance_chunk_org_id_organization"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_instance_chunk")),
    )
    op.create_index(
        op.f("ix_instance_chunk_experience_id"),
        "instance_chunk",
        ["experience_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_instance_chunk_item_id"), "instance_chunk", ["item_id"], unique=False
    )
    op.create_index(
        op.f("ix_instance_chunk_org_id"), "instance_chunk", ["org_id"], unique=False
    )
    op.create_index(
        "ix_instance_chunk_text_search",
        "instance_chunk",
        ["text_search"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_table(
        "operation",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('ingest')", name=op.f("ck_operation_kind")),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'succeeded', 'failed')",
            name=op.f("ck_operation_status"),
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["instance_item.id"],
            name=op.f("fk_operation_item_id_instance_item"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organization.id"],
            name=op.f("fk_operation_org_id_organization"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_operation")),
    )
    op.create_index(
        op.f("ix_operation_item_id"), "operation", ["item_id"], unique=False
    )
    op.create_index(op.f("ix_operation_org_id"), "operation", ["org_id"], unique=False)
    # The one organization and the one user. `app/domain/principal.py` holds
    # the same two ids.
    op.execute(
        sa.text(
            "INSERT INTO organization (id, slug, name) "
            "VALUES (:id, 'default', 'Default organization')"
        ).bindparams(id=ORG_ID)
    )
    op.execute(
        sa.text(
            "INSERT INTO app_user (id, org_id, name) VALUES (:id, :org_id, 'Default user')"
        ).bindparams(id=USER_ID, org_id=ORG_ID)
    )


def downgrade() -> None:
    """Drop the six tables and every row in them."""
    op.drop_index(op.f("ix_operation_org_id"), table_name="operation")
    op.drop_index(op.f("ix_operation_item_id"), table_name="operation")
    op.drop_table("operation")
    op.drop_index(
        "ix_instance_chunk_text_search",
        table_name="instance_chunk",
        postgresql_using="gin",
    )
    op.drop_index(op.f("ix_instance_chunk_org_id"), table_name="instance_chunk")
    op.drop_index(op.f("ix_instance_chunk_item_id"), table_name="instance_chunk")
    op.drop_index(op.f("ix_instance_chunk_experience_id"), table_name="instance_chunk")
    op.drop_table("instance_chunk")
    op.drop_index(op.f("ix_instance_item_org_id"), table_name="instance_item")
    op.drop_index(op.f("ix_instance_item_experience_id"), table_name="instance_item")
    op.drop_table("instance_item")
    op.drop_index(op.f("ix_experience_org_id"), table_name="experience")
    op.drop_table("experience")
    op.drop_index(op.f("ix_app_user_org_id"), table_name="app_user")
    op.drop_table("app_user")
    op.drop_table("organization")
