from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.rag.service import RAGService

router = APIRouter(tags=["chat"])

_service: RAGService | None = None


def get_rag_service() -> RAGService:
    global _service
    if _service is None:
        _service = RAGService()
    return _service


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    user_role: str = "quality_engineer"
    mode: Literal["vector", "hybrid", "hybrid_rerank"] = "hybrid_rerank"
    top_k: int = Field(default=5, ge=1, le=10)
    return_debug: bool = False


class Citation(BaseModel):
    index: int
    chunk_id: str | None = None
    doc_id: str | None = None
    version: str | None = None
    title: str | None = None
    heading: str | None = None
    effective_date: str | None = None
    doc_type: str | None = None
    score: float | None = None


class ChatResponse(BaseModel):
    answer: str
    refused: bool
    refusal_reason: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    retrieval_mode: str
    retrieval_score: float
    prompt_version: str
    model: str
    llm_fallback: bool = False
    degradations: list[str] = Field(default_factory=list)
    cache_hit: bool = False
    cache_backend: str = "memory"
    token_usage: dict[str, int] = Field(default_factory=dict)
    latency_ms: float
    retrieved_chunks: list[dict] | None = None


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    service = get_rag_service()
    payload = await service.ask(
        question=request.question,
        user_role=request.user_role,
        mode=request.mode,
        top_k=request.top_k,
        return_debug=request.return_debug,
    )
    return ChatResponse(**payload)
