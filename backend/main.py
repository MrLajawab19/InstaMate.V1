"""
InstaMate — FastAPI Application Factory
Startup sequence:
  1. Validate env + FFmpeg
  2. Setup logging
  3. Init database
  4. Register routes
  5. Start scheduler
  6. Serve static files (React build)
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.modules.logger import setup_logging, get_logger
from backend.middleware.auth import LocalhostOnlyMiddleware
from backend.middleware.errors import GlobalErrorMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    log = get_logger("startup")

    # 1. Validate environment (warns on missing optional keys in dev)
    from backend.config import validate_all, app_cfg
    validate_all(skip_api_keys=app_cfg.is_dev)

    # 2. Init database
    from backend.database import init_db
    init_db()

    # 3. Start scheduler
    from backend.modules.scheduler import create_scheduler, register_jobs
    scheduler = create_scheduler()
    register_jobs(scheduler)
    scheduler.start()
    log.info("✅  APScheduler started")

    log.info("🚀  InstaMate backend ready at http://127.0.0.1:5000")
    log.info("📖  API docs at http://127.0.0.1:5000/docs")

    yield  # Application runs here

    # Shutdown
    scheduler.shutdown(wait=False)
    log.info("👋  InstaMate backend shutdown complete")


def create_app() -> FastAPI:
    setup_logging()

    app = FastAPI(
        title="InstaMate",
        description="Instagram Automation Bot — Dashboard API",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # ── Middleware (order matters: outermost → innermost) ─────────
    app.add_middleware(GlobalErrorMiddleware)
    app.add_middleware(LocalhostOnlyMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Routes ────────────────────────────────────────────────────
    from backend.routes.accounts import router as accounts_router
    from backend.routes.system   import router as system_router
    from backend.routes.crawler  import router as crawler_router
    from backend.routes.api import (
        queue_router, analytics_router, errors_router,
        settings_router, niches_router, automation_router,
        submissions_router,
    )

    app.include_router(accounts_router)
    app.include_router(system_router)
    app.include_router(crawler_router)
    app.include_router(queue_router)
    app.include_router(analytics_router)
    app.include_router(errors_router)
    app.include_router(settings_router)
    app.include_router(niches_router)
    app.include_router(automation_router)
    app.include_router(submissions_router)

    # ── Static thumbnails ─────────────────────────────────────────
    from backend.config import paths
    paths.thumbnails.mkdir(parents=True, exist_ok=True)
    app.mount("/thumbnails", StaticFiles(directory=str(paths.thumbnails)), name="thumbnails")

    # ── Serve React build (production) ────────────────────────────
    frontend_build = Path(__file__).parent.parent / "frontend" / "dist"
    if frontend_build.exists():
        app.mount("/", StaticFiles(directory=str(frontend_build), html=True), name="frontend")

    @app.get("/ping")
    def ping():
        return {"status": "pong", "service": "InstaMate"}

    return app


app = create_app()
