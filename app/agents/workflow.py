"""LangGraph Agent 工作流：Supervisor 编排异常分析与检索问答。"""

from __future__ import annotations

import asyncio
import re
import time
from functools import lru_cache
from typing import Any, TypedDict

from app.observability.metrics import record_tool
from app.observability.trace import get_fault_mode, record_event
from app.rag.service import RAGService
from app.tools.business import (
    approve_report_draft,
    compare_batches,
    create_report_draft,
    query_spc,
    search_knowledge,
    trace_batch,
)

try:  # LangGraph 不可用时使用等价的顺序状态机
    from langgraph.graph import END, StateGraph

    LANGGRAPH_AVAILABLE = True
except Exception:  # pragma: no cover - 依赖可选
    END = "__end__"
    StateGraph = None
    LANGGRAPH_AVAILABLE = False

BATCH_ID_PATTERN = re.compile(r"B\d{8}-\d{2}")
EQUIPMENT_PATTERN = re.compile(r"EQ-[A-Z]+-\d{2}")


class AgentState(TypedDict, total=False):
    task: str
    user_role: str
    batch_id: str | None
    equipment_id: str | None
    auto_approve: bool
    intent: str
    plan: list[str]
    steps: list[dict[str, Any]]
    findings: list[str]
    errors: list[str]
    spc_result: dict[str, Any] | None
    trace_result: dict[str, Any] | None
    compare_result: dict[str, Any] | None
    knowledge_result: dict[str, Any] | None
    qa_result: dict[str, Any] | None
    draft: dict[str, Any] | None
    answer: str
    status: str
    requires_human_approval: bool


def _step(state: dict[str, Any], node: str, status: str, detail: str, started: float) -> list[dict]:
    steps = list(state.get("steps") or [])
    steps.append(
        {
            "node": node,
            "status": status,
            "detail": detail,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        }
    )
    return steps


async def _run_sync_tool(name: str, func, retries: int = 2, timeout: float = 3.0, **kwargs) -> dict[str, Any]:
    started = time.perf_counter()
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            if get_fault_mode() == "tool_timeout" and name in {
                "query_spc",
                "trace_batch",
                "compare_batches",
                "create_report_draft",
                "approve_report_draft",
            }:
                raise TimeoutError(f"injected timeout for {name}")
            result = await asyncio.wait_for(asyncio.to_thread(func, **kwargs), timeout=timeout)
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            record_tool(name, True)
            record_event(
                "tool",
                tool=name,
                ok=True,
                attempts=attempt,
                duration_ms=duration_ms,
            )
            return {
                "ok": True,
                "tool": name,
                "result": result,
                "attempts": attempt,
                "duration_ms": duration_ms,
            }
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            await asyncio.sleep(0.05 * attempt)
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    error = f"{type(last_error).__name__}: {last_error}"
    record_tool(name, False)
    record_event(
        "tool",
        tool=name,
        ok=False,
        attempts=retries,
        duration_ms=duration_ms,
        error=error,
    )
    return {
        "ok": False,
        "tool": name,
        "error": error,
        "attempts": retries,
        "duration_ms": duration_ms,
    }


async def supervisor_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    task = state.get("task", "").strip()
    batch_id = state.get("batch_id") or None
    if not batch_id:
        match = BATCH_ID_PATTERN.search(task)
        batch_id = match.group(0) if match else None
    equipment_match = EQUIPMENT_PATTERN.search(task)
    equipment_id = state.get("equipment_id") or (
        equipment_match.group(0) if equipment_match else None
    )

    anomaly_keywords = ["SPC", "spc", "预警", "异常", "原因", "影响范围", "分析", "告警"]
    is_anomaly = any(keyword in task for keyword in anomaly_keywords)

    if is_anomaly and not batch_id:
        intent = "clarify"
        plan = ["clarify"]
        detail = "异常分析任务缺少批次号，先向用户澄清"
    elif is_anomaly:
        intent = "anomaly_analysis"
        plan = [
            "query_spc",
            "trace_batch",
            "compare_batches",
            "search_knowledge",
            "create_report_draft",
            "human_approval",
        ]
        detail = f"识别为异常分析任务，批次={batch_id}"
    else:
        intent = "knowledge_qa"
        plan = ["retrieve_qa"]
        detail = "识别为知识问答任务"

    return {
        "intent": intent,
        "batch_id": batch_id,
        "equipment_id": equipment_id,
        "plan": plan,
        "steps": _step(state, "supervisor", "ok", detail, started),
        "findings": list(state.get("findings") or []),
        "errors": list(state.get("errors") or []),
        "status": "running",
        "requires_human_approval": False,
    }


