# FabCopilot 半导体工艺质量智能助手

个人 Demo 项目：把 SOP / FMEA / 8D 知识、SPC 告警、批次追溯和受控报告生成，做成一个有引用、可拒答、可评估、可监控的制造质量 Copilot。

> 数据边界：本项目的文档、业务表和问答集均为合成或脱敏模拟数据，不代表真实产线；所有评估指标均为本地基准，不包装成生产数据。本地默认使用 Mock LLM + 哈希 Embedding，可切换 Ollama 与 BGE/SentenceTransformer。

## 已实现能力

- **知识库与版本/权限控制**：20 篇带 JSON front matter 的 SOP、FMEA、8D、设备手册；按 Markdown 章节切分，继承 `version`、`is_current`、`access_roles` 等元数据。
- **RAG 检索链路**：纯向量基线、BM25 + 向量 + RRF 混合检索、混合检索 + Lexical Rerank 三组模式；仅检索当前版本、按角色过滤、低证据拒答、旧版本文档和权限陷阱识别；输出引用列表与 Prompt 版本。
- **LangGraph Agent**：Supervisor 路由到检索问答、澄清或异常分析；异常分析依次调用 `query_spc` → `trace_batch` → `compare_batches` → `search_knowledge` → 生成报告草稿，草稿默认 `PENDING_APPROVAL`，需人工确认，AI 不执行冻结、放行、停线等动作。
- **离线评估**：120 条黄金集（80 可回答、20 不可回答、10 旧版本陷阱、10 权限陷阱）+ 8 个 Agent 任务，覆盖检索消融、引用、忠实度、拒答、旧版本/权限泄漏、任务/工具选择准确率。
- **可观测性与稳定性**：`X-Request-ID`/`X-Trace-ID`、JSONL trace、Prometheus `/metrics`、`X-Fault-Mode` 故障注入；支持向量库不可用、Rerank 超时、LLM 超时、工具超时四类降级。
- **性能与成本**：Locust 压测脚本、P50/P95、吞吐、错误率、Token 指标、进程内 TTL 响应缓存与命中率统计。
- **演示与看板**：Streamlit 看板覆盖知识问答、异常分析 Agent 与人工确认、评估/故障注入/压测/实时观测；提供三个场景的 CLI 演示脚本。
- **Day 3 可选增强**：受控 NL2SQL（自然语言 → 白名单模板 → 参数化只读查询，SQLite authorizer 二次防护）；Redis 响应缓存与 API 限流（Redis 不可用自动回退内存）；本地 span 采集 + 可选 OTLP/HTTP 上报（Phoenix/Langfuse 兼容）。

## 架构

完整架构图见 [docs/architecture.md](docs/architecture.md)（包含总体架构、RAG 流程、LangGraph 状态图、评估与观测闭环）。

```text
Streamlit / API 调用方
        ↓
FastAPI 后端（/api/v1/chat、/api/v1/agent/run、/api/v1/agent/approve、/observability/*、/metrics）
        ↓
RAG 链路：检索（vector / hybrid / hybrid_rerank）→ 证据评估 → 生成或拒答 → 引用
        ↓
LangGraph Agent（Supervisor）
 ├─ 检索问答：RAG + 拒答
 ├─ 异常分析：SPC 查询 → 批次追溯 → 同条件对比 → 知识检索
 └─ 报告草稿：生成 PENDING_APPROVAL 草稿，人工确认
        ↓
PostgreSQL + pgvector（可选）/ 本地 JSON 索引 / BM25 / Redis（可选）/ Ollama 或 Mock LLM
        ↓
评估与监控：黄金集、trace、Prometheus 指标、性能报告
```

## 项目文档

- [系统设计方案（约 1 万字）](docs/FabCopilot_系统设计方案.md)
- [架构图](docs/architecture.md)
- [简历项目描述与面试表达](docs/resume_project_description.md)
- [评估报告](reports/eval_report.md)｜[故障注入结果](reports/fault_injection.json)｜[性能与成本报告](reports/perf_report.md)

## 目录结构

```text
fabcopilot/
  app/
    api/routes/       # health、chat、agent、observability 路由
    core/             # 配置与结构化日志
    db/               # 数据库连接
    rag/              # 解析、切分、Embedding、BM25、检索、Prompt、缓存、LLM
    agents/           # LangGraph 工作流
    tools/            # SPC、追溯、对比、知识检索、报告草稿
    eval/             # 指标与 RAGAS 适配
    observability/    # trace、Prometheus 指标
  frontend/           # Streamlit 看板（问答 / Agent / 评估监控）
  scripts/            # 数据生成、入库、评估、故障注入、演示脚本、Locust、性能汇总
  docs/               # 系统设计方案、架构图、简历项目描述
  data/               # 合成文档、业务表、问答集与本地索引
  tests/              # 测试
  reports/            # 评估、故障注入、性能报告
  docker-compose.yml
  Dockerfile
  requirements*.txt
```

## 本地快速开始（无需 Docker / Ollama）

```bash
cd fabcopilot
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash
pip install -r requirements.txt

# 如已存在 data/index 可跳过；重跑可完整重建
python scripts/ingest.py

uvicorn app.main:app --port 8000
```

打开 `http://127.0.0.1:8000/docs` 调试接口。离线默认配置：`LLM_PROVIDER=mock`、`EMBEDDING_PROVIDER=hash`，无需外部模型即可跑通全链路。

启动 Streamlit 看板（另开终端，API 需已启动）：

```bash
streamlit run frontend/streamlit_app.py
# 浏览器访问 http://localhost:8501
```

命令行演示三个场景（另开终端，API 需已启动）：

