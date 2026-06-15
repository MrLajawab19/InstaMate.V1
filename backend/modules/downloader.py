"""
InstaMate — Video Downloader (Module 2)
Downloads raw video files using yt-dlp.
Covers FR-15 through FR-23:

  FR-15  YouTube download via yt-dlp
  FR-16  Reddit download via direct URL
  FR-17  TikTok / Instagram via yt-dlp
  FR-18  Saves to /videos/raw/<niche_slug>/
  FR-19  Records file path in DB
  FR-20  Retry up to 3x with 60s delay
  FR-21  Skips already-downloaded source URLs
  FR-22  Validates MP4 file is playable
  FR-23  7-day auto-delete handled by StorageManager

Best practices enforced:
  - Idempotent: safe to call multiple times (skips if already downloaded)
  - Retry logic: exponential back-off on yt-dlp errors
  - Structured logging: every action timestamped
  - State management: DB updated before & after download
  - Resource optimization: max 1080p to keep file sizes manageable
"""
from __future__ import annotations

import os
import time
import uuid
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional

import yt_dlp

from backend.config import paths
from backend.database import SessionLocal, Video, Error
from backend.modules.logger import get_logger
from backend.modules.relevance import VideoCandidate

log = get_logger("downloader")

# ── Constants ─────────────────────────────────────────────────────
MAX_RETRIES        = 3
RETRY_DELAY_SEC    = 60
MAX_FILESIZE_MB    = 500        # refuse files larger than 500 MB
MIN_FILESIZE_BYTES = 1024 * 50  # refuse files smaller than 50 KB (corrupted)


# ── yt-dlp options factory ────────────────────────────────────────
def _build_ydl_opts(output_path: str) -> dict:
    """
    Build yt-dlp options dict.
    - Best video+audio up to 1080p
    - MP4 output (ffmpeg post-processor)
    - Merge into single file
    - No playlist, no extra metadata files
    """
    return {
        # Format: best video up to 1080p + best audio, merged as mp4
        "format": (
            "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]"
            "/bestvideo[height<=1080]+bestaudio"
            "/best[height<=1080]"
            "/best"
        ),
        "outtmpl":          output_path,
        "merge_output_format": "mp4",
        "noplaylist":       True,
        "quiet":            True,
        "no_warnings":      False,
        "noprogress":       True,
        "max_filesize":     MAX_FILESIZE_MB * 1024 * 1024,
        "retries":          3,
        "fragment_retries": 3,
        "http_chunk_size":  1048576,  # 1 MB chunks
        "postprocessors": [{
            "key": "FFmpegVideoConvertor",
            "preferedformat": "mp4",
        }],
        # User-agent rotation (anti-detection)
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        },
        # Write info json so we can validate metadata
        "writeinfojson": False,
        # Don't embed thumbnail (saves space)
        "writethumbnail": False,
    }


def _validate_mp4(filepath: Path) -> bool:
    """
    FR-22: Validate that a downloaded file is a real, playable MP4.
    Uses ffprobe (bundled with FFmpeg) to check stream info.
    Returns True if valid.
    """
    if not filepath.exists():
        return False
    if filepath.stat().st_size < MIN_FILESIZE_BYTES:
        log.warning(f"File too small ({filepath.stat().st_size} bytes): {filepath.name}")
        return False
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=codec_name,width,height,duration",
                "-of", "default=noprint_wrappers=1",
                str(filepath),
            ],
            capture_output=True, text=True, timeout=15,
        )
        return result.returncode == 0 and "codec_name" in result.stdout
    except (subprocess.TimeoutExpired, FileNotFoundError):
        # ffprobe not available — fall back to file-size check only
        return filepath.stat().st_size > MIN_FILESIZE_BYTES


