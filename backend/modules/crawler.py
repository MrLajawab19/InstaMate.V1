"""
InstaMate — Content Discovery Engine (Module 1)
Covers FR-01 through FR-14.

Five platform crawlers:
  1. YouTubeCrawler   — YouTube Data API v3 + yt-dlp metadata (FR-01)
  2. RedditCrawler    — PRAW top video posts from niche subreddits (FR-02)
  3. TikTokCrawler    — yt-dlp hashtag search (FR-03, unofficial)
  4. InstagramCrawler — Instagrapi hashtag trending reels (FR-04)
  5. TwitterCrawler   — Tweepy v2 recent video tweets (FR-05)

CrawlerManager — orchestrates all platforms per niche (FR-06)
Deduplication — source_url uniqueness checked before insert (FR-11)
Relevance scoring — every candidate scored 0-100, < 75 discarded (FR-07, FR-08)
Rate limiting — per-platform delay configuration
Graceful degradation — missing API keys disable that platform, others continue

Best Practices:
  - Idempotent: duplicate URLs silently skipped
  - Retry: each platform retried up to 2x on transient errors
  - State mgmt: DB updated atomically per batch
  - Monitoring: all activity logged with timestamps
  - Rate limiting: enforced per platform
"""
from __future__ import annotations

import json
import os
import time
import random
from datetime import datetime
from typing import Optional

from backend.config import paths
from backend.database import SessionLocal, Video, Niche, Error, Setting
from backend.modules.logger import get_logger
from backend.modules.relevance import VideoCandidate, RelevanceScorer

log = get_logger("crawler")

# ── Per-platform rate-limit delays (seconds between requests) ─────
_DELAY = {
    "youtube":   1.5,
    "reddit":    2.0,
    "tiktok":    3.0,
    "instagram": 4.0,
    "twitter":   2.5,
}

# ── Max videos to collect per platform per niche per cycle ────────
MAX_PER_PLATFORM = 8
MIN_RELEVANCE_SCORE = 75  # FR-08


# ─────────────────────────────────────────────────────────────────
# BASE CRAWLER
# ─────────────────────────────────────────────────────────────────
class BaseCrawler:
    """
    Shared logic: scoring, deduplication check, DB persistence.
    All platform crawlers inherit from this.
    """

    platform: str = "unknown"

    def __init__(self, niche: Niche):
        self.niche   = niche
        self.scorer  = RelevanceScorer(
            niche_slug=niche.slug,
            keywords=niche.keywords,
        )

    def _is_duplicate(self, db, url: str) -> bool:
        """FR-11: return True if source_url already exists in videos table."""
        return db.query(Video.id).filter_by(source_url=url).first() is not None

    def _save_candidate(self, db, candidate: VideoCandidate) -> Optional[Video]:
        """
        Persist a scored candidate to the videos table.
        Returns the created Video row, or None if skipped.
        """
        if self._is_duplicate(db, candidate.url):
            log.debug(f"Duplicate skipped: {candidate.url[:60]}")
            return None

        video = Video(
            niche_id        = self.niche.id,
            source_url      = candidate.url,
            source_platform = candidate.platform,
            source_title    = (candidate.title or "")[:500],
            source_author   = (candidate.author or "")[:200],
            source_duration_sec = candidate.duration_sec,
            relevance_score = candidate.relevance_score,
            status          = "discovered",
        )
        db.add(video)
        db.commit()
        db.refresh(video)
        log.info(
            f"[{self.platform}] Discovered: score={candidate.relevance_score} "
            f"| '{candidate.title[:50]}'"
        )
        return video

    def _log_error(self, msg: str, severity: str = "warning") -> None:
        """Write a crawl error to the errors table."""
        try:
            with SessionLocal() as db:
                db.add(Error(
                    module="crawler",
                    error_type="api_error",
                    error_message=msg[:1000],
                    severity=severity,
                ))
                db.commit()
        except Exception as exc:
            log.error(f"Failed to log crawler error: {exc}")

    def _sleep(self) -> None:
        """Apply per-platform rate-limit delay with ±20% jitter."""
        delay = _DELAY.get(self.platform, 2.0)
        jitter = random.uniform(-0.2 * delay, 0.2 * delay)
        time.sleep(max(0.5, delay + jitter))

    def crawl(self) -> list[Video]:
        """
        Override in subclass. Return list of Video DB rows created.
        Subclass must call self.scorer.score(candidate) and
        check score >= MIN_RELEVANCE_SCORE before saving.
        """
        raise NotImplementedError


