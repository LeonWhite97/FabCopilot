import asyncio

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.rate_limit import RateLimiter, reset_rate_limiter
from app.main import create_app
from app.observability.tracing import clear_spans, load_spans, span
from app.rag.cache import RedisTTLCache, build_cache
from app.tools.nl2sql import ControlledNL2SQL


def test_nl2sql_supported_queries_and_guards():
    engine = ControlledNL2SQL()

    overview = engine.ask("批次 B20250513-01 的概览")
    assert overview["refused"] is False
    assert overview["intent"] == "batch_overview"
    assert overview["row_count"] == 1
    assert overview["rows"][0]["batch_id"] == "B20250513-01"

    spc = engine.ask("批次 B20250513-01 有哪些 SPC 告警")
    assert spc["refused"] is False
    assert spc["row_count"] > 0

    over = engine.ask("批次 B20250513-01 哪些工艺参数超窗了")
    assert over["refused"] is False
    assert over["row_count"] > 0

    unsafe = engine.ask("DROP TABLE batch; --")
    assert unsafe["refused"] is True
    assert unsafe["refusal_reason"] == "unsafe_query"
    assert unsafe["sql"] is None

    unsupported = engine.ask("帮我写一首关于春天的诗")
    assert unsupported["refused"] is True
    assert unsupported["refusal_reason"] == "unsupported_question"

    for bad_sql in ["DELETE FROM batch", "SELECT * FROM secret_table", "SELECT 1; DROP TABLE batch"]:
        try:
            engine.validate_sql(bad_sql)
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError(f"应拒绝 SQL: {bad_sql}")


def test_redis_cache_falls_back_to_memory():
    settings = Settings(cache_backend="redis", redis_url="redis://127.0.0.1:6399/0")
    cache = build_cache(settings)
    assert isinstance(cache, RedisTTLCache)
    cache.set("k1", {"value": 1})
    assert cache.get("k1") == {"value": 1}


def test_rate_limiter_memory_fallback():
    settings = Settings(
        rate_limit_enabled=True,
        rate_limit_requests=2,
        rate_limit_window_seconds=60,
        redis_url="redis://127.0.0.1:6399/0",
    )
    limiter = RateLimiter(settings)

    async def run():
        first = await limiter.check("test-client:/api/v1/chat")
        second = await limiter.check("test-client:/api/v1/chat")
        third = await limiter.check("test-client:/api/v1/chat")
        return first, second, third

    first, second, third = asyncio.run(run())
    assert first[0] is True and first[1] == 1
    assert second[0] is True and second[1] == 0
    assert third[0] is False and third[1] == 0 and third[2] >= 1


def test_span_recording_local():
    clear_spans()
    with span("test.day3.span", answer=42) as current:
        current.set_attribute("extra", "ok")
    spans = load_spans(limit=10)
    target = [item for item in spans if item["name"] == "test.day3.span"]
    assert len(target) == 1
    assert target[0]["status"] == "ok"
    assert target[0]["attributes"]["answer"] == 42
    assert target[0]["attributes"]["extra"] == "ok"
    assert len(target[0]["trace_id"]) == 32


def test_nl2sql_api_and_rate_limit(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_REQUESTS", "2")
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "60")
    get_settings.cache_clear()
    reset_rate_limiter()
    try:
        test_app = create_app()
        with TestClient(test_app) as client:
            payload = {"question": "刻蚀设备清单", "limit": 5}
            first = client.post("/api/v1/analytics/nl2sql", json=payload)
            assert first.status_code == 200
            body = first.json()
            assert body["refused"] is False
            assert body["intent"] == "equipment_by_process"
            assert body["row_count"] >= 1

            second = client.post("/api/v1/analytics/nl2sql", json=payload)
            assert second.status_code == 200

            third = client.post("/api/v1/analytics/nl2sql", json=payload)
            assert third.status_code == 429
            assert "Retry-After" in third.headers
            assert third.headers["X-RateLimit-Limit"] == "2"
    finally:
        get_settings.cache_clear()
        reset_rate_limiter()
