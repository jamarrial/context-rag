"""Keep one chunk per position in an item, and index items by content hash.

Revision ID: 9b844faaf864
Revises: 327675042720
Create Date: 2026-12-05 22:58:10.780742

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "9b844faaf864"
down_revision: str | Sequence[str] | None = "327675042720"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the unique constraint and the index."""
    op.create_unique_constraint(
        op.f("uq_instance_chunk_item_id_position"),
        "instance_chunk",
        ["item_id", "position"],
    )
    op.create_index(
        "ix_instance_item_content_hash", "instance_item", ["content_hash"], unique=False
    )


def downgrade() -> None:
    """Drop the unique constraint and the index."""
    op.drop_index("ix_instance_item_content_hash", table_name="instance_item")
    op.drop_constraint(
        op.f("uq_instance_chunk_item_id_position"), "instance_chunk", type_="unique"
    )
