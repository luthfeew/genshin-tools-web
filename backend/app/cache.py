"""Small cache abstraction with Redis and in-process fallback.

The in-process variant keeps the local/dev experience dependency-free while the
Redis variant is used in production (including serverless deployments, where
Upstash/Redis holds locks, QR state, and short-lived caches).
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Protocol

from app.core.config import settings


class CacheBackend(Protocol):
    async def get(self, key: str) -> str | None: ...
    async def set(self, key: str, value: str, ttl: int | None = None) -> None: ...
    async def delete(self, key: str) -> None: ...
    async def incr(self, key: str, ttl: int) -> int: ...


class MemoryCache:
    def __init__(self) -> None:
        self._data: dict[str, tuple[str, float | None]] = {}
        self._lock = asyncio.Lock()
        self._counters: dict[str, tuple[int, float]] = {}

    def _expired(self, expires: float | None) -> bool:
        return expires is not None and expires <= time.monotonic()

    async def get(self, key: str) -> str | None:
        async with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            value, expires = entry
            if self._expired(expires):
                self._data.pop(key, None)
                return None
            return value

    async def set(self, key: str, value: str, ttl: int | None = None) -> None:
        expires = time.monotonic() + ttl if ttl else None
        async with self._lock:
            self._data[key] = (value, expires)

    async def delete(self, key: str) -> None:
        async with self._lock:
            self._data.pop(key, None)

    async def incr(self, key: str, ttl: int) -> int:
        async with self._lock:
            count, expires = self._counters.get(key, (0, time.monotonic() + ttl))
            if expires <= time.monotonic():
                count, expires = 0, time.monotonic() + ttl
            count += 1
            self._counters[key] = (count, expires)
            return count


class RedisCache:
    def __init__(self, url: str) -> None:
        from redis.asyncio import Redis

        self._redis = Redis.from_url(url, decode_responses=True)

    async def get(self, key: str) -> str | None:
        return await self._redis.get(key)

    async def set(self, key: str, value: str, ttl: int | None = None) -> None:
        await self._redis.set(key, value, ex=ttl)

    async def delete(self, key: str) -> None:
        await self._redis.delete(key)

    async def incr(self, key: str, ttl: int) -> int:
        value = await self._redis.incr(key)
        if value == 1:
            await self._redis.expire(key, ttl)
        return int(value)


_backend: CacheBackend | None = None


def get_cache() -> CacheBackend:
    global _backend
    if _backend is None:
        _backend = RedisCache(settings.redis_url) if settings.redis_url else MemoryCache()
    return _backend


class CacheClient:
    """Typed helper on top of the cache backend."""

    def __init__(self, backend: CacheBackend | None = None) -> None:
        self.backend = backend or get_cache()

    async def get_json(self, key: str) -> Any | None:
        raw = await self.backend.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    async def set_json(self, key: str, value: Any, ttl: int) -> None:
        await self.backend.set(key, json.dumps(value, default=str), ttl=ttl)

    async def delete(self, key: str) -> None:
        await self.backend.delete(key)

    async def delete_prefix(self, prefix: str) -> None:
        # Only the in-memory backend supports cheap prefix deletion; for Redis we
        # track known keys via a set where it matters.
        backend = self.backend
        if isinstance(backend, MemoryCache):
            async with backend._lock:
                for key in [k for k in backend._data if k.startswith(prefix)]:
                    backend._data.pop(key, None)

    async def incr(self, key: str, ttl: int) -> int:
        return await self.backend.incr(key, ttl)

    @asynccontextmanager
    async def lock(self, name: str, timeout: float = 30.0) -> AsyncIterator[None]:
        """Serialise work per key in-process.

        When Redis is configured we additionally take a best-effort Redis lock so
        API and worker processes do not hit the same HoYoLAB account at once.
        """
        local = _local_lock(name)
        async with local:
            redis_lock = None
            if settings.redis_url:
                redis_lock = _redis_lock(name, timeout)
                acquired = await redis_lock.acquire(blocking_timeout=timeout)
                if not acquired:
                    redis_lock = None
            try:
                yield
            finally:
                if redis_lock is not None:
                    try:
                        await redis_lock.release()
                    except Exception:
                        pass


_local_locks: dict[str, asyncio.Lock] = {}


def _local_lock(name: str) -> asyncio.Lock:
    lock = _local_locks.get(name)
    if lock is None:
        lock = asyncio.Lock()
        _local_locks[name] = lock
    return lock


def _redis_lock(name: str, timeout: float):
    from redis.asyncio.lock import Lock

    backend = get_cache()
    if not isinstance(backend, RedisCache):
        return None
    return backend._redis.lock(f"lock:{name}", timeout=timeout, blocking_timeout=timeout)
