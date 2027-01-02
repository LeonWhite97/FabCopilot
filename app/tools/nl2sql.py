"""受控 NL2SQL：自然语言 → 白名单模板 → 参数化只读查询。

安全边界：
1. 不执行模型自由生成的 SQL；只允许白名单模板生成的 SELECT；
2. SQLite authorizer 仅允许读取白名单表/列与聚合函数；
3. 所有参数使用 ? 占位符绑定，拒绝分号、注释与 DDL/DML 关键字；
4. 数据源为本地合成 CSV，结果只读，不写库、不访问真实生产数据。
"""

from __future__ import annotations

import csv
import re
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.rag.store import PROJECT_ROOT, resolve_path

TABLE_SCHEMAS: dict[str, dict[str, str]] = {
    "batch": {
        "batch_id": "TEXT",
        "product_code": "TEXT",
        "material_lot": "TEXT",
        "process": "TEXT",
        "equipment_id": "TEXT",
        "program_version": "TEXT",
        "start_time": "TEXT",
        "end_time": "TEXT",
        "status": "TEXT",
        "quantity": "INTEGER",
    },
    "equipment": {
        "equipment_id": "TEXT",
        "equipment_name": "TEXT",
        "process": "TEXT",
        "model": "TEXT",
        "status": "TEXT",
        "location": "TEXT",
    },
    "spc_signal": {
        "signal_id": "TEXT",
        "batch_id": "TEXT",
        "equipment_id": "TEXT",
        "process": "TEXT",
        "parameter": "TEXT",
        "signal_time": "TEXT",
        "rule_type": "TEXT",
        "severity": "TEXT",
        "value": "REAL",
        "control_limit": "REAL",
        "spec_limit": "REAL",
        "status": "TEXT",
    },
    "inspection_result": {
        "inspection_id": "TEXT",
        "batch_id": "TEXT",
        "equipment_id": "TEXT",
        "inspection_time": "TEXT",
        "inspection_item": "TEXT",
        "result": "TEXT",
        "bin_code": "TEXT",
        "defect_code": "TEXT",
        "reviewer_id": "TEXT",
    },
    "process_param": {
        "param_id": "TEXT",
        "batch_id": "TEXT",
        "equipment_id": "TEXT",
        "param_name": "TEXT",
        "param_value": "REAL",
        "lower_limit": "REAL",
        "upper_limit": "REAL",
        "unit": "TEXT",
        "timestamp": "TEXT",
    },
}

NUMERIC_COLUMNS = {
    table: {col for col, dtype in cols.items() if dtype in {"INTEGER", "REAL"}}
    for table, cols in TABLE_SCHEMAS.items()
}

ALLOWED_TABLES = set(TABLE_SCHEMAS)
ALLOWED_FUNCTIONS = {"count", "avg", "min", "max", "sum", "round", "lower", "upper", "coalesce"}
SAFE_SQL_RE = re.compile(r"^\s*select\b", re.IGNORECASE)
FORBIDDEN_SQL_RE = re.compile(
    r"(;|--|/\*|\*/|\b(drop|delete|update|insert|alter|attach|detach|pragma|create|replace|truncate|grant|revoke|vacuum)\b)",
    re.IGNORECASE,
)
UNSAFE_QUESTION_RE = re.compile(
    r"(;|--|/\*|\b(drop|delete|update|insert|alter|attach|detach|pragma|create|truncate)\b)",
    re.IGNORECASE,
)
BATCH_RE = re.compile(r"B\d{8}-\d{2}")
EQUIPMENT_RE = re.compile(r"EQ-[A-Z]+-\d+")

PROCESS_KEYWORDS = ["刻蚀", "键合", "光刻", "薄膜", "扩散", "清洗", "量测", "CMP"]
TEMPLATE_DESCRIPTIONS = {
    "batch_overview": "按批次号查询批次、产品、工艺、设备与数量概览",
    "spc_signals_by_batch": "按批次号查询 SPC 告警信号明细",
    "spc_severity_summary_by_batch": "按批次号统计 SPC 告警严重等级分布",
    "spc_high_risk": "查询高风险 SPC 告警列表",
    "spc_severity_summary_all": "统计全部 SPC 告警的严重等级分布",
    "inspection_summary_by_batch": "按批次号统计检测结果分布",
    "inspection_records_by_batch": "按批次号查询检测记录明细",
    "param_over_window_by_batch": "按批次号查询超出规格窗口的工艺参数",
    "equipment_all": "查询设备清单",
    "equipment_by_process": "按工艺段查询设备清单",
    "batches_by_process": "按工艺段查询批次清单",
}


