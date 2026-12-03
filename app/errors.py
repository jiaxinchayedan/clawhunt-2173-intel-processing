"""Translate database constraint violations into domain error codes.

The REST layer is out of scope for this order, but the constraint tests need a
stable, human-readable error code.  This module is the only place where a
PostgreSQL constraint name is mapped to a public error code, so an eventual
API layer can reuse it without inventing a second vocabulary.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError

# constraint name -> (public error code, HTTP status)
CONSTRAINT_ERRORS: dict[str, tuple[str, int]] = {
    "ck_intel_items_source_url_not_blank": ("SOURCE_URL_REQUIRED", 422),
    "ck_intel_items_summary_max_150": ("SUMMARY_TOO_LONG", 422),
    "ck_intel_items_item_type": ("ITEM_TYPE_INVALID", 422),
    "ck_intel_items_status": ("ITEM_STATUS_INVALID", 422),
    "ck_intel_tags_dimension": ("TAG_DIMENSION_INVALID", 422),
    "ck_intel_item_tags_source": ("TAG_SOURCE_INVALID", 422),
    "ck_intel_item_tags_confidence_range": ("CONFIDENCE_OUT_OF_RANGE", 422),
    "ck_intel_item_matches_score_range": ("SCORE_OUT_OF_RANGE", 422),
    "ck_intel_item_matches_status": ("MATCH_STATUS_INVALID", 422),
    "ck_intel_item_matches_removed_reason": ("REMOVED_REASON_REQUIRED", 422),
    "uq_intel_tags_org_code_active": ("TAG_CODE_ALREADY_EXISTS", 409),
    "uq_intel_item_tags_pair_active": ("ITEM_TAG_ALREADY_EXISTS", 409),
    "uq_intel_item_matches_item_member_active": ("MATCH_ALREADY_EXISTS", 409),
}

# Columns whose NOT NULL violation has a dedicated public error code.
NOT_NULL_ERRORS: dict[str, tuple[str, int]] = {
    "source_url": ("SOURCE_URL_REQUIRED", 422),
    "title": ("TITLE_REQUIRED", 422),
}


@dataclass(frozen=True)
class DomainConstraintError(Exception):
    code: str
    status_code: int
    constraint: str

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"{self.code} ({self.constraint})"


def translate_integrity_error(exc: IntegrityError) -> DomainConstraintError:
    """Map an ``IntegrityError`` to a domain error.

    PostgreSQL puts the constraint name in the driver message, e.g.
    ``violates check constraint "ck_intel_items_source_url_not_blank"``.
    """

    message = str(getattr(exc, "orig", exc))
    for name, (code, status) in CONSTRAINT_ERRORS.items():
        if name in message:
            return DomainConstraintError(code=code, status_code=status, constraint=name)
    for column, (code, status) in NOT_NULL_ERRORS.items():
        if f'null value in column "{column}"' in message:
            return DomainConstraintError(
                code=code, status_code=status, constraint=f"not_null:{column}"
            )
    return DomainConstraintError(
        code="DATABASE_CONSTRAINT_VIOLATION", status_code=422, constraint="unknown"
    )
