"""Lightweight SQLite helpers for multi-tenant persistence."""

from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Generator, Iterable, Tuple

DEFAULT_SQLITE_PATH = Path.cwd() / "data" / "assistant.db"


def _resolve_database_path() -> str:
    url = os.environ.get("DATABASE_URL")
    if url:
        if url.startswith("sqlite:///"):
            return url[len("sqlite:///") :]
        return url
    DEFAULT_SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
    return str(DEFAULT_SQLITE_PATH)


def _normalize_path(raw_path: str) -> str:
    raw_path = raw_path.strip()
    if raw_path in {":memory:", "file::memory:"}:
        return raw_path
    return str(Path(raw_path).expanduser())


@dataclass
class Database:
    """Provide scoped SQLite connections with foreign keys enabled."""

    path: str | None = None

    def __post_init__(self) -> None:
        if self.path is None:
            self.path = _resolve_database_path()
        self.path = _normalize_path(self.path)
        if self.path not in {":memory:", "file::memory:"}:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def session(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def init_database(path: str | None = None) -> None:
    db_path = _normalize_path(path or _resolve_database_path())
    if db_path not in {":memory:", "file::memory:"}:
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tenants (
                id TEXT PRIMARY KEY,
                slug TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS meetings (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                zoom_meeting_id TEXT NOT NULL,
                topic TEXT NOT NULL,
                start_time TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE CASCADE,
                UNIQUE (tenant_id, zoom_meeting_id)
            );
            CREATE TABLE IF NOT EXISTS notes (
                id TEXT PRIMARY KEY,
                meeting_id TEXT NOT NULL,
                author TEXT NOT NULL,
                source TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS summaries (
                id TEXT PRIMARY KEY,
                meeting_id TEXT NOT NULL UNIQUE,
                content TEXT NOT NULL,
                generated_at TEXT NOT NULL,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE
            );
            """
        )


def utc_now_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def new_id() -> str:
    return str(uuid.uuid4())