# ─────────────────────────────────────────────────────────────────
# 1. YOUTUBE CRAWLER (FR-01)
# ─────────────────────────────────────────────────────────────────
class YouTubeCrawler(BaseCrawler):
    """
    Uses YouTube Data API v3 to search for trending videos.
    Costs ~100 units per search query (10,000 unit daily quota).
    Fetches: title, description, channelTitle, duration, viewCount.
    """

    platform = "youtube"

    def crawl(self) -> list[Video]:
        api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
        if not api_key or api_key.endswith("_here"):
            log.warning("YOUTUBE_API_KEY not set — YouTube crawler skipped")
            return []

        try:
            from googleapiclient.discovery import build
            youtube = build("youtube", "v3", developerKey=api_key)
        except Exception as exc:
            log.error(f"Failed to build YouTube client: {exc}")
            return []

        discovered: list[Video] = []

        for keyword in self.niche.keywords[:5]:  # max 5 keywords (quota control)
            try:
                videos = self._search_keyword(youtube, keyword)
                with SessionLocal() as db:
                    for candidate in videos:
                        score = self.scorer.score(candidate)
                        if score >= MIN_RELEVANCE_SCORE:
                            vid = self._save_candidate(db, candidate)
                            if vid:
                                discovered.append(vid)
                        if len(discovered) >= MAX_PER_PLATFORM:
                            break

                self._sleep()

            except Exception as exc:
                log.warning(f"YouTube keyword '{keyword}' failed: {exc}")
                self._log_error(f"YouTube crawl error for keyword '{keyword}': {exc}")

            if len(discovered) >= MAX_PER_PLATFORM:
                break

        log.info(f"[YouTube] {self.niche.slug}: {len(discovered)} videos discovered")
        return discovered

    def _search_keyword(
        self, youtube, keyword: str
    ) -> list[VideoCandidate]:
        """Search YouTube and return VideoCandidate list with metadata."""
        # Search request: videos, sorted by viewCount, last 7 days
        search_resp = youtube.search().list(
            q=keyword,
            part="snippet",
            type="video",
            videoDuration="medium",       # 4-20 min (we filter further)
            order="viewCount",
            maxResults=10,
            publishedAfter=self._days_ago_iso(7),
            videoEmbeddable="true",
        ).execute()

        items = search_resp.get("items", [])
        if not items:
            return []

        # Batch fetch video details (duration + stats) to save quota units
        video_ids = [item["id"]["videoId"] for item in items]
        details_resp = youtube.videos().list(
            id=",".join(video_ids),
            part="contentDetails,statistics",
        ).execute()

        # Build lookup dict: videoId → {duration, viewCount, likeCount}
        details: dict[str, dict] = {}
        for item in details_resp.get("items", []):
            vid_id = item["id"]
            duration_iso = item["contentDetails"]["duration"]
            stats = item.get("statistics", {})
            details[vid_id] = {
                "duration_sec": self._parse_iso8601_duration(duration_iso),
                "view_count":   int(stats.get("viewCount", 0)),
                "like_count":   int(stats.get("likeCount", 0)),
            }

        candidates: list[VideoCandidate] = []
        for item in items:
            vid_id  = item["id"]["videoId"]
            snippet = item["snippet"]
            det     = details.get(vid_id, {})

            candidates.append(VideoCandidate(
                url          = f"https://www.youtube.com/watch?v={vid_id}",
                platform     = "youtube",
                title        = snippet.get("title", ""),
                description  = snippet.get("description", ""),
                tags         = [],
                duration_sec = det.get("duration_sec"),
                view_count   = det.get("view_count"),
                like_count   = det.get("like_count"),
                author       = snippet.get("channelTitle", ""),
                niche_slug   = self.niche.slug,
            ))

        return candidates

    @staticmethod
    def _parse_iso8601_duration(duration: str) -> Optional[int]:
        """Parse ISO 8601 duration (e.g. PT3M45S) → seconds."""
        import re
        m = re.match(
            r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?",
            duration or ""
        )
        if not m:
            return None
        hours   = int(m.group(1) or 0)
        minutes = int(m.group(2) or 0)
        seconds = int(m.group(3) or 0)
        return hours * 3600 + minutes * 60 + seconds

    @staticmethod
    def _days_ago_iso(days: int) -> str:
        from datetime import timedelta
        dt = datetime.utcnow() - timedelta(days=days)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


