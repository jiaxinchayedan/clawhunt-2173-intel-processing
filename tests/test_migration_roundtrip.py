"""标准 1：迁移往返与零漂移，在真实 PostgreSQL 16 上执行。

该测试使用独立的 ``MIGRATION_DATABASE_URL``，会先清空 public schema，
因此不要指向任何含有真实数据的数据库。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from sqlalchemy import create_engine, inspect, text

REPO_ROOT = Path(__file__).resolve().parents[1]


def _url() -> str:
    url = os.environ.get("MIGRATION_DATABASE_URL", "").strip()
    if not url:
        raise pytest.UsageError("MIGRATION_DATABASE_URL is not set")
    return url


def _run_alembic(*args: str) -> subprocess.CompletedProcess:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=REPO_ROOT,
        env={**os.environ, "DATABASE_URL": _url()},
        capture_output=True,
        text=True,
    )
    print(f"$ alembic {' '.join(args)}")
    print(result.stdout)
    print(result.stderr)
    return result


def _reset_schema() -> None:
    dsn = _url().replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute("DROP SCHEMA IF EXISTS public CASCADE")
        connection.execute("CREATE SCHEMA public")


def _intel_tables() -> set[str]:
    engine = create_engine(_url())
    try:
        return {
            name
            for name in inspect(engine).get_table_names()
            if name.startswith("intel_")
        }
    finally:
        engine.dispose()


def test_upgrade_downgrade_upgrade(session=None):
    _reset_schema()
    dsn = _url().replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(dsn, autocommit=True) as connection:
        # Boundary: an unrelated pre-existing table must survive downgrade.
        connection.execute("CREATE TABLE unrelated_probe (id integer PRIMARY KEY)")

    upgrade_1 = _run_alembic("upgrade", "head")
    assert upgrade_1.returncode == 0, upgrade_1.stderr
    assert _intel_tables() == {
        "intel_items",
        "intel_tags",
        "intel_item_tags",
        "intel_item_matches",
    }

    downgrade = _run_alembic("downgrade", "base")
    assert downgrade.returncode == 0, downgrade.stderr
    assert _intel_tables() == set()
    engine = create_engine(_url())
    try:
        assert "unrelated_probe" in inspect(engine).get_table_names()
    finally:
        engine.dispose()

    upgrade_2 = _run_alembic("upgrade", "head")
    assert upgrade_2.returncode == 0, upgrade_2.stderr

    check = _run_alembic("check")
    combined = check.stdout + check.stderr
    assert check.returncode == 0, combined
    assert "No new upgrade operations detected" in combined

    # The three uniqueness rules are partial indexes scoped to live rows.
    engine = create_engine(_url())
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                text(
                    "select indexname, indexdef from pg_indexes "
                    "where schemaname = 'public' and indexname like 'uq_intel_%' "
                    "order by indexname"
                )
            ).all()
    finally:
        engine.dispose()
    predicates = {name: definition for name, definition in rows}
    assert set(predicates) == {
        "uq_intel_item_matches_item_member_active",
        "uq_intel_item_tags_pair_active",
        "uq_intel_tags_org_code_active",
    }
    for name, definition in predicates.items():
        assert "deleted_at IS NULL" in definition, (name, definition)

    # Leave a clean database for the next suite run.
    _reset_schema()
