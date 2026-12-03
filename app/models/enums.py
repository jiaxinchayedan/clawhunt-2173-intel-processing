"""Enumerations for the intel-processing tables.

The work order specifies the allowed values in prose.  These Python enums are
the single source of truth: SQLAlchemy renders them as database CHECK
constraints (``native_enum=False, create_constraint=True``) and Pydantic
validates the same objects, so the API and the database cannot drift.
"""

from __future__ import annotations

from enum import Enum


class ItemType(str, Enum):
    POLICY = "policy"
    INDUSTRY_NEWS = "industry_news"
    EVENT_NOTICE = "event_notice"
    OTHER = "other"


class ItemStatus(str, Enum):
    EXTRACTED = "extracted"
    TAGGED = "tagged"
    SUMMARIZED = "summarized"
    IN_CHECK = "in_check"
    CHECKED = "checked"
    APPROVED = "approved"
    PUBLISHED = "published"
    REJECTED = "rejected"
    EXPIRED = "expired"
    DISCARDED = "discarded"
    PROCESSING_FAILED = "processing_failed"


class TagDimension(str, Enum):
    POLICY_TYPE = "policy_type"
    INDUSTRY = "industry"
    REGION = "region"
    QUALIFICATION = "qualification"
    COMPANY_SIZE = "company_size"


class TagSource(str, Enum):
    AI = "ai"
    HUMAN = "human"


class MatchStatus(str, Enum):
    SUGGESTED = "suggested"
    CONFIRMED = "confirmed"
    REMOVED = "removed"
