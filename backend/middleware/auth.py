"""
InstaMate — Localhost-Only Auth Middleware
Rejects any request not originating from 127.0.0.1.
The dashboard should never be exposed to the internet.
"""
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


class LocalhostOnlyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        client_host = request.client.host if request.client else ""
        if client_host not in ("127.0.0.1", "::1", "localhost"):
            return JSONResponse(
                status_code=403,
                content={
                    "detail": "Access denied — dashboard is localhost only",
                    "client": client_host,
                },
            )
        return await call_next(request)
