"""REST API endpoints for WebSentinel AI."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from flask import Blueprint, current_app, jsonify, request

from backend.agent.orchestrator import InvestigationOrchestrator
from backend.security.url_validator import UnsafeURLError, normalize_url, validate_public_url

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.get("/health")
def health_check():
    """Return service health and Gemini configuration state (never exposes secret keys)."""
    cfg = current_app.config["APP_CONFIG"]
    return jsonify({
        "status": "ok",
        "gemini_configured": bool(cfg.GEMINI_API_KEY),
        "model": cfg.GEMINI_MODEL,
        "limits": {
            "max_pages": cfg.MAX_PAGES,
            "max_crawl_depth": cfg.MAX_CRAWL_DEPTH,
            "max_ai_calls_per_scan": cfg.MAX_AI_CALLS_PER_SCAN,
        },
    })


@api_bp.post("/investigations")
def start_investigation():
    """Validate URL and launch an asynchronous autonomous investigation."""
    payload = request.get_json(silent=True) or {}
    raw_url = (payload.get("url") or "").strip()

    cfg = current_app.config["APP_CONFIG"]
    try:
        validated_url = normalize_url(raw_url) if cfg.TESTING else validate_public_url(raw_url)
    except UnsafeURLError as exc:
        return jsonify({"error": str(exc)}), 400

    investigation_id = uuid.uuid4().hex[:12]
    scan_date = datetime.now(timezone.utc).isoformat()

    db = current_app.extensions["db"]
    scan_manager = current_app.extensions["scan_manager"]
    scan_lock = current_app.extensions["scan_lock"]

    db.save_investigation(
        investigation_id=investigation_id,
        target_url=validated_url,
        scan_date=scan_date,
        status="running",
    )

    with scan_lock:
        scan_manager[investigation_id] = {
            "investigation_id": investigation_id,
            "status": "running",
            "progress_percent": 5,
            "current_step_index": 0,
            "current_message": "Queued investigation...",
            "error": None,
            "is_demo": False,
            "report": None,
        }

    app = current_app._get_current_object()

    def _run_background() -> None:
        def on_progress(step_idx: int, percent: int, message: str) -> None:
            with scan_lock:
                if investigation_id in scan_manager:
                    scan_manager[investigation_id].update({
                        "progress_percent": percent,
                        "current_step_index": step_idx,
                        "current_message": message,
                    })

        orchestrator = InvestigationOrchestrator(cfg)
        try:
            report = orchestrator.run(investigation_id, validated_url, on_progress=on_progress)
            db.save_investigation(
                investigation_id=investigation_id,
                target_url=validated_url,
                scan_date=report["scan_date"],
                status="completed",
                report=report,
            )
            with scan_lock:
                scan_manager[investigation_id].update({
                    "status": "completed",
                    "progress_percent": 100,
                    "current_step_index": 5,
                    "current_message": "Investigation complete.",
                    "report": report,
                })
        except Exception as exc:
            err_msg = str(exc)
            db.save_investigation(
                investigation_id=investigation_id,
                target_url=validated_url,
                scan_date=scan_date,
                status="failed",
                error_message=err_msg,
            )
            with scan_lock:
                scan_manager[investigation_id].update({
                    "status": "failed",
                    "error": err_msg,
                    "current_message": f"Investigation failed: {err_msg}",
                })

    if cfg.TESTING and payload.get("sync"):
        _run_background()
    else:
        worker = threading.Thread(target=_run_background, daemon=True, name=f"scan-{investigation_id}")
        worker.start()

    return jsonify({
        "investigation_id": investigation_id,
        "status": "running",
        "is_demo": False,
    }), 202


@api_bp.get("/investigations/<investigation_id>")
def get_investigation(investigation_id: str):
    """Return live progress for active scans or persisted results from SQLite."""
    scan_manager = current_app.extensions["scan_manager"]
    scan_lock = current_app.extensions["scan_lock"]

    with scan_lock:
        live = scan_manager.get(investigation_id)
        if live is not None:
            return jsonify(dict(live))

    db = current_app.extensions["db"]
    stored = db.get_investigation(investigation_id)
    if stored is None:
        return jsonify({"error": "Investigation not found."}), 404

    return jsonify({
        "investigation_id": stored["investigation_id"],
        "status": stored["status"],
        "progress_percent": 100 if stored["status"] == "completed" else 0,
        "current_step_index": 5,
        "current_message": "Loaded from investigation history.",
        "error": stored["error"],
        "is_demo": False,
        "report": stored["report"],
    })


@api_bp.get("/investigations")
def list_investigations():
    """List previous investigations from SQLite ordered newest first."""
    db = current_app.extensions["db"]
    items = db.list_investigations()
    return jsonify({"investigations": items})
