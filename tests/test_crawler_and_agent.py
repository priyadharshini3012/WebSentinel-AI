"""Tests for HTTP crawler, broken-link follow-up, Gemini budget, and orchestrator."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from backend.agent.gemini_client import GeminiClient
from backend.agent.orchestrator import InvestigationOrchestrator
from backend.config import Config
from backend.inspector.http_crawler import HttpSiteInspector


class _DemoSiteHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def do_HEAD(self) -> None:  # noqa: N802
        if self.path in ("/", "/checkout", "/thin", "/robots.txt"):
            self.send_response(200)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        routes = {
            "/robots.txt": (200, "text/plain", "User-agent: *\nDisallow: /secret\n"),
            "/": (
                200,
                "text/html",
                """<!DOCTYPE html><html lang="en"><head>
                <title>Test Home</title>
                <meta name="description" content="Home page for test site">
                </head><body>
                <h1>Welcome to WebSentinel Test Site</h1>
                <p>Enough visible content to pass the thin content check comfortably.</p>
                <a href="/checkout">Go Checkout</a>
                <a href="/old-checkout">Broken Link</a>
                <a href="/thin">Thin Page</a>
                <a href="/secret">Secret Page</a>
                <img src="/missing.png" alt="Missing asset">
                </body></html>""",
            ),
            "/checkout": (
                200,
                "text/html",
                """<!DOCTYPE html><html lang="en"><head>
                <title>Checkout</title>
                <meta name="description" content="Valid checkout route">
                </head><body>
                <h1>Checkout</h1>
                <p>Complete your test order cleanly on this valid page.</p>
                </body></html>""",
            ),
            "/thin": (
                200,
                "text/html",
                """<!DOCTYPE html><html><head></head><body>Hi<img src="/checkout"></body></html>""",
            ),
            "/secret": (
                200,
                "text/html",
                """<!DOCTYPE html><html lang="en"><head><title>Secret</title></head><body>Restricted by robots.txt</body></html>""",
            ),
        }

        if self.path in routes:
            code, ctype, body = routes[self.path]
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))
        else:
            self.send_response(404)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<h1>404 Not Found</h1>")


@pytest.fixture(scope="module")
def local_test_site():
    server = HTTPServer(("127.0.0.1", 0), _DemoSiteHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()


def test_http_crawler_detects_issues_and_respects_robots(local_test_site: str) -> None:
    cfg = Config(
        MAX_CRAWL_DEPTH=2,
        MAX_PAGES=10,
        RATE_LIMIT_DELAY_SECONDS=0.0,
        TESTING=True,
    )
    inspector = HttpSiteInspector(cfg)
    result = inspector.crawl_and_inspect(local_test_site)

    crawled_urls = [p["url"] for p in result["pages"]]
    assert f"{local_test_site}/secret" not in crawled_urls
    assert f"{local_test_site}/secret" in result["skipped_by_robots"]

    issue_names = [i["name"] for i in result["issues"]]
    assert any("404" in name for name in issue_names)
    assert any("Missing or Broken Image" in name for name in issue_names)
    assert any("Missing Page Title" in name for name in issue_names)
    assert any("Missing Meta Description" in name for name in issue_names)
    assert any("Empty or Incomplete Page Content" in name for name in issue_names)
    assert any("Images Missing alt Attribute" in name for name in issue_names)

    followup = inspector.investigate_broken_link(
        f"{local_test_site}/old-checkout",
        referring_page=f"{local_test_site}/",
    )
    assert f"{local_test_site}/checkout" in followup["alternative_valid_urls"]


def test_gemini_client_respects_call_budget_and_quota(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = Config(GEMINI_API_KEY="dummy-test-key", MAX_AI_CALLS_PER_SCAN=1)
    client = GeminiClient(cfg)

    class FakeModels:
        def generate_content(self, **_kwargs):
            class Resp:
                text = '{"executive_summary": "All good.", "issue_analyses": []}'
            return Resp()

    class FakeSDK:
        models = FakeModels()

    monkeypatch.setattr(client, "_get_client", lambda: FakeSDK())

    first = client.analyze_findings("https://example.com", [], [], "ok")
    assert first is not None
    assert client.calls_used == 1

    # Second call must be blocked by MAX_AI_CALLS_PER_SCAN=1
    second = client.analyze_findings("https://example.com", [], [], "ok")
    assert second is None
    assert client.status == "budget_reached"


def test_orchestrator_end_to_end_without_api_key(local_test_site: str) -> None:
    cfg = Config(
        GEMINI_API_KEY="",
        MAX_CRAWL_DEPTH=2,
        MAX_PAGES=10,
        RATE_LIMIT_DELAY_SECONDS=0.0,
        TESTING=True,
    )
    orchestrator = InvestigationOrchestrator(cfg)
    report = orchestrator.run("test-run-1", local_test_site)

    assert report["status"] == "completed"
    assert report["ai_status"] == "unconfigured"
    assert report["overview"]["pages_inspected"] >= 3
    assert report["overview"]["issues_detected"] >= 4
    assert report["overview"]["agent_followups"] >= 1
    assert any(i.get("followup_check") for i in report["issues"])
    assert len(report["agent_trace"]) >= 2
