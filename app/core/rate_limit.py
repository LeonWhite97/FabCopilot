"""API 限流：固定窗口计数，优先 Redis，不可用时回退进程内计数。"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class RateLimiter:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.limit = self.settings.rate_limit_requests
        self.window = self.settings.rate_limit_window_seconds
        self._memory: dict[str, tuple[int, float]] = {}
        self._lock = asyncio.Lock()
        self._redis: Any = None
        self._redis_down_until = 0.0
        try:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(
                self.settings.redis_url,
                socket_connect_timeout=0.2,
                socket_timeout=0.2,
                decode_responses=True,
            )
        except Exception as exc:  # pragma: no cover
            logger.warning("Redis 限流初始化失败，使用内存限流: %s", exc)

    async def check(self, key: str) -> tuple[bool, int, int]:
        """返回 (是否允许, 剩余次数, 重试等待秒数)。"""
        if self._redis is not None and time.time() >= self._redis_down_until:
            try:
                redis_key = f"fabcopilot:rl:{key}"
                count = await self._redis.incr(redis_key)
                if count == 1:
                    await self._redis.expire(redis_key, self.window)
                ttl = await self._redis.ttl(redis_key)
                remaining = max(self.limit - int(count), 0)
                return int(count) <= self.limit, remaining, max(int(ttl), 1)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Redis 限流不可用，30 秒内回退内存限流: %s", exc)
                self._redis_down_until = time.time() + 30

        now = time.time()
        async with self._lock:
            count, expires_at = self._memory.get(key, (0, now + self.window))
            if now >= expires_at:
                count, expires_at = 0, now + self.window
            count += 1
            self._memory[key] = (count, expires_at)
            # 防止 key 无限增长
            if len(self._memory) > 5000:
                self._memory = {k: v for k, v in self._memory.items() if v[1] > now}
        remaining = max(self.limit - count, 0)
        return count <= self.limit, remaining, max(int(expires_at - now), 1)


_limiter: RateLimiter | None = None


def get_rate_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = RateLimiter()
    return _limiter


def reset_rate_limiter() -> None:
    global _limiter
    _limiter = None
