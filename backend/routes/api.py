"""
InstaMate — Queue, Settings, Analytics, Errors, Automation routes
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import (
    Post, Video, Account, Niche, Error, Setting,
    AutomationRun, SubmittedContent, get_db
)
from backend.modules.logger import get_logger

# ── Queue ─────────────────────────────────────────────────────────
queue_router = APIRouter(prefix="/api/queue", tags=["Queue"])
log_queue = get_logger("routes.queue")


@queue_router.get("/")
def get_queue(db: Session = Depends(get_db)):
    """Pending + scheduled posts with thumbnail and metadata."""
    posts = (
        db.query(Post)
        .filter(Post.status.in_(["queued", "uploading"]))
        .order_by(Post.scheduled_at.asc())
        .limit(50)
        .all()
    )
    result = []
    for p in posts:
        video   = db.query(Video).filter_by(id=p.video_id).first()
        account = db.query(Account).filter_by(id=p.account_id).first()
        niche   = db.query(Niche).filter_by(id=p.niche_id).first()
        result.append({
            "id":            p.id,
            "scheduled_at":  p.scheduled_at.isoformat() if p.scheduled_at else None,
            "caption":       p.caption[:100] + "..." if len(p.caption) > 100 else p.caption,
            "hashtags":      p.hashtags[:80],
            "status":        p.status,
            "username":      account.username if account else "unknown",
            "niche_name":    niche.name if niche else "unknown",
            "thumbnail_url": f"/thumbnails/{video.thumbnail_path.split('/')[-1]}" if video and video.thumbnail_path else None,
            "duration_sec":  video.edited_duration_sec if video else None,
        })
    return result


@queue_router.delete("/{post_id}")
def cancel_post(post_id: int, db: Session = Depends(get_db)):
    post = db.query(Post).filter_by(id=post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    post.status = "cancelled"
    db.commit()
    return {"message": f"Post {post_id} cancelled"}


# ── Analytics ─────────────────────────────────────────────────────
analytics_router = APIRouter(prefix="/api/analytics", tags=["Analytics"])
log_analytics = get_logger("routes.analytics")


@analytics_router.get("/summary")
def analytics_summary(db: Session = Depends(get_db)):
    """Dashboard analytics summary card data."""
    from sqlalchemy import func
    total_posts = db.query(func.count(Post.id)).filter_by(status="posted").scalar() or 0
    total_followers = db.query(func.sum(Account.follower_count)).scalar() or 0
    avg_engagement = db.query(func.avg(Post.engagement_rate)).filter_by(status="posted").scalar() or 0.0
    top_post = (
        db.query(Post)
        .filter_by(status="posted")
        .order_by(Post.engagement_rate.desc())
        .first()
    )
    return {
        "total_posts_published": total_posts,
        "total_followers":       total_followers,
        "avg_engagement_rate":   round(float(avg_engagement), 2),
        "top_post_likes":        top_post.likes if top_post else 0,
        "top_post_url":          top_post.post_url if top_post else None,
    }


@analytics_router.get("/growth")
def analytics_growth(db: Session = Depends(get_db)):
    """Follower growth data per account for charts."""
    from backend.database import Analytics
    from sqlalchemy import func
    rows = (
        db.query(
            Analytics.account_id,
            func.date(Analytics.snapshotted_at).label("date"),
            func.max(Analytics.follower_count).label("followers"),
        )
        .group_by(Analytics.account_id, func.date(Analytics.snapshotted_at))
        .order_by(func.date(Analytics.snapshotted_at))
        .all()
    )
    return [{"account_id": r.account_id, "date": r.date, "followers": r.followers} for r in rows]


@analytics_router.get("/top-posts")
def top_posts(limit: int = 10, db: Session = Depends(get_db)):
    posts = (
        db.query(Post)
        .filter_by(status="posted")
        .order_by(Post.engagement_rate.desc())
        .limit(limit)
        .all()
    )
    result = []
    for p in posts:
        account = db.query(Account).filter_by(id=p.account_id).first()
        niche   = db.query(Niche).filter_by(id=p.niche_id).first()
        video   = db.query(Video).filter_by(id=p.video_id).first()
        result.append({
            "id":              p.id,
            "post_url":        p.post_url,
            "posted_at":       p.posted_at.isoformat() if p.posted_at else None,
            "likes":           p.likes,
            "comments":        p.comments,
            "engagement_rate": p.engagement_rate,
            "username":        account.username if account else "unknown",
            "niche_name":      niche.name if niche else "unknown",
            "thumbnail_url":   f"/thumbnails/{video.thumbnail_path.split('/')[-1]}" if video and video.thumbnail_path else None,
        })
    return result


# ── Errors ────────────────────────────────────────────────────────
errors_router = APIRouter(prefix="/api/errors", tags=["Errors"])
log_errors = get_logger("routes.errors")


@errors_router.get("/")
def list_errors(resolved: bool = False, limit: int = 100, db: Session = Depends(get_db)):
    errors = (
        db.query(Error)
        .filter_by(is_resolved=1 if resolved else 0)
        .order_by(Error.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id":            e.id,
            "module":        e.module,
            "error_type":    e.error_type,
            "error_message": e.error_message,
            "severity":      e.severity,
            "is_resolved":   e.is_resolved,
            "created_at":    e.created_at.isoformat(),
        }
        for e in errors
    ]


@errors_router.post("/{error_id}/resolve")
def resolve_error(error_id: int, db: Session = Depends(get_db)):
    err = db.query(Error).filter_by(id=error_id).first()
    if not err:
        raise HTTPException(status_code=404, detail="Error not found")
    err.is_resolved = 1
    err.resolved_at = datetime.utcnow()
    err.resolution_note = "Manually resolved via dashboard"
    db.commit()
    return {"message": f"Error {error_id} marked resolved"}


# ── Settings ─────────────────────────────────────────────────────
settings_router = APIRouter(prefix="/api/settings", tags=["Settings"])
log_settings = get_logger("routes.settings")


@settings_router.get("/")
def get_all_settings(db: Session = Depends(get_db)):
    rows = db.query(Setting).all()
    return {r.key: r.value for r in rows}


class SettingUpdate(BaseModel):
    value: str


@settings_router.put("/{key}")
def update_setting(key: str, data: SettingUpdate, db: Session = Depends(get_db)):
    Setting.set(db, key, data.value)
    log_settings.info(f"Setting updated: {key}={data.value}")
    return {"key": key, "value": data.value}


# ── Niches ────────────────────────────────────────────────────────
niches_router = APIRouter(prefix="/api/niches", tags=["Niches"])


@niches_router.get("/")
def list_niches(db: Session = Depends(get_db)):
    niches = db.query(Niche).all()
    return [
        {
            "id":                  n.id,
            "name":                n.name,
            "slug":                n.slug,
            "music_mood":          n.music_mood,
            "caption_tone":        n.caption_tone,
            "color_grade":         n.color_grade,
            "is_active":           n.is_active,
            "daily_post_count":    n.daily_post_count,
            "min_relevance_score": n.min_relevance_score,
            "keywords":            n.keywords,
            "posting_times":       n.posting_times,
        }
        for n in niches
    ]


# ── Automation Control (Module 12) ────────────────────────────────
automation_router = APIRouter(prefix="/api/automation", tags=["Automation"])
log_auto = get_logger("routes.automation")


class StartRunRequest(BaseModel):
    niche_ids: list[int]


@automation_router.post("/start")
def start_manual_run(data: StartRunRequest, db: Session = Depends(get_db)):
    """Start a manual automation run for selected niches."""
    import json

    # Check no run is already in progress
    active = db.query(AutomationRun).filter_by(status="running").first()
    if active:
        raise HTTPException(status_code=409, detail="A run is already in progress")

    run = AutomationRun(
        mode="manual",
        niche_ids_json=json.dumps(data.niche_ids),
        status="running",
        current_stage="crawl",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    # Kick off in background thread
    import threading
    threading.Thread(
        target=_execute_manual_run,
        args=(run.id, data.niche_ids),
        daemon=True,
    ).start()

    log_auto.info(f"Manual run started (id={run.id}) for niches: {data.niche_ids}")
    return {"run_id": run.id, "status": "running", "niche_ids": data.niche_ids}


@automation_router.post("/stop")
def stop_manual_run(db: Session = Depends(get_db)):
    """Gracefully stop the current manual run."""
    run = db.query(AutomationRun).filter_by(status="running").first()
    if not run:
        raise HTTPException(status_code=404, detail="No active run to stop")
    run.status    = "stopped"
    run.stopped_at = datetime.utcnow()
    run.stopped_by = "owner"
    db.commit()
    log_auto.info(f"Manual run {run.id} stopped by owner")
    return {"run_id": run.id, "status": "stopped"}


@automation_router.get("/status")
def run_status(db: Session = Depends(get_db)):
    """Current run progress (or null if idle)."""
    run = db.query(AutomationRun).filter_by(status="running").first()
    if not run:
        return None
    return {
        "run_id":         run.id,
        "status":         run.status,
        "current_stage":  run.current_stage,
        "videos_found":   run.videos_found,
        "videos_edited":  run.videos_edited,
        "posts_published":run.posts_published,
        "started_at":     run.started_at.isoformat(),
        "niche_ids":      run.niche_ids,
    }


@automation_router.get("/history")
def run_history(limit: int = 20, db: Session = Depends(get_db)):
    runs = (
        db.query(AutomationRun)
        .order_by(AutomationRun.started_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "run_id":         r.id,
            "mode":           r.mode,
            "status":         r.status,
            "niche_ids":      r.niche_ids,
            "videos_found":   r.videos_found,
            "videos_edited":  r.videos_edited,
            "posts_published":r.posts_published,
            "started_at":     r.started_at.isoformat(),
            "stopped_at":     r.stopped_at.isoformat() if r.stopped_at else None,
        }
        for r in runs
    ]


def _execute_manual_run(run_id: int, niche_ids: list[int]) -> None:
    """
    Runs in a background thread.
    Executes the full pipeline: crawl → download → edit → caption → post
    for the selected niches. Checks DB status before each stage to
    support graceful stop.
    """
    from backend.database import SessionLocal
    log_auto.info(f"Run {run_id}: pipeline starting for niches {niche_ids}")

    def _update_run(stage: str, **kwargs):
        with SessionLocal() as db:
            run = db.query(AutomationRun).filter_by(id=run_id).first()
            if not run or run.status != "running":
                return False   # Stopped by owner
            run.current_stage = stage
            for k, v in kwargs.items():
                setattr(run, k, v)
            db.commit()
        return True

    def _is_running() -> bool:
        with SessionLocal() as db:
            run = db.query(AutomationRun).filter_by(id=run_id).first()
            return run is not None and run.status == "running"

    try:
        stages = ["crawl", "download", "edit", "caption", "post"]
        for stage in stages:
            if not _is_running():
                log_auto.info(f"Run {run_id}: stopped before stage '{stage}'")
                return
            log_auto.info(f"Run {run_id}: stage '{stage}' starting")
            _update_run(stage)
            # Modules will be implemented in Phase 2–5
            # Placeholder: just log the stage
            import time; time.sleep(1)

        # Mark complete
        with SessionLocal() as db:
            run = db.query(AutomationRun).filter_by(id=run_id).first()
            if run and run.status == "running":
                run.status    = "completed"
                run.stopped_at = datetime.utcnow()
                run.stopped_by = "completed"
                run.current_stage = "done"
                db.commit()
        log_auto.info(f"Run {run_id}: pipeline completed successfully")

    except Exception as exc:
        log_auto.exception(f"Run {run_id}: pipeline failed: {exc}")
        with SessionLocal() as db:
            run = db.query(AutomationRun).filter_by(id=run_id).first()
            if run:
                run.status    = "failed"
                run.stopped_at = datetime.utcnow()
                run.stopped_by = "error"
                db.commit()


# ── Content Submissions (Module 10) ───────────────────────────────
submissions_router = APIRouter(prefix="/api/submissions", tags=["Submissions"])


class SubmitReelRequest(BaseModel):
    url:        str
    niche_id:   int
    account_id: Optional[int] = None
    purpose:    str  # learn | upgrade | both


@submissions_router.post("/")
def submit_reel(data: SubmitReelRequest, db: Session = Depends(get_db)):
    sub = SubmittedContent(
        niche_id=data.niche_id,
        account_id=data.account_id,
        source_url=data.url,
        source_platform=_detect_platform(data.url),
        purpose=data.purpose,
        status="pending",
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return {"submission_id": sub.id, "status": "pending"}


@submissions_router.get("/")
def list_submissions(db: Session = Depends(get_db)):
    subs = db.query(SubmittedContent).order_by(SubmittedContent.created_at.desc()).limit(50).all()
    return [
        {"id": s.id, "source_url": s.source_url, "purpose": s.purpose,
         "status": s.status, "created_at": s.created_at.isoformat()}
        for s in subs
    ]


def _detect_platform(url: str) -> str:
    url = url.lower()
    if "youtube" in url or "youtu.be" in url: return "youtube"
    if "tiktok" in url:   return "tiktok"
    if "instagram" in url:return "instagram"
    if "twitter" in url or "x.com" in url: return "twitter"
    return "other"
