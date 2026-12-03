"""Runtime configuration.

Only environment variables are read.  There is deliberately no default DSN,
password or API key in this module (or anywhere else in the repository).
"""

from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigurationError(RuntimeError):
    """Raised when a required environment variable is missing."""


@dataclass(frozen=True)
class Settings:
    database_url: str


def load_settings() -> Settings:
    """Load settings from the process environment.

    ``DATABASE_URL`` must be a SQLAlchemy database URL pointing at the
    PostgreSQL 16 instance.  The concrete value is supplied by the runtime,
    never by this repository.
    """

    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise ConfigurationError(
            "DATABASE_URL is not set; export it before starting the application"
        )
    return Settings(database_url=database_url)
