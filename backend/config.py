"""
InstaMate — Centralized Configuration
Loads all environment variables, validates required keys,
and exposes typed paths and constants to the rest of the app.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from dataclasses import dataclass, field
from dotenv import load_dotenv

# ── Load .env ────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _require(key: str) -> str:
    """Read an env var or exit with a helpful error."""
    val = os.getenv(key, "").strip()
    if not val or val.endswith("_here"):
        print(f"\n❌  Missing required env var: {key}")
        print(f"    Open .env and set a real value for {key}")
        print(f"    (See .env.example for instructions)\n")
        sys.exit(1)
    return val


def _optional(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


# ── Required API Keys (validated at startup) ──────────────────────
class _ApiKeys:
    ENCRYPTION_KEY: str = ""
    CLAUDE: str = ""
    YOUTUBE: str = ""
    REDDIT_CLIENT_ID: str = ""
    REDDIT_CLIENT_SECRET: str = ""
    REDDIT_USER_AGENT: str = ""
    TWITTER_BEARER: str = ""

    def load(self) -> "_ApiKeys":
        """Call once at startup — exits if any required key is missing."""
        self.ENCRYPTION_KEY = _require("ENCRYPTION_KEY")
        self.CLAUDE         = _require("CLAUDE_API_KEY")
        self.YOUTUBE        = _require("YOUTUBE_API_KEY")
        self.REDDIT_CLIENT_ID     = _require("REDDIT_CLIENT_ID")
        self.REDDIT_CLIENT_SECRET = _require("REDDIT_CLIENT_SECRET")
        self.REDDIT_USER_AGENT    = _optional("REDDIT_USER_AGENT", "InstaMate/1.0")
        self.TWITTER_BEARER = _require("TWITTER_BEARER_TOKEN")
        return self


@dataclass
class _Paths:
    """All filesystem paths used by the application."""
    base:            Path = field(default_factory=lambda: BASE_DIR)
    database:        Path = field(default_factory=lambda: BASE_DIR / "database" / "app.db")
    video_raw:       Path = field(default_factory=lambda: BASE_DIR / "videos" / "raw")
    video_edited:    Path = field(default_factory=lambda: BASE_DIR / "videos" / "edited")
    video_cache:     Path = field(default_factory=lambda: BASE_DIR / "videos" / "cache")
    thumbnails:      Path = field(default_factory=lambda: BASE_DIR / "videos" / "thumbnails")
    music:           Path = field(default_factory=lambda: BASE_DIR / "assets" / "music")
    extracted_sounds:Path = field(default_factory=lambda: BASE_DIR / "assets" / "extracted_sounds")
    fonts:           Path = field(default_factory=lambda: BASE_DIR / "assets" / "fonts")
    logs:            Path = field(default_factory=lambda: BASE_DIR / "logs")

    def ensure_all(self) -> None:
        """Create all directories if they don't exist."""
        for f in self.__dataclass_fields__:
            p = getattr(self, f)
            if isinstance(p, Path) and f != "database":
                p.mkdir(parents=True, exist_ok=True)
        self.database.parent.mkdir(parents=True, exist_ok=True)


@dataclass
class _AppConfig:
    """Non-secret application settings."""
    env:       str = field(default_factory=lambda: _optional("APP_ENV", "development"))
    timezone:  str = field(default_factory=lambda: _optional("TIMEZONE", "Asia/Kolkata"))
    api_host:  str = field(default_factory=lambda: _optional("API_HOST", "127.0.0.1"))
    api_port:  int = field(default_factory=lambda: int(_optional("API_PORT", "5000")))
    db_url:    str = field(default_factory=lambda: _optional(
        "DATABASE_URL", "sqlite:///./database/app.db"
    ))

    @property
    def is_dev(self) -> bool:
        return self.env == "development"


# ── Singleton instances ───────────────────────────────────────────
api_keys = _ApiKeys()
paths    = _Paths()
app_cfg  = _AppConfig()


def validate_all(skip_api_keys: bool = False) -> None:
    """
    Called once at startup.
    Validates API keys, ensures directories exist,
    and checks FFmpeg is reachable.
    In development mode, missing optional API keys emit warnings instead of exiting.
    """
    import subprocess

    # 1. Load & validate API keys (always need encryption key)
    if not skip_api_keys:
        api_keys.load()
    else:
        # Dev mode: only require encryption key
        api_keys.ENCRYPTION_KEY = _require("ENCRYPTION_KEY")
        # Warn about missing optional keys
        for key in ("CLAUDE_API_KEY", "YOUTUBE_API_KEY", "REDDIT_CLIENT_ID",
                    "REDDIT_CLIENT_SECRET", "TWITTER_BEARER_TOKEN"):
            val = os.getenv(key, "").strip()
            if not val or val.endswith("_here"):
                print(f"⚠️   {key} not configured — related features will be disabled")

    # 2. Ensure all directories exist
    paths.ensure_all()

    # 3. Validate FFmpeg
    try:
        result = subprocess.run(
            ["ffmpeg", "-version"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode != 0:
            raise RuntimeError("ffmpeg -version returned non-zero")
    except (FileNotFoundError, RuntimeError) as exc:
        print("\n❌  FFmpeg not found or not working.")
        print("    Install: winget install ffmpeg")
        print("    Then restart your terminal.\n")
        sys.exit(1)

    print("✅  Config validated — all keys present, FFmpeg OK")
