"""The tables of the instance layer, and the organization and user they belong to.

Every table but ``organization`` carries ``org_id``. ``instance_chunk`` also
copies ``experience_id``, so a search filters on both without a join.
"""

from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.domain.states import (
    ItemState,
    ItemType,
    OperationState,
    OperationType,
    values,
)

EMBEDDING_DIMENSIONS = 1024
"""The size of a stored vector. It is the size the catalog's embedder returns."""

TEXT_SEARCH_CONFIG = "english"
"""The PostgreSQL text search configuration of the full-text column."""


def _org() -> Mapped[UUID]:
    return mapped_column(Uuid, ForeignKey("organization.id"), index=True)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Organization(Base):
    """An organization. Every other row belongs to one."""

    __tablename__ = "organization"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(String(63), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    create_time: Mapped[datetime] = _created()


class AppUser(Base):
    """A person who uses the application."""

    __tablename__ = "app_user"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = _org()
    name: Mapped[str] = mapped_column(String(200))
    create_time: Mapped[datetime] = _created()


class Experience(Base):
    """One instance to be checked against a policy."""

    __tablename__ = "experience"
    __table_args__ = ()

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = _org()
    owner_user_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("app_user.id"))
    experience_type: Mapped[str] = mapped_column(String(100))
    deleted: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    create_time: Mapped[datetime] = _created()
    delete_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InstanceItem(Base):
    """One uploaded file of an experience."""

    __tablename__ = "instance_item"
    __table_args__ = (
        UniqueConstraint("experience_id", "content_hash"),
        Index("ix_instance_item_content_hash", "content_hash"),
        CheckConstraint(f"type IN ({values(ItemType)})", name="type"),
        CheckConstraint(f"state IN ({values(ItemState)})", name="state"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    experience_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("experience.id", ondelete="CASCADE"), index=True
    )
    org_id: Mapped[UUID] = _org()
    type: Mapped[str] = mapped_column(String(20), default=ItemType.DOCUMENT)
    title: Mapped[str] = mapped_column(String(500))
    source_uri: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    media_type: Mapped[str] = mapped_column(String(200))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    item_date: Mapped[date | None] = mapped_column(Date)
    state: Mapped[str] = mapped_column(String(20), default=ItemState.PENDING)
    profile: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    profile_raw: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    profile_schema_version: Mapped[int | None] = mapped_column(Integer)
    review_required: Mapped[bool] = mapped_column(Boolean, default=False)
    create_time: Mapped[datetime] = _created()


class InstanceChunk(Base):
    """One searchable piece of an item, with its vector and where it came from."""

    __tablename__ = "instance_chunk"
    __table_args__ = (
        UniqueConstraint("item_id", "position"),
        Index("ix_instance_chunk_text_search", "text_search", postgresql_using="gin"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    item_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("instance_item.id", ondelete="CASCADE"), index=True
    )
    experience_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("experience.id", ondelete="CASCADE"), index=True
    )
    org_id: Mapped[UUID] = _org()
    position: Mapped[int] = mapped_column(Integer)
    locator: Mapped[dict[str, Any]] = mapped_column(JSONB)
    text: Mapped[str] = mapped_column(Text)
    embedded_text: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list[float]] = mapped_column(VECTOR(EMBEDDING_DIMENSIONS))
    embedding_model: Mapped[str] = mapped_column(String(200))
    chunker_settings: Mapped[dict[str, Any]] = mapped_column(JSONB)
    profile_schema_version: Mapped[int | None] = mapped_column(Integer)
    text_search: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(f"to_tsvector('{TEXT_SEARCH_CONFIG}', embedded_text)", persisted=True),
    )


class Operation(Base):
    """One long-running piece of work, which a caller follows to its end."""

    __tablename__ = "operation"
    __table_args__ = (
        CheckConstraint(f"type IN ({values(OperationType)})", name="type"),
        CheckConstraint(f"state IN ({values(OperationState)})", name="state"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = _org()
    type: Mapped[str] = mapped_column(String(20), default=OperationType.INGEST)
    state: Mapped[str] = mapped_column(String(20), default=OperationState.PENDING)
    item_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("instance_item.id", ondelete="CASCADE"), index=True
    )
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(Text)
    create_time: Mapped[datetime] = _created()
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
