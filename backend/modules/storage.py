"""
InstaMate — Storage Manager
Handles file lifecycle, disk monitoring, and auto-cleanup.
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import psutil

from backend.config import paths
from backend.modules.logger import get_logger

log = get_logger("storage")

# Disk thresholds (GB)
THRESHOLD_WARNING  = 50
THRESHOLD_MEDIUM   = 20
THRESHOLD_HIGH     = 10
THRESHOLD_CRITICAL = 5


def _free_gb() -> float:
    usage = psutil.disk_usage(str(paths.base))
    return usage.free / (1024 ** 3)


def _used_gb() -> float:
    usage = psutil.disk_usage(str(paths.base))
    return usage.used / (1024 ** 3)


def _total_gb() -> float:
    usage = psutil.disk_usage(str(paths.base))
    return usage.total / (1024 ** 3)


class StorageManager:

    def safe_delete(self, filepath: str | Path | None) -> bool:
        """Delete a file safely. Returns True if deleted, False if already gone."""
        if not filepath:
            return False
        p = Path(filepath)
        if p.exists():
            try:
                p.unlink()
                log.info(f"🗑  Deleted: {p.name} ({p.stat().st_size / 1024:.1f} KB)")
                return True
            except OSError as exc:
                log.error(f"Failed to delete {p}: {exc}")
                return False
        return False

    def clear_cache(self) -> int:
        """Delete all files in the video cache directory. Returns count deleted."""
        count = 0
        for f in paths.video_cache.iterdir():
            if f.is_file():
                self.safe_delete(f)
                count += 1
        if count:
            log.info(f"🧹  Cache cleared: {count} temp files removed")
        return count

    def delete_raw_after_edit(self, raw_path: str | None) -> bool:
        """Delete raw video after editing completes successfully."""
        deleted = self.safe_delete(raw_path)
        if deleted:
            log.info(f"✅  Raw file deleted post-edit: {raw_path}")
        return deleted

    def delete_edited_after_upload(self, edited_path: str | None) -> bool:
        """Delete edited video only AFTER confirmed Instagram upload."""
        deleted = self.safe_delete(edited_path)
        if deleted:
            log.info(f"✅  Edited file deleted post-upload: {edited_path}")
        return deleted

    def check_thresholds(self) -> dict:
        """Check disk space and return status dict for health endpoint."""
        free = _free_gb()
        used = _used_gb()
        total = _total_gb()
        pct = (used / total * 100) if total > 0 else 0

        if free < THRESHOLD_CRITICAL:
            level = "EMERGENCY"
            log.critical(f"🔴 EMERGENCY: Only {free:.1f} GB free — pausing automation!")
            self._pause_automation()
        elif free < THRESHOLD_HIGH:
            level = "CRITICAL"
            log.error(f"🔴 CRITICAL disk: {free:.1f} GB free — deleting raw files now")
            self._delete_all_raw()
        elif free < THRESHOLD_MEDIUM:
            level = "HIGH"
            log.warning(f"🟠 HIGH disk: {free:.1f} GB free — deleting raw files > 24h old")
            self._delete_old_raw(hours=24)
        elif free < THRESHOLD_WARNING:
            level = "WARNING"
            log.warning(f"🟡 WARNING disk: {free:.1f} GB free")
        else:
            level = "OK"

        return {
            "free_gb": round(free, 2),
            "used_gb": round(used, 2),
            "total_gb": round(total, 2),
            "used_pct": round(pct, 1),
            "level": level,
        }

    def run_cleanup(self) -> None:
        """Daily cleanup job: purge old raw files, rotate DB errors."""
        log.info("🧹  Running daily storage cleanup")
        self.clear_cache()
        self._delete_old_raw(hours=7 * 24)  # 7-day hard limit
        self._purge_old_errors()
        self.check_thresholds()

    def _delete_old_raw(self, hours: int = 168) -> int:
        """Delete raw videos older than `hours` hours."""
        cutoff = datetime.utcnow() - timedelta(hours=hours)
        count = 0
        for f in paths.video_raw.rglob("*.mp4"):
            if f.stat().st_mtime < cutoff.timestamp():
                self.safe_delete(f)
                count += 1
        if count:
            log.info(f"🧹  Deleted {count} raw files older than {hours}h")
        return count

    def _delete_all_raw(self) -> int:
        """Emergency: delete ALL raw videos immediately."""
        count = 0
        for f in paths.video_raw.rglob("*.mp4"):
            self.safe_delete(f)
            count += 1
        log.error(f"🔴  Emergency cleanup: deleted {count} raw files")
        return count

    def _pause_automation(self) -> None:
        """Pause all automation via DB setting."""
        try:
            from backend.database import SessionLocal, Setting
            with SessionLocal() as db:
                Setting.set(db, "AUTOMATION_ENABLED", "0")
            log.critical("🔴  Automation PAUSED due to critically low disk space")
        except Exception as exc:
            log.error(f"Failed to pause automation: {exc}")

    def _purge_old_errors(self) -> None:
        """Delete error records older than ERROR_RETENTION_DAYS."""
        try:
            from backend.database import SessionLocal, Setting, Error
            with SessionLocal() as db:
                days = int(Setting.get(db, "ERROR_RETENTION_DAYS", "90"))
                cutoff = datetime.utcnow() - timedelta(days=days)
                deleted = db.query(Error).filter(Error.created_at < cutoff).delete()
                db.commit()
                if deleted:
                    log.info(f"🗑  Purged {deleted} error records older than {days} days")
        except Exception as exc:
            log.error(f"Error purge failed: {exc}")

    def get_status(self) -> dict:
        """Used by the health API endpoint."""
        return self.check_thresholds()
