"""SQLite-shaped API on top of psycopg for violations_log.py."""
from __future__ import annotations

import re
from contextlib import contextmanager

from db.connection import get_database_url, postgres_enabled


class _EmptyCursor:
    def fetchone(self):
        return None

    def fetchall(self):
        return []


class _CompatCursor:
    def __init__(self, cur):
        self._cur = cur

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()


def _glob_to_regex(pattern: str) -> str:
    """Convert a SQLite GLOB pattern to a Postgres regex."""
    out = ["^"]
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "*":
            out.append(".*")
        elif ch == "?":
            out.append(".")
        elif ch == "[":
            end = pattern.find("]", i)
            if end < 0:
                out.append(re.escape(ch))
            else:
                out.append(pattern[i : end + 1])
                i = end
        else:
            out.append(re.escape(ch))
        i += 1
    out.append("$")
    return "".join(out)


def _translate_sql(sql: str) -> str:
    s = sql
    s = re.sub(
        r"INSERT\s+OR\s+IGNORE\s+INTO",
        "INSERT INTO",
        s,
        count=1,
        flags=re.IGNORECASE,
    )
    if re.search(r"INSERT\s+INTO\s+violations\b", s, re.IGNORECASE) and "ON CONFLICT" not in s.upper():
        s = s.rstrip().rstrip(";") + " ON CONFLICT (image) DO NOTHING"

    def _glob_repl(match):
        col = match.group(1)
        pattern = match.group(2)
        return f"{col} ~ '{_glob_to_regex(pattern)}'"

    s = re.sub(r"(\w+)\s+GLOB\s+'([^']+)'", _glob_repl, s, flags=re.IGNORECASE)
    return s.replace("?", "%s")


class CompatConnection:
    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        stripped = (sql or "").strip().upper()
        if stripped.startswith("PRAGMA"):
            return _EmptyCursor()
        if stripped.startswith("CREATE TABLE") or stripped.startswith("CREATE INDEX"):
            return _EmptyCursor()
        if stripped.startswith("ALTER TABLE"):
            return _EmptyCursor()
        cur = self._conn.execute(_translate_sql(sql), params or ())
        return _CompatCursor(cur)

    def commit(self):
        self._conn.commit()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, _tb):
        if exc_type:
            self._conn.rollback()
        else:
            self._conn.commit()
        self._conn.close()


@contextmanager
def violations_connection():
    """Connection for violations_log: SQLite or Postgres compat wrapper."""
    if postgres_enabled():
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(get_database_url(), row_factory=dict_row)
        try:
            yield CompatConnection(conn)
        finally:
            try:
                conn.close()
            except Exception:
                pass
    else:
        import sqlite3

        import os

        from paths import VIOLATIONS_DIR

        db_path = os.path.join(VIOLATIONS_DIR, "violations.db")
        conn = sqlite3.connect(db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
        finally:
            conn.close()