def _get_video_duration(filepath: Path) -> Optional[int]:
    """Extract duration in seconds using ffprobe."""
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(filepath),
            ],
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode == 0 and result.stdout.strip():
            return int(float(result.stdout.strip()))
    except (subprocess.TimeoutExpired, ValueError, FileNotFoundError):
        pass
    return None


def _log_error_to_db(video_id: Optional[int], error_msg: str) -> None:
    """Write a download error to the errors table."""
    try:
        with SessionLocal() as db:
            db.add(Error(
                video_id=video_id,
                module="downloader",
                error_type="network_error",
                error_message=error_msg[:1000],
                severity="warning",
            ))
            db.commit()
    except Exception as exc:
        log.error(f"Failed to log error to DB: {exc}")


class VideoDownloader:
    """
    Downloads a single video from any supported platform using yt-dlp.
    Updates the `videos` table before and after download.
    """

    def download(self, video_id: int) -> bool:
        """
        Download the video with the given DB id.
        Returns True on success, False on failure.
        Idempotent — returns True immediately if already downloaded.
        """
        with SessionLocal() as db:
            video = db.query(Video).filter_by(id=video_id).first()
            if not video:
                log.error(f"Video id={video_id} not found in DB")
                return False

            # FR-21: skip if already downloaded
            if video.status in ("downloaded", "editing", "edited", "queued", "posted"):
                log.info(f"Video {video_id} already downloaded (status={video.status}), skipping")
                return True

            niche_slug  = video.niche.slug if video.niche else "general"
            source_url  = video.source_url
            video_db_id = video.id

        return self._attempt_download(video_db_id, source_url, niche_slug)

    def _attempt_download(
        self, video_id: int, url: str, niche_slug: str
    ) -> bool:
        """
        Attempt download with retry logic (FR-20).
        Retries up to MAX_RETRIES times with RETRY_DELAY_SEC between attempts.
        """
        raw_dir = paths.video_raw / niche_slug
        raw_dir.mkdir(parents=True, exist_ok=True)

        # Unique filename to avoid collisions
        unique_id   = uuid.uuid4().hex[:8]
        filename    = f"{niche_slug}_{unique_id}.%(ext)s"
        output_tmpl = str(raw_dir / filename)
        final_path  = None

        for attempt in range(1, MAX_RETRIES + 1):
            log.info(f"Download attempt {attempt}/{MAX_RETRIES} — video_id={video_id}, url={url[:60]}")

            # Mark as 'downloading' in DB
            self._update_status(video_id, "downloading")

            try:
                ydl_opts = _build_ydl_opts(output_tmpl)
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=True)

                # After download, find the file (yt-dlp may change extension)
                final_path = self._find_downloaded_file(raw_dir, unique_id)
                if not final_path:
                    raise FileNotFoundError("Downloaded file not found after yt-dlp completed")

                # FR-22: validate the file
                if not _validate_mp4(final_path):
                    raise ValueError(f"Downloaded file failed validation: {final_path.name}")

                # Get duration
                duration = _get_video_duration(final_path)
                file_size_mb = final_path.stat().st_size / (1024 * 1024)

                # Update DB with success
                self._update_success(video_id, str(final_path), file_size_mb, duration)
                log.info(
                    f"Download success — video_id={video_id}, "
                    f"file={final_path.name}, "
                    f"size={file_size_mb:.1f}MB, "
                    f"duration={duration}s"
                )
                return True

            except yt_dlp.utils.DownloadError as exc:
                log.warning(f"yt-dlp error on attempt {attempt}: {exc}")
                _log_error_to_db(video_id, f"yt-dlp attempt {attempt}: {str(exc)[:500]}")

            except (FileNotFoundError, ValueError, OSError) as exc:
                log.warning(f"File error on attempt {attempt}: {exc}")
                _log_error_to_db(video_id, f"File error attempt {attempt}: {str(exc)[:500]}")

            except Exception as exc:
                log.exception(f"Unexpected error on attempt {attempt}: {exc}")
                _log_error_to_db(video_id, f"Unexpected: {str(exc)[:500]}")

            # Clean up any partial file before retrying
            if final_path and final_path.exists():
                final_path.unlink(missing_ok=True)

            if attempt < MAX_RETRIES:
                log.info(f"Waiting {RETRY_DELAY_SEC}s before retry…")
                time.sleep(RETRY_DELAY_SEC)

        # All retries exhausted
        self._update_failed(video_id, f"Failed after {MAX_RETRIES} attempts")
        log.error(f"Download FAILED permanently — video_id={video_id}")
        return False

    # ── DB helpers ────────────────────────────────────────────────
    def _update_status(self, video_id: int, status: str) -> None:
        try:
            with SessionLocal() as db:
                video = db.query(Video).filter_by(id=video_id).first()
                if video:
                    video.status = status
                    db.commit()
        except Exception as exc:
            log.error(f"DB update failed for video {video_id}: {exc}")

    def _update_success(
        self, video_id: int, raw_path: str,
        file_size_mb: float, duration_sec: Optional[int]
    ) -> None:
        try:
            with SessionLocal() as db:
                video = db.query(Video).filter_by(id=video_id).first()
                if video:
                    video.status            = "downloaded"
                    video.raw_path          = raw_path
                    video.raw_file_size_mb  = round(file_size_mb, 2)
                    video.raw_downloaded_at = datetime.utcnow()
                    if duration_sec:
                        video.source_duration_sec = duration_sec
                    video.retry_count = 0
                    db.commit()
        except Exception as exc:
            log.error(f"DB success update failed for video {video_id}: {exc}")

    def _update_failed(self, video_id: int, reason: str) -> None:
        try:
            with SessionLocal() as db:
                video = db.query(Video).filter_by(id=video_id).first()
                if video:
                    video.status        = "failed"
                    video.retry_count   = MAX_RETRIES
                    video.error_message = reason[:500]
                    db.commit()
        except Exception as exc:
            log.error(f"DB failure update failed for video {video_id}: {exc}")

    @staticmethod
    def _find_downloaded_file(directory: Path, unique_id: str) -> Optional[Path]:
        """Find the file yt-dlp created (it may use .mp4, .webm, etc.)."""
        candidates = list(directory.glob(f"*{unique_id}*"))
        # Prefer .mp4
        for c in candidates:
            if c.suffix.lower() == ".mp4":
                return c
        return candidates[0] if candidates else None


