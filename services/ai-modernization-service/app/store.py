"""Artifact and human-decision persistence.

Local runtime uses PostgreSQL `ai_db.ai_artifacts`; tests/CI may use a SQLite URL
(`sqlite:///path`) so the service runs without external dependencies.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any


class ArtifactStore:
    def __init__(self, db_url: str | None = None):
        self.db_url = db_url or os.environ.get("AI_DB_URL", "postgresql://postgres@localhost:5432/ai_db")
        self._lock = threading.Lock()
        self._sqlite: sqlite3.Connection | None = None
        if self.db_url.startswith("sqlite:///"):
            path = self.db_url.replace("sqlite:///", "", 1)
            if path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._sqlite = sqlite3.connect(path, check_same_thread=False)
            self._sqlite.execute(
                """CREATE TABLE IF NOT EXISTS ai_artifacts (
                id TEXT PRIMARY KEY, capability TEXT NOT NULL, title TEXT NOT NULL, component TEXT NOT NULL,
                provider TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL, draft TEXT NOT NULL,
                citations TEXT NOT NULL, validation TEXT NOT NULL, created_at TEXT NOT NULL, decisions TEXT NOT NULL)"""
            )
            self._sqlite.commit()
        else:
            self._init_postgres()

    def _init_postgres(self) -> None:
        import psycopg

        with psycopg.connect(self.db_url, autocommit=True) as conn:
            conn.execute(
                """CREATE TABLE IF NOT EXISTS ai_artifacts (
                id TEXT PRIMARY KEY, capability TEXT NOT NULL, title TEXT NOT NULL, component TEXT NOT NULL,
                provider TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL, draft JSONB NOT NULL,
                citations JSONB NOT NULL, validation JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL,
                decisions JSONB NOT NULL DEFAULT '[]'::jsonb)"""
            )

    def _row_to_artifact(self, row: Any) -> dict[str, Any]:
        keys = ["id", "capability", "title", "component", "provider", "model", "status", "draft", "citations", "validation", "created_at", "decisions"]

        def get(key: str) -> Any:
            if isinstance(row, dict):
                return row[key]
            return row[keys.index(key)]

        decisions = get("decisions")
        if isinstance(decisions, str):
            decisions = json.loads(decisions)
        return {
            "id": str(get("id")),
            "capability": get("capability"),
            "title": get("title"),
            "component": get("component"),
            "provider": get("provider"),
            "model": get("model"),
            "status": get("status"),
            "draft": get("draft") if not isinstance(get("draft"), str) else json.loads(get("draft")),
            "citations": get("citations") if not isinstance(get("citations"), str) else json.loads(get("citations")),
            "validation": get("validation") if not isinstance(get("validation"), str) else json.loads(get("validation")),
            "createdAt": get("created_at") if isinstance(get("created_at"), str) else get("created_at").isoformat(),
            "decisions": decisions or [],
        }

    def save(self, artifact: dict[str, Any]) -> None:
        with self._lock:
            if self._sqlite is not None:
                self._sqlite.execute(
                    "INSERT INTO ai_artifacts (id, capability, title, component, provider, model, status, draft, citations, validation, created_at, decisions) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        artifact["id"], artifact["capability"], artifact["title"], artifact["component"],
                        artifact["provider"], artifact["model"], artifact["status"], json.dumps(artifact["draft"]),
                        json.dumps(artifact["citations"]), json.dumps(artifact["validation"]),
                        artifact["createdAt"], json.dumps(artifact["decisions"]),
                    ),
                )
                self._sqlite.commit()
                return
            import psycopg
            from psycopg.types.json import Jsonb
            from datetime import datetime

            created_at = artifact["createdAt"]
            if isinstance(created_at, str):
                created_at = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
            with psycopg.connect(self.db_url, autocommit=True) as conn:
                conn.execute(
                    "INSERT INTO ai_artifacts (id, capability, title, component, provider, model, status, draft, citations, validation, created_at, decisions) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        artifact["id"], artifact["capability"], artifact["title"], artifact["component"],
                        artifact["provider"], artifact["model"], artifact["status"], Jsonb(artifact["draft"]),
                        Jsonb(artifact["citations"]), Jsonb(artifact["validation"]), created_at,
                        Jsonb(artifact["decisions"]),
                    ),
                )

    def get(self, artifact_id: str) -> dict[str, Any] | None:
        if self._sqlite is not None:
            cur = self._sqlite.execute(
                "SELECT id, capability, title, component, provider, model, status, draft, citations, validation, created_at, decisions FROM ai_artifacts WHERE id = ?",
                (artifact_id,),
            )
            row = cur.fetchone()
            return self._row_to_artifact(row) if row else None
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(self.db_url, row_factory=dict_row) as conn:
            row = conn.execute(
                "SELECT id, capability, title, component, provider, model, status, draft, citations, validation, created_at, decisions FROM ai_artifacts WHERE id = %s",
                (artifact_id,),
            ).fetchone()
            return self._row_to_artifact(row) if row else None

    def update(self, artifact: dict[str, Any]) -> None:
        with self._lock:
            if self._sqlite is not None:
                self._sqlite.execute(
                    "UPDATE ai_artifacts SET status = ?, decisions = ? WHERE id = ?",
                    (artifact["status"], json.dumps(artifact["decisions"]), artifact["id"]),
                )
                self._sqlite.commit()
                return
            import psycopg
            from psycopg.types.json import Jsonb

            with psycopg.connect(self.db_url, autocommit=True) as conn:
                conn.execute(
                    "UPDATE ai_artifacts SET status = %s, decisions = %s WHERE id = %s",
                    (artifact["status"], Jsonb(artifact["decisions"]), artifact["id"]),
                )

    def list(self, capability: str | None, status: str | None, page: int, size: int) -> tuple[list[dict[str, Any]], int]:
        clauses, params = [], []
        if capability:
            clauses.append("capability = ?" if self._sqlite is not None else "capability = %s")
            params.append(capability)
        if status:
            clauses.append("status = ?" if self._sqlite is not None else "status = %s")
            params.append(status)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        if self._sqlite is not None:
            total = self._sqlite.execute(f"SELECT COUNT(*) FROM ai_artifacts{where}", params).fetchone()[0]
            rows = self._sqlite.execute(
                f"SELECT id, capability, title, component, provider, model, status, draft, citations, validation, created_at, decisions FROM ai_artifacts{where} ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                [*params, size, page * size],
            ).fetchall()
            return [self._row_to_artifact(row) for row in rows], int(total)
        import psycopg
        from psycopg.rows import dict_row

        pg_clauses = [c.replace("?", "%s") for c in clauses]
        pg_where = (" WHERE " + " AND ".join(pg_clauses)) if pg_clauses else ""
        with psycopg.connect(self.db_url, row_factory=dict_row) as conn:
            total = conn.execute(f"SELECT COUNT(*) AS count FROM ai_artifacts{pg_where}", params).fetchone()["count"]
            rows = conn.execute(
                f"SELECT id, capability, title, component, provider, model, status, draft, citations, validation, created_at, decisions FROM ai_artifacts{pg_where} ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
                [*params, size, page * size],
            ).fetchall()
            return [self._row_to_artifact(row) for row in rows], int(total)