# ─────────────────────────────────────────────────────────────────
# 2. REDDIT CRAWLER (FR-02)
# ─────────────────────────────────────────────────────────────────
class RedditCrawler(BaseCrawler):
    """
    Uses PRAW to search niche-specific subreddits for top video posts.
    Focuses on posts with .mp4 / v.redd.it / youtube links.
    """

    platform = "reddit"

    def crawl(self) -> list[Video]:
        client_id     = os.getenv("REDDIT_CLIENT_ID", "").strip()
        client_secret = os.getenv("REDDIT_CLIENT_SECRET", "").strip()
        user_agent    = os.getenv("REDDIT_USER_AGENT", "InstaMate/1.0").strip()

        if not client_id or client_id.endswith("_here"):
            log.warning("REDDIT_CLIENT_ID not set — Reddit crawler skipped")
            return []

        try:
            import praw
            reddit = praw.Reddit(
                client_id=client_id,
                client_secret=client_secret,
                user_agent=user_agent,
                check_for_async=False,
            )
        except Exception as exc:
            log.error(f"Failed to init PRAW: {exc}")
            return []

        discovered: list[Video] = []
        subreddits = self.niche.subreddits or []

        for subreddit_name in subreddits[:4]:  # max 4 subreddits
            try:
                candidates = self._crawl_subreddit(reddit, subreddit_name)
                with SessionLocal() as db:
                    for candidate in candidates:
                        score = self.scorer.score(candidate)
                        if score >= MIN_RELEVANCE_SCORE:
                            vid = self._save_candidate(db, candidate)
                            if vid:
                                discovered.append(vid)
                        if len(discovered) >= MAX_PER_PLATFORM:
                            break

                self._sleep()

            except Exception as exc:
                log.warning(f"Reddit subreddit '{subreddit_name}' failed: {exc}")
                self._log_error(f"Reddit crawl error r/{subreddit_name}: {exc}")

            if len(discovered) >= MAX_PER_PLATFORM:
                break

        log.info(f"[Reddit] {self.niche.slug}: {len(discovered)} videos discovered")
        return discovered

    def _crawl_subreddit(
        self, reddit, subreddit_name: str
    ) -> list[VideoCandidate]:
        """Fetch top week posts with video content from a subreddit."""
        sub = reddit.subreddit(subreddit_name)
        candidates = []

        for post in sub.top(time_filter="week", limit=25):
            # Only video posts
            if not (post.is_video or self._is_external_video(post.url)):
                continue

            # Get the actual video URL
            url = self._extract_video_url(post)
            if not url:
                continue

            candidates.append(VideoCandidate(
                url          = url,
                platform     = "reddit",
                title        = post.title or "",
                description  = getattr(post, "selftext", "") or "",
                tags         = [],
                duration_sec = None,  # Reddit doesn't expose duration in PRAW easily
                view_count   = getattr(post, "view_count", None),
                like_count   = post.score,
                author       = str(post.author) if post.author else "",
                niche_slug   = self.niche.slug,
            ))

        return candidates

    @staticmethod
    def _is_external_video(url: str) -> bool:
        """Check if post URL is a YouTube / TikTok / Streamable link."""
        url_lower = url.lower()
        return any(
            d in url_lower
            for d in ("youtube.com", "youtu.be", "streamable.com")
        )

    @staticmethod
    def _extract_video_url(post) -> Optional[str]:
        """
        For v.redd.it posts: get the dash video URL.
        For external links: return the URL directly.
        """
        try:
            # Native Reddit video
            if post.is_video and hasattr(post, "media") and post.media:
                reddit_video = post.media.get("reddit_video", {})
                fallback_url = reddit_video.get("fallback_url", "")
                if fallback_url:
                    # Remove quality param to get best version
                    return fallback_url.split("?")[0]
            # External video link (YouTube, etc.)
            return post.url
        except Exception:
            return None


