"""Shared column mixins.

Every business table in this delivery carries the seven unified columns
required by the work order::

    id, org_id, site_id, created_at, created_by, updated_at, deleted_at

``id`` is a UUID primary key.  ``org_id`` scopes the row to a tenant.
``site_id`` is nullable because some records are organisation-level rather
than site-level.  ``deleted_at`` is a soft-delete marker; rows with a value
are inactive but remain addressable for audit.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Uuid, func, select
from sqlalchemy.orm import Mapped, mapped_column


class UnifiedFieldsMixin:
    """The seven unified columns plus an ``active()`` query helper."""

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False, index=True
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    @classmethod
    def active(cls):
        """Return a SELECT limited to rows that are not soft-deleted."""

        return select(cls).where(cls.deleted_at.is_(None))
