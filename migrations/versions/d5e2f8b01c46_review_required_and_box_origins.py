"""Rename the review flag, and write a box's origin in upper snake case.

Revision ID: d5e2f8b01c46
Revises: c4d1e7a90b35
Create Date: 2026-12-07 20:30:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d5e2f8b01c46"
down_revision: str | Sequence[str] | None = "c4d1e7a90b35"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORIGINS = (("BOTTOMLEFT", "BOTTOM_LEFT"), ("TOPLEFT", "TOP_LEFT"))
# Each column of stored JSON that holds the rectangle of an element on a page.
BOXES = (("instance_item", "profile"), ("instance_chunk", "locator"))


def _rewrite_origins(old: int, new: int) -> None:
    for table, column in BOXES:
        for pair in ORIGINS:
            op.execute(
                f"UPDATE {table} SET {column} = replace({column}::text, "
                f'\'"origin": "{pair[old]}"\', \'"origin": "{pair[new]}"\')::jsonb '
                f'WHERE {column}::text LIKE \'%"origin": "{pair[old]}"%\''
            )


def upgrade() -> None:
    """Rename the column in place and rewrite the stored origins."""
    op.alter_column("instance_item", "needs_review", new_column_name="review_required")
    _rewrite_origins(0, 1)


def downgrade() -> None:
    """Put the earlier name and the earlier origins back."""
    _rewrite_origins(1, 0)
    op.alter_column("instance_item", "review_required", new_column_name="needs_review")
