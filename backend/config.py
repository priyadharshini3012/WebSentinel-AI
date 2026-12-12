"""Centralized configuration loader for WebSentinel AI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    """Application settings loaded from environment variables with safe defaults."""

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    HOST: str = "127.0.0.1"
    PORT: int = 5000
    DEBUG: bool = False
    DATABASE_PATH: str = str(BASE_DIR / "websentinel.db")

    # Crawl & security limits
    MAX_CRAWL_DEPTH: int = 2
    MAX_PAGES: int = 10
    REQUEST_TIMEOUT_SECONDS: int = 10
    MAX_RESPONSE_BYTES: int = 2 * 1024 * 1024  # 2 MB
    RATE_LIMIT_DELAY_SECONDS: float = 0.5
    USER_AGENT: str = "WebSentinelAI/1.0 (Read-Only Autonomous Website Investigator)"

    # AI & agent loop caps
    MAX_AI_CALLS_PER_SCAN: int = 6
    MAX_AGENT_STEPS: int = 8

    # Test hook (must remain False in production)
    TESTING: bool = False

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> "Config":
        """Load configuration from .env and OS environment variables."""
        load_dotenv(dotenv_path=env_path or (BASE_DIR / ".env"), override=False)

        raw_db = os.getenv("DATABASE_PATH", "websentinel.db").strip() or "websentinel.db"
        db_path = Path(raw_db)
        if not db_path.is_absolute():
            db_path = BASE_DIR / db_path

        return cls(
            GEMINI_API_KEY=os.getenv("GEMINI_API_KEY", "").strip(),
            GEMINI_MODEL=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite",
            HOST=os.getenv("HOST", "127.0.0.1").strip() or "127.0.0.1",
            PORT=_safe_int("PORT", 5000, min_val=1, max_val=65535),
            DEBUG=os.getenv("FLASK_DEBUG", "0").strip().lower() in ("1", "true", "yes"),
            DATABASE_PATH=str(db_path),
            MAX_CRAWL_DEPTH=_safe_int("MAX_CRAWL_DEPTH", 2, min_val=0, max_val=5),
            MAX_PAGES=_safe_int("MAX_PAGES", 10, min_val=1, max_val=50),
            REQUEST_TIMEOUT_SECONDS=_safe_int("REQUEST_TIMEOUT_SECONDS", 10, min_val=2, max_val=30),
            MAX_RESPONSE_BYTES=_safe_int("MAX_RESPONSE_BYTES", 2_097_152, min_val=65_536, max_val=10_485_760),
            RATE_LIMIT_DELAY_SECONDS=_safe_float("RATE_LIMIT_DELAY_SECONDS", 0.5, min_val=0.0, max_val=5.0),
            MAX_AI_CALLS_PER_SCAN=_safe_int("MAX_AI_CALLS_PER_SCAN", 6, min_val=1, max_val=15),
            MAX_AGENT_STEPS=_safe_int("MAX_AGENT_STEPS", 8, min_val=1, max_val=20),
        )


def _safe_int(name: str, default: int, min_val: int, max_val: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        val = int(raw.strip())
        return max(min_val, min(max_val, val))
    except ValueError:
        return default


def _safe_float(name: str, default: float, min_val: float, max_val: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        val = float(raw.strip())
        return max(min_val, min(max_val, val))
    except ValueError:
        return default
