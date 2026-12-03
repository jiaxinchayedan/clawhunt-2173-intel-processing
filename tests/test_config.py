"""Hard requirements: no hard-coded DSN, configuration read from env only."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from app.config import ConfigurationError, load_settings

REPO_ROOT = Path(__file__).resolve().parents[1]
DSN_PATTERN = re.compile(r"postgresql(?:\+psycopg)?://[^\s\"']+@")


def test_no_hardcoded_dsn():
    offenders: list[str] = []
    for path in list((REPO_ROOT / "app").rglob("*.py")) + list(
        (REPO_ROOT / "migrations").rglob("*.py")
    ):
        text = path.read_text(encoding="utf-8")
        for match in DSN_PATTERN.finditer(text):
            offenders.append(f"{path.relative_to(REPO_ROOT)}: {match.group(0)}")
    assert offenders == [], offenders


def test_load_settings_requires_environment(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(ConfigurationError):
        load_settings()


def test_load_settings_reads_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://demo@127.0.0.1:5432/demo")
    settings = load_settings()
    assert settings.database_url.endswith("/demo")
    assert "password" not in settings.database_url
