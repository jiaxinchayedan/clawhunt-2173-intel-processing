"""Pydantic schemas mirroring the database constraints.

These schemas are intentionally defensive: trimming and length checks happen
before the INSERT, while the database CHECK constraints remain the final
authority.  A caller that bypasses Pydantic still cannot store invalid data.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import ItemStatus, ItemType, MatchStatus, TagDimension, TagSource


class IntelItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: uuid.UUID | None = None
    raw_page_id: uuid.UUID | None = None
    title: str = Field(min_length=1)
    publisher: str | None = None
    published_at: date | None = None
    source_url: str = Field(min_length=1)
    body_text: str | None = None
    body_sentences: list = Field(default_factory=list)
    body_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    simhash: int | None = Field(default=None, ge=-(2**63), le=2**63 - 1)
    dup_group_id: uuid.UUID | None = None
    is_primary: bool = False
    item_type: ItemType = ItemType.OTHER
    summary: str | None = None
    applicable_to: str | None = None
    key_conditions: list = Field(default_factory=list)
    deadline: date | None = None
    deadline_source_text: str | None = None
    status: ItemStatus = ItemStatus.EXTRACTED
    discard_reason: str | None = None
    expired_at: datetime | None = None

    @field_validator("source_url")
    @classmethod
    def source_url_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("SOURCE_URL_REQUIRED")
        return value

    @field_validator("summary")
    @classmethod
    def summary_at_most_150_chars(cls, value: str | None) -> str | None:
        if value is not None and len(value) > 150:
            raise ValueError("SUMMARY_TOO_LONG")
        return value


class IntelItemRead(IntelItemCreate):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    site_id: uuid.UUID | None = None
    created_at: datetime
    created_by: uuid.UUID | None = None
    updated_at: datetime
    deleted_at: datetime | None = None


class IntelTagCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    dimension: TagDimension
    parent_id: uuid.UUID | None = None
    crm_tag_code: str | None = Field(default=None, max_length=64)

    @field_validator("code")
    @classmethod
    def code_normalised(cls, value: str) -> str:
        return value.strip().lower()


class IntelItemTagCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: uuid.UUID
    tag_id: uuid.UUID
    source: TagSource = TagSource.AI
    confidence: Decimal | None = Field(default=None, ge=0, le=1)


class IntelItemMatchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: uuid.UUID
    member_company_id: uuid.UUID
    score: int = Field(ge=0, le=100)
    matched_tags: list = Field(default_factory=list)
    manager_id: uuid.UUID | None = None
    status: MatchStatus = MatchStatus.SUGGESTED
    removed_reason: str | None = None

    @model_validator(mode="after")
    def removed_requires_reason(self) -> "IntelItemMatchCreate":
        if self.status is MatchStatus.REMOVED and not (self.removed_reason or "").strip():
            raise ValueError("REMOVED_REASON_REQUIRED")
        return self
