"""
InstaMate — Crawler API Routes
Exposes endpoints for:
  - Manual crawl trigger per niche or all niches
  - View crawl status / discovered video queue
  - View discovered videos pending download
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import Video, Niche, get_db
from backend.modules.logger import get_logger

router = APIRouter(prefix="/api/crawler", tags=["Crawler"])
log    = get_logger("routes.crawler")


# ── Schemas ───────────────────────────────────────────────────────
class CrawlRequest(BaseModel):
    niche_slug: Optional[str] = None  # None = all niches


class DownloadRequest(BaseModel):
    niche_slug: Optional[str] = None
    limit: int = 10


# ── Routes ────────────────────────────────────────────────────────
@router.post("/start")
def start_crawl(data: CrawlRequest, background_tasks: BackgroundTasks):
    """
    Trigger a crawl cycle manually.
    Runs in a background thread to avoid blocking the response.
    """
    background_tasks.add_task(_run_crawl, data.niche_slug)
    return {
        "message": "Crawl started",
        "niche":   data.niche_slug or "all",
    }


@router.post("/download")
def start_download(data: DownloadRequest, background_tasks: BackgroundTasks):
    """Trigger download of all 'discovered' videos."""
    background_tasks.add_task(_run_download, data.niche_slug, data.limit)
    return {
        "message": "Download batch started",
        "niche":   data.niche_slug or "all",
        "limit":   data.limit,
    }


@router.get("/discovered")
def list_discovered(
    niche_slug: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
):
    """List all discovered videos (not yet downloaded)."""
    query = db.query(Video).filter_by(status="discovered")

    if niche_slug:
        niche = db.query(Niche).filter_by(slug=niche_slug).first()
        if not niche:
            raise HTTPException(status_code=404, detail=f"Niche '{niche_slug}' not found")
        query = query.filter(Video.niche_id == niche.id)

    videos = (
        query
        .order_by(Video.relevance_score.desc(), Video.created_at.desc())
        .limit(limit)
        .all()
    )

    return [
        {
            "id":             v.id,
            "source_url":     v.source_url,
            "source_platform":v.source_platform,
            "source_title":   v.source_title,
            "relevance_score":v.relevance_score,
            "duration_sec":   v.source_duration_sec,
            "niche_id":       v.niche_id,
            "created_at":     v.created_at.isoformat(),
        }
        for v in videos
    ]


@router.get("/pipeline-summary")
def pipeline_summary(db: Session = Depends(get_db)):
    """
    Returns counts of videos at each pipeline stage.
    Used by dashboard to show pipeline health.
    """
    from sqlalchemy import func

    stages = [
        "discovered", "downloading", "downloaded",
        "editing", "edited", "queued", "posted", "failed",
    ]
    counts = {}
    for stage in stages:
        counts[stage] = db.query(func.count(Video.id)).filter_by(status=stage).scalar() or 0

    return counts


# ── Background task functions ─────────────────────────────────────
def _run_crawl(niche_slug: Optional[str]) -> None:
    """Called in background thread by FastAPI BackgroundTasks."""
    try:
        from backend.modules.crawler import CrawlerManager
        manager = CrawlerManager()
        if niche_slug:
            result = manager.run_niche_by_slug(niche_slug)
        else:
            result = manager.run_all()
        log.info(f"Manual crawl complete: {result}")
    except Exception as exc:
        log.exception(f"Manual crawl failed: {exc}")


def _run_download(niche_slug: Optional[str], limit: int) -> None:
    """Called in background thread by FastAPI BackgroundTasks."""
    try:
        from backend.modules.downloader import DownloadBatch
        batch = DownloadBatch(niche_slug=niche_slug, limit=limit)
        result = batch.run()
        log.info(f"Manual download batch complete: {result}")
    except Exception as exc:
        log.exception(f"Manual download batch failed: {exc}")
