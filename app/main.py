import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.agent import router as agent_router
from app.api.routes.chat import router as chat_router
from app.api.routes.health import router as health_router
from app.api.routes.observability import router as observability_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.observability.metrics import record_request
from app.observability.trace import (
    record_event,
    reset_fault_mode,
    reset_trace_id,
    set_fault_mode,
    set_trace_id,
)

try:
    from prometheus_client import make_asgi_app
except ImportError:  # pragma: no cover
    make_asgi_app = None

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info("Starting %s in %s mode", settings.app_name, settings.app_env)
    yield
    logger.info("Stopping %s", settings.app_name)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "FabCopilot 半导体工艺质量智能助手：RAG 知识问答、"
            "SPC 异常分析 Agent 与质量报告草稿。"
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        trace_token = set_trace_id(request_id)
        fault_token = set_fault_mode(request.headers.get("X-Fault-Mode", ""))
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            reset_fault_mode(fault_token)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Trace-ID"] = request_id
        record_request(request.method, request.url.path, response.status_code, duration_ms)
        record_event(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=duration_ms,
        )
        reset_trace_id(trace_token)
        logger.info(
            "request_id=%s method=%s path=%s status=%s duration_ms=%s",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
        )
        return response

    app.include_router(health_router, prefix=settings.api_prefix)
    app.include_router(chat_router, prefix=settings.api_prefix)
    app.include_router(agent_router, prefix=settings.api_prefix)
    app.include_router(observability_router, prefix=settings.api_prefix)
    if make_asgi_app is not None:
        app.mount("/metrics", make_asgi_app())

    @app.get("/", tags=["meta"])
    async def root() -> dict:
        return {
            "name": settings.app_name,
            "version": "0.1.0",
            "docs": "/docs",
            "health": f"{settings.api_prefix}/health",
        }

    return app


app = create_app()