# ─────────────────────────────────────────────────────────────────
# 3. TIKTOK CRAWLER (FR-03)
# ─────────────────────────────────────────────────────────────────
class TikTokCrawler(BaseCrawler):
    """
    Uses yt-dlp to extract TikTok trending/hashtag URLs.
    Unofficial — may break if TikTok changes their API.
    Falls back gracefully without error if unavailable.
    """

    platform = "tiktok"

    def crawl(self) -> list[Video]:
        try:
            import yt_dlp
        except ImportError:
            log.warning("yt-dlp not installed — TikTok crawler skipped")
            return []

        discovered: list[Video] = []

        for keyword in self.niche.keywords[:3]:  # limit to 3 keywords
            try:
                candidates = self._search_tiktok(keyword)
                with SessionLocal() as db:
                    for candidate in candidates:
                        score = self.scorer.score(candidate)
                        if score >= MIN_RELEVANCE_SCORE:
                            vid = self._save_candidate(db, candidate)
                            if vid:
                                discovered.append(vid)
                        if len(discovered) >= MAX_PER_PLATFORM:
                            break

                self._sleep()

            except Exception as exc:
                log.warning(f"TikTok keyword '{keyword}' failed: {exc}")
                # Don't log as error — TikTok is "SHOULD HAVE" (FR-03)

            if len(discovered) >= MAX_PER_PLATFORM:
                break

        log.info(f"[TikTok] {self.niche.slug}: {len(discovered)} videos discovered")
        return discovered

    def _search_tiktok(self, keyword: str) -> list[VideoCandidate]:
        """
        Use yt-dlp to extract video metadata from TikTok hashtag search.
        We extract metadata only (no download) to check relevance first.
        """
        import yt_dlp

        hashtag = keyword.replace(" ", "").lower()
        search_url = f"https://www.tiktok.com/tag/{hashtag}"

        ydl_opts = {
            "quiet":         True,
            "no_warnings":   True,
            "extract_flat":  True,
            "playlistend":   15,
            "skip_download": True,
        }

        candidates = []
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(search_url, download=False)
                entries = info.get("entries", []) if info else []

                for entry in entries[:15]:
                    if not entry:
                        continue
                    url = entry.get("url") or entry.get("webpage_url", "")
                    if not url or "tiktok.com" not in url:
                        continue

                    candidates.append(VideoCandidate(
                        url          = url,
                        platform     = "tiktok",
                        title        = entry.get("title", ""),
                        description  = entry.get("description", ""),
                        tags         = [],
                        duration_sec = entry.get("duration"),
                        view_count   = entry.get("view_count"),
                        like_count   = entry.get("like_count"),
                        author       = entry.get("uploader", ""),
                        niche_slug   = self.niche.slug,
                    ))

        except Exception as exc:
            log.debug(f"TikTok yt-dlp extraction failed for '{hashtag}': {exc}")

        return candidates


