"""
InstaMate — Global Error Handler
Catches all unhandled exceptions and returns structured JSON.
Logs full stack trace to errors.log.
"""
from __future__ import annotations

import traceback
from datetime import datetime

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from backend.modules.logger import get_logger

log = get_logger("errors")


class GlobalErrorMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        try:
            return await call_next(request)
        except Exception as exc:
            tb = traceback.format_exc()
            log.error(f"Unhandled exception on {request.method} {request.url}: {exc}\n{tb}")
            return JSONResponse(
                status_code=500,
                content={
                    "detail": str(exc),
                    "type": type(exc).__name__,
                    "path": str(request.url),
                    "timestamp": datetime.utcnow().isoformat(),
                },
            )
