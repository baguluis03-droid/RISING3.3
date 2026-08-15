"""Runtime middleware for the central online Rising Star API.

The middleware is deliberately observational: it never retries or replays
requests, so write commands such as advance-week and payments remain governed
by their existing idempotency rules.
"""
from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

try:
    from runtime_settings import RuntimeSettings
except ImportError:  # package import in unit tests
    from .runtime_settings import RuntimeSettings


def install_runtime_middleware(
    app: FastAPI,
    settings: RuntimeSettings,
    *,
    logger: logging.Logger,
) -> None:
    """Install CORS, host validation, request timing and safe headers."""
    app.add_middleware(
        CORSMiddleware,
        allow_credentials=True,
        allow_origins=list(settings.cors_origins),
        allow_origin_regex=settings.cors_origin_regex,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Server-Timing"],
        max_age=600,
    )
    if settings.allowed_hosts and settings.allowed_hosts != ("*",):
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=list(settings.allowed_hosts),
        )

    @app.middleware("http")
    async def runtime_observability(request: Request, call_next):
        request_id = str(request.headers.get("x-request-id") or "").strip()
        if (
            not request_id
            or len(request_id) > 96
            or any(ch.isspace() for ch in request_id)
        ):
            request_id = str(uuid.uuid4())

        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

        response.headers["X-Request-ID"] = request_id
        response.headers["Server-Timing"] = f"app;dur={elapsed_ms:.2f}"
        if settings.security_headers_enabled:
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("Referrer-Policy", "no-referrer")
            response.headers.setdefault("X-Frame-Options", "DENY")

        if elapsed_ms >= settings.slow_request_ms:
            logger.warning(
                "slow_request method=%s path=%s status=%s elapsed_ms=%.2f request_id=%s",
                request.method,
                request.url.path,
                response.status_code,
                elapsed_ms,
                request_id,
            )
        return response