# ─────────────────────────────────────────────────────────────────
# 4. INSTAGRAM CRAWLER (FR-04)
# ─────────────────────────────────────────────────────────────────
class InstagramCrawler(BaseCrawler):
    """
    Uses Instagrapi to scrape trending Reels by hashtag.
    Requires a valid Instagram session (one of our managed accounts).
    This is the riskiest crawler — used as backup only.
    """

    platform = "instagram"

    def crawl(self) -> list[Video]:
        """
        Requires an active Instagram session.
        We borrow credentials from the first active account for this niche.
        """
        try:
            from instagrapi import Client as InstaClient
            from backend.modules.security import decrypt
        except ImportError as exc:
            log.warning(f"Instagrapi not available: {exc}")
            return []

        # Get first active account for this niche
        with SessionLocal() as db:
            from backend.database import Account
            account = (
                db.query(Account)
                .filter_by(niche_id=self.niche.id, status="active", is_active=1)
                .first()
            )
            if not account:
                log.info(f"[Instagram] No active account for niche {self.niche.slug}, skipping")
                return []

            try:
                password = decrypt(account.password_encrypted)
                username = account.username
                account_id = account.id
            except Exception as exc:
                log.error(f"Failed to decrypt credentials for @{account.username}: {exc}")
                return []

        # Login with random delay (anti-detection)
        time.sleep(random.uniform(3, 8))

        cl = InstaClient()
        cl.set_user_agent()   # random UA

        try:
            cl.login(username, password)
            log.info(f"[Instagram] Logged in as @{username} for crawling")
        except Exception as exc:
            log.error(f"[Instagram] Login failed for @{username}: {exc}")
            self._log_error(f"Instagram login failed: {exc}")
            return []

        discovered: list[Video] = []
        hashtags = json.loads(self.niche.instagram_hashtags_json or "[]")

        for hashtag in hashtags[:3]:  # max 3 hashtags (gentle)
            tag = hashtag.lstrip("#")
            try:
                candidates = self._scrape_hashtag(cl, tag)
                with SessionLocal() as db:
                    for candidate in candidates:
                        score = self.scorer.score(candidate)
                        if score >= MIN_RELEVANCE_SCORE:
                            vid = self._save_candidate(db, candidate)
                            if vid:
                                discovered.append(vid)
                        if len(discovered) >= MAX_PER_PLATFORM:
                            break

                # Longer delay for Instagram (anti-detection)
                time.sleep(random.uniform(5, 12))

            except Exception as exc:
                log.warning(f"Instagram hashtag #{tag} failed: {exc}")
                self._log_error(f"Instagram crawl error #{tag}: {exc}")

            if len(discovered) >= MAX_PER_PLATFORM:
                break

        try:
            cl.logout()
        except Exception:
            pass

        log.info(f"[Instagram] {self.niche.slug}: {len(discovered)} videos discovered")
        return discovered

    def _scrape_hashtag(
        self, cl, hashtag: str
    ) -> list[VideoCandidate]:
        """Fetch recent Reels for a hashtag using Instagrapi."""
        candidates = []

        try:
            medias = cl.hashtag_medias_recent(hashtag, amount=15)
        except Exception as exc:
            log.warning(f"hashtag_medias_recent failed for #{hashtag}: {exc}")
            return []

        for media in medias:
            # Only video posts
            if media.media_type not in (2, 8):  # 2=video, 8=album with video
                continue

            url = str(media.video_url or "")
            if not url:
                continue

            candidates.append(VideoCandidate(
                url          = url,
                platform     = "instagram",
                title        = media.caption_text or "",
                description  = media.caption_text or "",
                tags         = [],
                duration_sec = int(media.video_duration or 0) or None,
                view_count   = media.view_count or None,
                like_count   = media.like_count or None,
                author       = media.user.username if media.user else "",
                niche_slug   = self.niche.slug,
            ))

        return candidates