async def qa_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    service = RAGService()
    result = await service.ask(
        question=state["task"],
        user_role=state.get("user_role", "quality_engineer"),
        mode="hybrid_rerank",
        top_k=5,
    )
    detail = "回答完成" if not result["refused"] else f"拒答: {result['refusal_reason']}"
    return {
        "qa_result": result,
        "answer": result["answer"],
        "status": "refused" if result["refused"] else "completed",
        "steps": _step(state, "retrieve_qa_agent", "ok", detail, started),
    }


async def clarify_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    answer = (
        "异常分析需要明确的批次号，例如 B20250513-01。"
        "请补充批次号后我再继续查询 SPC 告警、批次追溯和同条件对比。"
    )
    return {
        "answer": answer,
        "status": "needs_clarification",
        "steps": _step(state, "clarify", "ok", "缺少批次号，已请求用户补充", started),
    }


async def spc_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    run = await _run_sync_tool(
        "query_spc",
        query_spc,
        batch_id=state.get("batch_id"),
        equipment_id=None if state.get("batch_id") else state.get("equipment_id"),
        limit=20,
    )
    if not run["ok"]:
        errors = list(state.get("errors") or []) + [f"query_spc: {run['error']}"]
        findings = list(state.get("findings") or []) + [
            f"SPC 查询工具失败（{run['error']}），告警证据缺失，按未知风险人工确认。"
        ]
        return {
            "errors": errors,
            "findings": findings,
            "spc_result": {"error": run["error"]},
            "steps": _step(state, "query_spc_tool", "error", run["error"], started),
        }
    result = run["result"]
    findings = list(state.get("findings") or [])
    high_risk = [
        s for s in result["signals"] if s["severity"] == "高风险"
    ]
    findings.append(
        f"SPC 共命中 {result['total']} 条信号，其中高风险 {len(high_risk)} 条；"
        f"规则类型包括：{', '.join(sorted({s['rule_type'] for s in result['signals']})) or '无'}。"
    )
    return {
        "spc_result": result,
        "findings": findings,
        "steps": _step(state, "query_spc_tool", "ok", f"返回 {result['returned']} 条信号", started),
    }


async def trace_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    batch_id = state.get("batch_id")
    run = await _run_sync_tool("trace_batch", trace_batch, batch_id=batch_id)
    if not run["ok"]:
        errors = list(state.get("errors") or []) + [f"trace_batch: {run['error']}"]
        findings = list(state.get("findings") or []) + [
            f"批次追溯工具失败（{run['error']}），影响范围暂无法确认，按未知风险人工确认。"
        ]
        return {
            "errors": errors,
            "findings": findings,
            "trace_result": {"error": run["error"]},
            "steps": _step(state, "trace_batch_tool", "error", run["error"], started),
        }
    result = run["result"]
    summary = result["summary"]
    findings = list(state.get("findings") or [])
    over = result.get("over_window_params") or []
    over_text = "、".join(
        f"{item['param_name']}={item['param_value']}{item['unit']}" for item in over[:3]
    ) or "无"
    findings.append(
        f"批次 {batch_id} 状态为 {result['batch']['status']}，设备 {result['batch']['equipment_id']}，"
        f"检测 {summary['inspection_count']} 条，异常 {summary['failed_inspections']} 条、"
        f"待复核 {summary['review_inspections']} 条，参数超窗 {summary['over_window_param_count']} 个（{over_text}）。"
    )
    return {
        "trace_result": result,
        "findings": findings,
        "steps": _step(state, "trace_batch_tool", "ok", "批次追溯完成", started),
    }


async def compare_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    batch_id = state.get("batch_id")
    run = await _run_sync_tool("compare_batches", compare_batches, batch_id=batch_id)
    if not run["ok"]:
        errors = list(state.get("errors") or []) + [f"compare_batches: {run['error']}"]
        findings = list(state.get("findings") or []) + [
            f"同条件对比工具失败（{run['error']}），无法判断是否共性异常，按未知风险人工确认。"
        ]
        return {
            "errors": errors,
            "findings": findings,
            "compare_result": {"error": run["error"]},
            "steps": _step(state, "compare_batches_tool", "error", run["error"], started),
        }
    result = run["result"]
    findings = list(state.get("findings") or [])
    if result["comparison_count"] == 0:
        findings.append("没有找到同条件对照批次，按未知风险处理，不输出“风险低”结论。")
    else:
        rates = "、".join(
            f"{item['batch_id']}:{item['abnormal_rate']}"
            for item in result["comparisons"][:3]
        )
        findings.append(
            f"找到 {result['comparison_count']} 个同条件对照批次，异常检测率分别为 {rates}；"
            f"目标批次异常检测率为 {result['target']['abnormal_rate']}。"
        )
    return {
        "compare_result": result,
        "findings": findings,
        "steps": _step(state, "compare_batches_tool", "ok", "同条件批次对比完成", started),
    }


