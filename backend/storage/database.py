"""SQLite persistence layer for WebSentinel AI investigation history and reports."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


class InvestigationDatabase:
    """Manages SQLite storage for investigation metadata, findings, and generated reports."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS investigations (
                    id TEXT PRIMARY KEY,
                    target_url TEXT NOT NULL,
                    scan_date TEXT NOT NULL,
                    status TEXT NOT NULL,
                    issues_count INTEGER NOT NULL DEFAULT 0,
                    findings_json TEXT NOT NULL DEFAULT '{}',
                    report_json TEXT NOT NULL DEFAULT '{}',
                    error_message TEXT
                )
                """
            )
            conn.commit()

    def save_investigation(
        self,
        *,
        investigation_id: str,
        target_url: str,
        scan_date: str,
        status: str,
        report: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> None:
        issues = (report or {}).get("issues", [])
        pages = (report or {}).get("pages", [])
        findings_payload = {"pages": pages, "issues": issues}
        issues_count = len(issues)

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO investigations (
                    id, target_url, scan_date, status, issues_count,
                    findings_json, report_json, error_message
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    target_url = excluded.target_url,
                    scan_date = excluded.scan_date,
                    status = excluded.status,
                    issues_count = excluded.issues_count,
                    findings_json = excluded.findings_json,
                    report_json = excluded.report_json,
                    error_message = excluded.error_message
                """,
                (
                    investigation_id,
                    target_url,
                    scan_date,
                    status,
                    issues_count,
                    json.dumps(findings_payload, ensure_ascii=False),
                    json.dumps(report or {}, ensure_ascii=False),
                    error_message,
                ),
            )
            conn.commit()

    def get_investigation(self, investigation_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM investigations WHERE id = ?",
                (investigation_id,),
            ).fetchone()

        if row is None:
            return None

        report = json.loads(row["report_json"] or "{}")
        return {
            "investigation_id": row["id"],
            "target_url": row["target_url"],
            "scan_date": row["scan_date"],
            "status": row["status"],
            "issues_count": row["issues_count"],
            "error": row["error_message"],
            "is_demo": False,
            "report": report if report else None,
        }

    def list_investigations(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, target_url, scan_date, status, issues_count, report_json, error_message
                FROM investigations
                ORDER BY scan_date DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            report = json.loads(row["report_json"] or "{}")
            results.append({
                "investigation_id": row["id"],
                "target_url": row["target_url"],
                "scan_date": row["scan_date"],
                "status": row["status"],
                "issues_count": row["issues_count"],
                "overview": report.get("overview", {"issues_detected": row["issues_count"]}),
                "error": row["error_message"],
                "is_demo": False,
            })
        return results
