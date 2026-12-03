#!/usr/bin/env python
"""Offline structural self-check for the four intel tables.

Standard library only: it reads the model and migration files as text, so it
runs without PostgreSQL, SQLAlchemy or Pydantic.  It complements, but does not
replace, the PostgreSQL 16 runtime tests.

Usage (from the repository root)::

    python scripts/offline_selfcheck.py
"""

from __future__ import annotations

import re
from pathlib import Path

MODEL = Path("app/models/intel.py").read_text(encoding="utf-8")
MIGRATION_FILES = sorted(Path("migrations/versions").glob("*.py"))
assert len(MIGRATION_FILES) == 1, f"expected one revision, got {len(MIGRATION_FILES)}"
MIGRATION = MIGRATION_FILES[0].read_text(encoding="utf-8")

TABLES = ["intel_items", "intel_tags", "intel_item_tags", "intel_item_matches"]
missing_tables = [name for name in TABLES if f'__tablename__ = "{name}"' not in MODEL]
assert not missing_tables, f"missing tables: {missing_tables}"

REQUIRED = [
    "ck_intel_items_source_url_not_blank",
    "ck_intel_items_summary_max_150",
    "uq_intel_tags_org_code_active",
    "uq_intel_item_tags_pair_active",
    "uq_intel_item_matches_item_member_active",
]
missing_constraints = [name for name in REQUIRED if name not in MODEL]
assert not missing_constraints, f"missing constraints: {missing_constraints}"

assert MODEL.count("deleted_at IS NULL") >= 3, "partial unique predicates missing"
assert "char_length(summary) <= 150" in MODEL
assert "length(btrim(source_url)) > 0" in MODEL
assert re.search(r"down_revision[^=]*=\s*None", MIGRATION), "not a single base revision"
assert MIGRATION.count("postgresql_where") >= 3, "migration lost partial-index predicates"

print("offline_selfcheck=ok")
print(f"tables={len(TABLES)} revisions={len(MIGRATION_FILES)} partial_unique_indexes=3")
