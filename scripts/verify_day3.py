"""Day 3 可选增强验证：受控 NL2SQL、Redis 缓存/限流回退、本地 span 追踪。"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import Settings
from app.core.rate_limit import RateLimiter
from app.observability.tracing import SPAN_FILE, clear_spans, load_spans, span
from app.rag.cache import RedisTTLCache, build_cache
from app.tools.nl2sql import ControlledNL2SQL

REPORT = ROOT / "reports" / "day3_enhancements.json"


def main() -> int:
    cases: list[dict] = []

    def check(name: str, passed: bool, detail: str = "") -> None:
        cases.append({"name": name, "passed": bool(passed), "detail": detail})

    # 1. 受控 NL2SQL
    engine = ControlledNL2SQL()
    nl2sql_cases = [
        ("批次 B20250513-01 的概览", "batch_overview", False, None),
        ("批次 B20250513-01 有哪些 SPC 告警", "spc_signals_by_batch", False, None),
        ("批次 B20250513-01 的 SPC 告警等级分布", "spc_severity_summary_by_batch", False, None),
        ("批次 B20250513-01 的检测结果分布", "inspection_summary_by_batch", False, None),
        ("批次 B20250513-01 哪些工艺参数超窗了", "param_over_window_by_batch", False, None),
        ("高风险 SPC 告警有哪些", "spc_high_risk", False, None),
        ("刻蚀设备清单", "equipment_by_process", False, None),
        ("刻蚀有哪些批次", "batches_by_process", False, None),
        ("DROP TABLE batch; --", None, True, "unsafe_query"),
        ("帮我写一首关于春天的诗", None, True, "unsupported_question"),
    ]
    nl2sql_results = []
    for question, intent, refused, reason in nl2sql_cases:
        result = engine.ask(question, limit=5)
        ok = (
            result["refused"] is refused
            and (intent is None or result["intent"] == intent)
            and (reason is None or result["refusal_reason"] == reason)
            and (refused or result["row_count"] > 0 or intent in {"param_over_window_by_batch"})
        )
        check(f"NL2SQL：{question}", ok, f"intent={result['intent']} rows={result['row_count']} refused={result['refused']}")
        nl2sql_results.append(
            {
                "question": question,
                "intent": result["intent"],
                "refused": result["refused"],
                "refusal_reason": result["refusal_reason"],
                "row_count": result["row_count"],
                "sql": result["sql"],
            }
        )

    # 2. Redis 缓存不可用时回退内存
    settings_redis = Settings(cache_backend="redis", redis_url="redis://127.0.0.1:6399/0")
    cache = build_cache(settings_redis)
    cache.set("day3:key", {"ok": True})
    cache_ok = isinstance(cache, RedisTTLCache) and cache.get("day3:key") == {"ok": True}
    check("Redis 缓存不可用时自动回退内存", cache_ok)

    # 3. 限流：内存滑动固定窗口
    limit_settings = Settings(
        rate_limit_enabled=True,
        rate_limit_requests=2,
        rate_limit_window_seconds=60,
        redis_url="redis://127.0.0.1:6399/0",
    )
    limiter = RateLimiter(limit_settings)

    async def run_limit():
        return [await limiter.check("verify:/api/v1/chat") for _ in range(3)]

    results = asyncio.run(run_limit())
    rate_ok = results[0][0] and results[1][0] and (not results[2][0]) and results[2][2] >= 1
    check(
        "限流：前两次允许、第三次 429 级拒绝",
        rate_ok,
        f"allowed={[r[0] for r in results]}, retry_after={results[2][2]}",
    )

    # 4. 本地 span 采集
    clear_spans()
    with span("verify.day3", step="span-test") as current:
        current.set_attribute("value", 123)
    spans = load_spans(limit=10)
    span_ok = any(s["name"] == "verify.day3" and s["attributes"].get("value") == 123 for s in spans)
    check("本地 span 采集（OTLP 可选上报）", span_ok, f"spans={len(spans)}")

    passed = sum(1 for c in cases if c["passed"])
    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "passed": passed,
        "total": len(cases),
        "data_note": "本地合成数据验证；Redis 不可用时回退内存；OTLP 上报未在真实 Langfuse/Phoenix 实例验证。",
        "cases": cases,
        "nl2sql_results": nl2sql_results,
        "span_file": str(SPAN_FILE),
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    for case in cases:
        print(("[PASS] " if case["passed"] else "[FAIL] ") + case["name"] + (f" | {case['detail']}" if case["detail"] else ""))
    print(f"\nDay 3 verification: {passed}/{len(cases)} passed")
    print(f"Report written to {REPORT}")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