async def knowledge_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    query = f"{state['task']} 批次 {state.get('batch_id')} 工艺 质量 处置"
    try:
        result = await asyncio.wait_for(
            search_knowledge(
                query=query,
                user_role=state.get("user_role", "quality_engineer"),
                mode="hybrid_rerank",
                top_k=5,
            ),
            timeout=5.0,
        )
    except Exception as exc:  # noqa: BLE001
        errors = list(state.get("errors") or []) + [f"search_knowledge: {exc}"]
        findings = list(state.get("findings") or []) + [
            f"知识检索工具失败（{exc}），无现行依据，建议人工确认。"
        ]
        return {
            "errors": errors,
            "findings": findings,
            "knowledge_result": {"sufficient": False, "error": str(exc)},
            "steps": _step(state, "search_knowledge_tool", "error", str(exc), started),
        }
    findings = list(state.get("findings") or [])
    if result["sufficient"]:
        titles = "；".join(
            f"《{c['title']}》v{c['version']} {c['heading']}"
            for c in result["citations"][:3]
        )
        findings.append(f"知识库命中现行依据：{titles}。")
        status = "ok"
        detail = f"命中 {len(result['citations'])} 条引用"
    else:
        reason = result.get("refusal_reason") or "no_evidence"
        findings.append(f"知识库证据不足（{reason}），不生成确定性处置依据，建议人工确认。")
        status = "degraded"
        detail = f"证据不足: {reason}"
    return {
        "knowledge_result": result,
        "findings": findings,
        "steps": _step(state, "search_knowledge_tool", status, detail, started),
    }


async def report_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    batch_id = state.get("batch_id")
    if not batch_id:
        return {
            "steps": _step(state, "report_draft", "error", "缺少批次号", started),
            "status": "failed",
        }
    knowledge = state.get("knowledge_result") or {}
    citations = knowledge.get("citations") or []
    findings = list(state.get("findings") or [])
    run = await _run_sync_tool(
        "create_report_draft",
        create_report_draft,
        batch_id=batch_id,
        question=state["task"],
        findings=findings,
        citations=citations,
        user_role=state.get("user_role", "quality_engineer"),
        require_approval=True,
    )
    if not run["ok"]:
        errors = list(state.get("errors") or []) + [f"create_report_draft: {run['error']}"]
        answer = (
            f"已完成批次 {batch_id} 的异常分析，但报告草稿生成失败（{run['error']}）。\n"
            + "\n".join(f"- {item}" for item in findings)
            + "\n\n当前证据不完整，按人工确认处理，AI 未执行任何高风险动作。"
        )
        return {
            "errors": errors,
            "answer": answer,
            "status": "pending_approval",
            "requires_human_approval": True,
            "steps": _step(state, "report_draft", "error", run["error"], started),
        }
    draft = run["result"]
    answer = (
        f"已完成批次 {batch_id} 的异常分析，共形成 {len(findings)} 条关键发现。\n"
        + "\n".join(f"- {item}" for item in findings)
        + f"\n\n已生成报告草稿 {draft['draft_id']}，状态为 {draft['status']}。"
        "AI 只生成建议和草稿，未执行冻结、放行、停线等动作，需人工确认。"
    )
    return {
        "draft": draft,
        "answer": answer,
        "status": "pending_approval",
        "requires_human_approval": True,
        "steps": _step(state, "report_draft", "ok", f"生成草稿 {draft['draft_id']}", started),
    }


