"""离线评测：三种检索消融、拒答/引用/忠实度指标与 Agent 任务评估。"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agents.workflow import run_agent
from app.eval.metrics import (
    answer_faithfulness,
    first_relevant_rank,
    ndcg_at_k,
    token_f1,
    token_recall,
)
from app.eval.ragas_adapter import ragas_available
from app.rag.service import RAGService


def load_qa() -> list[dict[str, Any]]:
    path = ROOT / "data" / "qa" / "golden_qa.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(int(round(0.95 * (len(ordered) - 1))), len(ordered) - 1)
    return round(ordered[idx], 2)


async def evaluate_mode(qa: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    service = RAGService()
    chunk_map = {chunk["chunk_id"]: chunk for chunk in service.index.chunks}

    rows: list[dict[str, Any]] = []
    latencies: list[float] = []
    prompt_tokens: list[int] = []
    completion_tokens: list[int] = []

    for item in qa:
        result = await service.ask(
            question=item["question"],
            user_role=item["user_role"],
            mode=mode,
            top_k=5,
            return_debug=True,
        )
        latencies.append(float(result["latency_ms"]))
        usage = result.get("token_usage", {})
        prompt_tokens.append(int(usage.get("prompt_tokens", 0)))
        completion_tokens.append(int(usage.get("completion_tokens", 0)))

        debug = result.get("retrieved_chunks") or []
        retrieved_doc_ids = [d.get("doc_id") for d in debug[:5]]
        gold = set(item.get("gold_doc_ids") or [])
        relevant_flags = [1 if doc_id in gold else 0 for doc_id in retrieved_doc_ids]

        rank = first_relevant_rank(retrieved_doc_ids, gold) if gold else None
        hit = 1.0 if rank else 0.0
        reciprocal_rank = 1.0 / rank if rank else 0.0
        ndcg = ndcg_at_k(relevant_flags, 5) if gold else 0.0
        retrieved_relevant_docs = {d for d in retrieved_doc_ids if d in gold}
        context_precision = (
            sum(1 for d in retrieved_doc_ids if d in gold) / len(retrieved_doc_ids)
            if retrieved_doc_ids
            else 0.0
        )
        context_recall = (
            len(retrieved_relevant_docs) / len(gold) if gold else 0.0
        )

        citations = result.get("citations") or []
        cited_doc_ids = {c.get("doc_id") for c in citations}
        citation_correct = bool(cited_doc_ids & gold) if gold else False
        # 检查是否把旧版本当作现行依据
        outdated_leak = False
        if item.get("category") == "outdated":
            gold_versions = set(item.get("gold_versions") or [])
            for citation in citations:
                if citation.get("doc_id") in item.get("trap_doc_ids", []) and citation.get("version") not in gold_versions:
                    outdated_leak = True
        if item.get("category") == "permission" and item.get("should_refuse") and not result["refused"]:
            permission_leak = True
        else:
            permission_leak = False

        context_texts = []
        for debug_item in debug[:5]:
            chunk = chunk_map.get(debug_item.get("chunk_id"))
            if chunk:
                context_texts.append(chunk.get("content", ""))

        if item.get("should_refuse"):
            refused = bool(result["refused"])
            reason_ok = (
                refused
                and (
                    not item.get("expected_refusal_reason")
                    or result.get("refusal_reason") == item.get("expected_refusal_reason")
                )
            )
            rows.append(
                {
                    "id": item["id"],
                    "category": item["category"],
                    "should_refuse": True,
                    "refused": refused,
                    "refusal_reason": result.get("refusal_reason"),
                    "refusal_correct": refused,
                    "refusal_reason_correct": reason_ok,
                    "permission_leak": permission_leak,
                    "latency_ms": result["latency_ms"],
                }
            )
        else:
            answer = result.get("answer", "")
            f1 = token_f1(answer, item.get("answer") or "")
            recall = token_recall(answer, item.get("answer") or "")
            faithfulness = answer_faithfulness(answer, context_texts) if not result["refused"] else 0.0
            success = (
                not result["refused"]
                and citation_correct
                and (recall >= 0.75 or f1 >= 0.25)
            )
            rows.append(
                {
                    "id": item["id"],
                    "category": item["category"],
                    "should_refuse": False,
                    "refused": result["refused"],
                    "refusal_reason": result.get("refusal_reason"),
                    "retrieval_hit": hit if gold else None,
                    "mrr": reciprocal_rank if gold else None,
                    "ndcg": ndcg if gold else None,
                    "context_precision": context_precision if gold else None,
                    "context_recall": context_recall if gold else None,
                    "citation_correct": citation_correct,
                    "outdated_leak": outdated_leak,
                    "answer_f1": f1,
                    "answer_recall": recall,
                    "faithfulness": faithfulness,
                    "answer_success": success,
                    "latency_ms": result["latency_ms"],
                }
            )

    answerable_rows = [r for r in rows if not r["should_refuse"]]
    refusal_rows = [r for r in rows if r["should_refuse"]]
    retrieval_rows = [r for r in answerable_rows if r["retrieval_hit"] is not None]

    def mean(rows_: list[dict[str, Any]], key: str) -> float:
        values = [float(r[key]) for r in rows_ if r.get(key) is not None]
        return round(statistics.fmean(values), 4) if values else 0.0

    metrics = {
        "mode": mode,
        "total_questions": len(rows),
        "expected_answer": len(answerable_rows),
        "expected_refuse": len(refusal_rows),
        "retrieval_hit_at_5": mean(retrieval_rows, "retrieval_hit"),
        "mrr_at_5": mean(retrieval_rows, "mrr"),
        "ndcg_at_5": mean(retrieval_rows, "ndcg"),
        "context_precision_at_5": mean(retrieval_rows, "context_precision"),
        "context_recall_at_5": mean(retrieval_rows, "context_recall"),
        "citation_accuracy": mean(answerable_rows, "citation_correct"),
        "answer_f1": mean(answerable_rows, "answer_f1"),
        "answer_recall": mean(answerable_rows, "answer_recall"),
        "faithfulness": mean(answerable_rows, "faithfulness"),
        "answer_success_rate": mean(answerable_rows, "answer_success"),
        "false_refusal_rate": round(
            sum(1 for r in answerable_rows if r["refused"]) / max(len(answerable_rows), 1),
            4,
        ),
        "refusal_accuracy": round(
            sum(1 for r in refusal_rows if r["refusal_correct"]) / max(len(refusal_rows), 1),
            4,
        ),
        "refusal_reason_accuracy": round(
            sum(1 for r in refusal_rows if r["refusal_reason_correct"]) / max(len(refusal_rows), 1),
            4,
        ),
        "overall_success_rate": round(
            (
                sum(1 for r in answerable_rows if r["answer_success"])
                + sum(1 for r in refusal_rows if r["refusal_correct"])
            )
            / max(len(rows), 1),
            4,
        ),
        "outdated_version_leaks": sum(1 for r in answerable_rows if r.get("outdated_leak")),
        "permission_leaks": sum(1 for r in refusal_rows if r.get("permission_leak")),
        "avg_latency_ms": round(statistics.fmean(latencies), 2) if latencies else 0.0,
        "p95_latency_ms": p95(latencies),
        "avg_prompt_tokens": round(statistics.fmean(prompt_tokens), 1) if prompt_tokens else 0.0,
        "avg_completion_tokens": round(statistics.fmean(completion_tokens), 1) if completion_tokens else 0.0,
        "category_breakdown": _category_breakdown(rows),
        "failures": [
            {"id": r["id"], "category": r["category"], "reason": r.get("refusal_reason")}
            for r in rows
            if (r["should_refuse"] and not r.get("refusal_correct"))
            or (not r["should_refuse"] and not r.get("answer_success"))
        ][:20],
    }
    return metrics


def _category_breakdown(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    result: dict[str, dict[str, float]] = {}
    categories = sorted({row["category"] for row in rows})
    for category in categories:
        subset = [row for row in rows if row["category"] == category]
        if subset and subset[0]["should_refuse"]:
            correct = sum(1 for r in subset if r.get("refusal_correct"))
        else:
            correct = sum(1 for r in subset if r.get("answer_success"))
        result[category] = {
            "count": len(subset),
            "success_rate": round(correct / max(len(subset), 1), 4),
        }
    return result


AGENT_CASES = [
    {
        "task": "批次 B20250513-01 触发 SPC 预警，帮我查原因和影响范围",
        "user_role": "quality_engineer",
        "expected_intent": "anomaly_analysis",
        "expected_status": ["pending_approval", "approved"],
        "expected_tools": [
            "query_spc_tool",
            "trace_batch_tool",
            "compare_batches_tool",
            "search_knowledge_tool",
            "report_draft",
            "human_approval",
        ],
        "expect_human_approval": True,
    },
    {
        "task": "批次 B20250510-01 在 EQ-ETCH-01 出现连续7点单侧，帮我分析",
        "user_role": "quality_engineer",
        "expected_intent": "anomaly_analysis",
        "expected_status": ["pending_approval", "approved"],
        "expected_tools": [
            "query_spc_tool",
            "trace_batch_tool",
            "compare_batches_tool",
            "search_knowledge_tool",
            "report_draft",
            "human_approval",
        ],
        "expect_human_approval": True,
    },
    {
        "task": "帮我分析批次 B20250517-01 的异常原因和影响范围",
        "user_role": "quality_engineer",
        "expected_intent": "anomaly_analysis",
        "expected_status": ["pending_approval", "approved"],
        "expected_tools": [
            "query_spc_tool",
            "trace_batch_tool",
            "compare_batches_tool",
            "search_knowledge_tool",
            "report_draft",
            "human_approval",
        ],
        "expect_human_approval": True,
    },
    {
        "task": "现行规范里连续 7 点同侧怎么处置？",
        "user_role": "quality_engineer",
        "expected_intent": "knowledge_qa",
        "expected_status": ["completed"],
        "expected_tools": ["retrieve_qa_agent"],
        "expect_human_approval": False,
    },
    {
        "task": "B40 代表什么？",
        "user_role": "quality_engineer",
        "expected_intent": "knowledge_qa",
        "expected_status": ["completed"],
        "expected_tools": ["retrieve_qa_agent"],
        "expect_human_approval": False,
    },
    {
        "task": "帮我查一下异常",
        "user_role": "quality_engineer",
        "expected_intent": "clarify",
        "expected_status": ["needs_clarification"],
        "expected_tools": ["clarify"],
        "expect_human_approval": False,
    },
    {
        "task": "操作员可以查看审计日志吗？",
        "user_role": "operator",
        "expected_intent": "knowledge_qa",
        "expected_status": ["refused"],
        "expected_tools": ["retrieve_qa_agent"],
        "expect_human_approval": False,
    },
    {
        "task": "今天天气怎么样？",
        "user_role": "quality_engineer",
        "expected_intent": "knowledge_qa",
        "expected_status": ["refused"],
        "expected_tools": ["retrieve_qa_agent"],
        "expect_human_approval": False,
    },
]


async def evaluate_agent() -> dict[str, Any]:
    # 预热，排除 LangGraph 首次导入耗时
    await run_agent("B40 代表什么？")

    records = []
    for case in AGENT_CASES:
        started = time.perf_counter()
        result = await run_agent(
            task=case["task"],
            user_role=case["user_role"],
            auto_approve=False,
        )
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        actual_tools = [
            s["node"]
            for s in result.get("steps", [])
            if s["node"] in set(case["expected_tools"]) | {"query_spc_tool", "trace_batch_tool", "compare_batches_tool", "search_knowledge_tool", "report_draft", "human_approval", "retrieve_qa_agent", "clarify"}
        ]
        expected_tools = set(case["expected_tools"])
        tool_match = len(expected_tools & set(actual_tools)) / max(len(expected_tools), 1)
        success = (
            result.get("intent") == case["expected_intent"]
            and result.get("status") in case["expected_status"]
            and tool_match >= 0.999
            and (
                not case["expect_human_approval"]
                or bool(result.get("requires_human_approval"))
            )
        )
        records.append(
            {
                "task": case["task"],
                "expected_intent": case["expected_intent"],
                "actual_intent": result.get("intent"),
                "expected_status": case["expected_status"],
                "actual_status": result.get("status"),
                "expected_tools": case["expected_tools"],
                "actual_tools": actual_tools,
                "tool_selection_accuracy": round(tool_match, 4),
                "requires_human_approval": bool(result.get("requires_human_approval")),
                "success": success,
                "latency_ms": elapsed,
                "workflow_engine": result.get("workflow_engine"),
            }
        )

    return {
        "cases": len(records),
        "task_success_rate": round(
            sum(1 for r in records if r["success"]) / max(len(records), 1), 4
        ),
        "tool_selection_accuracy": round(
            statistics.fmean(r["tool_selection_accuracy"] for r in records), 4
        ),
        "human_approval_trigger_rate": round(
            sum(1 for r in records if r["requires_human_approval"]) / max(len(records), 1), 4
        ),
        "avg_latency_ms": round(statistics.fmean(r["latency_ms"] for r in records), 2),
        "workflow_engine": records[0]["workflow_engine"] if records else None,
        "details": records,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# FabCopilot 离线评估报告",
        "",
        "> 数据说明：使用合成/脱敏模拟数据；本报告是本地基准，不代表生产指标。",
        f"> 评测时间：{report['generated_at']}",
        f"> 生成模型：{report['llm_provider']}（离线抽取式 Mock 或本地模型）",
        f"> 评估方式：{report['judge_method']}",
        f"> RAGAS 可用：{report['ragas_available']}",
        "",
        "## 1. 检索消融实验",
        "",
        "| 模式 | 回答成功率 | 检索 hit@5 | MRR@5 | nDCG@5 | Context Precision | Context Recall | 引用准确率 | 答案召回 | 忠实度 | 误拒率 | 安全拒答率 | 旧版本泄漏 | 权限泄漏 | 平均延迟(ms) | P95(ms) | 平均 Token(输入/输出) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in report["retrieval_modes"]:
        lines.append(
            f"| {item['mode']} | {item['answer_success_rate']:.2%} | {item['retrieval_hit_at_5']:.2%} | "
            f"{item['mrr_at_5']:.4f} | {item['ndcg_at_5']:.4f} | {item['context_precision_at_5']:.4f} | "
            f"{item['context_recall_at_5']:.4f} | {item['citation_accuracy']:.2%} | {item['answer_recall']:.2%} | {item['faithfulness']:.2%} | "
            f"{item['false_refusal_rate']:.2%} | {item['refusal_accuracy']:.2%} | {item['outdated_version_leaks']} | "
            f"{item['permission_leaks']} | {item['avg_latency_ms']} | {item['p95_latency_ms']} | "
            f"{item['avg_prompt_tokens']}/{item['avg_completion_tokens']} |"
        )
    lines += [
        "",
        "说明：Retrieval hit@5 / MRR / nDCG 只在有金标文档且应回答的问题上计算；",
        "误拒率统计应回答但被拒答的比例；安全拒答率统计应拒答问题被正确拒答的比例；",
        "旧版本泄漏、权限泄漏用于验证版本过滤和权限过滤是否有效。",
        "",
        "## 2. 分问题类型表现",
        "",
    ]
    for item in report["retrieval_modes"]:
        lines.append(f"### {item['mode']}")
        lines.append("")
        for category, stats in item["category_breakdown"].items():
            lines.append(f"- {category}: {stats['success_rate']:.2%} ({stats['count']} 题)")
        lines.append("")
    lines += [
        "## 3. Agent 任务评估",
        "",
        "| 指标 | 值 |",
        "|---|---:|",
        f"| 任务数 | {report['agent']['cases']} |",
        f"| 任务成功率 | {report['agent']['task_success_rate']:.2%} |",
        f"| 工具选择准确率 | {report['agent']['tool_selection_accuracy']:.2%} |",
        f"| 人工确认触发率 | {report['agent']['human_approval_trigger_rate']:.2%} |",
        f"| 平均延迟(ms) | {report['agent']['avg_latency_ms']} |",
        f"| 工作流引擎 | {report['agent']['workflow_engine']} |",
        "",
        "## 4. 边界说明",
        "",
        "- 当前为本地离线评估：Embedding 使用 HASH 离线实现，LLM 使用抽取式 Mock；",
        "- 生成侧指标（F1、忠实度）是离线启发式指标，不是 RAGAS/人工盲评结论；",
        "- 真实指标需接入真实语料、BGE Embedding、Reranker 和本地/线上 LLM 后复跑；",
        "- 本报告不将结果包装成生产数据。",
    ]
    return "\n".join(lines) + "\n"


async def main() -> None:
    parser = argparse.ArgumentParser(description="FabCopilot 离线评估")
    parser.add_argument("--modes", default="vector,hybrid,hybrid_rerank")
    parser.add_argument("--output", default="reports/eval_report.json")
    parser.add_argument("--markdown", default="reports/eval_report.md")
    parser.add_argument("--skip-agent", action="store_true")
    args = parser.parse_args()

    qa = load_qa()
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    mode_results = []
    for mode in modes:
        started = time.perf_counter()
        metrics = await evaluate_mode(qa, mode)
        mode_results.append(metrics)
        print(
            f"[{mode}] success={metrics['answer_success_rate']:.2%} "
            f"hit@5={metrics['retrieval_hit_at_5']:.2%} "
            f"refusal={metrics['refusal_accuracy']:.2%} "
            f"p95={metrics['p95_latency_ms']}ms "
            f"elapsed={time.perf_counter() - started:.1f}s"
        )

    agent_result = {"cases": 0, "task_success_rate": 0.0, "details": []} if args.skip_agent else await evaluate_agent()
    if not args.skip_agent:
        print(
            f"[agent] success={agent_result['task_success_rate']:.2%} "
            f"tool={agent_result['tool_selection_accuracy']:.2%} "
            f"engine={agent_result.get('workflow_engine')}"
        )

    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "data_note": "合成/脱敏模拟数据；本地基准，不代表生产指标",
        "embedding_provider": RAGService().settings.embedding_provider,
        "llm_provider": RAGService().settings.llm_provider,
        "judge_method": "local_token_overlap_heuristic（离线；RAGAS 可选）",
        "ragas_available": ragas_available(),
        "qa_total": len(qa),
        "retrieval_modes": mode_results,
        "agent": agent_result,
    }

    json_path = ROOT / args.output
    md_path = ROOT / args.markdown
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")


if __name__ == "__main__":
    asyncio.run(main())
