"""ORM models for the intel-processing tables.

Tables
------
``intel_items``          one row per extracted intel article
``intel_tags``           tag dictionary (five dimensions)
``intel_item_tags``      many-to-many tagging relation
``intel_item_matches``   suggested / confirmed matches to member companies

All four tables carry the seven unified columns and use PostgreSQL-native
types where the work order asks for them (UUID, JSONB, TIMESTAMPTZ).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.base import UnifiedFieldsMixin
from app.models.enums import (
    ItemStatus,
    ItemType,
    MatchStatus,
    TagDimension,
    TagSource,
)


class IntelItem(UnifiedFieldsMixin, Base):
    __tablename__ = "intel_items"

    source_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    raw_page_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    publisher: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    body_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_sentences: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    body_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    simhash: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    dup_group_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, index=True)
    is_primary: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    item_type: Mapped[str] = mapped_column(
        SAEnum(
            ItemType,
            name="ck_intel_items_item_type",
            native_enum=False,
            create_constraint=True,
            validate_strings=False,
            values_callable=lambda enum: [member.value for member in enum],
        ),
        nullable=False,
        default=ItemType.OTHER.value,
        server_default=ItemType.OTHER.value,
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    applicable_to: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_conditions: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    deadline_source_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        SAEnum(
            ItemStatus,
            name="ck_intel_items_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=False,
            values_callable=lambda enum: [member.value for member in enum],
        ),
        nullable=False,
        default=ItemStatus.EXTRACTED.value,
        server_default=ItemStatus.EXTRACTED.value,
    )
    discard_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "length(btrim(source_url)) > 0",
            name="ck_intel_items_source_url_not_blank",
        ),
        CheckConstraint(
            "summary IS NULL OR char_length(summary) <= 150",
            name="ck_intel_items_summary_max_150",
        ),
        Index("ix_intel_items_simhash", "simhash"),
        Index("ix_intel_items_status_published_at", "status", "published_at"),
    )


class IntelTag(UnifiedFieldsMixin, Base):
    __tablename__ = "intel_tags"

    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    dimension: Mapped[str] = mapped_column(
        SAEnum(
            TagDimension,
            name="ck_intel_tags_dimension",
            native_enum=False,
            create_constraint=True,
            validate_strings=False,
            values_callable=lambda enum: [member.value for member in enum],
        ),
        nullable=False,
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intel_tags.id", ondelete="SET NULL"),
        nullable=True,
    )
    crm_tag_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    parent: Mapped["IntelTag | None"] = relationship(remote_side="IntelTag.id")

    __table_args__ = (
        Index(
            "uq_intel_tags_org_code_active",
            "org_id",
            "code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_intel_tags_dimension", "dimension"),
    )


class IntelItemTag(UnifiedFieldsMixin, Base):
    __tablename__ = "intel_item_tags"

    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intel_items.id", ondelete="CASCADE"),
        nullable=False,
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intel_tags.id", ondelete="CASCADE"),
        nullable=False,
    )
    source: Mapped[str] = mapped_column(
        SAEnum(
            TagSource,
            name="ck_intel_item_tags_source",
            native_enum=False,
            create_constraint=True,
            validate_strings=False,
            values_callable=lambda enum: [member.value for member in enum],
        ),
        nullable=False,
        default=TagSource.AI.value,
        server_default=TagSource.AI.value,
    )
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)

    __table_args__ = (
        Index(
            "uq_intel_item_tags_pair_active",
            "item_id",
            "tag_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_intel_item_tags_confidence_range",
        ),
        Index("ix_intel_item_tags_tag_id", "tag_id"),
    )


class IntelItemMatch(UnifiedFieldsMixin, Base):
    __tablename__ = "intel_item_matches"

    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("intel_items.id", ondelete="CASCADE"),
        nullable=False,
    )
    member_company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    matched_tags: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(
        SAEnum(
            MatchStatus,
            name="ck_intel_item_matches_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=False,
            values_callable=lambda enum: [member.value for member in enum],
        ),
        nullable=False,
        default=MatchStatus.SUGGESTED.value,
        server_default=MatchStatus.SUGGESTED.value,
    )
    removed_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index(
            "uq_intel_item_matches_item_member_active",
            "item_id",
            "member_company_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        CheckConstraint(
            "score >= 0 AND score <= 100",
            name="ck_intel_item_matches_score_range",
        ),
        CheckConstraint(
            "status <> 'removed' OR "
            "(removed_reason IS NOT NULL AND length(btrim(removed_reason)) > 0)",
            name="ck_intel_item_matches_removed_reason",
        ),
        Index("ix_intel_item_matches_status", "status"),
    )
