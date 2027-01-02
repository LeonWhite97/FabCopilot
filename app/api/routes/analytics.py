from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.observability.trace import record_event
from app.observability.tracing import span
from app.tools.nl2sql import get_nl2sql

router = APIRouter(prefix="/analytics", tags=["analytics"])


class NL2SQLRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=20, ge=1, le=100)


class NL2SQLResponse(BaseModel):
    question: str
    refused: bool
    refusal_reason: str | None = None
    answer: str
    intent: str | None = None
    description: str = ""
    sql: str | None = None
    params: list[Any] = Field(default_factory=list)
    tables: list[str] = Field(default_factory=list)
    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    row_count: int = 0
    latency_ms: float = 0.0
    execution_ms: float = 0.0
    source: str = "synthetic_csv"


@router.post("/nl2sql", response_model=NL2SQLResponse)
async def nl2sql_query(request: NL2SQLRequest) -> NL2SQLResponse:
    engine = get_nl2sql()
    with span("nl2sql.execute", question=request.question[:120], limit=request.limit) as current:
        result = engine.ask(request.question, limit=request.limit)
        current.set_attribute("intent", result.get("intent") or "")
        current.set_attribute("refused", bool(result.get("refused")))
        current.set_attribute("row_count", result.get("row_count", 0))
    record_event(
        "nl2sql",
        question=request.question,
        intent=result.get("intent"),
        refused=bool(result.get("refused")),
        refusal_reason=result.get("refusal_reason"),
        row_count=result.get("row_count", 0),
        execution_ms=result.get("execution_ms", 0.0),
        latency_ms=result.get("latency_ms", 0.0),
    )
    return NL2SQLResponse(**result)
