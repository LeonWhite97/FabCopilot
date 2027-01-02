import os

from fastapi import APIRouter, Query

from app.observability.metrics import summarize_traces
from app.observability.trace import load_traces
from app.observability.tracing import SPAN_FILE, load_spans

router = APIRouter(tags=["observability"])


@router.get("/observability/summary")
async def observability_summary(limit: int = Query(default=1000, ge=1, le=5000)) -> dict:
    return summarize_traces(limit=limit)


@router.get("/observability/traces")
async def observability_traces(limit: int = Query(default=50, ge=1, le=500)) -> dict:
    return {"traces": load_traces(limit=limit)}


@router.get("/observability/spans")
async def observability_spans(limit: int = Query(default=100, ge=1, le=500)) -> dict:
    return {
        "spans": load_spans(limit=limit),
        "local_file": str(SPAN_FILE),
        "otlp_configured": bool(os.getenv("OTLP_TRACES_ENDPOINT", "").strip()),
        "note": "本地 span 始终可用；配置 OTLP_TRACES_ENDPOINT 后可上报 Phoenix/Langfuse。",
    }
