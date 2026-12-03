"""Shared pytest fixtures.

The suite is deliberately PostgreSQL-only: the order's acceptance criteria are
database constraints (CHECK, partial unique indexes, JSONB, UUID), and SQLite
would not prove them.  ``TEST_DATABASE_URL`` must point at a disposable empty
database.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[1]


def _database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        raise pytest.UsageError(
            "TEST_DATABASE_URL is not set; point it at a disposable PostgreSQL 16 database"
        )
    return url


@pytest.fixture(scope="session")
def engine():
    url = _database_url()
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=REPO_ROOT,
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "alembic upgrade head failed before tests:\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    eng = create_engine(url, pool_pre_ping=True)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine):
    with Session(engine) as sess:
        yield sess
    # Each test starts from empty tables; TRUNCATE also clears failed rows.
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE TABLE intel_item_matches, intel_item_tags, "
                "intel_tags, intel_items RESTART IDENTITY CASCADE"
            )
        )
