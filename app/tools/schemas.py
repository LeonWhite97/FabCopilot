"""Agent 工具参数与输出 Schema。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class QuerySPCArgs(BaseModel):
    equipment_id: str | None = None
    batch_id: str | None = None
    severity: Literal["关注", "预警", "高风险"] | None = None
    limit: int = Field(default=10, ge=1, le=50)


class TraceBatchArgs(BaseModel):
    batch_id: str = Field(min_length=1, max_length=64)


class CompareBatchesArgs(BaseModel):
    batch_id: str = Field(min_length=1, max_length=64)
    limit: int = Field(default=3, ge=1, le=5)


class SearchKnowledgeArgs(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    user_role: str = "quality_engineer"
    mode: Literal["vector", "hybrid", "hybrid_rerank"] = "hybrid_rerank"
    top_k: int = Field(default=5, ge=1, le=10)


class CreateReportDraftArgs(BaseModel):
    batch_id: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=1, max_length=1000)
    findings: list[str] = Field(default_factory=list)
    citations: list[dict] = Field(default_factory=list)
    user_role: str = "quality_engineer"
    require_approval: bool = True


class AgentRunRequest(BaseModel):
    task: str = Field(min_length=1, max_length=2000)
    user_role: str = "quality_engineer"
    batch_id: str | None = None
    auto_approve: bool = False
