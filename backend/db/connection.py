"""Postgres connection helpers. Active when DATABASE_URL is set in .env."""
from __future__ import annotations

import os
from contextlib import contextmanager

from paths import ENV_PATH

_dsn: str | None = None


def _load_env():
    try:
        from dotenv import load_dotenv

        load_dotenv(ENV_PATH)
    except ImportError:
        pass


def postgres_enabled() -> bool:
    global _dsn
    if _dsn is None:
        _load_env()
        _dsn = (os.getenv("DATABASE_URL") or "").strip()
    return bool(_dsn)


def get_database_url() -> str:
    if not postgres_enabled():
        raise RuntimeError("DATABASE_URL is not set")
    return _dsn  # type: ignore[return-value]


@contextmanager
def get_connection():
    """Yield a psycopg connection with dict rows."""
    import psycopg
    from psycopg.rows import dict_row

    conn = psycopg.connect(get_database_url(), row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
