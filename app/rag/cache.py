"""响应缓存：默认进程内 TTL；可选 Redis，Redis 不可用时自动回退内存。"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any

logger = logging.getLogger(__name__)


class TTLCache:
    backend = "memory"

    def __init__(self, ttl_seconds: int = 300, max_size: int = 512) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_size = max_size
        self._store: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        now = time.time()
        with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at < now:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            if len(self._store) >= self.max_size:
                oldest_key = min(self._store, key=lambda k: self._store[k][0])
                self._store.pop(oldest_key, None)
            self._store[key] = (time.time() + self.ttl_seconds, value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


class RedisTTLCache:
    """Redis 响应缓存，带短暂熔断：Redis 异常时降级为进程内 TTL 缓存。"""

    backend = "redis"

    def __init__(
        self,
        redis_url: str,
        ttl_seconds: int = 300,
        max_size: int = 512,
        prefix: str = "fabcopilot:rag:",
        connect_timeout: float = 0.3,
    ) -> None:
        self.redis_url = redis_url
        self.ttl_seconds = ttl_seconds
        self.prefix = prefix
        self.fallback = TTLCache(ttl_seconds=ttl_seconds, max_size=max_size)
        self._client = None
        self._down_until = 0.0
        self._lock = threading.Lock()
        try:
            import redis

            self._client = redis.Redis.from_url(
                redis_url,
                socket_connect_timeout=connect_timeout,
                socket_timeout=connect_timeout,
                decode_responses=True,
            )
        except Exception as exc:  # pragma: no cover - 依赖缺失/配置错误
            logger.warning("Redis cache 初始化失败，使用内存缓存: %s", exc)

    def _redis_available(self) -> bool:
        return self._client is not None and time.time() >= self._down_until

    def _mark_down(self, exc: Exception) -> None:
        logger.warning("Redis cache 不可用，30 秒内回退内存缓存: %s", exc)
        self._down_until = time.time() + 30

    def get(self, key: str) -> Any | None:
        if self._redis_available():
            try:
                raw = self._client.get(self.prefix + key)
                if raw is None:
                    return None
                return json.loads(raw)
            except Exception as exc:  # noqa: BLE001
                self._mark_down(exc)
        return self.fallback.get(key)

    def set(self, key: str, value: Any) -> None:
        if self._redis_available():
            try:
                self._client.setex(
                    self.prefix + key,
                    self.ttl_seconds,
                    json.dumps(value, ensure_ascii=False, default=str),
                )
                return
            except Exception as exc:  # noqa: BLE001
                self._mark_down(exc)
        self.fallback.set(key, value)

    def clear(self) -> None:
        self.fallback.clear()
        if self._redis_available():
            try:
                keys = self._client.keys(self.prefix + "*")
                if keys:
                    self._client.delete(*keys)
            except Exception as exc:  # noqa: BLE001
                self._mark_down(exc)


def build_cache(settings) -> TTLCache | RedisTTLCache:
    backend = (getattr(settings, "cache_backend", "memory") or "memory").lower()
    if backend == "redis":
        return RedisTTLCache(
            redis_url=settings.redis_url,
            ttl_seconds=settings.cache_ttl_seconds,
            max_size=settings.cache_max_size,
        )
    return TTLCache(
        ttl_seconds=settings.cache_ttl_seconds,
        max_size=settings.cache_max_size,
    )
