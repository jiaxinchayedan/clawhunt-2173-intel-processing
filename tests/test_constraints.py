"""Constraint tests against a real PostgreSQL 16 database."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.errors import translate_integrity_error
from app.models.intel import IntelItem, IntelItemMatch, IntelItemTag, IntelTag

ORG_A = uuid.UUID("11111111-1111-4111-8111-111111111111")
ORG_B = uuid.UUID("22222222-2222-4222-8222-222222222222")


def make_item(session, **overrides):
    values = {
        "org_id": ORG_A,
        "title": "Demo policy notice",
        "source_url": "https://example.com/demo/policy-001",
        "publisher": "Example Publisher",
        "body_text": "Fictional body used only for constraint tests.",
        "body_sentences": [{"idx": 0, "start": 0, "end": 7}],
        "body_sha256": "a" * 64,
        "item_type": "policy",
        "summary": "Fictional summary.",
        "status": "extracted",
    }
    values.update(overrides)
    item = IntelItem(**values)
    session.add(item)
    session.flush()
    return item


def make_tag(session, **overrides):
    values = {
        "org_id": ORG_A,
        "code": "policy-tax",
        "name": "Tax policy",
        "dimension": "policy_type",
    }
    values.update(overrides)
    tag = IntelTag(**values)
    session.add(tag)
    session.flush()
    return tag


def expect_integrity_error(session, error_code: str):
    with pytest.raises(IntegrityError) as raised:
        session.flush()
    translated = translate_integrity_error(raised.value)
    session.rollback()
    assert translated.code == error_code
    return translated


def test_source_url_blank_and_null_rejected(session):
    """标准 2：source_url 为空串或 NULL 的条目写入失败。"""

    for blank in ("", "   "):
        session.add(
            IntelItem(org_id=ORG_A, title="t", source_url=blank, body_sentences=[], key_conditions=[])
        )
        translated = expect_integrity_error(session, "SOURCE_URL_REQUIRED")
        assert translated.status_code == 422

    session.add(
        IntelItem(org_id=ORG_A, title="t", source_url=None, body_sentences=[], key_conditions=[])
    )
    translated = expect_integrity_error(session, "SOURCE_URL_REQUIRED")
    assert translated.status_code == 422

    # Boundary: leading/trailing spaces around a real URL are accepted.
    item = make_item(session, source_url=" https://example.com/demo/padded ")
    session.commit()
    assert item.source_url.startswith(" ")


def test_summary_length_boundary(session):
    """标准 3：summary 超过 150 字的写入被拒绝。"""

    make_item(session, summary="政" * 150)
    session.commit()
    session.add(
        IntelItem(
            org_id=ORG_A,
            title="t",
            source_url="https://example.com/demo/too-long",
            summary="政" * 151,
            body_sentences=[],
            key_conditions=[],
        )
    )
    translated = expect_integrity_error(session, "SUMMARY_TOO_LONG")
    assert translated.status_code == 422

    session.add(
        IntelItem(
            org_id=ORG_A,
            title="t",
            source_url="https://example.com/demo/ascii-long",
            summary="a" * 151,
            body_sentences=[],
            key_conditions=[],
        )
    )
    expect_integrity_error(session, "SUMMARY_TOO_LONG")

    make_item(session, summary="a" * 150, source_url="https://example.com/demo/ascii-ok")
    session.commit()


def test_match_pair_unique(session):
    """标准 4：同一 item 与同一会员企业的匹配记录重复写入被唯一约束拦截。"""

    item = make_item(session)
    member_id = uuid.uuid4()
    session.add(
        IntelItemMatch(
            org_id=ORG_A,
            item_id=item.id,
            member_company_id=member_id,
            score=88,
            matched_tags=["policy-tax"],
        )
    )
    session.commit()
    session.add(
        IntelItemMatch(
            org_id=ORG_A,
            item_id=item.id,
            member_company_id=member_id,
            score=77,
            matched_tags=["policy-tax"],
        )
    )
    translated = expect_integrity_error(session, "MATCH_ALREADY_EXISTS")
    assert translated.status_code == 409

    active_count = session.scalar(
        select(func.count()).select_from(IntelItemMatch).where(
            IntelItemMatch.item_id == item.id,
            IntelItemMatch.member_company_id == member_id,
            IntelItemMatch.deleted_at.is_(None),
        )
    )
    assert active_count == 1

    # Boundary: after a soft delete, the pair may be inserted again.
    match = session.scalars(
        select(IntelItemMatch).where(
            IntelItemMatch.item_id == item.id,
            IntelItemMatch.member_company_id == member_id,
        )
    ).one()
    match.deleted_at = func.now()
    session.flush()
    session.add(
        IntelItemMatch(
            org_id=ORG_A,
            item_id=item.id,
            member_company_id=member_id,
            score=91,
            matched_tags=["policy-tax"],
        )
    )
    session.commit()
    active_count = session.scalar(
        select(func.count()).select_from(IntelItemMatch).where(
            IntelItemMatch.item_id == item.id,
            IntelItemMatch.member_company_id == member_id,
            IntelItemMatch.deleted_at.is_(None),
        )
    )
    assert active_count == 1


def test_tag_code_unique_only_for_active_rows(session):
    make_tag(session, code="policy-tax")
    session.commit()

    session.add(IntelTag(org_id=ORG_A, code="policy-tax", name="Duplicate", dimension="policy_type"))
    translated = expect_integrity_error(session, "TAG_CODE_ALREADY_EXISTS")
    assert translated.status_code == 409

    # Different org may reuse the code.
    make_tag(session, org_id=ORG_B, code="policy-tax", name="Other org")
    session.commit()

    # Soft-deleted row releases the code.
    tag = session.scalars(select(IntelTag).where(IntelTag.org_id == ORG_A, IntelTag.code == "policy-tax")).one()
    tag.deleted_at = func.now()
    session.flush()
    make_tag(session, code="policy-tax", name="Reused after soft delete")
    session.commit()


def test_item_tag_pair_unique(session):
    item = make_item(session)
    tag = make_tag(session)
    session.add(IntelItemTag(org_id=ORG_A, item_id=item.id, tag_id=tag.id, source="ai", confidence=0.9))
    session.commit()
    session.add(IntelItemTag(org_id=ORG_A, item_id=item.id, tag_id=tag.id, source="human", confidence=1.0))
    translated = expect_integrity_error(session, "ITEM_TAG_ALREADY_EXISTS")
    assert translated.status_code == 409


def test_score_range_and_removed_reason(session):
    item = make_item(session)
    session.commit()
    session.add(
        IntelItemMatch(
            org_id=ORG_A,
            item_id=item.id,
            member_company_id=uuid.uuid4(),
            score=101,
            matched_tags=[],
        )
    )
    expect_integrity_error(session, "SCORE_OUT_OF_RANGE")

    session.add(
        IntelItemMatch(
            org_id=ORG_A,
            item_id=item.id,
            member_company_id=uuid.uuid4(),
            score=50,
            matched_tags=[],
            status="removed",
            removed_reason=None,
        )
    )
    expect_integrity_error(session, "REMOVED_REASON_REQUIRED")

    session.add(
        IntelItemMatch(
            org_id=ORG_A,
            item_id=item.id,
            member_company_id=uuid.uuid4(),
            score=50,
            matched_tags=[],
            status="removed",
            removed_reason="not relevant",
        )
    )
    session.commit()


def test_confidence_and_enum_values_rejected(session):
    item = make_item(session)
    tag = make_tag(session)
    session.commit()
    session.add(IntelItemTag(org_id=ORG_A, item_id=item.id, tag_id=tag.id, source="ai", confidence=1.5))
    expect_integrity_error(session, "CONFIDENCE_OUT_OF_RANGE")

    session.add(
        IntelItem(
            org_id=ORG_A,
            title="t",
            source_url="https://example.com/demo/bad-type",
            item_type="not_a_type",
            body_sentences=[],
            key_conditions=[],
        )
    )
    expect_integrity_error(session, "ITEM_TYPE_INVALID")

    session.add(
        IntelItem(
            org_id=ORG_A,
            title="t",
            source_url="https://example.com/demo/bad-status",
            status="not_a_status",
            body_sentences=[],
            key_conditions=[],
        )
    )
    expect_integrity_error(session, "ITEM_STATUS_INVALID")


def test_unified_columns_and_soft_delete_filter(session):
    expected = {
        "id",
        "org_id",
        "site_id",
        "created_at",
        "created_by",
        "updated_at",
        "deleted_at",
    }
    for model in (IntelItem, IntelTag, IntelItemTag, IntelItemMatch):
        assert expected.issubset(set(model.__table__.columns.keys()))

    item = make_item(session)
    make_item(session, source_url="https://example.com/demo/second")
    session.commit()

    active_before = session.scalars(IntelItem.active()).all()
    assert len(active_before) == 2

    item.deleted_at = func.now()
    session.commit()
    active_after = session.scalars(IntelItem.active()).all()
    assert len(active_after) == 1
    assert active_after[0].id != item.id


def test_jsonb_and_bigint_storage(session):
    item = make_item(
        session,
        body_sentences=[{"idx": 0, "start": 0, "end": 5}, {"idx": 1, "start": 6, "end": 11}],
        key_conditions=[{"field": "deadline", "text": "before 2026-12-31"}],
        simhash=-(2**63),
        is_primary=True,
    )
    session.commit()
    session.refresh(item)
    assert item.body_sentences[1]["end"] == 11
    assert item.key_conditions[0]["field"] == "deadline"
    assert item.simhash == -(2**63)
    assert item.is_primary is True
