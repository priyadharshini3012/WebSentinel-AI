"""WebSentinel AI Flask application factory."""

from __future__ import annotations

import threading
from pathlib import Path

from flask import Flask, send_from_directory

from backend.api.routes import api_bp
from backend.config import Config
from backend.storage.database import InvestigationDatabase

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def create_app(config: Config | None = None) -> Flask:
    """Create and configure the Flask application serving API routes and static frontend."""
    cfg = config or Config.from_env()

    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIR),
        static_url_path="",
    )
    app.config["APP_CONFIG"] = cfg
    app.config["TESTING"] = cfg.TESTING

    app.extensions["db"] = InvestigationDatabase(cfg.DATABASE_PATH)
    app.extensions["scan_manager"] = {}
    app.extensions["scan_lock"] = threading.Lock()

    app.register_blueprint(api_bp)

    @app.get("/")
    def serve_dashboard():
        return send_from_directory(str(FRONTEND_DIR), "index.html")

    return app
