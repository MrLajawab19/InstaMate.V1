"""
InstaMate — APScheduler Setup
All automation jobs in one place.
- SQLAlchemy job store → jobs survive reboots
- Checks AUTOMATION_MODE setting before running scheduled jobs
- All posting times have ±30 minute jitter
"""
from __future__ import annotations

import logging
import random
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED

from backend.config import app_cfg, paths
from backend.modules.logger import get_logger

log = get_logger("scheduler")

_scheduler: BackgroundScheduler | None = None


def _job_listener(event):
    """Log job success/failure to structured logs."""
    if event.exception:
        log.error(f"Job {event.job_id} FAILED: {event.exception}")
    else:
        log.info(f"Job {event.job_id} completed OK")


def _is_scheduled_mode() -> bool:
    """Check DB setting before running any auto job."""
    try:
        from backend.database import SessionLocal
        from backend.database import Setting
        with SessionLocal() as db:
            mode = Setting.get(db, "AUTOMATION_MODE", "manual")
            enabled = Setting.get(db, "AUTOMATION_ENABLED", "1")
        return mode == "scheduled" and enabled == "1"
    except Exception:
        return False


# ── Job Wrappers ─────────────────────────────────────────────────
# Each wrapper checks mode before doing real work.

def _crawl_all_niches():
    if not _is_scheduled_mode():
        return
    log.info("Scheduled crawl starting for all niches")
    try:
        from backend.modules.crawler import CrawlerManager
        summary = CrawlerManager().run_all()
        total = sum(r.get("discovered", 0) for r in summary.values())
        log.info(f"Crawl complete — {total} total videos discovered")
    except Exception as exc:
        log.exception(f"Crawl job failed: {exc}")


def _edit_batch():
    if not _is_scheduled_mode():
        return
    log.info("Scheduled edit batch starting")
    # Phase 3 — Editor will be implemented next
    # For now, first run the download batch to get files ready
    try:
        from backend.modules.downloader import DownloadBatch
        result = DownloadBatch(limit=15).run()
        log.info(f"Download batch complete: {result}")
    except Exception as exc:
        log.exception(f"Download batch failed: {exc}")


def _generate_captions():
    if not _is_scheduled_mode():
        return
    log.info("✍️  Scheduled caption generation starting")
    try:
        from backend.modules.captioner import CaptionBatch
        CaptionBatch().run()
    except Exception as exc:
        log.exception(f"Caption generation failed: {exc}")


def _post_niche(niche_slug: str):
    if not _is_scheduled_mode():
        return
    log.info(f"📤  Scheduled posting for niche: {niche_slug}")
    try:
        from backend.modules.poster import PostingEngine
        PostingEngine().post_niche(niche_slug)
    except Exception as exc:
        log.exception(f"Posting failed for {niche_slug}: {exc}")


def _update_analytics():
    log.info("📊  Analytics update starting")
    try:
        from backend.modules.analytics import AnalyticsUpdater
        AnalyticsUpdater().run()
    except Exception as exc:
        log.exception(f"Analytics update failed: {exc}")


def _cleanup_storage():
    log.info("🧹  Storage cleanup starting")
    try:
        from backend.modules.storage import StorageManager
        StorageManager().run_cleanup()
    except Exception as exc:
        log.exception(f"Storage cleanup failed: {exc}")


def _health_check():
    log.debug("💓  Health check ping")
    try:
        from backend.modules.storage import StorageManager
        StorageManager().check_thresholds()
    except Exception as exc:
        log.exception(f"Health check failed: {exc}")


# ── Scheduler Factory ─────────────────────────────────────────────
def create_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is not None:
        return _scheduler

    db_url = f"sqlite:///{paths.database}"

    jobstores   = {"default": SQLAlchemyJobStore(url=db_url)}
    executors   = {"default": ThreadPoolExecutor(max_workers=3)}
    job_defaults = {"coalesce": True, "max_instances": 1, "misfire_grace_time": 600}

    _scheduler = BackgroundScheduler(
        jobstores=jobstores,
        executors=executors,
        job_defaults=job_defaults,
        timezone=app_cfg.timezone,
    )
    _scheduler.add_listener(_job_listener, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
    return _scheduler


def register_jobs(scheduler: BackgroundScheduler) -> None:
    """
    Register all recurring jobs. Uses replace_existing=True
    so re-registering on restart doesn't duplicate.
    """
    # ── Content Discovery: every 6 hours ─────────────────────────
    scheduler.add_job(
        _crawl_all_niches, "cron",
        hour="0,6,12,18", minute=0,
        id="crawl_all_niches", replace_existing=True,
    )

    # ── Video Editing: nightly 1 AM ───────────────────────────────
    scheduler.add_job(
        _edit_batch, "cron",
        hour=1, minute=0,
        id="edit_batch", replace_existing=True,
    )

    # ── Caption Generation: nightly 2:30 AM ──────────────────────
    scheduler.add_job(
        _generate_captions, "cron",
        hour=2, minute=30,
        id="generate_captions", replace_existing=True,
    )

    # ── Posting: each niche at optimal time + ±30 min jitter ─────
    _niche_posts = [
        ("easy_money",    9,  0),
        ("fitness",       10, 0),
        ("entertainment", 11, 0),
        ("education",     12, 0),
        ("food",          13, 0),
    ]
    for slug, hour, minute in _niche_posts:
        jitter = random.randint(-30, 30)
        actual_min = (minute + jitter) % 60
        actual_hour = (hour + (minute + jitter) // 60) % 24
        scheduler.add_job(
            _post_niche, "cron",
            args=[slug],
            hour=actual_hour, minute=actual_min,
            id=f"post_morning_{slug}", replace_existing=True,
        )

    # ── Evening posting: 6 PM ─────────────────────────────────────
    for slug, _, _ in _niche_posts:
        jitter = random.randint(-45, 45)
        actual_min = (jitter % 60 + 60) % 60
        actual_hour = (18 + jitter // 60) % 24
        scheduler.add_job(
            _post_niche, "cron",
            args=[slug],
            hour=actual_hour, minute=actual_min,
            id=f"post_evening_{slug}", replace_existing=True,
        )

    # ── Analytics update: every 12 hours ─────────────────────────
    scheduler.add_job(
        _update_analytics, "interval",
        hours=12,
        id="update_analytics", replace_existing=True,
    )

    # ── Storage cleanup: daily 3:30 AM ───────────────────────────
    scheduler.add_job(
        _cleanup_storage, "cron",
        hour=3, minute=30,
        id="cleanup_storage", replace_existing=True,
    )

    # ── Health check: every 30 minutes ───────────────────────────
    scheduler.add_job(
        _health_check, "interval",
        minutes=30,
        id="health_check", replace_existing=True,
    )

    log.info(f"✅  Scheduler: {len(scheduler.get_jobs())} jobs registered")


def get_scheduler() -> BackgroundScheduler | None:
    return _scheduler
