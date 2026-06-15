"""
InstaMate — System Routes
Health check, storage status, automation toggle.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.database import Setting, get_db
from backend.modules.storage import StorageManager
from backend.modules.logger import get_logger

router = APIRouter(prefix="/api/system", tags=["System"])
log    = get_logger("routes.system")


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    """Returns bot health status for the dashboard banner."""
    storage = StorageManager().get_status()
    automation_enabled = Setting.get(db, "AUTOMATION_ENABLED", "1")
    automation_mode    = Setting.get(db, "AUTOMATION_MODE", "manual")

    from backend.modules.scheduler import get_scheduler
    scheduler = get_scheduler()
    scheduler_running = scheduler is not None and scheduler.running

    return {
        "status": "ok",
        "timestamp": datetime.utcnow().isoformat(),
        "automation_enabled": automation_enabled == "1",
        "automation_mode": automation_mode,
        "scheduler_running": scheduler_running,
        "storage": storage,
        "version": Setting.get(db, "SYSTEM_VERSION", "1.0.0"),
    }


@router.get("/storage")
def storage_status():
    """Detailed disk usage for the dashboard storage widget."""
    return StorageManager().get_status()


@router.post("/automation/toggle")
def toggle_automation(db: Session = Depends(get_db)):
    """Toggle AUTOMATION_ENABLED between 0 and 1."""
    current = Setting.get(db, "AUTOMATION_ENABLED", "1")
    new_val = "0" if current == "1" else "1"
    Setting.set(db, "AUTOMATION_ENABLED", new_val)
    log.info(f"Automation {'ENABLED' if new_val == '1' else 'DISABLED'} by owner")
    return {"automation_enabled": new_val == "1"}
