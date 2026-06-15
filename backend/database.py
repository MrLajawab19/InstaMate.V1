"""
InstaMate — All SQLAlchemy ORM Models + Database Init
Covers all 12 tables:
  Original (9): niches, accounts, videos, posts, errors,
                analytics, hashtag_cache, settings, scheduler_jobs (managed by APScheduler)
  Addendum (3): submitted_content, sound_library, automation_runs
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy import (
    Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey,
    Index, Integer, String, Text, LargeBinary, event, text
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import app_cfg, paths

# ── Engine & Session ─────────────────────────────────────────────
DATABASE_URL = f"sqlite:///{paths.database}"
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_conn, _):
    """Enable WAL mode + foreign key enforcement on every connection."""
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.close()


# ── Base ──────────────────────────────────────────────────────────
class Base(DeclarativeBase):
    pass


# ─────────────────────────────────────────────────────────────────
# TABLE: niches
# ─────────────────────────────────────────────────────────────────
class Niche(Base):
    __tablename__ = "niches"

    id                       = Column(Integer, primary_key=True, autoincrement=True)
    name                     = Column(String(100), nullable=False)
    slug                     = Column(String(50), nullable=False, unique=True)
    keywords_json            = Column(Text, nullable=False)          # JSON array
    subreddits_json          = Column(Text, default=None)            # JSON array
    instagram_hashtags_json  = Column(Text, default=None)            # JSON array
    posting_times_json       = Column(Text, nullable=False)          # JSON array e.g. ["09:00","18:00"]
    music_mood               = Column(String(20), nullable=False, default="neutral")
    caption_tone             = Column(String(20), nullable=False, default="friendly")
    cta_template             = Column(Text, nullable=False)
    color_grade              = Column(String(20), nullable=False, default="standard")
    text_overlay_style       = Column(String(20), nullable=False, default="bold")
    is_active                = Column(Integer, nullable=False, default=1)
    crawl_interval_hours     = Column(Integer, nullable=False, default=6)
    min_relevance_score      = Column(Integer, nullable=False, default=75)
    daily_post_count         = Column(Integer, nullable=False, default=2)
    # Style learner fields (Module 10 addendum)
    avg_clip_sec             = Column(Float, default=7.0)
    cut_frequency            = Column(String(10), default="medium")
    transition_type          = Column(String(30), default="fade")
    pacing                   = Column(String(10), default="medium")
    color_grade_learned      = Column(String(30), default=None)
    audio_style              = Column(String(15), default="mixed")
    # Module 11: extracted sound ratio
    extracted_sound_ratio    = Column(Float, default=0.4)
    created_at               = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at               = Column(DateTime, nullable=False, default=datetime.utcnow,
                                      onupdate=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("music_mood IN ('upbeat','chill','motivational','dramatic','neutral')"),
        CheckConstraint("caption_tone IN ('motivational','informative','casual','friendly','aspirational')"),
        CheckConstraint("color_grade IN ('punchy','warm','bright','standard','moody')"),
        CheckConstraint("text_overlay_style IN ('bold','clean','minimal','dynamic')"),
        CheckConstraint("is_active IN (0,1)"),
    )

    # Helpers
    @property
    def keywords(self) -> list[str]:
        return json.loads(self.keywords_json or "[]")

    @property
    def subreddits(self) -> list[str]:
        return json.loads(self.subreddits_json or "[]")

    @property
    def posting_times(self) -> list[str]:
        return json.loads(self.posting_times_json or "[]")

    def __repr__(self):
        return f"<Niche {self.slug}>"


# ─────────────────────────────────────────────────────────────────
# TABLE: accounts
# ─────────────────────────────────────────────────────────────────
class Account(Base):
    __tablename__ = "accounts"

    id                       = Column(Integer, primary_key=True, autoincrement=True)
    niche_id                 = Column(Integer, ForeignKey("niches.id", ondelete="RESTRICT"), nullable=False)
    username                 = Column(String(100), nullable=False, unique=True)
    email                    = Column(String(255), nullable=False)
    password_encrypted       = Column(LargeBinary, nullable=False)
    session_token_encrypted  = Column(LargeBinary, default=None)
    session_expires_at       = Column(DateTime, default=None)
    status                   = Column(String(20), nullable=False, default="active")
    follower_count           = Column(Integer, default=0)
    following_count          = Column(Integer, default=0)
    posts_count              = Column(Integer, default=0)
    avg_engagement_rate      = Column(Float, default=0.0)
    last_post_at             = Column(DateTime, default=None)
    last_login_at            = Column(DateTime, default=None)
    action_block_count       = Column(Integer, nullable=False, default=0)
    action_block_resume_at   = Column(DateTime, default=None)
    is_active                = Column(Integer, nullable=False, default=1)
    notes                    = Column(Text, default=None)
    created_at               = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at               = Column(DateTime, nullable=False, default=datetime.utcnow,
                                      onupdate=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("status IN ('active','paused','action_blocked','banned')"),
        CheckConstraint("is_active IN (0,1)"),
    )

    niche = relationship("Niche", backref="accounts")

    def __repr__(self):
        return f"<Account @{self.username} [{self.status}]>"


# ─────────────────────────────────────────────────────────────────
# TABLE: videos
# ─────────────────────────────────────────────────────────────────
class Video(Base):
    __tablename__ = "videos"

    id                  = Column(Integer, primary_key=True, autoincrement=True)
    niche_id            = Column(Integer, ForeignKey("niches.id", ondelete="RESTRICT"), nullable=False)
    source_url          = Column(Text, nullable=False, unique=True)
    source_platform     = Column(String(20), nullable=False)
    source_title        = Column(Text, default=None)
    source_author       = Column(Text, default=None)
    source_duration_sec = Column(Integer, default=None)
    relevance_score     = Column(Integer, nullable=False)
    raw_path            = Column(Text, default=None)
    raw_file_size_mb    = Column(Float, default=None)
    raw_downloaded_at   = Column(DateTime, default=None)
    edited_path         = Column(Text, default=None)
    edited_file_size_mb = Column(Float, default=None)
    edited_duration_sec = Column(Integer, default=None)
    thumbnail_path      = Column(Text, default=None)
    edited_at           = Column(DateTime, default=None)
    status              = Column(String(20), nullable=False, default="discovered")
    retry_count         = Column(Integer, nullable=False, default=0)
    error_message       = Column(Text, default=None)
    created_at          = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at          = Column(DateTime, nullable=False, default=datetime.utcnow,
                                 onupdate=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("source_platform IN ('youtube','tiktok','instagram','reddit','twitter')"),
        CheckConstraint(
            "status IN ('discovered','downloading','downloaded','editing',"
            "'edited','queued','posted','failed','abandoned')"
        ),
        CheckConstraint("relevance_score BETWEEN 0 AND 100"),
        Index("idx_videos_source_url", "source_url", unique=True),
        Index("idx_videos_niche_id", "niche_id"),
        Index("idx_videos_status", "status"),
        Index("idx_videos_created_at", "created_at"),
    )

    niche = relationship("Niche", backref="videos")

    def __repr__(self):
        return f"<Video {self.id} [{self.status}] {self.source_platform}>"


# ─────────────────────────────────────────────────────────────────
# TABLE: posts
# ─────────────────────────────────────────────────────────────────
class Post(Base):
    __tablename__ = "posts"

    id                   = Column(Integer, primary_key=True, autoincrement=True)
    video_id             = Column(Integer, ForeignKey("videos.id", ondelete="RESTRICT"), nullable=False)
    account_id           = Column(Integer, ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False)
    niche_id             = Column(Integer, ForeignKey("niches.id", ondelete="RESTRICT"), nullable=False)
    caption              = Column(Text, nullable=False)
    hashtags             = Column(Text, nullable=False)
    scheduled_at         = Column(DateTime, nullable=False)
    posted_at            = Column(DateTime, default=None)
    post_url             = Column(Text, default=None)
    instagram_media_id   = Column(Text, default=None)
    status               = Column(String(20), nullable=False, default="queued")
    retry_count          = Column(Integer, nullable=False, default=0)
    last_error           = Column(Text, default=None)
    likes                = Column(Integer, nullable=False, default=0)
    comments             = Column(Integer, nullable=False, default=0)
    shares               = Column(Integer, nullable=False, default=0)
    reach                = Column(Integer, nullable=False, default=0)
    impressions          = Column(Integer, nullable=False, default=0)
    saves                = Column(Integer, nullable=False, default=0)
    engagement_rate      = Column(Float, nullable=False, default=0.0)
    analytics_updated_at = Column(DateTime, default=None)
    created_at           = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("status IN ('queued','uploading','posted','failed','cancelled')"),
        CheckConstraint("retry_count <= 3"),
        Index("idx_posts_account_id", "account_id"),
        Index("idx_posts_video_id", "video_id"),
        Index("idx_posts_niche_id", "niche_id"),
        Index("idx_posts_status", "status"),
        Index("idx_posts_scheduled_at", "scheduled_at"),
        Index("idx_posts_posted_at", "posted_at"),
        Index("idx_posts_status_sched", "status", "scheduled_at"),
        Index("idx_posts_niche_posted", "niche_id", "posted_at"),
    )

    video   = relationship("Video",   backref="posts")
    account = relationship("Account", backref="posts")
    niche   = relationship("Niche",   backref="posts")

    def __repr__(self):
        return f"<Post {self.id} [{self.status}]>"


# ─────────────────────────────────────────────────────────────────
# TABLE: errors
# ─────────────────────────────────────────────────────────────────
class Error(Base):
    __tablename__ = "errors"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    account_id      = Column(Integer, ForeignKey("accounts.id", ondelete="SET NULL"), default=None)
    video_id        = Column(Integer, ForeignKey("videos.id",   ondelete="SET NULL"), default=None)
    post_id         = Column(Integer, ForeignKey("posts.id",    ondelete="SET NULL"), default=None)
    module          = Column(String(30), nullable=False)
    error_type      = Column(String(30), nullable=False)
    error_message   = Column(Text, nullable=False)
    stack_trace     = Column(Text, default=None)
    severity        = Column(String(10), nullable=False, default="error")
    is_resolved     = Column(Integer, nullable=False, default=0)
    resolved_at     = Column(DateTime, default=None)
    resolution_note = Column(Text, default=None)
    created_at      = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint(
            "module IN ('crawler','downloader','editor','captioner',"
            "'poster','scheduler','storage','analytics','submission','automation')"
        ),
        CheckConstraint(
            "error_type IN ('login_failed','upload_failed','action_block',"
            "'network_error','edit_failed','api_error','disk_full',"
            "'validation_error','rate_limit','auth_error','unknown')"
        ),
        CheckConstraint("severity IN ('info','warning','error','critical')"),
        CheckConstraint("is_resolved IN (0,1)"),
        Index("idx_errors_module",      "module"),
        Index("idx_errors_severity",    "severity"),
        Index("idx_errors_is_resolved", "is_resolved"),
        Index("idx_errors_created_at",  "created_at"),
    )

    def __repr__(self):
        return f"<Error {self.module}/{self.error_type} [{self.severity}]>"


# ─────────────────────────────────────────────────────────────────
# TABLE: analytics
# ─────────────────────────────────────────────────────────────────
class Analytics(Base):
    __tablename__ = "analytics"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    post_id         = Column(Integer, ForeignKey("posts.id",    ondelete="CASCADE"), nullable=False)
    account_id      = Column(Integer, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    niche_id        = Column(Integer, ForeignKey("niches.id",   ondelete="CASCADE"), nullable=False)
    follower_count  = Column(Integer, nullable=False, default=0)
    likes           = Column(Integer, nullable=False, default=0)
    comments        = Column(Integer, nullable=False, default=0)
    shares          = Column(Integer, nullable=False, default=0)
    saves           = Column(Integer, nullable=False, default=0)
    reach           = Column(Integer, nullable=False, default=0)
    impressions     = Column(Integer, nullable=False, default=0)
    engagement_rate = Column(Float, nullable=False, default=0.0)
    snapshotted_at  = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        Index("idx_analytics_post_id",       "post_id"),
        Index("idx_analytics_account_id",    "account_id"),
        Index("idx_analytics_niche_id",      "niche_id"),
        Index("idx_analytics_snapshotted_at","snapshotted_at"),
        Index("idx_analytics_acct_time",     "account_id", "snapshotted_at"),
    )


# ─────────────────────────────────────────────────────────────────
# TABLE: hashtag_cache
# ─────────────────────────────────────────────────────────────────
class HashtagCache(Base):
    __tablename__ = "hashtag_cache"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    niche_id     = Column(Integer, ForeignKey("niches.id", ondelete="CASCADE"), nullable=False)
    hashtags_json= Column(Text, nullable=False)
    tier         = Column(String(10), nullable=False)
    fetched_at   = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at   = Column(DateTime, nullable=False)

    __table_args__ = (
        CheckConstraint("tier IN ('viral','mid','niche','brand')"),
        Index("idx_hashtag_cache_niche",   "niche_id"),
        Index("idx_hashtag_cache_expires", "expires_at"),
    )


# ─────────────────────────────────────────────────────────────────
# TABLE: settings
# ─────────────────────────────────────────────────────────────────
class Setting(Base):
    __tablename__ = "settings"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    key         = Column(String(100), nullable=False, unique=True)
    value       = Column(Text, default=None)
    description = Column(Text, default=None)
    updated_at  = Column(DateTime, nullable=False, default=datetime.utcnow,
                         onupdate=datetime.utcnow)

    @staticmethod
    def get(db: Session, key: str, default: str = "") -> str:
        row = db.query(Setting).filter_by(key=key).first()
        return row.value if row else default

    @staticmethod
    def set(db: Session, key: str, value: str) -> None:
        row = db.query(Setting).filter_by(key=key).first()
        if row:
            row.value = value
        else:
            db.add(Setting(key=key, value=value))
        db.commit()


# ─────────────────────────────────────────────────────────────────
# TABLE: submitted_content  (Addendum — Module 10)
# ─────────────────────────────────────────────────────────────────
class SubmittedContent(Base):
    __tablename__ = "submitted_content"

    id                  = Column(Integer, primary_key=True, autoincrement=True)
    niche_id            = Column(Integer, ForeignKey("niches.id"), nullable=False)
    account_id          = Column(Integer, ForeignKey("accounts.id"), default=None)
    source_url          = Column(Text, nullable=False)
    source_platform     = Column(String(20), nullable=False)
    purpose             = Column(String(10), nullable=False)   # learn | upgrade | both
    # Style analysis results
    avg_clip_sec        = Column(Float, default=None)
    cut_frequency       = Column(String(10), default=None)
    transition_type     = Column(Text, default=None)
    pacing              = Column(String(10), default=None)
    color_grade         = Column(Text, default=None)
    audio_style         = Column(String(15), default=None)
    resulting_video_id  = Column(Integer, ForeignKey("videos.id"), default=None)
    status              = Column(String(20), nullable=False, default="pending")
    error_message       = Column(Text, default=None)
    created_at          = Column(DateTime, nullable=False, default=datetime.utcnow)
    completed_at        = Column(DateTime, default=None)

    __table_args__ = (
        CheckConstraint("source_platform IN ('youtube','tiktok','instagram','twitter','other')"),
        CheckConstraint("purpose IN ('learn','upgrade','both')"),
        CheckConstraint(
            "status IN ('pending','downloading','analysing','learnt','upgrading','queued','failed')"
        ),
        Index("idx_submitted_niche_id", "niche_id"),
        Index("idx_submitted_status",   "status"),
    )


# ─────────────────────────────────────────────────────────────────
# TABLE: sound_library  (Addendum — Module 11)
# ─────────────────────────────────────────────────────────────────
class SoundLibrary(Base):
    __tablename__ = "sound_library"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    source_video_id = Column(Integer, ForeignKey("videos.id"), default=None)
    source_type     = Column(String(20), nullable=False, default="crawled")
    file_path       = Column(Text, nullable=False)
    duration_sec    = Column(Float, nullable=False)
    mood            = Column(String(15), nullable=False)
    tempo_bpm       = Column(Float, default=None)
    is_speech       = Column(Integer, nullable=False, default=0)
    niche_id        = Column(Integer, ForeignKey("niches.id"), default=None)
    times_used      = Column(Integer, nullable=False, default=0)
    added_at        = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("source_type IN ('crawled','user_submitted')"),
        CheckConstraint("mood IN ('upbeat','chill','dramatic','motivational','neutral')"),
        CheckConstraint("is_speech IN (0,1)"),
        Index("idx_sound_library_niche", "niche_id"),
        Index("idx_sound_library_mood",  "mood"),
    )


# ─────────────────────────────────────────────────────────────────
# TABLE: automation_runs  (Addendum — Module 12)
# ─────────────────────────────────────────────────────────────────
class AutomationRun(Base):
    __tablename__ = "automation_runs"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    mode            = Column(String(15), nullable=False, default="manual")
    niche_ids_json  = Column(Text, nullable=False)    # e.g. '[1,2,5]'
    status          = Column(String(15), nullable=False, default="running")
    current_stage   = Column(String(15), default="crawl")
    videos_found    = Column(Integer, default=0)
    videos_edited   = Column(Integer, default=0)
    posts_published = Column(Integer, default=0)
    started_at      = Column(DateTime, nullable=False, default=datetime.utcnow)
    stopped_at      = Column(DateTime, default=None)
    stopped_by      = Column(String(20), default=None)   # 'owner' | 'completed' | 'error'

    __table_args__ = (
        CheckConstraint("mode IN ('manual','scheduled')"),
        CheckConstraint("status IN ('running','completed','stopped','failed')"),
        CheckConstraint("current_stage IN ('crawl','download','edit','caption','post','done')"),
        Index("idx_automation_runs_status", "status"),
    )

    @property
    def niche_ids(self) -> list[int]:
        return json.loads(self.niche_ids_json or "[]")


# ─────────────────────────────────────────────────────────────────
# SEED DATA
# ─────────────────────────────────────────────────────────────────
_NICHE_SEEDS = [
    {
        "name": "Easy Money", "slug": "easy_money",
        "keywords_json": '["passive income","make money online","side hustle","earn money","financial freedom"]',
        "subreddits_json": '["passive_income","beermoney","sidehustle","personalfinance"]',
        "instagram_hashtags_json": '["#passiveincome","#makemoneyonline","#sidehustle","#financialfreedom"]',
        "posting_times_json": '["09:00","18:00"]',
        "music_mood": "motivational", "caption_tone": "aspirational",
        "cta_template": "Save this for later! Follow for daily money tips. 💰",
        "color_grade": "punchy", "text_overlay_style": "bold",
    },
    {
        "name": "Fitness", "slug": "fitness",
        "keywords_json": '["workout routine","gym tips","home workout","muscle building","weight loss"]',
        "subreddits_json": '["fitness","bodyweightfitness","gym","crossfit"]',
        "instagram_hashtags_json": '["#fitness","#workout","#gymlife","#fitnessmotivation","#gains"]',
        "posting_times_json": '["07:00","18:00"]',
        "music_mood": "upbeat", "caption_tone": "motivational",
        "cta_template": "Try this today! Tag someone who needs this. 💪",
        "color_grade": "punchy", "text_overlay_style": "dynamic",
    },
    {
        "name": "Entertainment", "slug": "entertainment",
        "keywords_json": '["funny moments","viral videos","comedy","prank","shocking","amazing"]',
        "subreddits_json": '["funny","videos","entertainment","mildlyinteresting"]',
        "instagram_hashtags_json": '["#funny","#viral","#entertainment","#trending","#comedy"]',
        "posting_times_json": '["12:00","20:00"]',
        "music_mood": "upbeat", "caption_tone": "casual",
        "cta_template": "Comment your reaction! 😂 Share with a friend who needs this.",
        "color_grade": "standard", "text_overlay_style": "bold",
    },
    {
        "name": "Children Education", "slug": "education",
        "keywords_json": '["kids learning","educational for kids","fun facts","school hacks","child development"]',
        "subreddits_json": '["education","homeschool","learnprogramming","todayilearned"]',
        "instagram_hashtags_json": '["#kidslearning","#education","#funfacts","#kidseducation","#learning"]',
        "posting_times_json": '["10:00","16:00"]',
        "music_mood": "chill", "caption_tone": "informative",
        "cta_template": "Share with parents! 📚 Follow for more learning tips.",
        "color_grade": "bright", "text_overlay_style": "clean",
    },
    {
        "name": "Food", "slug": "food",
        "keywords_json": '["easy recipes","cooking hacks","food trends","quick meals","restaurant review"]',
        "subreddits_json": '["food","recipes","easyrecipes","cooking","mealprep"]',
        "instagram_hashtags_json": '["#food","#recipes","#cooking","#foodie","#foodhacks","#easyrecipes"]',
        "posting_times_json": '["11:00","19:00"]',
        "music_mood": "chill", "caption_tone": "friendly",
        "cta_template": "Save this recipe! 🍴 Which one would you try first?",
        "color_grade": "warm", "text_overlay_style": "minimal",
    },
]

_SETTINGS_SEEDS = [
    ("AUTOMATION_ENABLED",        "1",     "Master switch — 0 pauses all jobs"),
    ("AUTOMATION_MODE",           "manual","manual or scheduled"),
    ("DISK_WARNING_GB",           "50",    "Trigger warning when free disk below this (GB)"),
    ("DISK_CRITICAL_GB",          "10",    "Pause downloads when free disk below this (GB)"),
    ("MAX_RETRIES_UPLOAD",        "3",     "Max Instagram upload retry attempts"),
    ("MAX_RETRIES_DOWNLOAD",      "3",     "Max video download retry attempts"),
    ("ACTION_BLOCK_COOLDOWN_HOURS","24",   "Hours to pause account after action block"),
    ("CLAUDE_DAILY_BUDGET_USD",   "1.00",  "Max USD to spend on Claude per day"),
    ("LOG_RETENTION_DAYS",        "30",    "Days to keep log files"),
    ("ERROR_RETENTION_DAYS",      "90",    "Days to keep error records in DB"),
    ("ANALYTICS_FETCH_HOURS",     "12",    "How often to fetch post analytics"),
    ("SESSION_TOKEN_TTL_HOURS",   "72",    "Hours to reuse Instagrapi session"),
    ("CRAWL_MAX_VIDEOS_PER_CYCLE","20",    "Max videos to fetch per niche per crawl"),
    ("AUDIO_EXTRACTION_ENABLED",  "1",     "Global toggle for Module 11 sound library"),
    ("MIN_SOUND_DURATION_SEC",    "5",     "Minimum audio clip length for sound library"),
    ("SYSTEM_VERSION",            "1.0.0", "Application version"),
]


def init_db() -> None:
    """
    Create all tables, seed 5 default niches and 16 settings.
    Idempotent — safe to call multiple times.
    """
    paths.ensure_all()
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        # Seed niches (skip if already present)
        existing_slugs = {n.slug for n in db.query(Niche.slug).all()}
        for seed in _NICHE_SEEDS:
            if seed["slug"] not in existing_slugs:
                db.add(Niche(**seed))

        # Seed settings (skip if already present)
        existing_keys = {s.key for s in db.query(Setting.key).all()}
        for key, value, description in _SETTINGS_SEEDS:
            if key not in existing_keys:
                db.add(Setting(key=key, value=value, description=description))

        db.commit()

    print("[OK] Database initialized -- tables created, niches & settings seeded")


def get_db():
    """FastAPI dependency — yields a DB session and closes it after request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
