from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.tools.business import ToolError, approve_report_draft
from app.tools.schemas import AgentRunRequest

router = APIRouter(tags=["agent"])


class AgentApproveRequest(BaseModel):
    draft_id: str = Field(min_length=1, max_length=128)
    approver: str = Field(min_length=1, max_length=64)


@router.post("/agent/run")
async def agent_run(request: AgentRunRequest) -> dict:
    from app.agents.workflow import run_agent

    return await run_agent(
        task=request.task,
        user_role=request.user_role,
        batch_id=request.batch_id,
        auto_approve=request.auto_approve,
    )


@router.post("/agent/approve")
async def agent_approve(request: AgentApproveRequest) -> dict:
    try:
        return approve_report_draft(request.draft_id, request.approver)
    except ToolError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
