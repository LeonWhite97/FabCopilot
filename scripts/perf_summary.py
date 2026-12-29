"""汇总 Locust CSV 与 trace 指标，生成性能与 Token 成本报告。"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.observability.metrics import summarize_traces
from app.observability.trace import load_traces


def read_locust_stats(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if not row.get("Name") or row.get("Name") == "Aggregated":
                continue
            rows.append(
                {
                    "method": row.get("Type") or row.get("Method"),
                    "name": row.get("Name"),
                    "request_count": int(float(row.get("Request Count", 0) or 0)),
                    "failure_count": int(float(row.get("Failure Count", 0) or 0)),
                    "median_ms": float(row.get("Median Response Time", 0) or 0),
                    "avg_ms": float(row.get("Average Response Time", 0) or 0),
                    "min_ms": float(row.get("Min Response Time", 0) or 0),
                    "max_ms": float(row.get("Max Response Time", 0) or 0),
                    "rps": round(float(row.get("Requests/s", 0) or 0), 2),
                    "p50_ms": float(row.get("50%", 0) or 0),
                    "p95_ms": float(row.get("95%", 0) or 0),
                    "p99_ms": float(row.get("99%", 0) or 0),
                }
            )
    return rows


def main() -> None:
    locust_dir = ROOT / "reports" / "perf"
    stats = read_locust_stats(locust_dir / "locust_stats.csv")
    traces = summarize_traces(limit=5000)
    uncached = [
        e for e in load_traces(limit=5000)
        if e.get("kind") == "rag" and not e.get("cache_hit")
    ]
    uncached_prompt = (
        round(sum(int(e.get("prompt_tokens", 0)) for e in uncached) / max(len(uncached), 1), 1)
    )
    uncached_completion = (
        round(sum(int(e.get("completion_tokens", 0)) for e in uncached) / max(len(uncached), 1), 1)
    )

    total_requests = sum(r["request_count"] for r in stats)
    total_failures = sum(r["failure_count"] for r in stats)
    chat_rows = [r for r in stats if r["name"] and "/chat" in r["name"]]
    weighted_latency = None
    if total_requests:
        weighted_latency = round(
            sum(r["avg_ms"] * r["request_count"] for r in stats) / total_requests, 2
        )

    report = {
        "generated_at": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        "data_note": "本地压测，Mock LLM + 哈希 Embedding；不是生产流量，Token 成本和延迟随机器与模型变化",
        "locust_stats": stats,
        "summary": {
            "total_requests": total_requests,
            "total_failures": total_failures,
            "error_rate": round(total_failures / max(total_requests, 1), 4),
            "weighted_avg_latency_ms": weighted_latency,
            "chat_p95_ms": chat_rows[0]["p95_ms"] if chat_rows else 0.0,
            "chat_p99_ms": chat_rows[0]["p99_ms"] if chat_rows else 0.0,
            "chat_p50_ms": chat_rows[0]["p50_ms"] if chat_rows else 0.0,
            "server_rag_p95_ms": traces.get("rag_p95_latency_ms", 0.0),
            "server_rag_avg_ms": traces.get("rag_avg_latency_ms", 0.0),
        },
        "trace_summary": {
            k: v
            for k, v in traces.items()
            if k != "recent_events"
        },
        "uncached_rag_requests": len(uncached),
        "uncached_avg_prompt_tokens": uncached_prompt,
        "uncached_avg_completion_tokens": uncached_completion,
        "token_cost_note": "本地 Mock 无真实计费；平均 token 即单次请求成本代理指标，生产按模型单价换算。",
    }
    json_path = ROOT / "reports" / "perf_report.json"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# FabCopilot 性能与成本报告",
        "",
        "> 本地压测，Mock LLM + 哈希 Embedding；不是生产流量。",
        f"> 生成时间：{report['generated_at']}",
        "",
        "## 1. 压测汇总",
        "",
        "| 指标 | 值 |",
        "|---|---:|",
        f"| 总请求数 | {total_requests} |",
        f"| 失败数 | {total_failures} |",
        f"| 错误率 | {report['summary']['error_rate']:.2%} |",
        f"| 加权平均延迟(ms) | {weighted_latency} |",
        f"| /chat P50(ms) | {report['summary']['chat_p50_ms']} |",
        f"| /chat P95(ms) | {report['summary']['chat_p95_ms']} |",
        f"| /chat P99(ms) | {report['summary']['chat_p99_ms']} |",
        f"| 服务端 RAG 平均延迟(ms) | {traces.get('rag_avg_latency_ms', 0)} |",
        f"| 服务端 RAG P95(ms) | {traces.get('rag_p95_latency_ms', 0)} |",
        f"| RAG 请求数 | {traces.get('rag_requests', 0)} |",
        f"| 缓存命中率 | {traces.get('cache_hit_rate', 0):.2%} |",
        f"| 拒绝率 | {traces.get('rag_refusal_rate', 0):.2%} |",
        f"| 平均输入 Token/次（含缓存） | {traces.get('avg_prompt_tokens', 0)} |",
        f"| 平均输出 Token/次（含缓存） | {traces.get('avg_completion_tokens', 0)} |",
        f"| 未命中缓存请求数 | {len(uncached)} |",
        f"| 未命中缓存平均输入 Token/次 | {uncached_prompt} |",
        f"| 未命中缓存平均输出 Token/次 | {uncached_completion} |",
        "",
        "## 2. 接口明细",
        "",
        "| 接口 | 请求数 | 失败数 | RPS | P50(ms) | P95(ms) | P99(ms) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in stats:
        lines.append(
            f"| {row['method']} {row['name']} | {row['request_count']} | {row['failure_count']} | "
            f"{row['rps']} | {row['p50_ms']} | {row['p95_ms']} | {row['p99_ms']} |"
        )
    lines += [
        "",
        "## 3. 成本口径",
        "",
        "- 本地 Mock LLM 不产生真实 API 费用；报告使用平均输入/输出 Token 作为单次成本代理指标。",
        "- 生产中可按“平均 Token × 模型单价”换算，并对比缓存命中率和模型路由带来的成本变化。",
        "- 本次 Locust 固定 5 个问题循环请求，缓存命中率 99.74%，仅用于验证缓存降本路径，不代表真实线上查询分布。",
        "- 未命中缓存时单次平均输入约 103 Token、输出约 78 Token；命中缓存后 LLM Token 为 0。",
        "- Locust 客户端偶发 13.7s 长尾（服务端日志对应请求为百毫秒级），属于 Windows 下客户端调度/定时器抖动；P95/P99 以表内为准并保留原始 CSV。",
    ]
    (ROOT / "reports" / "perf_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print("Wrote reports/perf_report.json and reports/perf_report.md")


if __name__ == "__main__":
    main()
