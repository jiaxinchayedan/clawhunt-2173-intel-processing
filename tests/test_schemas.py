"""Pydantic schema checks mirroring the database constraints."""

from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app.schemas.intel import (
    IntelItemCreate,
    IntelItemMatchCreate,
    IntelTagCreate,
)


def test_source_url_and_summary_validators():
    with pytest.raises(ValidationError):
        IntelItemCreate(title="t", source_url="   ")

    with pytest.raises(ValidationError):
        IntelItemCreate(title="t", source_url="https://example.com/x", summary="a" * 151)

    item = IntelItemCreate(
        title="t",
        source_url="  https://example.com/x  ",
        summary="a" * 150,
        status="published",
        item_type="policy",
    )
    assert item.source_url == "https://example.com/x"
    assert len(item.summary) == 150


def test_tag_code_is_normalised():
    tag = IntelTagCreate(code="  Policy-Tax  ", name="Tax", dimension="policy_type")
    assert tag.code == "policy-tax"

    with pytest.raises(ValidationError):
        IntelTagCreate(code="x", name="Tax", dimension="not_a_dimension")


def test_match_removed_requires_reason():
    with pytest.raises(ValidationError):
        IntelItemMatchCreate(
            item_id=uuid.uuid4(),
            member_company_id=uuid.uuid4(),
            score=50,
            status="removed",
        )

    match = IntelItemMatchCreate(
        item_id=uuid.uuid4(),
        member_company_id=uuid.uuid4(),
        score=100,
        status="removed",
        removed_reason="not relevant",
    )
    assert match.status.value == "removed"

    with pytest.raises(ValidationError):
        IntelItemMatchCreate(
            item_id=uuid.uuid4(),
            member_company_id=uuid.uuid4(),
            score=101,
        )
