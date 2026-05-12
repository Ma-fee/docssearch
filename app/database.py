"""Database engine, session, and FTS5 table initialization."""

import os
from pathlib import Path
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

DB_PATH = Path(__file__).parent.parent / "data" / "docsearch.db"
DATABASE_URL = os.getenv("DOCSEARCH_DATABASE_URL", f"sqlite:///{DB_PATH}")
IS_MEMORY = ":memory:" in DATABASE_URL

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if not IS_MEMORY else {},
    echo=False,
)


def get_db() -> Session:
    with Session(engine) as db:
        yield db


@event.listens_for(engine, "connect")
def _setup_fts(dbapi_connection, _connection_record):
    """Enable FTS5 extension and create tables on first connect."""
    dbapi_connection.execute("PRAGMA journal_mode=WAL")
    dbapi_connection.execute("PRAGMA foreign_keys=ON")

    dbapi_connection.execute(
        """
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            deleted_at TEXT
        )
        """
    )

    dbapi_connection.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
            title,
            content,
            tokenize='trigram'
        )
        """
    )

    # Triggers to keep FTS index in sync
    dbapi_connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS documents_ai AFTER INSERT ON documents BEGIN
            INSERT INTO documents_fts(rowid, title, content)
            VALUES (new.rowid, new.title, new.content);
        END
        """
    )
    dbapi_connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS documents_ad AFTER DELETE ON documents BEGIN
            DELETE FROM documents_fts WHERE rowid = old.rowid;
        END
        """
    )
    dbapi_connection.execute(
        """
        CREATE TRIGGER IF NOT EXISTS documents_au AFTER UPDATE ON documents BEGIN
            DELETE FROM documents_fts WHERE rowid = old.rowid;
            INSERT INTO documents_fts(rowid, title, content)
            VALUES (new.rowid, new.title, new.content);
        END
        """
    )


def init_db():
    """Initialize DB tables (called on startup)."""
    if not IS_MEMORY:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    engine.connect().close()
