"""
InstaMate — Structured Logging Setup
Configures three log streams:
  - app.log    : all activity (INFO+)
  - errors.log : errors only (ERROR+)
  - api.log    : HTTP requests (managed by uvicorn access logger)
  - console    : colorized output in development
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from backend.config import paths, app_cfg

_CONFIGURED = False


def _sizeof_fmt(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(num) < 1024.0:
            return f"{num:3.1f} {unit}"
        num /= 1024.0
    return f"{num:.1f} TB"


class _ColorFormatter(logging.Formatter):
    """Colorized console output for development."""
    COLORS = {
        logging.DEBUG:    "\033[37m",   # white
        logging.INFO:     "\033[36m",   # cyan
        logging.WARNING:  "\033[33m",   # yellow
        logging.ERROR:    "\033[31m",   # red
        logging.CRITICAL: "\033[35m",   # magenta
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelno, self.RESET)
        record.levelname = f"{color}{record.levelname:<8}{self.RESET}"
        return super().format(record)


def setup_logging() -> None:
    """
    Call once at startup (idempotent).
    Sets up rotating file handlers + optional colorized console.
    """
    global _CONFIGURED
    if _CONFIGURED:
        return
    _CONFIGURED = True

    log_dir: Path = paths.logs
    log_dir.mkdir(parents=True, exist_ok=True)

    # Max 10 MB per file, keep 5 backups = max 50 MB logs
    _MAX_BYTES   = 10 * 1024 * 1024
    _BACKUP_COUNT = 5

    file_fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # ── app.log (INFO+) ──────────────────────────────────────────
    app_handler = RotatingFileHandler(
        log_dir / "app.log",
        maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    app_handler.setLevel(logging.INFO)
    app_handler.setFormatter(file_fmt)

    # ── errors.log (ERROR+) ──────────────────────────────────────
    err_handler = RotatingFileHandler(
        log_dir / "errors.log",
        maxBytes=_MAX_BYTES, backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    err_handler.setLevel(logging.ERROR)
    err_handler.setFormatter(file_fmt)

    # ── Console ──────────────────────────────────────────────────
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.DEBUG if app_cfg.is_dev else logging.INFO)
    if app_cfg.is_dev:
        console.setFormatter(_ColorFormatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%H:%M:%S",
        ))
    else:
        console.setFormatter(file_fmt)

    # ── Root logger ──────────────────────────────────────────────
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.addHandler(app_handler)
    root.addHandler(err_handler)
    root.addHandler(console)

    # Silence noisy third-party loggers
    for noisy in ("uvicorn.access", "sqlalchemy.engine", "apscheduler"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Get a named logger. Always call setup_logging() first."""
    return logging.getLogger(f"instamate.{name}")
