from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
REPORTS_DIR = ROOT / "reports"
DEFAULT_API = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")

REFUSAL_LABELS = {
    "no_evidence": "知识库证据不足",
    "outdated_version": "仅命中过期版本，不能作为现行依据",
    "permission_denied": "当前角色无权访问相关文档",
    "conflicting_evidence": "证据存在冲突",
}

QA_EXAMPLES = [
    "现行规范里连续 7 点位于中心线同侧怎么处置？",
    "现行 BIN 字典里 B40 代表什么？",
    "刻蚀射频功率的允许窗口是多少？",
    "键合拉力低于 5 N 怎么处理？",
    "4M 变更后需要监控几批？",
    "2027 年刻蚀机采购预算怎么安排？",
]

DEFAULT_AGENT_TASK = "批次 B20250513-01 触发 SPC 预警，帮我查原因和影响范围"

st.set_page_config(
    page_title="FabCopilot 半导体工艺质量智能助手",
    page_icon="🏭",
    layout="wide",
)


def load_json(name: str) -> dict[str, Any] | None:
    path = REPORTS_DIR / name
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def api_request(
    base_url: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 120.0,
) -> tuple[bool, int, Any]:
    url = f"{base_url}{path}"
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.request(method, url, json=payload, headers=headers or {})
        try:
            data = response.json()
        except Exception:  # noqa: BLE001
            data = response.text
        return response.status_code < 400, response.status_code, data
    except Exception as exc:  # noqa: BLE001
        return False, 0, f"请求失败：{exc}"


def percent(value: Any) -> str:
    try:
        return f"{float(value) * 100:.2f}%"
    except Exception:  # noqa: BLE001
        return "-"


def render_sidebar() -> tuple[str, str, str, str]:
    with st.sidebar:
        st.header("运行配置")
        api_base = st.text_input("API 地址", value=DEFAULT_API)
        api_base = api_base.rstrip("/")

        ok_health, _, health = api_request(api_base, "GET", "/api/v1/health", timeout=3)
        if ok_health and isinstance(health, dict):
            st.success(f"API 正常 · {health.get('service')} / {health.get('env')}")
        else:
            st.error("API 不可达，请先启动 `uvicorn app.main:app --port 8000`")
            st.caption(str(health)[:120])

        ready_ok, _, ready = api_request(api_base, "GET", "/api/v1/ready", timeout=4)
        if isinstance(ready, dict):
            checks = ready.get("checks", {})
            pg = "✅" if checks.get("postgres") else "⚠️ 未连接"
            redis = "✅" if checks.get("redis") else "⚠️ 未连接"
            st.caption(f"PostgreSQL：{pg} ｜ Redis：{redis}")
            if not (checks.get("postgres") and checks.get("redis")):
                st.caption("离线 Demo 默认使用 JSON 索引与进程内缓存，不依赖 PG/Redis。")

        st.divider()
        st.subheader("查询参数")
        user_role = st.selectbox(
            "用户角色",
            ["quality_engineer", "process_engineer", "equipment_engineer", "quality_manager", "admin"],
            index=0,
        )
        mode = st.selectbox(
            "检索模式",
            ["hybrid_rerank", "hybrid", "vector"],
            index=0,
            help="hybrid_rerank：混合检索 + 词法重排；hybrid：BM25 + 向量 + RRF；vector：纯向量基线",
        )
        fault_mode = st.selectbox(
            "故障注入（演示用）",
            ["无", "vector_down", "rerank_timeout", "llm_timeout", "tool_timeout"],
            index=0,
            help="通过 X-Fault-Mode 请求头触发降级，用于验证系统稳定性。",
        )
        st.divider()
        st.caption(
            "数据边界：全部文档、业务表、问答集均为合成/脱敏模拟数据；"
            "本地默认 Mock LLM + 哈希 Embedding，指标不代表生产。"
        )
    return api_base, user_role, mode, fault_mode


