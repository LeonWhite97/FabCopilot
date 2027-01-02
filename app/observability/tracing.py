"""轻量链路 span 采集：本地 JSONL + 可选 OTLP/HTTP JSON 上报（Phoenix / Langfuse 兼容）。

本地离线环境无需额外依赖即可记录 span；配置以下环境变量后可上报到支持 OTLP/HTTP 的平台：
- OTLP_TRACES_ENDPOINT：例如 http://localhost:6006/v1/traces（Phoenix）或 Langfuse OTLP 地址
- OTLP_TRACES_HEADERS：JSON 字符串，例如 {"Authorization": "Basic xxx"}
"""

from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
import logging
import os
import threading
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.observability.trace import get_trace_id
from app.rag.store import PROJECT_ROOT

logger = logging.getLogger(__name__)
SPAN_FILE = PROJECT_ROOT / "reports" / "spans.jsonl"
_lock = threading.Lock()
_span_stack: contextvars.ContextVar[tuple[str, ...]] = contextvars.ContextVar("span_stack", default=())


class SpanHandle:
    def __init__(self, attributes: dict[str, Any]) -> None:
        self.attributes = attributes

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value


def _trace_id_hex() -> str:
    raw = get_trace_id() or uuid.uuid4().hex
    hex_only = "".join(ch for ch in raw.lower() if ch in "0123456789abcdef")
    if len(hex_only) >= 32:
        return hex_only[:32]
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _tracing_enabled() -> bool:
    return os.getenv("TRACING_ENABLED", "true").lower() not in {"0", "false", "no", "off"}


def _any_value(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    if value is None:
        return {"stringValue": ""}
    if isinstance(value, (list, tuple, dict)):
        return {"stringValue": json.dumps(value, ensure_ascii=False, default=str)}
    return {"stringValue": str(value)}


def _post_otlp(payload: dict[str, Any], headers: dict[str, str]) -> None:
    try:
        request = urllib.request.Request(
            headers["_endpoint"],
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={k: v for k, v in headers.items() if not k.startswith("_")},
        )
        with urllib.request.urlopen(request, timeout=2):
            return
    except Exception as exc:  # noqa: BLE001
        logger.debug("OTLP span 上报失败（已忽略，不影响主流程）: %s", exc)


def _export_otlp(record: dict[str, Any]) -> None:
    endpoint = os.getenv("OTLP_TRACES_ENDPOINT", "").strip()
    if not endpoint:
        return
    headers: dict[str, str] = {"Content-Type": "application/json", "_endpoint": endpoint}
    raw_headers = os.getenv("OTLP_TRACES_HEADERS", "").strip()
    if raw_headers:
        try:
            parsed = json.loads(raw_headers)
            if isinstance(parsed, dict):
                headers.update({str(k): str(v) for k, v in parsed.items()})
        except json.JSONDecodeError:
            logger.warning("OTLP_TRACES_HEADERS 不是合法 JSON，已忽略")
    start_ns = int(record["start_time"] * 1_000_000_000)
    end_ns = int(record["end_time"] * 1_000_000_000)
    span_payload: dict[str, Any] = {
        "traceId": record["trace_id"],
        "spanId": record["span_id"],
        "name": record["name"],
        "kind": 1,
        "startTimeUnixNano": str(start_ns),
        "endTimeUnixNano": str(end_ns),
        "attributes": [
            {"key": key, "value": _any_value(value)}
            for key, value in (record.get("attributes") or {}).items()
        ],
        "status": {"code": 2 if record.get("status") == "error" else 1},
    }
    if record.get("parent_span_id"):
        span_payload["parentSpanId"] = record["parent_span_id"]
    payload = {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": "FabCopilot"}}
                    ]
                },
                "scopeSpans": [{"scope": {"name": "fabcopilot"}, "spans": [span_payload]}],
            }
        ]
    }
    threading.Thread(target=_post_otlp, args=(payload, headers), daemon=True).start()


def _write_span(record: dict[str, Any]) -> None:
    line = json.dumps(record, ensure_ascii=False, default=str)
    with _lock:
        SPAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        with SPAN_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


@contextlib.contextmanager
def span(name: str, **attributes: Any) -> Iterator[SpanHandle]:
    """记录一个 span；无论本地还是外部上报失败都不影响业务主流程。"""
    handle = SpanHandle(dict(attributes))
    if not _tracing_enabled():
        yield handle
        return
    stack = _span_stack.get()
    parent_id = stack[-1] if stack else None
    span_id = uuid.uuid4().hex[:16]
    trace_id = _trace_id_hex()
    started = time.time()
    started_perf = time.perf_counter()
    token = _span_stack.set(stack + (span_id,))
    status = "ok"
    try:
        yield handle
    except Exception as exc:  # noqa: BLE001
        status = "error"
        handle.attributes["error"] = str(exc)[:300]
        raise
    finally:
        _span_stack.reset(token)
        ended = time.time()
        record = {
            "timestamp": started,
            "time": datetime.fromtimestamp(started, tz=timezone.utc).isoformat(),
            "trace_id": trace_id,
            "span_id": span_id,
            "parent_span_id": parent_id,
            "name": name,
            "status": status,
            "duration_ms": round((time.perf_counter() - started_perf) * 1000, 2),
            "start_time": started,
            "end_time": ended,
            "attributes": handle.attributes,
        }
        try:
            _write_span(record)
            _export_otlp(record)
        except Exception as exc:  # noqa: BLE001
            logger.debug("span 记录失败（已忽略）: %s", exc)


def load_spans(limit: int = 200) -> list[dict[str, Any]]:
    if not SPAN_FILE.exists():
        return []
    with _lock:
        lines = SPAN_FILE.read_text(encoding="utf-8").splitlines()
    spans: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        try:
            spans.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return spans


def clear_spans() -> None:
    with _lock:
        if SPAN_FILE.exists():
            SPAN_FILE.unlink()