```bash
python scripts/demo_scenarios.py --scenario all --output reports/demo_transcript.md
# 或单独运行：--scenario qa / agent / fault
```

演示脚本覆盖：① 规范问答与拒答边界（可回答、不可回答、权限陷阱）；② 批次异常分析 Agent + 报告草稿人工确认；③ 故障注入（LLM 超时回退、工具超时转人工确认）。

### 主要接口

- `POST /api/v1/chat`：知识问答（字段：`question`、`user_role`、`mode`、`top_k`）
- `POST /api/v1/agent/run`：Agent 任务（如批次异常分析）
- `POST /api/v1/agent/approve`：人工确认报告草稿
- `GET /api/v1/health`、`GET /api/v1/ready`
- `POST /api/v1/analytics/nl2sql`：受控问数（字段：`question`、`limit`）
- `GET /api/v1/observability/summary`、`GET /api/v1/observability/traces`、`GET /api/v1/observability/spans`
- `GET /metrics`：Prometheus 指标

### Docker Compose（完整依赖路径）

```bash
cp .env.example .env
docker compose up -d --build
```

启动后访问：前端 `http://localhost:8501`、API 文档 `http://localhost:8000/docs`、Ollama `http://localhost:11434`。首次启动后可按需拉取本地模型：`docker compose exec ollama ollama pull qwen2.5:3b-instruct`。

## 评估结果（本地合成数据基准）

```bash
python scripts/run_eval.py
```

| 检索模式 | 回答成功率 | Hit@5 | 拒答准确率 | P95 延迟 |
|---|---:|---:|---:|---:|
| vector | 74.74% | 96.84% | 100% | 11.55ms |
| hybrid | 75.79% | 98.95% | 100% | 32.42ms |
| hybrid_rerank | 83.16% | 100% | 100% | 34.75ms |

- Agent 任务成功率 100%，工具选择准确率 100%，工作流引擎为 LangGraph。
- 详细结果见 [reports/eval_report.md](reports/eval_report.md)；评测使用离线 token overlap 启发式判定，不冒充 RAGAS/生产指标。

## 故障注入与稳定性

```bash
python scripts/fault_injection.py
```

通过请求头 `X-Fault-Mode` 触发降级：`vector_down`、`rerank_timeout`、`llm_timeout`、`tool_timeout`。本地验证 5/5 通过，结果见 [reports/fault_injection.json](reports/fault_injection.json)。

## 性能与成本（本地压测）

```bash
locust -f scripts/locustfile.py --host http://127.0.0.1:8000 --headless -u 10 -r 5 -t 90s --csv reports/perf/locust --only-summary
python scripts/perf_summary.py
```

本地压测结果：总请求 2169，失败 0，吞吐约 23.79 RPS，`/chat` P50 220ms、P95 310ms、P99 850ms；固定 5 个问题循环时缓存命中率 99.74%，未命中缓存时平均输入约 103 Token、输出约 78 Token。完整口径见 [reports/perf_report.md](reports/perf_report.md)。

## Day 3 可选增强

### 受控 NL2SQL（白名单模板，不执行模型自由生成的 SQL）

```bash
curl -X POST http://127.0.0.1:8000/api/v1/analytics/nl2sql \
  -H "Content-Type: application/json" \
  -d '{"question": "批次 B20250513-01 哪些工艺参数超窗了", "limit": 10}'
```

- 仅支持白名单模板：批次概览、SPC 告警/等级分布、检测结果分布/记录、工艺参数超窗、设备清单、批次清单、高风险 SPC 告警；
- 自然语言只用于意图识别与参数提取（批次号、工艺段），SQL 由模板生成并使用 `?` 参数绑定；
- SQLite 内存库加载合成 CSV，`set_authorizer` 仅允许 SELECT 白名单表/列与聚合函数；
- 拒绝分号、注释、DDL/DML 关键字；无法匹配模板时返回 `unsupported_question`，检测到危险输入返回 `unsafe_query`。

### Redis 缓存与限流（自动回退内存）

- 配置 `CACHE_BACKEND=redis` 启用 Redis 响应缓存；连接失败时 30 秒内自动回退进程内 TTL 缓存；
- 配置 `RATE_LIMIT_ENABLED=true`、`RATE_LIMIT_REQUESTS=120`、`RATE_LIMIT_WINDOW_SECONDS=60` 启用固定窗口限流，超限返回 `429`、`Retry-After`、`X-RateLimit-*`；
- 本地默认关闭限流、使用内存缓存，避免影响离线演示与压测；Docker Compose 默认启用 Redis 缓存与限流。

### 链路追踪（本地 span + 可选 OTLP 上报）

- `app/observability/tracing.py` 记录 RAG 检索/生成、NL2SQL 执行等 span 到 `reports/spans.jsonl`，可通过 `GET /api/v1/observability/spans` 查看；
- 设置 `OTLP_TRACES_ENDPOINT`（如 Phoenix `http://localhost:6006/v1/traces` 或 Langfuse OTLP 地址）与 `OTLP_TRACES_HEADERS` 后，以 OTLP/HTTP JSON 后台上报，失败不影响主流程；
- 说明：本地上报逻辑已实现并通过本地 span 验证，未连接真实 Langfuse/Phoenix 实例做端到端验证。

本地验证：

```bash
python scripts/verify_day3.py   # 13/13 通过（NL2SQL、Redis 回退、限流、span）
pytest
```

结果见 [reports/day3_enhancements.json](reports/day3_enhancements.json)。

## 测试

```bash
pytest
python -m compileall -q app scripts
```

## 后续计划

1. 在可用环境完成 Docker Compose 端到端验证与真实模型（Ollama/BGE）对比；
2. 接入真实 Phoenix/Langfuse 实例验证 OTLP 上报与看板展示。