def render_qa_tab(api_base: str, user_role: str, mode: str, fault_mode: str) -> None:
    st.subheader("规范知识问答")
    st.caption("混合检索 + 重排 → 证据评估 → 生成或拒答 → 引用。证据不足、旧版本、无权限时明确拒答。")

    col_q, col_opt = st.columns([3, 1])
    with col_q:
        example = st.selectbox("快捷示例", ["自定义"] + QA_EXAMPLES, index=1)
        default_question = example if example != "自定义" else QA_EXAMPLES[0]
        question = st.text_area("请输入工艺/质量/设备问题", value=default_question, height=90)
    with col_opt:
        top_k = st.slider("top_k", min_value=1, max_value=8, value=5)
        show_debug = st.checkbox("显示检索调试信息", value=False)

    if st.button("提交问题", type="primary", use_container_width=True):
        headers = {"X-Fault-Mode": fault_mode} if fault_mode != "无" else {}
        payload = {
            "question": question,
            "user_role": user_role,
            "mode": mode,
            "top_k": top_k,
            "return_debug": show_debug,
        }
        with st.spinner("检索与评估中..."):
            ok, status, data = api_request(api_base, "POST", "/api/v1/chat", payload, headers)
        if not ok:
            st.error(f"调用失败（HTTP {status}）：{data}")
            st.session_state.pop("qa_result", None)
        else:
            st.session_state["qa_result"] = data

    result = st.session_state.get("qa_result")
    if not result:
        return

    st.divider()
    if result.get("refused"):
        reason = result.get("refusal_reason") or "no_evidence"
        st.warning(f"已拒答 · {REFUSAL_LABELS.get(reason, reason)}（{reason}）")
    else:
        st.success("已基于现行有效文档生成回答")
    st.markdown(result.get("answer", ""))

    metrics = st.columns(5)
    metrics[0].metric("检索模式", result.get("retrieval_mode", "-"))
    metrics[1].metric("证据分数", f"{float(result.get('retrieval_score') or 0):.3f}")
    metrics[2].metric("延迟", f"{float(result.get('latency_ms') or 0):.1f} ms")
    metrics[3].metric("模型", result.get("model", "-"))
    metrics[4].metric("缓存命中", "是" if result.get("cache_hit") else "否")

    token_usage = result.get("token_usage") or {}
    st.caption(
        f"Prompt 版本：{result.get('prompt_version', '-')} ｜ "
        f"输入 Token：{token_usage.get('prompt_tokens', 0)} ｜ "
        f"输出 Token：{token_usage.get('completion_tokens', 0)} ｜ "
        f"LLM 回退：{'是' if result.get('llm_fallback') else '否'}"
    )
    if result.get("degradations"):
        st.info("降级路径：" + "、".join(result["degradations"]))

    citations = result.get("citations") or []
    if citations:
        st.markdown("#### 引用依据")
        rows = [
            {
                "序号": c.get("index"),
                "文档编号": c.get("doc_id"),
                "版本": c.get("version"),
                "标题": c.get("title"),
                "章节": c.get("heading"),
                "生效日期": c.get("effective_date"),
                "分数": round(float(c.get("score") or 0), 4),
            }
            for c in citations
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    if show_debug and result.get("retrieved_chunks"):
        with st.expander("检索调试信息", expanded=False):
            st.json(result["retrieved_chunks"])

    with st.expander("原始响应 JSON", expanded=False):
        st.json(result)


def render_agent_tab(api_base: str, user_role: str, fault_mode: str) -> None:
    st.subheader("批次异常分析 Agent")
    st.caption(
        "LangGraph 编排：Supervisor → SPC 查询 → 批次追溯 → 同条件对比 → 知识检索 → 报告草稿 → 人工确认。"
        "AI 只生成建议与草稿，不执行冻结/放行/停线。"
    )

    col_a, col_b = st.columns([3, 1])
    with col_a:
        task = st.text_area("异常分析任务", value=DEFAULT_AGENT_TASK, height=90)
    with col_b:
        batch_id = st.text_input("批次号", value="B20250513-01")
        auto_approve = st.checkbox("自动审批（仅演示）", value=False)
        st.caption("默认必须人工确认，草稿状态 PENDING_APPROVAL。")

    if st.button("运行异常分析", type="primary", use_container_width=True):
        headers = {"X-Fault-Mode": fault_mode} if fault_mode != "无" else {}
        payload = {
            "task": task,
            "user_role": user_role,
            "batch_id": batch_id or None,
            "auto_approve": auto_approve,
        }
        with st.spinner("Agent 正在执行工具链与报告草稿生成..."):
            ok, status, data = api_request(api_base, "POST", "/api/v1/agent/run", payload, headers)
        if not ok:
            st.error(f"Agent 调用失败（HTTP {status}）：{data}")
            st.session_state.pop("agent_result", None)
        else:
            st.session_state["agent_result"] = data

    result = st.session_state.get("agent_result")
    if not result:
        return

    st.divider()
    cols = st.columns(5)
    cols[0].metric("意图", result.get("intent", "-"))
    cols[1].metric("状态", result.get("status", "-"))
    cols[2].metric("工作流引擎", result.get("workflow_engine", "-"))
    cols[3].metric("需人工确认", "是" if result.get("requires_human_approval") else "否")
    cols[4].metric("错误数", len(result.get("errors") or []))

    if result.get("requires_human_approval"):
        st.warning("当前结果需要人工确认：AI 未执行任何冻结、放行、停线操作。")
    if result.get("errors"):
        st.error("执行过程中的错误/降级：\n" + "\n".join(f"- {e}" for e in result["errors"]))
    if result.get("answer"):
        st.markdown("#### 分析结论")
        st.markdown(result["answer"])

    findings = result.get("findings") or []
    if findings:
        st.markdown("#### 关键发现")
        for item in findings:
            st.markdown(f"- {item}")

    steps = result.get("steps") or []
    if steps:
        st.markdown("#### 工具调用步骤")
        rows = [
            {
                "节点": s.get("node") or s.get("step") or s.get("name"),
                "状态": s.get("status"),
                "详情": s.get("detail") or s.get("error") or "",
                "耗时(ms)": s.get("duration_ms"),
            }
            for s in steps
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    draft = result.get("draft")
    if isinstance(draft, dict):
        st.markdown("#### 报告草稿")
        draft_cols = st.columns(4)
        draft_cols[0].metric("草稿编号", draft.get("draft_id", "-"))
        draft_cols[1].metric("状态", draft.get("status", "-"))
        draft_cols[2].metric("需人工确认", "是" if draft.get("requires_human_approval") else "否")
        draft_cols[3].metric("已执行动作", len(draft.get("executed_actions") or []))
        if draft.get("content_preview"):
            st.code(draft["content_preview"], language="markdown")
        if draft.get("status") == "PENDING_APPROVAL":
            approver = st.text_input("审批人", value="quality_manager", key="approver_input")
            if st.button("人工确认草稿", use_container_width=True):
                ok, status, approve_data = api_request(
                    api_base,
                    "POST",
                    "/api/v1/agent/approve",
                    {"draft_id": draft["draft_id"], "approver": approver},
                )
                if ok:
                    st.success(f"草稿 {draft['draft_id']} 已由 {approver} 确认，未执行任何高风险动作。")
                    st.json(approve_data)
                else:
                    st.error(f"审批失败（HTTP {status}）：{approve_data}")

    with st.expander("原始响应 JSON", expanded=False):
        st.json(result)


def render_observability_tab(api_base: str) -> None:
    st.subheader("评估与监控看板")
    st.caption("展示本地合成数据基准、故障注入结果、压测摘要与实时观测汇总。")

    eval_report = load_json("eval_report.json")
    fault_report = load_json("fault_injection.json")
    perf_report = load_json("perf_report.json")

    st.markdown("#### 1. 离线评估结果（120 条黄金集）")
    if eval_report:
        st.caption(
            f"生成时间：{eval_report.get('generated_at', '-')} ｜ "
            f"Embedding：{eval_report.get('embedding_provider')} ｜ "
            f"LLM：{eval_report.get('llm_provider')} ｜ "
            f"判定：{eval_report.get('judge_method')} ｜ "
            f"RAGAS 可用：{eval_report.get('ragas_available')}"
        )
        modes = eval_report.get("retrieval_modes") or []
        if modes:
            rows = [
                {
                    "模式": m.get("mode"),
                    "回答成功率": percent(m.get("answer_success_rate")),
                    "Hit@5": percent(m.get("retrieval_hit_at_5")),
                    "拒答准确率": percent(m.get("refusal_accuracy")),
                    "旧版本泄漏": m.get("outdated_version_leaks"),
                    "权限泄漏": m.get("permission_leaks"),
                    "P95(ms)": m.get("p95_latency_ms"),
                }
                for m in modes
            ]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            chart_df = pd.DataFrame(
                {
                    "回答成功率": [float(m.get("answer_success_rate", 0)) for m in modes],
                    "Hit@5": [float(m.get("retrieval_hit_at_5", 0)) for m in modes],
                    "拒答准确率": [float(m.get("refusal_accuracy", 0)) for m in modes],
                },
                index=[m.get("mode") for m in modes],
            )
            st.bar_chart(chart_df)

        agent = eval_report.get("agent") or {}
        if agent:
            st.markdown("##### Agent 任务评测")
            cols = st.columns(4)
            cols[0].metric("任务数", agent.get("cases", 0))
            cols[1].metric("任务成功率", percent(agent.get("task_success_rate")))
            cols[2].metric("工具选择准确率", percent(agent.get("tool_selection_accuracy")))
            cols[3].metric("工作流引擎", agent.get("workflow_engine", "-"))
    else:
        st.info("未找到 reports/eval_report.json，请先运行 `python scripts/run_eval.py`。")

    st.divider()
    st.markdown("#### 2. 故障注入与降级验证")
    if fault_report:
        st.caption(
            f"生成时间：{fault_report.get('generated_at', '-')} ｜ "
            f"通过：{fault_report.get('passed')}/{fault_report.get('total')} ｜ "
            f"说明：{fault_report.get('data_note', '')}"
        )
        rows = [
            {
                "用例": c.get("name"),
                "故障模式": c.get("fault_mode"),
                "结果": "PASS" if c.get("passed") else "FAIL",
                "详情": json.dumps(c.get("detail", {}), ensure_ascii=False)[:120],
            }
            for c in fault_report.get("cases") or []
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.info("未找到 reports/fault_injection.json，请先运行 `python scripts/fault_injection.py`。")

    st.divider()
    st.markdown("#### 3. 本地性能与成本")
    if perf_report:
        summary = perf_report.get("summary") or {}
        cols = st.columns(5)
        cols[0].metric("总请求数", summary.get("total_requests", 0))
        cols[1].metric("错误率", percent(summary.get("error_rate", 0)))
        cols[2].metric("P50(ms)", summary.get("chat_p50_ms", 0))
        cols[3].metric("P95(ms)", summary.get("chat_p95_ms", 0))
        cols[4].metric("P99(ms)", summary.get("chat_p99_ms", 0))
        st.caption(perf_report.get("data_note", ""))
        trace_summary = perf_report.get("trace_summary") or {}
        st.caption(
            f"缓存命中率：{percent(trace_summary.get('cache_hit_rate', 0))} ｜ "
            f"平均输入 Token：{trace_summary.get('avg_prompt_tokens', 0)} ｜ "
            f"平均输出 Token：{trace_summary.get('avg_completion_tokens', 0)}"
        )
    else:
        st.info("未找到 reports/perf_report.json，请先运行 `python scripts/perf_summary.py`。")

    st.divider()
    st.markdown("#### 4. 实时观测（API）")
    if st.button("刷新实时观测"):
        ok, status, summary = api_request(api_base, "GET", "/api/v1/observability/summary", timeout=5)
        if ok and isinstance(summary, dict):
            cols = st.columns(4)
            cols[0].metric("HTTP 请求数", summary.get("http_requests", 0))
            cols[1].metric("HTTP 错误率", percent(summary.get("http_error_rate", 0)))
            cols[2].metric("RAG 拒答率", percent(summary.get("rag_refusal_rate", 0)))
            cols[3].metric("缓存命中率", percent(summary.get("cache_hit_rate", 0)))
            cols2 = st.columns(4)
            cols2[0].metric("Agent 运行数", summary.get("agent_runs", 0))
            cols2[1].metric("工具成功率", percent(summary.get("tool_success_rate", 0)))
            cols2[2].metric("平均输入 Token", summary.get("avg_prompt_tokens", 0))
            cols2[3].metric("平均输出 Token", summary.get("avg_completion_tokens", 0))
            with st.expander("观测汇总 JSON", expanded=False):
                st.json(summary)
        else:
            st.error(f"观测接口不可用（HTTP {status}）：{summary}")


def main() -> None:
    st.title("FabCopilot 半导体工艺质量智能助手")
    st.caption(
        "个人 Demo：版本化知识库 + 混合检索/Rerank + 三态拒答 + LangGraph 异常分析 + 评估监控。"
        "全部数据为合成模拟数据，不代表真实产线。"
    )

    api_base, user_role, mode, fault_mode = render_sidebar()
    tab_qa, tab_agent, tab_obs = st.tabs(["知识问答", "异常分析 Agent", "评估与监控"])

    with tab_qa:
        render_qa_tab(api_base, user_role, mode, fault_mode)
    with tab_agent:
        render_agent_tab(api_base, user_role, fault_mode)
    with tab_obs:
        render_observability_tab(api_base)


if __name__ == "__main__":
    main()
