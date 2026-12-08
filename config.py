"""Application configuration for SmartChat AI."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Base configuration loaded from environment variables."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")

    # Primary database: PostgreSQL. Falls back to local SQLite only if DATABASE_URL
    # is unset so local development/testing works out of the box.
    _raw_db_url = os.getenv("DATABASE_URL", "").strip()
    if _raw_db_url.startswith("postgres://"):
        _raw_db_url = _raw_db_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif _raw_db_url.startswith("postgresql://"):
        _raw_db_url = _raw_db_url.replace("postgresql://", "postgresql+psycopg://", 1)

    _default_sqlite = f"sqlite:///{BASE_DIR / 'smartchat_dev.db'}"
    SQLALCHEMY_DATABASE_URI = _raw_db_url or _default_sqlite
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Disable runtime API key updates from the UI when FLASK_ENV=production
    ALLOW_UI_KEY_CONFIG = (
        os.getenv(
            "ALLOW_UI_KEY_CONFIG",
            "false" if os.getenv("FLASK_ENV", "development") == "production" else "true",
        ).lower()
        == "true"
    )

    # Google Gemini API settings
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    # Maximum number of prior messages sent as context to Gemini per turn
    MAX_HISTORY_MESSAGES = int(os.getenv("MAX_HISTORY_MESSAGES", "30"))
