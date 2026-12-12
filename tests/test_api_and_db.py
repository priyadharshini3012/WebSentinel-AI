"""Tests for SQLite persistence and Flask REST API endpoints."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from backend import create_app
from backend.config import Config
from backend.storage.database import InvestigationDatabase


class _SimpleHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def do_HEAD(self) -> None:  # noqa: N802
        self.send_response(200 if self.path == "/" else 404)
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"<!DOCTYPE html><html lang='en'><head><title>API Test</title>"
                b"<meta name='description' content='desc'></head>"
                b"<body><h1>Hello</h1><p>Sufficient test body text to pass check.</p>"
                b"<a href='/missing-page'>Missing</a></body></html>"
            )
        else:
            self.send_response(404)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"Not found")


def test_api_full_investigation_persisted_to_sqlite(tmp_path: Path) -> None:
    server = HTTPServer(("127.0.0.1", 0), _SimpleHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        cfg = Config(
            DATABASE_PATH=str(tmp_path / "full_api.db"),
            GEMINI_API_KEY="",
            RATE_LIMIT_DELAY_SECONDS=0.0,
            TESTING=True,
        )
        app = create_app(cfg)
        client = app.test_client()

        res = client.post(
            "/api/investigations",
            json={"url": f"http://127.0.0.1:{port}", "sync": True},
        )
        assert res.status_code == 202
        inv_id = res.get_json()["investigation_id"]

        detail = client.get(f"/api/investigations/{inv_id}")
        assert detail.status_code == 200
        payload = detail.get_json()
        assert payload["status"] == "completed"
        assert payload["report"]["overview"]["issues_detected"] >= 1

        history = client.get("/api/investigations")
        assert history.status_code == 200
        items = history.get_json()["investigations"]
        assert any(item["investigation_id"] == inv_id for item in items)
    finally:
        server.shutdown()


def test_sqlite_save_get_and_list(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    db = InvestigationDatabase(str(db_file))

    sample_report = {
        "investigation_id": "abc123",
        "target_url": "https://example.com/",
        "scan_date": "2026-12-11T10:00:00+00:00",
        "status": "completed",
        "overview": {"pages_inspected": 2, "issues_detected": 1},
        "pages": [{"url": "https://example.com/", "status_code": 200}],
        "issues": [{"id": "iss-1", "name": "Missing Title", "severity": "Medium"}],
    }

    db.save_investigation(
        investigation_id="abc123",
        target_url="https://example.com/",
        scan_date="2026-12-11T10:00:00+00:00",
        status="completed",
        report=sample_report,
    )

    loaded = db.get_investigation("abc123")
    assert loaded is not None
    assert loaded["status"] == "completed"
    assert loaded["issues_count"] == 1
    assert loaded["report"]["target_url"] == "https://example.com/"

    items = db.list_investigations()
    assert len(items) == 1
    assert items[0]["investigation_id"] == "abc123"


def test_api_health_and_ssrf_rejection(tmp_path: Path) -> None:
    cfg = Config(
        DATABASE_PATH=str(tmp_path / "api_test.db"),
        GEMINI_API_KEY="",
        TESTING=False,
    )
    app = create_app(cfg)
    client = app.test_client()

    home = client.get("/")
    assert home.status_code == 200
    assert b"WebSentinel AI" in home.data

    health = client.get("/api/health")
    assert health.status_code == 200
    data = health.get_json()
    assert data["status"] == "ok"
    assert data["gemini_configured"] is False

    bad = client.post("/api/investigations", json={"url": "http://127.0.0.1:5000"})
    assert bad.status_code == 400
    assert "error" in bad.get_json()

    missing = client.get("/api/investigations/does-not-exist")
    assert missing.status_code == 404
