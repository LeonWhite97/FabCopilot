"""trace_id、故障注入上下文与 JSONL 事件记录。"""

from __future__ import annotations

import contextvars
import json
import threading
import time
from pathlib import Path
from typing import Any

from app.rag.store import PROJECT_ROOT

TRACE_FILE = PROJECT_ROOT / "reports" / "traces.jsonl"
_lock = threading.Lock()

_trace_id: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="")
_fault_mode: contextvars.ContextVar[str] = contextvars.ContextVar("fault_mode", default="")


def set_trace_id(value: str):
    return _trace_id.set(value)


def get_trace_id() -> str:
    return _trace_id.get()


def reset_trace_id(token) -> None:
    _trace_id.reset(token)


def set_fault_mode(value: str):
    return _fault_mode.set(value)


def get_fault_mode() -> str:
    return _fault_mode.get()


def reset_fault_mode(token) -> None:
    _fault_mode.reset(token)


def record_event(kind: str, **fields: Any) -> None:
    event = {
        "timestamp": time.time(),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "trace_id": get_trace_id() or "-",
        "kind": kind,
        **fields,
    }
    line = json.dumps(event, ensure_ascii=False)
    with _lock:
        TRACE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with TRACE_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


def load_traces(limit: int = 500) -> list[dict[str, Any]]:
    if not TRACE_FILE.exists():
        return []
    with _lock:
        lines = TRACE_FILE.read_text(encoding="utf-8").splitlines()
    events = []
    for line in lines[-limit:]:
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def clear_traces() -> None:
    with _lock:
        if TRACE_FILE.exists():
            TRACE_FILE.unlink()
