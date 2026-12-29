"""Prometheus 指标与基于 trace JSONL 的汇总。"""

from __future__ import annotations

import statistics
from typing import Any

from prometheus_client import Counter, Histogram

from app.observability.trace import load_traces

REQUEST_COUNT = Counter(
    "fabcopilot_requests_total",
    "HTTP 请求总数",
    ["method", "path", "status"],
)
REQUEST_LATENCY = Histogram(
    "fabcopilot_request_duration_seconds",
    "HTTP 请求耗时",
    ["method", "path"],
)
RAG_TOTAL = Counter(
    "fabcopilot_rag_requests_total",
    "RAG 请求总数",
    ["mode", "refused"],
)
LLM_TOKENS = Counter(
    "fabcopilot_llm_tokens_total",
    "LLM Token 用量",
    ["kind"],
)
TOOL_CALLS = Counter(
    "fabcopilot_tool_calls_total",
    "Agent 工具调用次数",
    ["tool", "status"],
)


def record_request(method: str, path: str, status: int, duration_ms: float) -> None:
    REQUEST_COUNT.labels(method=method, path=path, status=str(status)).inc()
    REQUEST_LATENCY.labels(method=method, path=path).observe(duration_ms / 1000.0)


def record_rag(mode: str, refused: bool, prompt_tokens: int, completion_tokens: int) -> None:
    RAG_TOTAL.labels(mode=mode, refused=str(refused).lower()).inc()
    LLM_TOKENS.labels(kind="prompt").inc(prompt_tokens)
    LLM_TOKENS.labels(kind="completion").inc(completion_tokens)


def record_tool(tool: str, ok: bool) -> None:
    TOOL_CALLS.labels(tool=tool, status="ok" if ok else "error").inc()


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(int(round(p * (len(ordered) - 1))), len(ordered) - 1)
    return round(ordered[idx], 2)


def summarize_traces(limit: int = 1000) -> dict[str, Any]:
    events = load_traces(limit=limit)
    requests = [e for e in events if e.get("kind") == "request"]
    rags = [e for e in events if e.get("kind") == "rag"]
    agents = [e for e in events if e.get("kind") == "agent"]
    tools = [e for e in events if e.get("kind") == "tool"]

    request_latencies = [float(e.get("duration_ms", 0)) for e in requests]
    rag_latencies = [float(e.get("latency_ms", 0)) for e in rags]
    prompt_tokens = [int(e.get("prompt_tokens", 0)) for e in rags]
    completion_tokens = [int(e.get("completion_tokens", 0)) for e in rags]
    refused = [e for e in rags if e.get("refused")]
    cache_hits = [e for e in rags if e.get("cache_hit")]
    tool_ok = [e for e in tools if e.get("ok")]
    errors = [e for e in requests if int(e.get("status", 200)) >= 500]

    return {
        "trace_events": len(events),
        "http_requests": len(requests),
        "http_errors": len(errors),
        "http_error_rate": round(len(errors) / max(len(requests), 1), 4),
        "http_avg_latency_ms": round(statistics.fmean(request_latencies), 2) if request_latencies else 0.0,
        "http_p95_latency_ms": percentile(request_latencies, 0.95),
        "rag_requests": len(rags),
        "rag_refusal_rate": round(len(refused) / max(len(rags), 1), 4),
        "cache_hit_rate": round(len(cache_hits) / max(len(rags), 1), 4),
        "rag_avg_latency_ms": round(statistics.fmean(rag_latencies), 2) if rag_latencies else 0.0,
        "rag_p95_latency_ms": percentile(rag_latencies, 0.95),
        "total_prompt_tokens": sum(prompt_tokens),
        "total_completion_tokens": sum(completion_tokens),
        "avg_prompt_tokens": round(statistics.fmean(prompt_tokens), 1) if prompt_tokens else 0.0,
        "avg_completion_tokens": round(statistics.fmean(completion_tokens), 1) if completion_tokens else 0.0,
        "agent_runs": len(agents),
        "agent_success_rate": round(
            sum(1 for e in agents if e.get("status") in {"pending_approval", "approved", "completed"})
            / max(len(agents), 1),
            4,
        ),
        "tool_calls": len(tools),
        "tool_success_rate": round(len(tool_ok) / max(len(tools), 1), 4),
        "recent_events": events[-30:],
    }
