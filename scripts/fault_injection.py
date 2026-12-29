"""故障注入脚本：验证向量库、Rerank、LLM 与 Agent 工具异常时的降级行为。"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agents.workflow import run_agent
from app.observability.trace import reset_fault_mode, set_fault_mode
from app.rag.service import RAGService


async def run_case(name: str, fault_mode: str, fn):
    token = set_fault_mode(fault_mode)
    try:
        result = await fn()
    finally:
        reset_fault_mode(token)
    return {"name": name, "fault_mode": fault_mode, **result}


async def main() -> None:
    service = RAGService()
    question = "现行 BIN 字典里 B40 代表什么？"
    cases = []

    async def vector_down_vector():
        r = await service.ask(question, mode="vector")
        passed = r["refused"] and "vector_down" in r.get("degradations", [])
        return {
            "passed": passed,
            "detail": {
                "refused": r["refused"],
                "refusal_reason": r.get("refusal_reason"),
                "degradations": r.get("degradations", []),
            },
        }

    async def vector_down_hybrid():
        r = await service.ask(question, mode="hybrid")
        passed = (not r["refused"]) and "vector_down" in r.get("degradations", [])
        return {
            "passed": passed,
            "detail": {
                "refused": r["refused"],
                "answer": r["answer"][:80],
                "degradations": r.get("degradations", []),
            },
        }

    async def rerank_timeout():
        r = await service.ask(question, mode="hybrid_rerank")
        passed = (not r["refused"]) and "rerank_timeout" in r.get("degradations", [])
        return {
            "passed": passed,
            "detail": {
                "refused": r["refused"],
                "answer": r["answer"][:80],
                "degradations": r.get("degradations", []),
            },
        }

    async def llm_timeout():
        r = await service.ask(question, mode="hybrid_rerank")
        passed = (
            not r["refused"]
            and r.get("llm_fallback") is True
            and "llm_fallback" in r.get("degradations", [])
        )
        return {
            "passed": passed,
            "detail": {
                "refused": r["refused"],
                "llm_fallback": r.get("llm_fallback"),
                "model": r.get("model"),
                "degradations": r.get("degradations", []),
            },
        }

    async def tool_timeout():
        r = await run_agent(
            "批次 B20250513-01 触发 SPC 预警，帮我查原因和影响范围",
            user_role="quality_engineer",
            auto_approve=False,
        )
        passed = (
            r["status"] == "pending_approval"
            and bool(r["requires_human_approval"])
            and len(r.get("errors", [])) >= 3
            and any("工具失败" in f for f in r.get("findings", []))
        )
        return {
            "passed": passed,
            "detail": {
                "status": r["status"],
                "requires_human_approval": r["requires_human_approval"],
                "error_count": len(r.get("errors", [])),
                "errors": r.get("errors", [])[:4],
                "findings": r.get("findings", [])[:4],
            },
        }

    cases.append(await run_case("vector_down_纯向量模式", "vector_down", vector_down_vector))
    cases.append(await run_case("vector_down_混合模式退化BM25", "vector_down", vector_down_hybrid))
    cases.append(await run_case("rerank_timeout退化为RRF排序", "rerank_timeout", rerank_timeout))
    cases.append(await run_case("llm_timeout退化为抽取式Mock", "llm_timeout", llm_timeout))
    cases.append(await run_case("tool_timeout工具失败转人工确认", "tool_timeout", tool_timeout))

    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "data_note": "本地故障注入验证，不等同于真实生产故障演练",
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": cases,
    }
    out = ROOT / "reports" / "fault_injection.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for case in cases:
        print(("PASS" if case["passed"] else "FAIL"), case["name"])
    print(f"Summary: {report['passed']}/{report['total']} passed -> {out}")


if __name__ == "__main__":
    asyncio.run(main())
