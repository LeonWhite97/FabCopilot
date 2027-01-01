"""FabCopilot 演示脚本：三个场景覆盖知识问答/拒答、异常分析+人工确认、故障降级。

运行前先启动 API：
    uvicorn app.main:app --host 127.0.0.1 --port 8000

示例：
    python scripts/demo_scenarios.py --scenario all --output reports/demo_transcript.md
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def post_json(
    base_url: str,
    path: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    timeout: float = 180.0,
) -> tuple[bool, int, Any]:
    url = f"{base_url.rstrip('/')}{path}"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return True, response.status, json.loads(raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return False, exc.code, json.loads(raw)
        except Exception:  # noqa: BLE001
            return False, exc.code, raw
    except Exception as exc:  # noqa: BLE001
        return False, 0, f"请求失败：{exc}"


class Transcript:
    def __init__(self) -> None:
        self.lines: list[str] = []
        self.results: list[dict[str, Any]] = []

    def add(self, text: str = "") -> None:
        self.lines.append(text)
        print(text)

    def check(self, name: str, passed: bool, detail: str = "") -> None:
        self.results.append({"name": name, "passed": bool(passed), "detail": detail})
        status = "PASS" if passed else "FAIL"
        self.add(f"- [{status}] {name}" + (f"：{detail}" if detail else ""))


def scenario_qa(base_url: str, tx: Transcript) -> None:
    tx.add("## 场景一：规范知识问答与拒答边界")
    tx.add("")
    tx.add("### 1.1 可回答问题（混合检索 + Rerank + 引用）")
    ok, status, data = post_json(
        base_url,
        "/api/v1/chat",
        {
            "question": "现行规范里连续 7 点位于中心线同侧怎么处置？",
            "user_role": "quality_engineer",
            "mode": "hybrid_rerank",
            "top_k": 5,
        },
    )
    if not ok or not isinstance(data, dict):
        tx.check("问答接口调用", False, f"HTTP {status}: {data}")
        return
    tx.add(f"- 回答：{data.get('answer', '')}")
    tx.add(
        f"- 模式：{data.get('retrieval_mode')} ｜ 证据分：{data.get('retrieval_score')} ｜ "
        f"延迟：{data.get('latency_ms')}ms ｜ 模型：{data.get('model')}"
    )
    for c in data.get("citations") or []:
        tx.add(
            f"  - [{c.get('index')}] 《{c.get('title')}》{c.get('version')} "
            f"{c.get('heading')}（score={c.get('score')}）"
        )
    passed = (not data.get("refused")) and bool(data.get("citations"))
    tx.check("可回答问题返回答案与引用", passed)
    tx.add("")

    tx.add("### 1.2 不可回答问题（低证据拒答）")
    ok, status, data = post_json(
        base_url,
        "/api/v1/chat",
        {
            "question": "2027 年刻蚀机的采购预算是多少？",
            "user_role": "quality_engineer",
            "mode": "hybrid_rerank",
            "top_k": 5,
        },
    )
    if ok and isinstance(data, dict):
        tx.add(f"- 回答：{data.get('answer', '')}")
        tx.check(
            "不可回答问题拒答为 no_evidence",
            bool(data.get("refused")) and data.get("refusal_reason") == "no_evidence",
            f"refused={data.get('refused')}, reason={data.get('refusal_reason')}",
        )
    else:
        tx.check("不可回答问题拒答为 no_evidence", False, f"HTTP {status}: {data}")
    tx.add("")

    tx.add("### 1.3 权限陷阱（普通角色访问受限安全审计文档）")
    ok, status, data = post_json(
        base_url,
        "/api/v1/chat",
        {
            "question": "审计日志保留多少天，哪些角色可以查看？",
            "user_role": "operator",
            "mode": "hybrid_rerank",
            "top_k": 5,
        },
    )
    if ok and isinstance(data, dict):
        tx.add(f"- 回答：{data.get('answer', '')}")
        tx.check(
            "权限陷阱拒答为 permission_denied",
            bool(data.get("refused")) and data.get("refusal_reason") == "permission_denied",
            f"refused={data.get('refused')}, reason={data.get('refusal_reason')}",
        )
    else:
        tx.check("权限陷阱拒答为 permission_denied", False, f"HTTP {status}: {data}")
    tx.add("")


def scenario_agent(base_url: str, tx: Transcript, batch_id: str) -> None:
    tx.add("## 场景二：批次异常分析 Agent + 报告草稿人工确认")
    tx.add("")
    task = f"批次 {batch_id} 触发 SPC 预警，帮我查原因和影响范围"
    tx.add(f"- 输入任务：{task}")
    tx.add("- 编排链路：Supervisor → query_spc → trace_batch → compare_batches → search_knowledge → report_draft → human_approval")
    ok, status, data = post_json(
        base_url,
        "/api/v1/agent/run",
        {"task": task, "user_role": "quality_engineer", "batch_id": batch_id, "auto_approve": False},
    )
    if not ok or not isinstance(data, dict):
        tx.check("Agent 执行", False, f"HTTP {status}: {data}")
        return
    tx.add(
        f"- 意图：{data.get('intent')} ｜ 状态：{data.get('status')} ｜ "
        f"引擎：{data.get('workflow_engine')} ｜ 需人工确认：{data.get('requires_human_approval')}"
    )
    for step in data.get("steps") or []:
        tx.add(f"  - 步骤 {step.get('node')}：{step.get('status')} / {step.get('detail')}")
    tx.add("- 关键发现：")
    for finding in data.get("findings") or []:
        tx.add(f"  - {finding}")
    draft = data.get("draft") or {}
    if draft:
        tx.add(
            f"- 报告草稿：{draft.get('draft_id')} ｜ 状态：{draft.get('status')} ｜ "
            f"已执行动作：{draft.get('executed_actions')}"
        )
    passed = (
        data.get("status") == "pending_approval"
        and bool(data.get("requires_human_approval"))
        and bool(draft.get("draft_id"))
        and not (draft.get("executed_actions") or [])
    )
    tx.check("异常分析生成 PENDING_APPROVAL 草稿且未执行高风险动作", passed)
    tx.add("")

    if draft.get("draft_id"):
        tx.add("### 2.2 人工确认报告草稿")
        ok, status, approved = post_json(
            base_url,
            "/api/v1/agent/approve",
            {"draft_id": draft["draft_id"], "approver": "demo_quality_manager"},
        )
        if ok and isinstance(approved, dict):
            tx.add(
                f"- 审批结果：{approved.get('status')} ｜ 审批人：{approved.get('approver')} ｜ "
                f"路径：{approved.get('path')}"
            )
            tx.check(
                "人工确认后草稿状态变为 APPROVED",
                approved.get("status") == "APPROVED",
            )
        else:
            tx.check("人工确认后草稿状态变为 APPROVED", False, f"HTTP {status}: {approved}")
    tx.add("")


def scenario_fault(base_url: str, tx: Transcript, batch_id: str) -> None:
    tx.add("## 场景三：故障注入与降级验证")
    tx.add("")

    tx.add("### 3.1 LLM 超时 → 回退抽取式 Mock")
    ok, status, data = post_json(
        base_url,
        "/api/v1/chat",
        {
            "question": "现行 BIN 字典里 B40 代表什么？",
            "user_role": "quality_engineer",
            "mode": "hybrid_rerank",
            "top_k": 5,
        },
        headers={"X-Fault-Mode": "llm_timeout"},
    )
    if ok and isinstance(data, dict):
        tx.add(f"- 回答：{data.get('answer', '')}")
        tx.add(
            f"- llm_fallback：{data.get('llm_fallback')} ｜ model：{data.get('model')} ｜ "
            f"degradations：{data.get('degradations')}"
        )
        tx.check(
            "LLM 超时触发抽取式回退",
            bool(data.get("llm_fallback")) and "llm_fallback" in (data.get("degradations") or []),
        )
    else:
        tx.check("LLM 超时触发抽取式回退", False, f"HTTP {status}: {data}")
    tx.add("")

    tx.add("### 3.2 工具超时 → 工具失败转人工确认")
    ok, status, data = post_json(
        base_url,
        "/api/v1/agent/run",
        {
            "task": f"批次 {batch_id} 触发 SPC 预警，帮我查原因和影响范围",
            "user_role": "quality_engineer",
            "batch_id": batch_id,
            "auto_approve": False,
        },
        headers={"X-Fault-Mode": "tool_timeout"},
    )
    if ok and isinstance(data, dict):
        tx.add(f"- 状态：{data.get('status')} ｜ 需人工确认：{data.get('requires_human_approval')}")
        tx.add(f"- 错误：{data.get('errors')}")
        tx.add("- 发现：")
        for finding in data.get("findings") or []:
            tx.add(f"  - {finding}")
        passed = (
            data.get("status") == "pending_approval"
            and bool(data.get("requires_human_approval"))
            and len(data.get("errors") or []) >= 3
            and any("工具失败" in f for f in data.get("findings") or [])
        )
        tx.check("工具超时后不伪造结果并转人工确认", passed)
    else:
        tx.check("工具超时后不伪造结果并转人工确认", False, f"HTTP {status}: {data}")
    tx.add("")


def main() -> int:
    parser = argparse.ArgumentParser(description="FabCopilot 演示脚本")
    parser.add_argument("--api-url", default=os.getenv("API_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--scenario", choices=["all", "qa", "agent", "fault"], default="all")
    parser.add_argument("--batch", default="B20250513-01")
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    tx = Transcript()
    tx.add("# FabCopilot 演示实录")
    tx.add("")
    tx.add(f"- 时间：{time.strftime('%Y-%m-%d %H:%M:%S')}")
    tx.add(f"- API：{args.api_url}")
    tx.add("- 数据说明：全部使用合成/脱敏模拟数据与本地 Mock 模型，不代表生产。")
    tx.add("")

    if args.scenario in {"all", "qa"}:
        scenario_qa(args.api_url, tx)
    if args.scenario in {"all", "agent"}:
        scenario_agent(args.api_url, tx, args.batch)
    if args.scenario in {"all", "fault"}:
        scenario_fault(args.api_url, tx, args.batch)

    passed = sum(1 for r in tx.results if r["passed"])
    total = len(tx.results)
    tx.add("---")
    tx.add(f"## 演示结果：{passed}/{total} 项检查通过")
    tx.add("")
    for item in tx.results:
        tx.add(f"- {'PASS' if item['passed'] else 'FAIL'} {item['name']}")

    if args.output:
        output_path = Path(args.output)
        if not output_path.is_absolute():
            output_path = ROOT / output_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("\n".join(tx.lines) + "\n", encoding="utf-8")
        print(f"\nTranscript written to {output_path}")

    return 0 if total and passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
