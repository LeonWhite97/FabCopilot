import asyncio

import redis.asyncio as aioredis
from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import engine

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "env": settings.app_env,
        "version": "0.1.0",
    }


async def _check_postgres() -> bool:
    try:
        async with engine.connect() as conn:
            await asyncio.wait_for(conn.execute(text("SELECT 1")), timeout=2)
        return True
    except Exception:
        return False


async def _check_redis() -> bool:
    client = aioredis.from_url(
        get_settings().redis_url,
        socket_connect_timeout=1,
        socket_timeout=1,
    )
    try:
        await asyncio.wait_for(client.ping(), timeout=2)
        return True
    except Exception:
        return False
    finally:
        await client.aclose()


@router.get("/ready")
async def ready(response: Response) -> dict:
    postgres_ok, redis_ok = await asyncio.gather(
        _check_postgres(),
        _check_redis(),
    )
    is_ready = postgres_ok and redis_ok
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ready" if is_ready else "degraded",
        "checks": {
            "postgres": postgres_ok,
            "redis": redis_ok,
        },
    }