async def approval_node(state: AgentState) -> dict[str, Any]:
    started = time.perf_counter()
    draft = state.get("draft") or {}
    if not draft:
        if state.get("status") == "pending_approval":
            return {
                "status": "pending_approval",
                "requires_human_approval": True,
                "steps": _step(
                    state,
                    "human_approval",
                    "waiting",
                    "草稿生成失败，保留分析发现并等待人工确认",
                    started,
                ),
            }
        return {
            "steps": _step(state, "human_approval", "error", "没有可审批草稿", started),
            "status": "failed",
        }
    if not state.get("auto_approve", False):
        return {
            "status": "pending_approval",
            "requires_human_approval": True,
            "steps": _step(
                state,
                "human_approval",
                "waiting",
                "等待人工确认（未自动执行任何高风险动作）",
                started,
            ),
        }
    run = await _run_sync_tool(
        "approve_report_draft",
        approve_report_draft,
        draft_id=draft["draft_id"],
        approver="demo-auto-approver",
    )
    if not run["ok"]:
        return {
            "steps": _step(state, "human_approval", "error", run["error"], started),
            "status": "pending_approval",
        }
    return {
        "draft": run["result"],
        "status": "approved",
        "requires_human_approval": True,
        "steps": _step(state, "human_approval", "ok", "已由演示审批人确认", started),
    }


def route_after_supervisor(state: AgentState) -> str:
    intent = state.get("intent")
    if intent == "knowledge_qa":
        return "qa"
    if intent == "clarify":
        return "clarify"
    return "spc"


@lru_cache(maxsize=1)
def get_langgraph_app():
    if not LANGGRAPH_AVAILABLE:
        return None
    graph = StateGraph(AgentState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("qa", qa_node)
    graph.add_node("clarify", clarify_node)
    graph.add_node("spc", spc_node)
    graph.add_node("trace", trace_node)
    graph.add_node("compare", compare_node)
    graph.add_node("knowledge", knowledge_node)
    graph.add_node("report", report_node)
    graph.add_node("approval", approval_node)

    graph.set_entry_point("supervisor")
    graph.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        {"qa": "qa", "clarify": "clarify", "spc": "spc"},
    )
    graph.add_edge("qa", END)
    graph.add_edge("clarify", END)
    graph.add_edge("spc", "trace")
    graph.add_edge("trace", "compare")
    graph.add_edge("compare", "knowledge")
    graph.add_edge("knowledge", "report")
    graph.add_edge("report", "approval")
    graph.add_edge("approval", END)
    return graph.compile()


async def _run_fallback(initial: AgentState) -> AgentState:
    state: AgentState = dict(initial)
    state.update(await supervisor_node(state))
    route = route_after_supervisor(state)
    if route == "qa":
        state.update(await qa_node(state))
    elif route == "clarify":
        state.update(await clarify_node(state))
    else:
        for node in (spc_node, trace_node, compare_node, knowledge_node, report_node, approval_node):
            state.update(await node(state))
    return state


async def run_agent(
    task: str,
    user_role: str = "quality_engineer",
    batch_id: str | None = None,
    auto_approve: bool = False,
) -> dict[str, Any]:
    initial: AgentState = {
        "task": task,
        "user_role": user_role,
        "batch_id": batch_id,
        "auto_approve": auto_approve,
        "steps": [],
        "findings": [],
        "errors": [],
        "status": "running",
    }
    app = get_langgraph_app()
    if app is not None:
        final_state: dict[str, Any] = await app.ainvoke(initial)
    else:
        final_state = await _run_fallback(initial)  # type: ignore[assignment]

    record_event(
        "agent",
        intent=final_state.get("intent"),
        batch_id=final_state.get("batch_id"),
        status=final_state.get("status"),
        step_count=len(final_state.get("steps", [])),
        error_count=len(final_state.get("errors", [])),
        requires_human_approval=bool(final_state.get("requires_human_approval", False)),
        workflow_engine="langgraph" if LANGGRAPH_AVAILABLE else "builtin_fallback",
    )

    return {
        "task": task,
        "intent": final_state.get("intent"),
        "batch_id": final_state.get("batch_id"),
        "plan": final_state.get("plan", []),
        "status": final_state.get("status"),
        "requires_human_approval": bool(final_state.get("requires_human_approval", False)),
        "answer": final_state.get("answer", ""),
        "findings": final_state.get("findings", []),
        "steps": final_state.get("steps", []),
        "errors": final_state.get("errors", []),
        "draft": final_state.get("draft"),
        "qa_result": final_state.get("qa_result"),
        "spc_result": final_state.get("spc_result"),
        "trace_result": final_state.get("trace_result"),
        "compare_result": final_state.get("compare_result"),
        "knowledge_result": final_state.get("knowledge_result"),
        "workflow_engine": "langgraph" if LANGGRAPH_AVAILABLE else "builtin_fallback",
    }
