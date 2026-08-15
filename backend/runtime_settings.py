"""Runtime configuration and security policy for the online single-player app.

The current Rising Star architecture uses a central FastAPI/MongoDB backend.
This module keeps deployment/runtime policy out of ``server.py`` and makes
production defaults explicit without breaking local Expo development.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
import re
from typing import Optional, Tuple


_LOCAL_ORIGIN_REGEX = (
    r"^https?://(?:localhost|127\.0\.0\.1|10(?:\.\d{1,3}){3}|"
    r"192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})"
    r"(?::\d{1,5})?$"
)


def _split_csv(value: str | None) -> Tuple[str, ...]:
    values = []
    for item in str(value or "").split(","):
        normalized = item.strip().rstrip("/")
        if normalized and normalized not in values:
            values.append(normalized)
    return tuple(values)


def _truthy(value: str | None, *, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _bounded_int(value: str | None, *, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(str(value or "").strip())
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def _is_secure_origin(origin: str) -> bool:
    return bool(re.match(r"^https://[^\s/]+(?::\d{1,5})?$", origin, re.IGNORECASE))


@dataclass(frozen=True)
class RuntimeSettings:
    environment: str
    cors_origins: Tuple[str, ...]
    cors_origin_regex: Optional[str]
    allowed_hosts: Tuple[str, ...]
    slow_request_ms: int
    docs_enabled: bool
    security_headers_enabled: bool

    @property
    def production(self) -> bool:
        return self.environment == "production"

    def public_config(self) -> dict:
        return {
            "environment": self.environment,
            "online_required": True,
            "backend_authority": "central_fastapi_mongodb",
            "cors_policy": "explicit_production_origins" if self.production else "local_development_origins",
            "request_timing": True,
            "docs_enabled": self.docs_enabled,
        }


def load_runtime_settings() -> RuntimeSettings:
    environment = str(os.environ.get("RISING_ENV") or "development").strip().lower()
    if environment not in {"development", "test", "production"}:
        environment = "development"

    configured_origins = _split_csv(os.environ.get("RISING_CORS_ORIGINS"))
    if environment == "production":
        # Fail closed for browser clients unless deployment explicitly declares
        # HTTPS origins. Native Expo/Android requests are not browser-CORS bound.
        cors_origins = tuple(origin for origin in configured_origins if _is_secure_origin(origin))
        cors_origin_regex = None
    else:
        local_defaults = (
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8081",
            "http://127.0.0.1:8081",
        )
        cors_origins = tuple(dict.fromkeys((*local_defaults, *configured_origins)))
        cors_origin_regex = _LOCAL_ORIGIN_REGEX

    configured_hosts = _split_csv(os.environ.get("RISING_ALLOWED_HOSTS"))
    allowed_hosts = configured_hosts or (("*",) if environment != "production" else tuple())

    return RuntimeSettings(
        environment=environment,
        cors_origins=cors_origins,
        cors_origin_regex=cors_origin_regex,
        allowed_hosts=allowed_hosts,
        slow_request_ms=_bounded_int(
            os.environ.get("RISING_SLOW_REQUEST_MS"),
            default=1500,
            minimum=250,
            maximum=30000,
        ),
        docs_enabled=_truthy(
            os.environ.get("RISING_ENABLE_API_DOCS"),
            default=environment != "production",
        ),
        security_headers_enabled=_truthy(
            os.environ.get("RISING_SECURITY_HEADERS"),
            default=True,
        ),
    )