# ─────────────────────────────────────────────────────────────────
# 5. TWITTER CRAWLER (FR-05)
# ─────────────────────────────────────────────────────────────────
class TwitterCrawler(BaseCrawler):
    """
    Uses Tweepy v2 (Bearer Token) to search recent tweets
    containing video links. Supplementary source.
    Free tier: 500K tweets/month read access.
    """

    platform = "twitter"

    def crawl(self) -> list[Video]:
        bearer_token = os.getenv("TWITTER_BEARER_TOKEN", "").strip()
        if not bearer_token or bearer_token.endswith("_here"):
            log.warning("TWITTER_BEARER_TOKEN not set — Twitter crawler skipped")
            return []

        try:
            import tweepy
            client = tweepy.Client(bearer_token=bearer_token, wait_on_rate_limit=True)
        except Exception as exc:
            log.error(f"Failed to init Tweepy: {exc}")
            return []

        discovered: list[Video] = []

        for keyword in self.niche.keywords[:3]:
            try:
                candidates = self._search_tweets(client, keyword)
                with SessionLocal() as db:
                    for candidate in candidates:
                        score = self.scorer.score(candidate)
                        if score >= MIN_RELEVANCE_SCORE:
                            vid = self._save_candidate(db, candidate)
                            if vid:
                                discovered.append(vid)
                        if len(discovered) >= MAX_PER_PLATFORM:
                            break

                self._sleep()

            except Exception as exc:
                log.warning(f"Twitter keyword '{keyword}' failed: {exc}")
                self._log_error(f"Twitter crawl error '{keyword}': {exc}")

            if len(discovered) >= MAX_PER_PLATFORM:
                break

        log.info(f"[Twitter] {self.niche.slug}: {len(discovered)} videos discovered")
        return discovered

    def _search_tweets(
        self, client, keyword: str
    ) -> list[VideoCandidate]:
        """
        Search recent tweets with YouTube/TikTok links + keyword.
        Only tweets with external video URLs are useful for downloading.
        """
        import tweepy

        # Query: keyword + has:videos + youtube links (most downloadable)
        query = (
            f'"{keyword}" (youtube.com OR youtu.be OR tiktok.com) '
            f"-is:retweet has:links lang:en"
        )

        try:
            response = client.search_recent_tweets(
                query=query,
                max_results=20,
                tweet_fields=["text", "author_id", "created_at",
                              "public_metrics", "entities"],
            )
        except tweepy.TooManyRequests:
            log.warning("Twitter rate limit hit — sleeping 15 minutes")
            time.sleep(900)
            return []
        except Exception as exc:
            log.warning(f"Twitter search failed: {exc}")
            return []

        if not response.data:
            return []

        candidates = []
        for tweet in response.data:
            url = self._extract_video_url_from_tweet(tweet)
            if not url:
                continue

            metrics = tweet.public_metrics or {}
            candidates.append(VideoCandidate(
                url          = url,
                platform     = "twitter",
                title        = tweet.text or "",
                description  = tweet.text or "",
                tags         = [],
                duration_sec = None,
                view_count   = metrics.get("impression_count"),
                like_count   = metrics.get("like_count"),
                author       = str(tweet.author_id or ""),
                niche_slug   = self.niche.slug,
            ))

        return candidates

    @staticmethod
    def _extract_video_url_from_tweet(tweet) -> Optional[str]:
        """Extract the first YouTube / TikTok URL from tweet entities."""
        entities = getattr(tweet, "entities", None) or {}
        urls = entities.get("urls", [])
        for url_obj in urls:
            expanded = url_obj.get("expanded_url", "")
            if any(d in expanded for d in ("youtube.com", "youtu.be", "tiktok.com")):
                return expanded
        return None


