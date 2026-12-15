
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .config import get_settings


def get_database_path() -> Path:
    settings = get_settings()
    configured_path = getattr(settings, "database_path", "data/agent2.db")

    path = Path(configured_path)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path

    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(get_database_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_database() -> None:
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agent2_research_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                query TEXT NOT NULL,
                answer_text TEXT NOT NULL,
                citations TEXT NOT NULL,
                confidence REAL,
                needs_human INTEGER NOT NULL,
                raw TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS agent2_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id TEXT,
                source_url TEXT NOT NULL,
                title TEXT,
                document_type TEXT,
                content_hash TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(source_url)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS agent2_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                content TEXT NOT NULL,
                FOREIGN KEY(document_id)
                    REFERENCES agent2_documents(id)
                    ON DELETE CASCADE,
                UNIQUE(document_id, chunk_index)
            )
        """)

        conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS agent2_chunks_fts
            USING fts5(
                content,
                content='agent2_chunks',
                content_rowid='id',
                tokenize='unicode61'
            )
        """)

        conn.executescript("""
            CREATE TRIGGER IF NOT EXISTS agent2_chunks_ai
            AFTER INSERT ON agent2_chunks BEGIN
                INSERT INTO agent2_chunks_fts(rowid, content)
                VALUES (new.id, new.content);
            END;

            CREATE TRIGGER IF NOT EXISTS agent2_chunks_ad
            AFTER DELETE ON agent2_chunks BEGIN
                INSERT INTO agent2_chunks_fts(
                    agent2_chunks_fts, rowid, content
                )
                VALUES ('delete', old.id, old.content);
            END;

            CREATE TRIGGER IF NOT EXISTS agent2_chunks_au
            AFTER UPDATE ON agent2_chunks BEGIN
                INSERT INTO agent2_chunks_fts(
                    agent2_chunks_fts, rowid, content
                )
                VALUES ('delete', old.id, old.content);

                INSERT INTO agent2_chunks_fts(rowid, content)
                VALUES (new.id, new.content);
            END;
        """)


def save_research(request, response) -> None:
    citations = [
        citation.model_dump(mode="json")
        for citation in response.citations
    ]

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO agent2_research_runs
            (query, answer_text, citations, confidence, needs_human, raw)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                request.query,
                response.answer_text,
                json.dumps(citations),
                response.confidence,
                int(response.needs_human),
                json.dumps(response.raw or {}),
            ),
        )


def search_chunks(query: str, limit: int = 8) -> list[dict]:
    if not query.strip():
        return []

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                c.id AS chunk_id,
                c.document_id,
                c.chunk_index,
                c.content,
                d.company_id,
                d.source_url,
                d.title,
                bm25(agent2_chunks_fts) AS relevance
            FROM agent2_chunks_fts
            JOIN agent2_chunks c
                ON c.id = agent2_chunks_fts.rowid
            JOIN agent2_documents d
                ON d.id = c.document_id
            WHERE agent2_chunks_fts MATCH ?
            ORDER BY relevance
            LIMIT ?
            """,
            (query, max(1, min(limit, 50))),
        ).fetchall()

    return [dict(row) for row in rows]
