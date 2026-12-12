"""Tests for read-only Playwright browser inspection."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from backend.config import Config
from backend.inspector.browser_inspector import ReadOnlyBrowserInspector


class _BrowserDemoHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"""<!DOCTYPE html><html lang="en"><head><title>Browser Test</title></head>
                <body>
                    <h1>Interactive Test</h1>
                    <a href="#">Dead Link Button</a>
                    <button type="button"></button>
                    <img src="/nope.png" alt="Broken">
                    <script>console.error("Simulated console error");</script>
                </body></html>"""
            )
        else:
            self.send_response(404)
            self.end_headers()


@pytest.fixture(scope="module")
def browser_test_site():
    server = HTTPServer(("127.0.0.1", 0), _BrowserDemoHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}/"
    server.shutdown()


def test_playwright_detects_console_broken_image_and_ui_controls(browser_test_site: str) -> None:
    cfg = Config(REQUEST_TIMEOUT_SECONDS=10, TESTING=True)
    inspector = ReadOnlyBrowserInspector(cfg)
    result = inspector.inspect_pages([browser_test_site], max_browser_pages=1)

    assert result["available"] is True
    assert result["pages_checked"] == 1

    categories = {issue["category"] for issue in result["issues"]}
    assert "js_error" in categories
    assert "browser_network" in categories
    assert "ui_control" in categories
