"""Small runtime performance primitives for hot read paths.

Sprint 2.4A keeps this intentionally framework-agnostic: routers may use the
TTL cache and stage timer, while ``server.py`` remains a thin bootstrap file.
The cache is process-local, bounded, stampede-safe and only used for derived
read models that can be rebuilt from MongoDB.
"""
from __future__ import annotations

import asyncio
import copy
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, Hashable, Optional, Tuple


@dataclass
class _Entry:
    expires_at: float
    value: Any


class AsyncTTLCache:
    """Bounded async TTL cache with in-flight request coalescing.

    Values are deep-copied on read/write so route handlers cannot accidentally
    mutate a shared cached payload. This is for small/medium JSON read models,
    not binary assets or authoritative game state.
    """

    def __init__(self, *, ttl_seconds: float, max_entries: int = 128) -> None:
        self.ttl_seconds = max(0.05, float(ttl_seconds))
        self.max_entries = max(1, int(max_entries))
        self._entries: "OrderedDict[Hashable, _Entry]" = OrderedDict()
        self._inflight: Dict[Hashable, asyncio.Task] = {}
        self.hits = 0
        self.misses = 0
        self.coalesced = 0

    def _prune(self, now: Optional[float] = None) -> None:
        now = time.monotonic() if now is None else now
        expired = [key for key, item in self._entries.items() if item.expires_at <= now]
        for key in expired:
            self._entries.pop(key, None)
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)

    def get(self, key: Hashable) -> Tuple[bool, Any]:
        now = time.monotonic()
        self._prune(now)
        item = self._entries.get(key)
        if item is None:
            self.misses += 1
            return False, None
        self._entries.move_to_end(key)
        self.hits += 1
        return True, copy.deepcopy(item.value)

    def set(self, key: Hashable, value: Any, *, ttl_seconds: Optional[float] = None) -> None:
        ttl = self.ttl_seconds if ttl_seconds is None else max(0.05, float(ttl_seconds))
        self._entries[key] = _Entry(time.monotonic() + ttl, copy.deepcopy(value))
        self._entries.move_to_end(key)
        self._prune()

    def invalidate(self, key: Optional[Hashable] = None, *, prefix: Optional[str] = None) -> None:
        if key is not None:
            self._entries.pop(key, None)
            return
        if prefix is not None:
            for existing in list(self._entries.keys()):
                if str(existing).startswith(prefix):
                    self._entries.pop(existing, None)
            return
        self._entries.clear()

    async def get_or_create(
        self,
        key: Hashable,
        factory: Callable[[], Awaitable[Any]],
        *,
        ttl_seconds: Optional[float] = None,
    ) -> Tuple[Any, bool, bool]:
        """Return ``(value, cache_hit, coalesced)``."""
        hit, value = self.get(key)
        if hit:
            return value, True, False

        task = self._inflight.get(key)
        if task is not None:
            self.coalesced += 1
            value = await task
            return copy.deepcopy(value), False, True

        async def _run() -> Any:
            produced = await factory()
            self.set(key, produced, ttl_seconds=ttl_seconds)
            return produced

        task = asyncio.create_task(_run())
        self._inflight[key] = task
        try:
            produced = await task
            return copy.deepcopy(produced), False, False
        finally:
            self._inflight.pop(key, None)

    def stats(self) -> Dict[str, int]:
        self._prune()
        return {
            "entries": len(self._entries),
            "inflight": len(self._inflight),
            "hits": int(self.hits),
            "misses": int(self.misses),
            "coalesced": int(self.coalesced),
        }


class StageTimer:
    """Collect cheap per-stage wall-clock timings for QA/debug payloads."""

    def __init__(self) -> None:
        self.started = time.perf_counter()
        self._last = self.started
        self.stages: Dict[str, float] = {}

    def mark(self, name: str) -> float:
        now = time.perf_counter()
        elapsed = round((now - self._last) * 1000.0, 2)
        self.stages[str(name)] = elapsed
        self._last = now
        return elapsed

    def total_ms(self) -> float:
        return round((time.perf_counter() - self.started) * 1000.0, 2)

    def payload(self, **extra: Any) -> Dict[str, Any]:
        return {
            "server_elapsed_ms": self.total_ms(),
            "stages_ms": dict(self.stages),
            **extra,
        }
