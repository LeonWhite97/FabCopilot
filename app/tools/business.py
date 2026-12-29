"""Agent 白名单工具：SPC 查询、批次追溯、同条件对比、知识检索、报告草稿。"""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.rag.service import RAGService
from app.rag.store import PROJECT_ROOT, resolve_path
from app.tools.schemas import (
    CreateReportDraftArgs,
    QuerySPCArgs,
    TraceBatchArgs,
    CompareBatchesArgs,
    SearchKnowledgeArgs,
)


class ToolError(Exception):
    """工具执行失败，包含错误码与可读信息。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _data_path(filename: str) -> Path:
    settings = get_settings()
    return resolve_path(settings.data_dir) / "synthetic" / filename


@lru_cache(maxsize=16)
def _load_csv(filename: str) -> list[dict[str, str]]:
    path = _data_path(filename)
    if not path.exists():
        raise ToolError("DATA_NOT_FOUND", f"数据文件不存在: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _to_float(value: str | None) -> float | None:
    try:
        return float(value) if value not in {None, ""} else None
    except ValueError:
        return None


def query_spc(
    equipment_id: str | None = None,
    batch_id: str | None = None,
    severity: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    args = QuerySPCArgs(
        equipment_id=equipment_id,
        batch_id=batch_id,
        severity=severity,
        limit=limit,
    )
    rows = _load_csv("spc_signal.csv")
    filtered = []
    for row in rows:
        if args.equipment_id and row["equipment_id"] != args.equipment_id:
            continue
        if args.batch_id and row["batch_id"] != args.batch_id:
            continue
        if args.severity and row["severity"] != args.severity:
            continue
        filtered.append(
            {
                "signal_id": row["signal_id"],
                "batch_id": row["batch_id"],
                "equipment_id": row["equipment_id"],
                "process": row["process"],
                "parameter": row["parameter"],
                "signal_time": row["signal_time"],
                "rule_type": row["rule_type"],
                "severity": row["severity"],
                "value": _to_float(row["value"]),
                "control_limit": _to_float(row["control_limit"]),
                "spec_limit": _to_float(row["spec_limit"]),
                "status": row["status"],
            }
        )
    filtered.sort(key=lambda item: item["signal_time"], reverse=True)
    return {
        "total": len(filtered),
        "returned": min(len(filtered), args.limit),
        "signals": filtered[: args.limit],
        "source_table": "spc_signal",
    }


def trace_batch(batch_id: str) -> dict[str, Any]:
    args = TraceBatchArgs(batch_id=batch_id)
    batches = _load_csv("batch.csv")
    batch = next((row for row in batches if row["batch_id"] == args.batch_id), None)
    if batch is None:
        raise ToolError("BATCH_NOT_FOUND", f"未找到批次: {args.batch_id}")

    equipment = next(
        (row for row in _load_csv("equipment.csv") if row["equipment_id"] == batch["equipment_id"]),
        {},
    )
    inspections = [
        row for row in _load_csv("inspection_result.csv") if row["batch_id"] == args.batch_id
    ]
    params = [
        row for row in _load_csv("process_param.csv") if row["batch_id"] == args.batch_id
    ]
    signals = [
        row for row in _load_csv("spc_signal.csv") if row["batch_id"] == args.batch_id
    ]

    over_window = []
    for row in params:
        value = _to_float(row.get("param_value"))
        low = _to_float(row.get("lower_limit"))
        high = _to_float(row.get("upper_limit"))
        if value is not None and (
            (low is not None and value < low) or (high is not None and value > high)
        ):
            over_window.append(
                {
                    "param_name": row["param_name"],
                    "param_value": value,
                    "lower_limit": low,
                    "upper_limit": high,
                    "unit": row["unit"],
                    "timestamp": row["timestamp"],
                }
            )

    return {
        "batch": batch,
        "equipment": equipment,
        "inspections": inspections,
        "process_params": params,
        "spc_signals": signals,
        "over_window_params": over_window,
        "summary": {
            "quantity": int(batch.get("quantity") or 0),
            "inspection_count": len(inspections),
            "failed_inspections": sum(1 for r in inspections if r["result"] == "FAIL"),
            "review_inspections": sum(1 for r in inspections if r["result"] == "REVIEW"),
            "spc_signal_count": len(signals),
            "high_risk_signal_count": sum(1 for r in signals if r["severity"] == "高风险"),
            "over_window_param_count": len(over_window),
        },
    }


def compare_batches(batch_id: str, limit: int = 3) -> dict[str, Any]:
    args = CompareBatchesArgs(batch_id=batch_id, limit=limit)
    batches = _load_csv("batch.csv")
    target = next((row for row in batches if row["batch_id"] == args.batch_id), None)
    if target is None:
        raise ToolError("BATCH_NOT_FOUND", f"未找到批次: {args.batch_id}")

    inspections = _load_csv("inspection_result.csv")
    params = _load_csv("process_param.csv")
    signals = _load_csv("spc_signal.csv")

    def metrics(batch: dict[str, str]) -> dict[str, Any]:
        bid = batch["batch_id"]
        b_inspections = [r for r in inspections if r["batch_id"] == bid]
        b_params = [r for r in params if r["batch_id"] == bid]
        b_signals = [r for r in signals if r["batch_id"] == bid]
        over = 0
        for row in b_params:
            value = _to_float(row.get("param_value"))
            low = _to_float(row.get("lower_limit"))
            high = _to_float(row.get("upper_limit"))
            if value is not None and (
                (low is not None and value < low) or (high is not None and value > high)
            ):
                over += 1
        failed = sum(1 for r in b_inspections if r["result"] in {"FAIL", "REVIEW"})
        return {
            "batch_id": bid,
            "equipment_id": batch["equipment_id"],
            "material_lot": batch["material_lot"],
            "program_version": batch["program_version"],
            "status": batch["status"],
            "inspection_count": len(b_inspections),
            "abnormal_inspection_count": failed,
            "abnormal_rate": round(failed / max(len(b_inspections), 1), 3),
            "over_window_param_count": over,
            "high_risk_signal_count": sum(1 for r in b_signals if r["severity"] == "高风险"),
        }

    candidates = []
    for row in batches:
        if row["batch_id"] == args.batch_id:
            continue
        if row["process"] != target["process"]:
            continue
        similarity = 0
        if row["product_code"] == target["product_code"]:
            similarity += 2
        if row["material_lot"] == target["material_lot"]:
            similarity += 2
        if row["equipment_id"] == target["equipment_id"]:
            similarity += 1
        if row["program_version"] == target["program_version"]:
            similarity += 1
        candidates.append((similarity, row))
    candidates.sort(key=lambda item: item[0], reverse=True)

    target_metrics = metrics(target)
    comparisons = []
    for similarity, row in candidates[: args.limit]:
        item = metrics(row)
        item["similarity_score"] = similarity
        comparisons.append(item)

    return {
        "target": target_metrics,
        "comparisons": comparisons,
        "comparison_count": len(comparisons),
        "note": "无同条件对照批次时，不输出“风险低”结论，按未知风险处理。" if not comparisons else None,
    }


async def search_knowledge(
    query: str,
    user_role: str = "quality_engineer",
    mode: str = "hybrid_rerank",
    top_k: int = 5,
) -> dict[str, Any]:
    args = SearchKnowledgeArgs(
        query=query, user_role=user_role, mode=mode, top_k=top_k
    )
    service = RAGService()
    results = service.index.retrieve(
        query=args.query,
        mode=args.mode,
        user_role=args.user_role,
        top_k=args.top_k,
    )
    assessment = service.index.assess_evidence(args.query, results, user_role=args.user_role)
    citations = service.build_citations(results) if assessment.sufficient else []
    snippets = []
    for item in results[: args.top_k]:
        chunk = item["chunk"]
        snippets.append(
            {
                "doc_id": chunk.get("doc_id"),
                "version": chunk.get("version"),
                "title": chunk.get("title"),
                "heading": chunk.get("heading"),
                "content": chunk.get("content"),
                "score": item.get("rerank_score", item.get("score", 0.0)),
            }
        )
    return {
        "sufficient": assessment.sufficient,
        "refusal_reason": assessment.reason,
        "top_score": assessment.top_score,
        "citations": citations,
        "snippets": snippets if assessment.sufficient else [],
    }


def create_report_draft(
    batch_id: str,
    question: str,
    findings: list[str] | None = None,
    citations: list[dict] | None = None,
    user_role: str = "quality_engineer",
    require_approval: bool = True,
) -> dict[str, Any]:
    args = CreateReportDraftArgs(
        batch_id=batch_id,
        question=question,
        findings=findings or [],
        citations=citations or [],
        user_role=user_role,
        require_approval=require_approval,
    )
    safe_batch = re.sub(r"[^A-Za-z0-9_-]", "_", args.batch_id)
    draft_id = f"DR-{datetime.now().strftime('%Y%m%d%H%M%S')}-{safe_batch}"
    draft_dir = PROJECT_ROOT / "reports" / "drafts"
    draft_dir.mkdir(parents=True, exist_ok=True)
    path = draft_dir / f"{draft_id}.md"

    findings_md = "\n".join(f"- {item}" for item in args.findings) or "- 待补充"
    citations_md = "\n".join(
        f"- [{idx + 1}] 《{c.get('title')}》v{c.get('version')} {c.get('heading')}"
        for idx, c in enumerate(args.citations[:10])
    ) or "- 无"
    content = f"""# 异常分析报告草稿（{draft_id}）