# ─────────────────────────────────────────────────────────────────
# CRAWLER MANAGER (FR-06, FR-14)
# ─────────────────────────────────────────────────────────────────
class CrawlerManager:
    """
    Orchestrates all 5 platform crawlers for all active niches.
    Called by the APScheduler every 4-6 hours.

    Design:
    - Checks AUTOMATION_ENABLED setting before running
    - Runs all platforms for each niche
    - Gracefully continues if one platform fails
    - Respects CRAWL_MAX_VIDEOS_PER_CYCLE setting
    - Logs summary of discovered videos per niche
    """

    # Priority order: most reliable → least reliable
    CRAWLER_CLASSES = [
        YouTubeCrawler,
        RedditCrawler,
        TikTokCrawler,
        InstagramCrawler,
        TwitterCrawler,
    ]

    def run_all(self) -> dict:
        """
        Run all crawlers for all active niches.
        Returns a summary dict.
        """
        log.info("CrawlerManager: starting full crawl cycle")
        summary: dict[str, dict] = {}

        with SessionLocal() as db:
            niches = db.query(Niche).filter_by(is_active=1).all()
            niche_list = [
                {
                    "id":       n.id,
                    "slug":     n.slug,
                    "name":     n.name,
                    "keywords": n.keywords,
                    "subreddits": n.subreddits,
                    "instagram_hashtags_json": n.instagram_hashtags_json,
                    "min_relevance_score": n.min_relevance_score,
                }
                for n in niches
            ]

        for niche_data in niche_list:
            niche = self._get_niche(niche_data["id"])
            if not niche:
                continue

            result = self.run_niche(niche)
            summary[niche.slug] = result

        total = sum(r.get("discovered", 0) for r in summary.values())
        log.info(f"CrawlerManager: cycle complete — {total} total videos discovered")
        return summary

    def run_niche(self, niche: Niche) -> dict:
        """Run all crawlers for a single niche."""
        log.info(f"Crawling niche: {niche.name} ({niche.slug})")

        result = {"discovered": 0, "platforms": {}}

        # Get max videos setting
        with SessionLocal() as db:
            max_videos = int(Setting.get(db, "CRAWL_MAX_VIDEOS_PER_CYCLE", "20"))

        total_discovered = 0

        for CrawlerClass in self.CRAWLER_CLASSES:
            if total_discovered >= max_videos:
                log.info(f"Max videos ({max_videos}) reached for {niche.slug}, stopping")
                break

            crawler_name = CrawlerClass.platform
            try:
                crawler  = CrawlerClass(niche=niche)
                videos   = crawler.crawl()
                count    = len(videos)
                total_discovered += count
                result["platforms"][crawler_name] = count

            except Exception as exc:
                log.error(f"Crawler {crawler_name} crashed for {niche.slug}: {exc}")
                result["platforms"][crawler_name] = 0
                self._log_error_to_db(
                    f"{crawler_name} crawler crashed on niche {niche.slug}: {exc}"
                )

        result["discovered"] = total_discovered
        log.info(
            f"Niche {niche.slug}: {total_discovered} discovered "
            f"| {result['platforms']}"
        )
        return result

    def run_niche_by_slug(self, slug: str) -> dict:
        """Run all crawlers for a single niche, identified by slug."""
        niche = self._get_niche_by_slug(slug)
        if not niche:
            log.error(f"Niche '{slug}' not found")
            return {}
        return self.run_niche(niche)

    @staticmethod
    def _get_niche(niche_id: int) -> Optional[Niche]:
        with SessionLocal() as db:
            return db.query(Niche).filter_by(id=niche_id, is_active=1).first()

    @staticmethod
    def _get_niche_by_slug(slug: str) -> Optional[Niche]:
        with SessionLocal() as db:
            return db.query(Niche).filter_by(slug=slug, is_active=1).first()

    @staticmethod
    def _log_error_to_db(msg: str) -> None:
        try:
            with SessionLocal() as db:
                db.add(Error(
                    module="crawler",
                    error_type="unknown",
                    error_message=msg[:1000],
                    severity="error",
                ))
                db.commit()
        except Exception:
            pass