@dataclass
class NL2SQLPlan:
    question: str
    intent: str | None
    description: str
    sql: str | None = None
    params: tuple[Any, ...] = field(default_factory=tuple)
    tables: list[str] = field(default_factory=list)
    refused: bool = False
    refusal_reason: str | None = None


class ControlledNL2SQL:
    def __init__(self, settings: Settings | None = None, data_dir: str | Path | None = None) -> None:
        self.settings = settings or get_settings()
        base = Path(data_dir) if data_dir is not None else resolve_path(self.settings.data_dir) / "synthetic"
        self.data_dir = base
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(":memory:", check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._load_tables()
        self._conn.set_authorizer(self._authorizer)

    # ---------- 初始化只读数据 ----------
    def _load_tables(self) -> None:
        cur = self._conn.cursor()
        for table, columns in TABLE_SCHEMAS.items():
            column_sql = ", ".join(f"{col} {dtype}" for col, dtype in columns.items())
            cur.execute(f"CREATE TABLE {table} ({column_sql})")
            path = self.data_dir / f"{table}.csv"
            if not path.exists():
                continue
            with path.open("r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                rows = []
                for raw in reader:
                    cleaned = {}
                    for col in columns:
                        value = raw.get(col)
                        if value is None:
                            value = raw.get(f"\ufeff{col}")
                        if value == "":
                            value = None
                        elif value is not None and columns[col] in {"INTEGER", "REAL"}:
                            try:
                                value = int(float(value)) if columns[col] == "INTEGER" else float(value)
                            except (TypeError, ValueError):
                                value = None
                        cleaned[col] = value
                    rows.append(tuple(cleaned[col] for col in columns))
            placeholders = ", ".join(["?"] * len(columns))
            cur.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)
        self._conn.commit()

    @staticmethod
    def _authorizer(action, arg1, arg2, dbname, source) -> int:
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            if arg1 in ALLOWED_TABLES and (not arg2 or arg2 in TABLE_SCHEMAS[arg1]):
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_FUNCTION:
            if (arg2 or "").lower() in ALLOWED_FUNCTIONS:
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK if action == getattr(sqlite3, "SQLITE_TRANSACTION", -1) else sqlite3.SQLITE_DENY

    # ---------- 模板规划 ----------
    def _process_in_question(self, question: str) -> str | None:
        for process in PROCESS_KEYWORDS:
            if process in question:
                return process
        return None

    def plan_question(self, question: str, limit: int = 20) -> NL2SQLPlan:
        q = question.strip()
        if UNSAFE_QUESTION_RE.search(q):
            return NL2SQLPlan(
                question=q,
                intent=None,
                description="",
                refused=True,
                refusal_reason="unsafe_query",
            )
        batch_match = BATCH_RE.search(q)
        process = self._process_in_question(q)
        has = lambda *words: any(w in q for w in words)  # noqa: E731

        if batch_match:
            batch_id = batch_match.group(0)
            if has("超窗", "越限") or (has("参数") and has("超出", "超出窗口", "异常")):
                return NL2SQLPlan(
                    question=q,
                    intent="param_over_window_by_batch",
                    description=TEMPLATE_DESCRIPTIONS["param_over_window_by_batch"],
                    sql=(
                        "SELECT param_id, param_name, param_value, lower_limit, upper_limit, unit, timestamp "
                        "FROM process_param WHERE batch_id = ? "
                        "AND (param_value < lower_limit OR param_value > upper_limit) "
                        "ORDER BY timestamp LIMIT ?"
                    ),
                    params=(batch_id, limit),
                    tables=["process_param"],
                )
            if has("SPC", "spc", "预警", "告警", "信号", "规则"):
                if has("多少", "数量", "统计", "分布", "汇总", "汇总一下"):
                    return NL2SQLPlan(
                        question=q,
                        intent="spc_severity_summary_by_batch",
                        description=TEMPLATE_DESCRIPTIONS["spc_severity_summary_by_batch"],
                        sql=(
                            "SELECT severity, COUNT(*) AS signal_count FROM spc_signal "
                            "WHERE batch_id = ? GROUP BY severity ORDER BY signal_count DESC LIMIT ?"
                        ),
                        params=(batch_id, limit),
                        tables=["spc_signal"],
                    )
                return NL2SQLPlan(
                    question=q,
                    intent="spc_signals_by_batch",
                    description=TEMPLATE_DESCRIPTIONS["spc_signals_by_batch"],
                    sql=(
                        "SELECT signal_id, batch_id, equipment_id, process, parameter, signal_time, "
                        "rule_type, severity, value, control_limit, spec_limit, status "
                        "FROM spc_signal WHERE batch_id = ? "
                        "ORDER BY CASE severity WHEN '高风险' THEN 0 ELSE 1 END, signal_time LIMIT ?"
                    ),
                    params=(batch_id, limit),
                    tables=["spc_signal"],
                )
            if has("检测", "AOI", "aoi", "不良", "缺陷", "复判"):
                if has("明细", "记录", "清单", "列表"):
                    return NL2SQLPlan(
                        question=q,
                        intent="inspection_records_by_batch",
                        description=TEMPLATE_DESCRIPTIONS["inspection_records_by_batch"],
                        sql=(
                            "SELECT inspection_id, batch_id, equipment_id, inspection_time, inspection_item, "
                            "result, bin_code, defect_code, reviewer_id FROM inspection_result "
                            "WHERE batch_id = ? ORDER BY inspection_time LIMIT ?"
                        ),
                        params=(batch_id, limit),
                        tables=["inspection_result"],
                    )
                return NL2SQLPlan(
                    question=q,
                    intent="inspection_summary_by_batch",
                    description=TEMPLATE_DESCRIPTIONS["inspection_summary_by_batch"],
                    sql=(
                        "SELECT result, COUNT(*) AS inspection_count FROM inspection_result "
                        "WHERE batch_id = ? GROUP BY result ORDER BY inspection_count DESC LIMIT ?"
                    ),
                    params=(batch_id, limit),
                    tables=["inspection_result"],
                )
            return NL2SQLPlan(
                question=q,
                intent="batch_overview",
                description=TEMPLATE_DESCRIPTIONS["batch_overview"],
                sql=(
                    "SELECT b.batch_id, b.product_code, b.material_lot, b.process, b.equipment_id, "
                    "b.program_version, b.start_time, b.end_time, b.status, b.quantity, "
                    "e.equipment_name, e.model FROM batch b "
                    "LEFT JOIN equipment e ON b.equipment_id = e.equipment_id "
                    "WHERE b.batch_id = ? LIMIT ?"
                ),
                params=(batch_id, limit),
                tables=["batch", "equipment"],
            )

        if has("高风险") and has("SPC", "spc", "告警", "信号"):
            return NL2SQLPlan(
                question=q,
                intent="spc_high_risk",
                description=TEMPLATE_DESCRIPTIONS["spc_high_risk"],
                sql=(
                    "SELECT signal_id, batch_id, equipment_id, parameter, signal_time, rule_type, severity "
                    "FROM spc_signal WHERE severity = '高风险' ORDER BY signal_time DESC LIMIT ?"
                ),
                params=(limit,),
                tables=["spc_signal"],
            )
        if has("SPC", "spc", "告警", "信号") and has("统计", "分布", "多少", "汇总"):
            return NL2SQLPlan(
                question=q,
                intent="spc_severity_summary_all",
                description=TEMPLATE_DESCRIPTIONS["spc_severity_summary_all"],
                sql=(
                    "SELECT severity, COUNT(*) AS signal_count FROM spc_signal "
                    "GROUP BY severity ORDER BY signal_count DESC LIMIT ?"
                ),
                params=(limit,),
                tables=["spc_signal"],
            )
        if has("设备", "机台", "equipment"):
            if process:
                return NL2SQLPlan(
                    question=q,
                    intent="equipment_by_process",
                    description=TEMPLATE_DESCRIPTIONS["equipment_by_process"],
                    sql=(
                        "SELECT equipment_id, equipment_name, process, model, status, location "
                        "FROM equipment WHERE process = ? ORDER BY equipment_id LIMIT ?"
                    ),
                    params=(process, limit),
                    tables=["equipment"],
                )
            return NL2SQLPlan(
                question=q,
                intent="equipment_all",
                description=TEMPLATE_DESCRIPTIONS["equipment_all"],
                sql=(
                    "SELECT equipment_id, equipment_name, process, model, status, location "
                    "FROM equipment ORDER BY equipment_id LIMIT ?"
                ),
                params=(limit,),
                tables=["equipment"],
            )
        if has("批次") and process:
            return NL2SQLPlan(
                question=q,
                intent="batches_by_process",
                description=TEMPLATE_DESCRIPTIONS["batches_by_process"],
                sql=(
                    "SELECT batch_id, product_code, material_lot, process, equipment_id, "
                    "start_time, end_time, status, quantity FROM batch "
                    "WHERE process = ? ORDER BY start_time DESC LIMIT ?"
                ),
                params=(process, limit),
                tables=["batch"],
            )

        return NL2SQLPlan(
            question=q,
            intent=None,
            description="",
            refused=True,
            refusal_reason="unsupported_question",
        )

    @staticmethod
    def validate_sql(sql: str) -> None:
        if not SAFE_SQL_RE.match(sql):
            raise ValueError("只允许执行 SELECT 语句")
        if FORBIDDEN_SQL_RE.search(sql):
            raise ValueError("SQL 包含被禁止的关键字或符号")
        tables = set(re.findall(r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_]*)", sql, flags=re.IGNORECASE))
        unknown = {t.lower() for t in tables} - ALLOWED_TABLES
        if unknown:
            raise ValueError(f"不允许访问的表: {sorted(unknown)}")

    # ---------- 执行 ----------
    def ask(self, question: str, limit: int = 20) -> dict[str, Any]:
        started = time.perf_counter()
        plan = self.plan_question(question, limit=limit)
        if plan.refused or not plan.sql:
            elapsed = round((time.perf_counter() - started) * 1000, 2)
            reason = plan.refusal_reason or "unsupported_question"
            messages = {
                "unsafe_query": "检测到不安全输入，已拒绝执行。受控问数只接受白名单问题，不允许 DDL/DML 或注释注入。",
                "unsupported_question": (
                    "当前问题不在受控模板范围内，已拒答。可尝试：批次概览、批次 SPC 告警、批次检测结果、"
                    "批次工艺参数超窗、设备清单、高风险 SPC 告警等。"
                ),
            }
            return {
                "question": question,
                "refused": True,
                "refusal_reason": reason,
                "answer": messages.get(reason, messages["unsupported_question"]),
                "intent": None,
                "description": "",
                "sql": None,
                "params": [],
                "tables": [],
                "columns": [],
                "rows": [],
                "row_count": 0,
                "latency_ms": elapsed,
                "execution_ms": 0.0,
                "source": "synthetic_csv",
            }

        self.validate_sql(plan.sql)
        exec_started = time.perf_counter()
        with self._lock:
            cursor = self._conn.execute(plan.sql, plan.params)
            rows = [dict(row) for row in cursor.fetchall()]
            columns = [item[0] for item in cursor.description or []]
        execution_ms = round((time.perf_counter() - exec_started) * 1000, 2)
        elapsed = round((time.perf_counter() - started) * 1000, 2)
        return {
            "question": question,
            "refused": False,
            "refusal_reason": None,
            "answer": f"已按受控模板查询，共返回 {len(rows)} 行（数据源：本地合成 CSV，只读）。",
            "intent": plan.intent,
            "description": plan.description,
            "sql": plan.sql,
            "params": list(plan.params),
            "tables": plan.tables,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "latency_ms": elapsed,
            "execution_ms": execution_ms,
            "source": "synthetic_csv",
        }


_nl2sql: ControlledNL2SQL | None = None


def get_nl2sql() -> ControlledNL2SQL:
    global _nl2sql
    if _nl2sql is None:
        _nl2sql = ControlledNL2SQL()
    return _nl2sql