- 状态：{'DRAFT_PENDING_APPROVAL' if args.require_approval else 'DRAFT'}
- 批次：{args.batch_id}
- 角色：{args.user_role}
- 生成时间：{datetime.now().isoformat(timespec='seconds')}

## 1. 分析问题
{args.question}

## 2. 关键发现
{findings_md}

## 3. 知识库依据
{citations_md if citations_md else '- 无'}

## 4. 处置建议
- 本报告仅为草稿，不直接执行冻结、放行、停线等动作。
- 是否冻结/复测/加严检验，必须由质量经理或授权人员确认。

## 5. 审批
- 审批人：待填写
- 审批意见：待填写
"""
    path.write_text(content, encoding="utf-8")
    return {
        "draft_id": draft_id,
        "status": "PENDING_APPROVAL" if args.require_approval else "DRAFT",
        "path": str(path),
        "requires_human_approval": args.require_approval,
        "executed_actions": [],
        "content_preview": content[:800],
    }


def approve_report_draft(draft_id: str, approver: str) -> dict[str, Any]:
    draft_dir = PROJECT_ROOT / "reports" / "drafts"
    path = draft_dir / f"{re.sub(r'[^A-Za-z0-9_-]', '_', draft_id)}.md"
    if not path.exists():
        raise ToolError("DRAFT_NOT_FOUND", f"未找到报告草稿: {draft_id}")
    content = path.read_text(encoding="utf-8")
    content = content.replace("DRAFT_PENDING_APPROVAL", "APPROVED")
    content = content.replace("- 审批人：待填写", f"- 审批人：{approver}")
    content = content.replace(
        "- 审批意见：待填写",
        f"- 审批意见：已确认，仅生成分析结论，未自动执行冻结/放行/停线。",
    )
    path.write_text(content, encoding="utf-8")
    return {"draft_id": draft_id, "status": "APPROVED", "approver": approver, "path": str(path)}