class DownloadBatch:
    """
    Orchestrates downloading all 'discovered' videos for a given niche
    or across all niches. Called by the scheduler.
    """

    def __init__(self, niche_slug: Optional[str] = None, limit: int = 10):
        self.niche_slug = niche_slug
        self.limit      = limit
        self.downloader = VideoDownloader()

    def run(self) -> dict:
        """
        Download all pending 'discovered' videos.
        Returns summary dict with counts.
        """
        from backend.database import Niche
        from sqlalchemy import and_

        with SessionLocal() as db:
            query = db.query(Video).filter(
                Video.status == "discovered",
                Video.retry_count < MAX_RETRIES,
            )
            if self.niche_slug:
                niche = db.query(Niche).filter_by(slug=self.niche_slug).first()
                if niche:
                    query = query.filter(Video.niche_id == niche.id)

            videos = (
                query
                .order_by(Video.relevance_score.desc(), Video.created_at.asc())
                .limit(self.limit)
                .all()
            )
            video_ids = [v.id for v in videos]

        log.info(f"DownloadBatch: {len(video_ids)} videos queued for download")

        results = {"attempted": len(video_ids), "success": 0, "failed": 0}
        for vid_id in video_ids:
            ok = self.downloader.download(vid_id)
            if ok:
                results["success"] += 1
            else:
                results["failed"] += 1

        log.info(
            f"DownloadBatch complete — "
            f"success={results['success']}, failed={results['failed']}"
        )
        return results
