from fastapi import APIRouter, Query

from app.observability.metrics import summarize_traces
from app.observability.trace import load_traces

router = APIRouter(tags=["observability"])


@router.get("/observability/summary")
async def observability_summary(limit: int = Query(default=1000, ge=1, le=5000)) -> dict:
    return summarize_traces(limit=limit)


@router.get("/observability/traces")
async def observability_traces(limit: int = Query(default=50, ge=1, le=500)) -> dict:
    return {"traces": load_traces(limit=limit)}
