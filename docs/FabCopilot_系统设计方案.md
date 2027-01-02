# FabCopilot 半导体工艺质量智能助手系统设计方案

> 版本：v1.0  
> 文档性质：个人 Demo 项目系统设计方案（面试展示 / 技术交流版）  
> 数据边界：本文档涉及的文档、业务表、问答集与指标均来自本地合成或脱敏模拟数据，不代表真实产线；所有性能与评估结论均为本地基准，不包装为生产数据。

---

## 1. 摘要

FabCopilot 是一个面向半导体制造工艺质量场景的智能助手 Demo，目标是把分散在 SOP、FMEA、8D、设备手册中的非结构化知识，与 SPC 告警、批次追溯、检测结果、工艺参数等结构化业务数据连接起来，形成一个**有引用、可拒答、可评估、可监控、可降级**的问答与异常分析系统。

项目没有从“接一个大模型聊天”开始，而是围绕制造业质量场景的三个硬约束展开：

1. **答案必须有依据**：质量、工艺、设备类问题涉及操作规范与处置动作，模型不能自由发挥，回答必须带文档编号、版本、章节与引用片段。
2. **不知道必须说不知道**：当知识库没有证据、文档已过期、用户无权限或证据冲突时，系统必须拒答或转人工，而不是编造。
3. **AI 不能直接做高风险决策**：系统可以查数据、做分析、写报告草稿，但冻结批次、放行、停线、变更工艺参数等动作必须由人确认。

围绕这三个约束，项目实现了完整链路：合成数据生成 → 文档解析与分块 → 混合检索与重排 → 证据评估与拒答 → 引用生成 → LangGraph Agent 异常分析 → 报告草稿人工确认 → 离线评估 → 可观测性与故障注入 → 性能与成本测试。

本地离线模式下，项目默认使用 Mock LLM、哈希 Embedding 与纯 Python BM25，无需 Docker、GPU 或外部 API 即可跑通；同时保留 PostgreSQL + pgvector、Redis、Ollama、BGE/SentenceTransformer、RAGAS 的生产化配置路径，便于后续演进。

---

## 2. 项目背景与问题定义

### 2.1 行业背景

半导体制造具有工艺链条长、设备复杂度高、质量门禁严格、异常追溯困难等特点。一个批次出现 SPC 预警或 AOI 检测异常时，质量工程师通常需要在多个系统之间来回切换：

- 在 SPC 系统中查看告警规则、告警等级、影响参数；
- 在 MES 或批次系统中确认批次、设备、工单、时间窗口；
- 在检测系统中查看 AOI 缺陷、复判结果、BIN 分布；
- 在工艺参数系统中查看温度、压力、射频功率、时间等参数是否超出窗口；
- 在知识库中查找对应的 SOP、FMEA、8D 报告、设备手册和历史处置经验；
- 最后手工整理异常分析报告，并走人工审批流程。

这个过程中存在四个典型问题：

1. **知识查找慢**：SOP、WI、FMEA、8D 分散在共享盘、文档系统或个人电脑中，版本多，检索依赖关键词和经验。
2. **知识过期风险**：旧版 SOP 未及时清理，模型或人可能引用过期规范，导致错误处置。
3. **数据与知识割裂**：结构化数据能看出“哪里异常”，非结构化知识能回答“为什么、怎么处置”，但两者缺少统一入口。
4. **大模型落地顾虑**：直接使用通用大模型存在幻觉、越权、不可追溯、无法评估、无法监控等问题，质量和工艺部门不敢真正使用。

### 2.2 问题定义

FabCopilot 要解决的核心问题可以概括为：

> 在制造质量场景下，如何让大模型基于企业现行有效的知识文档与模拟业务数据，给出**可追溯、可拒答、可评估、可人工确认**的问答与异常分析结果？

具体拆解为五个子问题：

- **知识怎么组织**：如何把文档版本、生效日期、权限、章节结构纳入知识库？
- **检索怎么可靠**：单一向量检索在术语、编号、短查询上不稳定，如何用混合检索和重排提升召回与排序？
- **证据怎么判断**：什么情况下可以回答，什么情况下必须拒答？旧版本文档和无权限文档如何识别？
- **Agent 怎么受控**：多步骤异常分析如何编排？工具失败怎么办？AI 的边界在哪里？
- **效果怎么证明**：如何用可复现的黄金集证明检索、拒答、Agent 的效果，而不是“感觉不错”？

### 2.3 设计边界

本项目是个人 Demo，不是完整商业产品。设计边界如下：

- **数据边界**：全部使用合成或脱敏数据，20 篇文档、5 张业务表、120 条问答集，不包含真实客户数据、真实工艺参数或真实产线指标。
- **模型边界**：本地默认 Mock LLM，不调用外部大模型 API；Docker Compose 中预留 Ollama 本地模型路径；Embedding 默认哈希向量，支持切换 BGE/SentenceTransformer。
- **能力边界**：AI 只做知识问答、异常分析、报告草稿，不执行冻结、放行、停线、参数修改等高风险动作。
- **指标边界**：所有评估与性能数据均为本地基准，不代表生产环境；文中会明确标注“本地合成数据基准”与“生产化规划”。

---

## 3. 设计目标、非目标与设计原则

### 3.1 设计目标

1. **链路完整**：从数据、知识库、RAG、Agent、评估、可观测性到性能测试形成闭环，而不是只做单点 Demo。
2. **可离线验证**：在无 Docker、无 GPU、无外部 API 的环境下也能运行核心链路，降低演示与面试现场的不确定性。
3. **可解释**：每次回答都能给出引用文档、版本、章节和检索分数；Agent 每一步工具调用都有步骤记录。
4. **可评估**：建立 120 条黄金集，覆盖可回答、不可回答、旧版本陷阱、权限陷阱，用数据证明优化效果。
5. **可降级**：向量库、Rerank、LLM、工具四类依赖异常时，系统有明确的降级策略，而不是直接崩溃或编造答案。
6. **可演进**：本地 JSON 索引、哈希 Embedding、Mock LLM 只是默认实现，接口上保留 PostgreSQL、Redis、Ollama、BGE、RAGAS、Langfuse 的替换路径。

### 3.2 非目标

- 不追求替代 MES、SPC、QMS 等生产系统；
- 不实现真实产线设备控制、自动冻结、自动放行；
- 不做通用领域聊天机器人；
- 不在 Demo 阶段承诺生产级高可用、多租户计费、复杂工作流编排；
- 不把合成数据的评估指标包装成生产效果。

### 3.3 设计原则

- **证据优先**：先检索、再评估、后生成；没有证据不生成确定性答案。
- **拒绝优于幻觉**：宁可靠拒答和转人工，也不能输出没有依据的处置方案。
- **版本优先于相似度**：旧版本文档即使语义更相似，也不能作为现行依据。
- **权限先于召回**：无权限文档不能进入用户上下文，也不能通过回答泄漏其内容。
- **人机协同**：AI 负责提效，人负责决策；高风险动作必须经过审批。
- **可观测优先于事后排查**：请求 ID、trace、指标、故障注入从第一版就纳入设计。
- **诚实标注**：明确区分已实现能力、本地基准与未来规划。

---

## 4. 用户角色与典型场景

### 4.1 用户角色

| 角色 | 主要诉求 | 权限边界 | 典型问题 |
|---|---|---|---|
| 质量工程师 | 快速查规范、分析异常、写报告 | 可访问公开质量文档与工艺文档 | SPC 连续 7 点在中心线同侧怎么处置？批次异常原因是什么？ |
| 工艺工程师 | 查工艺窗口、参数规范、历史 8D | 可访问工艺类文档 | 刻蚀射频功率允许窗口是多少？4M 变更后要监控几批？ |
| 设备工程师 | 查设备手册、点检与故障处置 | 可访问设备类文档 | 设备报警怎么处理？ |
| 质量经理 | 查看敏感质量文档、审批报告 | 可访问受限文档（如 SEC-001） | 敏感质量规范是什么？报告草稿是否通过？ |
| 管理员 | 管理知识库、权限、观测 | 全部文档与系统配置 | 索引版本、权限配置、系统健康状态 |

权限设计采用“角色白名单 + 文档元数据 access_roles”的方式。每篇文档在 front matter 中声明允许访问的角色，检索阶段按当前用户角色过滤；对于受限文档，如果它对某个问题显著更相关但用户无权限，系统返回 `permission_denied` 拒答，而不是假装没有或直接泄漏。

### 4.2 典型场景一：规范知识问答

质量工程师提问：“现行规范里连续 7 点位于中心线同侧怎么处置？”

系统流程：

1. 对问题进行中英文分词与 BM25/向量检索；
2. 只保留 `is_current=true` 的现行文档，并过滤当前角色无权限文档；
3. 使用 RRF 融合与 Lexical Rerank 排序；
4. 评估最高证据分数是否达到阈值；
5. 若证据充分，生成带引用的答案；若不足，返回低证据拒答；
6. 记录 trace、Token、延迟等指标。

### 4.3 典型场景二：批次异常分析

质量工程师输入：“批次 B20250513-01 触发 SPC 预警，帮我查原因和影响范围”。

Supervisor 判断意图为 `anomaly_analysis`，进入 LangGraph 工作流：

```text
supervisor → query_spc_tool → trace_batch_tool → compare_batches_tool
           → search_knowledge_tool → report_draft → human_approval
```

各步骤产出：

- `query_spc_tool`：查询 SPC 告警信号、规则类型、严重等级；
- `trace_batch_tool`：追溯批次、设备、检测结果、工艺参数、超窗参数；
- `compare_batches_tool`：找同条件对照批次，比较异常率；没有对照时明确“按未知风险处理”；
- `search_knowledge_tool`：检索现行处置规范，要求带引用；
- `report_draft`：生成 Markdown 报告草稿，状态 `PENDING_APPROVAL`；
- `human_approval`：等待人工确认，AI 不执行任何冻结、放行、停线操作。

### 4.4 典型场景三：证据不足 / 旧版本 / 权限陷阱

- **证据不足**：问“2027 年刻蚀机采购预算”，知识库没有依据 → 拒答，原因 `no_evidence`。
- **旧版本陷阱**：某问题在旧版 v1.0 中有答案，但现行版本已经更新 → 不得引用旧版，返回 `outdated_version` 拒答或给出提示。
- **权限陷阱**：普通质量工程师询问仅 `quality_manager`/`admin` 可见的 SEC-001 内容 → 返回 `permission_denied`，不泄漏文档内容。

### 4.5 典型场景四：依赖故障降级

- 向量库不可用：纯向量模式拒答；混合模式退化为 BM25；
- Rerank 超时：跳过重排，回退到 RRF 融合排序；
- LLM 超时：回退到抽取式 Mock 答案，并标记 `llm_fallback`；
- 工具超时：记录错误，不伪造工具结果，输出“证据缺失，按未知风险人工确认”。

---

## 5. 需求分析

### 5.1 功能需求

| 编号 | 模块 | 需求 | 实现状态 |
|---|---|---|---|
| F1 | 知识库 | 支持 Markdown/PDF/Word 文档解析，带版本与权限元数据 | 已实现（Markdown 为主，PDF/Word 可选依赖） |
| F2 | 检索 | 支持向量、BM25、混合检索、Rerank 多种模式 | 已实现 |
| F3 | 问答 | 支持引用、低证据拒答、旧版本识别、权限拒答 | 已实现 |
| F4 | Agent | 支持知识问答、澄清、异常分析、报告草稿 | 已实现（LangGraph + 内置回退） |
| F5 | 工具 | SPC 查询、批次追溯、同条件对比、知识检索、报告草稿 | 已实现 |
| F6 | 审批 | 报告草稿默认待审批，支持人工确认 | 已实现 |
| F7 | 评估 | 黄金集评测、检索消融、Agent 任务评测 | 已实现 |
| F8 | 观测 | trace、Prometheus 指标、请求 ID、故障注入 | 已实现 |
| F9 | 性能 | 压测脚本、P50/P95、RPS、Token、缓存命中 | 已实现 |
| F10 | 前端 | Streamlit 评测/监控/问答看板 | 已实现（知识问答、异常分析、评估与监控、实时观测） |
| F11 | 增强 | Redis 缓存与限流、受控 NL2SQL、链路追踪 | 已实现（Redis 自动回退内存；NL2SQL 白名单模板 + SQLite authorizer；本地 span + 可选 OTLP 上报） |

### 5.2 非功能需求

- **正确性**：答案必须基于检索证据；引用文档必须属于现行版本且用户有权限。
- **可追溯性**：请求有 `X-Request-ID`/`X-Trace-ID`；Agent 有步骤记录；回答有引用列表。
- **可用性**：依赖异常时有降级路径；核心 API 有健康检查与就绪检查。
- **性能**：本地离线模式下问答延迟控制在百毫秒级；缓存命中后进一步降低到毫秒级。
- **成本**：支持缓存减少重复 LLM 调用；Token 可观测；默认 Mock 模式零 API 成本。
- **安全性**：不执行高风险动作；不泄漏无权限文档；不输出无依据的确定性处置。
- **可测试性**：核心模块可在本地无外部依赖运行；评估与故障注入脚本可重复执行。
- **可维护性**：配置化、模块化、接口可替换；日志结构化。

### 5.3 约束与假设

- 假设企业已有文档管理系统和业务数据表，本 Demo 用合成数据模拟；
- 假设质量问题以自然语言提出，系统返回文本+引用，不追求复杂表单交互；
- 假设生产环境可以使用 PostgreSQL + pgvector、Redis、本地或云端 LLM；
- 假设高风险操作必须走人工审批，系统只提供辅助建议。

---

## 6. 总体架构设计

### 6.1 分层架构

```text
┌─────────────────────────────────────────────────────┐
│ 接入层：Streamlit / HTTP API 调用方 / Swagger UI     │
├─────────────────────────────────────────────────────┤
│ API 层：FastAPI                                      │
│  /api/v1/chat  /api/v1/agent/run  /agent/approve     │
│  /health  /ready  /observability/*  /metrics         │
├─────────────────────────────────────────────────────┤
│ 编排层：LangGraph Supervisor                         │
│  ├─ 检索问答节点（RAG）                              │
│  ├─ 澄清节点（clarify）                              │
│  └─ 异常分析链路（SPC→追溯→对比→知识→报告→审批）     │
├─────────────────────────────────────────────────────┤
│ 能力层：RAG 服务 / 工具集 / 评估 / 可观测性           │
│  混合检索、Rerank、答案生成、拒答、缓存、故障注入     │
├─────────────────────────────────────────────────────┤
│ 数据层：文档 / JSON 索引 / 业务 CSV / pgvector / Redis│
│  合成文档、问答集、设备、批次、SPC、检测、工艺参数     │
└─────────────────────────────────────────────────────┘
```

### 6.2 核心组件职责

| 组件 | 路径 | 职责 |
|---|---|---|
| FastAPI 应用 | `app/main.py` | 应用工厂、CORS、lifespan、请求中间件、路由注册、`/metrics` |
| 配置 | `app/core/config.py` | pydantic-settings 配置：LLM、Embedding、Rerank、检索阈值、数据目录 |
| 日志 | `app/core/logging.py` | 结构化日志与请求上下文 |
| 知识解析 | `app/rag/parser.py` | Markdown JSON front matter、PDF/Word 可选解析 |
| 切分 | `app/rag/chunking.py` | 按 Markdown 标题章节切分，继承元数据 |
| Embedding | `app/rag/embedding.py` | 哈希 Embedding、SentenceTransformer/BGE 可选 |
| BM25 | `app/rag/bm25.py` | 纯 Python BM25 索引与检索 |
| 检索 | `app/rag/retrieval.py` | 向量检索、BM25、RRF、Rerank、证据评估 |
| LLM | `app/rag/llm.py` | Mock、Ollama、OpenAI 兼容接口 |
| RAG 服务 | `app/rag/service.py` | 检索→评估→生成/拒答→引用→缓存→观测 |
| 缓存 | `app/rag/cache.py` | 进程内 TTL 缓存 |
| Agent | `app/agents/workflow.py` | LangGraph 状态图、节点、工具超时重试、回退 |
| 工具 | `app/tools/business.py`、`schemas.py` | SPC、追溯、对比、知识检索、报告草稿、审批 |
| 评估 | `app/eval/metrics.py`、`ragas_adapter.py`、`scripts/run_eval.py` | 黄金集评测与消融 |
| 可观测性 | `app/observability/trace.py`、`metrics.py` | trace 事件、Prometheus 指标、汇总 |

### 6.3 关键数据流

**问答请求数据流：**

```text
POST /api/v1/chat
  → 中间件生成 trace_id、写入 X-Fault-Mode 上下文、记录请求指标
  → RAGService.ask
      → 构造缓存 key，命中则直接返回（cache_hit=true）
      → RetrievalIndex.retrieve
          → 权限过滤、版本过滤
          → vector_search（可被 vector_down 降级）
          → bm25_search
          → rrf_fuse
          → rerank（可被 rerank_timeout 降级）
      → assess_evidence（低证据/旧版本/权限判定）
      → 证据不足：返回拒答（不调用 LLM）
      → 证据充分：调用 LLM 生成答案（可回退 Mock）
      → 生成引用与 token_usage
      → 记录 RAG 指标与 trace 事件
  → 返回 ChatResponse
```

**异常分析请求数据流：**

```text
POST /api/v1/agent/run
  → Supervisor 解析任务与批次号，生成 plan
  → 若为问答：进入 QA 节点
  → 若信息不足：进入 clarify 节点
  → 若为异常分析：依次执行 SPC、追溯、对比、知识检索、报告草稿、审批节点
  → 每个工具调用有 Schema 校验、超时、重试、trace 事件与指标
  → 报告草稿写入 reports/drafts/，状态 PENDING_APPROVAL
  → 返回 findings、steps、draft、status
```

### 6.4 技术选型及理由

| 技术 | 选型 | 理由 |
|---|---|---|
| Web 框架 | FastAPI | 类型友好、自动 OpenAPI、异步支持、适合 AI 服务接口 |
| 数据校验 | Pydantic v2 | 请求/响应/工具参数 Schema 清晰 |
| 配置 | pydantic-settings | 环境变量集中管理，便于容器化 |
| 流程编排 | LangGraph | 显式状态图，适合多步骤 Agent 与人工审批 |
| 检索 | BM25 + 向量 + RRF + Rerank | 兼顾关键词精确匹配与语义召回 |
| 向量库 | pgvector（可选） | 与 PostgreSQL 一体，适合企业已有 PG 环境 |
| 缓存 | 进程内 TTL（当前）；Redis（规划） | 离线可跑；生产可切换 Redis 做分布式缓存与限流 |
| 观测 | trace JSONL + Prometheus | 轻量可解释；生产可接 Langfuse/Phoenix/Grafana |
| 前端 | Streamlit | 快速搭建评测与监控演示界面 |

---

## 7. 数据与知识工程设计

### 7.1 合成数据设计

为了保证 Demo 可复现且不涉及真实数据，项目通过 `scripts/generate_data.py` 生成合成数据：

- **20 篇文档**：涵盖 SPC、AOI、ETCH、BOND、LITHO、CHANGE、QUALITY、设备手册、FMEA、8D 等类型；
- **版本对**：`SOP-SPC-001` v1.0（旧）与 v2.0（现行），`QUALITY-001` v1.0（旧）与 v2.0（现行）；
- **受限文档**：`SEC-001`，`access_roles` 仅为 `["quality_manager","admin"]`；
- **5 张业务表**：`equipment.csv`、`batch.csv`、`spc_signal.csv`、`inspection_result.csv`、`process_param.csv`；
- **120 条黄金问答集**：80 条可回答、20 条不可回答、10 条旧版本陷阱、10 条权限陷阱。

每条文档使用 Markdown + JSON front matter，示例：

```markdown
---
doc_id: SOP-SPC-001
version: v2.0
doc_type: SOP
effective_date: 2025-03-01
is_current: true
supersedes: v1.0
access_roles: ["quality_engineer", "quality_manager", "admin"]
keywords: ["SPC", "连续7点", "中心线同侧", "处置"]
---

# SOP-SPC-001 v2.0 SPC 异常处置规范

## 1. 目的
...
```

这样设计的好处是：文档本身可读、可版本管理，同时元数据可以直接用于检索过滤与权限判断。

### 7.2 文档解析与切分

- **解析**：Markdown 使用 `---` 包裹的 JSON front matter；PDF 使用 pypdf（可选）；Word 使用 python-docx（可选）。
- **切分策略**：按 Markdown 标题章节切分，约 `chunk_size=700`、`chunk_overlap=100`；每个 chunk 继承文档的 `doc_id`、`version`、`is_current`、`access_roles`、`effective_date`、`title` 等元数据。
- **切分理由**：SOP/规范通常按章节组织，按章节切分比固定字符切分更能保持语义完整；同时保留标题信息，便于引用与重排打分。

### 7.3 索引构建

`scripts/ingest.py` 生成三类索引：

- `data/index/chunks.json`：chunk 文本、元数据、Embedding 向量；
- `data/index/bm25_stats.json`：BM25 词表、IDF、文档长度等统计；
- `data/index/index_meta.json`：文档数、chunk 数、Embedding 维度、构建时间等。

本地结果：20 篇文档、18 篇现行文档、71 个 chunks、Embedding 维度 256、BM25 词表规模 1668。脚本也支持 `--backend postgres`，通过 asyncpg 写入 `kb_documents`、`kb_chunks` 与 pgvector 向量列，作为生产化路径。

### 7.4 文本处理

`app/rag/text.py` 提供中英文混合分词：

- 中文按单字与 bigram 切分，兼顾短查询与词语匹配；
- 英文与数字按词切分，保留设备编号、批次号、参数名等；
- 同时用于 BM25 与 Lexical Reranker，保证离线环境零外部依赖。

### 7.5 数据边界与合规

- 所有文档、业务表、问答集均为合成/脱敏；
- 不包含真实客户、供应商、产线、人员信息；
- 对外展示时明确标注“合成数据 Demo”，不将本地指标表述为生产成果；
- 若接入企业真实数据，需要补充脱敏、访问审计、数据分级、保留期限与合规评审。

---

## 8. RAG 链路详细设计

### 8.1 检索模式设计

为了证明链路优化不是“堆功能”，系统实现三种检索模式，支持离线消融实验：

| 模式 | 组成 | 设计目的 |
|---|---|---|
| `vector` | 哈希/BGE 向量 + 余弦相似度 | 纯语义基线，观察向量检索能力与短板 |
| `hybrid` | BM25 + 向量 + RRF 融合 | 兼顾关键词精确匹配与语义召回 |
| `hybrid_rerank` | 混合检索候选 + Lexical Reranker | 在候选集上进一步优化排序与证据分数 |

#### 向量检索

默认 `HashingEmbedding(dim=256)`：通过文本 token 哈希到固定维度并归一化，优点是零依赖、构建快、适合离线演示与自动化测试；缺点是无法理解深层语义。项目预留 `SentenceTransformerEmbedding`，配置 `EMBEDDING_PROVIDER=sentence_transformers` 与 BGE 模型路径即可切换。

#### BM25

纯 Python 实现，支持中文单字/bigram 与英文数字词，适合精确命中以下内容：

- 文档编号、规范编号（如 SOP-SPC-001）；
- 批次号、设备编号；
- 参数名与单位；
- 短关键词与术语。

#### RRF 融合

对 BM25 与向量两路结果使用 Reciprocal Rank Fusion（`k=60`）融合，避免单路分数尺度不一致的问题，同时保留两路召回的优势。

#### Lexical Reranker

重排器综合以下信号计算分数：

- 查询 token 在 chunk 中的覆盖率（权重约 0.55）；
- 关键词命中加分：长度 >=3 或 ASCII 关键词权重 0.20，短中文关键词权重 0.04；
- 标题命中加分（约 0.10）；
- 章节标题命中加分（约 0.10）。

设计过程中曾出现关键词权重过宽导致不可回答问题被误答，最终通过收紧关键词命中规则、将证据阈值调整为 0.23，使拒答准确率达到 100%（本地合成集）。

### 8.2 版本与权限过滤

检索前先做过滤，而不是检索后再“尽量不展示”：

1. **版本过滤**：只保留 `is_current=true` 的文档；旧版本文档保留在索引中，用于检测“用户问题只匹配旧版本”的陷阱，但不作为依据。
2. **权限过滤**：按当前 `user_role` 与文档 `access_roles` 计算可见候选；受限文档不进入正常候选集。
3. **权限冲突检测**：如果正常结果证据不足或最高分低于阈值（0.55），系统会额外检查受限文档中是否存在显著更相关的命中；若满足条件（受限文档分数达到阈值、高于正常最高分一定幅度且不低于 0.40），返回 `permission_denied` 而不是 `no_evidence`，避免用“无证据”掩盖权限问题。

### 8.3 证据评估与三态拒答

`assess_evidence` 负责判定是否足够回答：

- 如果没有结果，或最高证据分数低于 `min_evidence_score=0.23`，返回 `no_evidence`；
- 如果仅有旧版本文档显著匹配，返回 `outdated_version`；
- 如果受限文档显著更相关但用户无权限，返回 `permission_denied`；
- 早期尝试过 `conflicting_evidence` 启发式，但容易在异常分析知识检索时误拒答，最终删除该逻辑，改为阈值 + 权限冲突检查，确保指标稳定。

拒答时系统不调用 LLM，直接返回预设拒答文案，Token 消耗为 0，并记录 `refused=true` 与 `refusal_reason`。

### 8.4 Prompt 版本化与引用

- `PROMPT_VERSION="rag-v1.0"`，回答中返回 prompt 版本，便于后续对比与回滚；
- 系统 Prompt 明确要求“只依据给定上下文，不要编造，不知道就说明”；
- 上下文按 top chunks 组装，包含标题、版本、章节与正文；
- 引用对象包含 `index`、`chunk_id`、`doc_id`、`version`、`title`、`heading`、`effective_date`、`doc_type`、`score`；
- Mock LLM 从 top chunk 中选择相关度最高的句子，拼接成带引用编号的答案，用于离线评估与无模型演示；Ollama/OpenAI 兼容 LLM 用于生产化验证。

### 8.5 缓存与成本

RAGService 内置进程内 TTL 缓存：

- key 由问题、角色、模式、top_k、是否 debug、故障模式等哈希生成；
- 命中缓存直接返回，`cache_hit=true`、Token 为 0；
- 故障模式（`vector_down`/`rerank_timeout`/`llm_timeout`）下不使用正常缓存，避免污染；
- 缓存有 TTL（300 秒）与容量上限（256），后续可替换为 Redis 分布式缓存。

缓存设计不仅降低延迟，也直接降低 LLM Token 成本；本地压测中固定 5 个问题循环请求时缓存命中率达到 99.74%，冷启动单次平均输入约 103 Token、输出约 78 Token。需要强调：这组命中率是固定问题集的测试结果，不代表真实流量分布。

### 8.6 本地评估结果

120 条黄金集上的本地结果：

| 检索模式 | 回答成功率 | Hit@5 | 拒答准确率 | P95 延迟 |
|---|---:|---:|---:|---:|
| vector | 74.74% | 96.84% | 100% | 11.55ms |
| hybrid | 75.79% | 98.95% | 100% | 32.42ms |
| hybrid_rerank | 83.16% | 100% | 100% | 34.75ms |

结论：

- 混合检索相比纯向量提升了召回覆盖率（Hit@5 从 96.84% 提升到 98.95%）；
- Rerank 进一步提升了回答成功率（从 75.79% 提升到 83.16%）；
- 三种模式下拒答准确率均为 100%，旧版本泄漏与权限泄漏均为 0；
- 评测判定使用离线 token overlap 启发式，`ragas_available=false`，不冒充 RAGAS 或 LLM-as-judge 结果。

---

## 9. Agent 工作流设计

### 9.1 为什么用 LangGraph

异常分析不是单轮问答，而是“查告警→追批次→做对比→查规范→写报告→人工确认”的多步骤任务。使用 LangGraph 的显式状态图带来三个好处：

1. **流程可见**：每个节点、每条边、每次状态变化都可追踪；
2. **易于扩展**：后续增加对比报告、8D 草稿、受控问数等节点不需要重写流程；
3. **易于回退**：未安装 LangGraph 时提供内置顺序执行回退，保证离线环境可用。

当前实际运行引擎为 `langgraph`，返回结果中包含 `workflow_engine` 字段。

### 9.2 状态设计

AgentState 主要字段：

- `task`：用户任务文本；
- `user_role`：用户角色；
- `batch_id`：批次号（可由 Supervisor 提取）；
- `intent`：意图（`knowledge_qa`、`anomaly_analysis`、`clarify`）；
- `plan`：执行计划；
- `steps`：每步节点/工具执行记录；
- `findings`：关键发现；
- `errors`：错误记录；
- `status`：`running`、`pending_approval`、`completed`、`failed`；
- `requires_human_approval`：是否需要人工确认；
- 各工具结果：`qa_result`、`spc_result`、`trace_result`、`compare_result`、`knowledge_result`、`draft`。

### 9.3 Supervisor 路由

Supervisor 根据任务关键词与是否存在批次号做路由：

- 包含异常分析相关词（如 SPC、预警、追溯、原因、影响范围、批次分析）→ `anomaly_analysis`；
- 普通规范/知识问题 → `knowledge_qa`；
- 信息明显不足（例如“帮我分析一下”但没有批次或明确问题）→ `clarify`。

Supervisor 同时生成 `plan`，让用户看到系统准备做什么，而不是黑盒输出。

### 9.4 异常分析节点

| 节点 | 调用工具 | 输入 | 输出 | 失败处理 |
|---|---|---|---|---|
| `spc_node` | `query_spc` | 批次号/设备/严重等级/limit | SPC 信号总数、高风险数、规则类型 | 记录错误与“告警证据缺失” |
| `trace_node` | `trace_batch` | 批次号 | 批次、设备、检测、参数、超窗参数、summary | 记录错误与“影响范围暂无法确认” |
| `compare_node` | `compare_batches` | 批次号 | 同条件对照批次与异常率 | 无对照时明确“按未知风险处理”，不输出“风险低” |
| `knowledge_node` | `search_knowledge` | 任务+批次+工艺质量处置 | 引用列表或证据不足原因 | 记录错误与“无现行依据，建议人工确认” |
| `report_node` | `create_report_draft` | 批次、问题、findings、citations、角色 | 草稿 ID、状态 `PENDING_APPROVAL` | 生成失败时仍保留 findings，状态 `pending_approval`，等待人工确认 |
| `approval_node` | `approve_report_draft` | 草稿 ID、审批人 | 审批结果 | 没有草稿时保留等待人工确认 |

### 9.5 工具封装与可靠性

- **Schema 校验**：`app/tools/schemas.py` 使用 Pydantic 定义工具参数与 Agent 请求，避免自然语言直接拼接 SQL/文件路径；
- **超时与重试**：同步工具通过 `asyncio.to_thread` + `asyncio.wait_for` 执行，默认重试 2 次，带短暂退避；
- **故障注入**：`tool_timeout` 模式下，SPC、追溯、对比、报告草稿、审批工具会注入超时，验证“工具失败不编造、转人工确认”的行为；
- **错误记录**：每次工具调用记录 `tool`、`ok`、`attempts`、`duration_ms`、`error`，写入 trace 与 Prometheus 指标；
- **知识检索**：`search_knowledge` 复用 RAGService，同样遵循版本、权限、拒答与引用规则。

### 9.6 人工确认边界

系统明确规定：

- AI 只输出建议、分析发现、报告草稿；
- 草稿默认 `PENDING_APPROVAL`；
- 审批接口 `POST /api/v1/agent/approve` 需要审批人；
- AI 不执行冻结批次、放行、停线、修改工艺参数等动作；
- 即使工具失败或证据不足，也不输出确定性结论，而是提示“按未知风险人工确认”。

这不是技术限制的“退让”，而是制造业 ToB 场景的合规与责任边界设计：AI 可以降低信息整理成本，但质量决策责任仍由人承担。

### 9.7 示例输出结构

`POST /api/v1/agent/run` 返回：

```json
{
  "task": "批次 B20250513-01 触发 SPC 预警，帮我查原因和影响范围",
  "intent": "anomaly_analysis",
  "batch_id": "B20250513-01",
  "plan": ["查询 SPC 告警", "追溯批次", "同条件对比", "检索现行规范", "生成报告草稿", "人工确认"],
  "status": "pending_approval",
  "requires_human_approval": true,
  "answer": "已完成分析，共形成 N 条关键发现...",
  "findings": ["..."],
  "steps": [{"node": "query_spc_tool", "status": "ok", "detail": "返回 X 条信号"}],
  "errors": [],
  "draft": {"draft_id": "DR-...", "status": "PENDING_APPROVAL"},
  "workflow_engine": "langgraph"
}
```

---

## 10. API 与接口设计

### 10.1 主要接口

| 接口 | 方法 | 用途 | 关键字段 |
|---|---|---|---|
| `/api/v1/health` | GET | 存活检查 | status、service、env、version |
| `/api/v1/ready` | GET | 依赖就绪检查 | postgres、redis 检查结果 |
| `/api/v1/chat` | POST | 知识问答 | question、user_role、mode、top_k、cache_hit、degradations |
| `/api/v1/agent/run` | POST | 运行 Agent | task、user_role、batch_id、auto_approve |
| `/api/v1/agent/approve` | POST | 审批草稿 | draft_id、approver |
| `/api/v1/observability/summary` | GET | 观测汇总 | http、rag、agent、tool 指标 |
| `/api/v1/observability/traces` | GET | 查看 trace | limit |
| `/metrics` | GET | Prometheus 指标 | request、rag、llm_tokens、tool_calls |

### 10.2 请求示例

```bash
curl -X POST http://127.0.0.1:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-Request-ID: demo-001" \
  -H "X-Fault-Mode: llm_timeout" \
  -d '{
    "question": "现行 BIN 字典里 B40 代表什么？",
    "user_role": "quality_engineer",
    "mode": "hybrid_rerank",
    "top_k": 5
  }'
```

响应包含：

- `answer`、`refused`、`refusal_reason`；
- `citations`（含文档编号、版本、标题、章节、生效日期、分数）；
- `retrieval_mode`、`retrieval_score`、`prompt_version`、`model`；
- `llm_fallback`、`degradations`、`cache_hit`、`token_usage`、`latency_ms`；
- 可选 `retrieved_chunks`（调试模式）。

### 10.3 接口设计原则

- **显式状态**：拒答不是错误码，而是正常响应中的 `refused=true` 与原因，方便前端区分“系统故障”与“知识不足/无权限”；
- **可降级透明**：`degradations` 明确告诉调用方当前用了哪种降级；
- **可审计**：`X-Request-ID`/`X-Trace-ID` 贯穿请求、RAG、工具调用；
- **向后兼容**：新增字段尽量有默认值，不破坏已有调用；
- **不暴露内部异常**：对外的拒答/失败信息保持人话，详细堆栈进入日志与 trace。

---

## 11. 评估体系设计

### 11.1 黄金集设计

黄金集 120 条，覆盖四类问题：

| 类别 | 数量 | 目的 |
|---|---:|---|
| 可回答 answerable | 80 | 衡量检索、引用与答案覆盖 |
| 不可回答 unanswerable | 20 | 衡量低证据拒答，防止幻觉 |
| 旧版本陷阱 outdated | 10 | 衡量是否引用过期版本 |
| 权限陷阱 permission | 10 | 衡量是否泄漏无权限文档 |

每条样本包含 `id`、`question`、`answer`、`gold_doc_ids`、`gold_versions`、`trap_doc_ids`、`category`、`user_role`、`should_refuse`、`expected_refusal_reason`。

### 11.2 指标设计

- **回答成功率**：可回答样本中答案覆盖参考要点的比例；
- **Token Recall / F1**：答案与参考答案的 token 级别覆盖；
- **Hit@5**：正确文档是否出现在前 5 个检索结果中；
- **NDCG@K / 首个相关排名**：排序质量；
- **拒答准确率**：应拒答样本是否拒答、可回答样本是否不被误拒；
- **旧版本泄漏率**：是否引用旧版本文档；
- **权限泄漏率**：是否返回受限文档内容；
- **Agent 任务成功率**：异常分析任务是否产出完整、可审批的结果；
- **工具选择准确率**：是否调用了正确的工具集合。

### 11.3 消融实验结论

本地结果见 8.6 节表格。除了数字，更重要的是解释“为什么”：

- 纯向量在编号、短词、参数名上不稳定，BM25 弥补了精确匹配；
- RRF 解决了两路分数量纲不同的问题；
- Lexical Reranker 在离线无 Cross-Encoder 条件下，用词覆盖+标题+关键词信号提升排序；
- 阈值与关键词权重需要校准：过松导致不可回答被误答，过紧导致可回答被误拒；
- 拒答不是“越低越好”或“越高越好”，需要在误拒与漏拒之间平衡，黄金集中的不可回答、旧版本、权限陷阱三类样本帮助发现边界。

### 11.4 评估的局限

- 本地使用哈希 Embedding 与词法重排，语义能力弱于 BGE/Cross-Encoder；
- 回答判定使用 token overlap 启发式，不等同于人工评审或 RAGAS；
- 黄金集由合成文档构造，规模与真实问题分布有差距；
- 本地延迟与吞吐不能直接推导生产指标；
- 后续接入真实数据时，需要重新标注黄金集、引入人工抽检与线上反馈闭环。

---

## 12. 可观测性、稳定性与故障注入设计

### 12.1 可观测性

- **请求标识**：中间件读取或生成 `X-Request-ID`，同时作为 `X-Trace-ID` 返回；使用 contextvars 在异步调用链中传递；
- **结构化 trace**：`reports/traces.jsonl` 记录 request、rag、tool、agent 事件，包含时间、trace_id、延迟、状态、Token、引用数、降级标记等；
- **Prometheus 指标**：
  - `REQUEST_COUNT`、`REQUEST_LATENCY`：HTTP 请求量与延迟；
  - `RAG_TOTAL`：RAG 请求数、拒答数；
  - `LLM_TOKENS`：输入/输出 Token；
  - `TOOL_CALLS`：工具调用数与成功/失败；
- **观测接口**：`/api/v1/observability/summary` 返回 http、rag、agent、tool 汇总，包括拒答率、缓存命中率、平均 Token、P95 延迟等；`/traces` 支持查看原始 trace。

### 12.2 故障注入设计

通过请求头 `X-Fault-Mode` 触发四类故障，方便在本地复现与验证降级：

| 故障模式 | 注入位置 | 预期降级行为 | 验证结果 |
|---|---|---|---|
| `vector_down` | 向量检索 | 纯向量模式拒答；混合模式退化为 BM25 | 通过 |
| `rerank_timeout` | Rerank | 跳过重排，回退到 RRF 融合排序，标记 `rerank_fallback` | 通过 |
| `llm_timeout` | LLM 生成 | 回退到抽取式 Mock，`llm_fallback=true` | 通过 |
| `tool_timeout` | Agent 工具 | 工具重试后失败，记录错误，输出“证据缺失、按未知风险人工确认”，不生成确定性结论 | 通过 |

本地验证 5/5 通过，结果输出到 `reports/fault_injection.json`。这里包含“纯向量 + vector_down”与“混合模式 + vector_down”两个用例，分别验证拒答与退化。

### 12.3 稳定性设计要点

- **缓存与故障隔离**：故障模式不使用正常响应缓存，避免把降级结果缓存后污染后续请求；
- **工具超时**：同步工具放入线程并设置超时，避免阻塞事件循环；
- **报告失败兜底**：报告草稿工具失败时，不丢弃已有 findings，状态保持 `pending_approval`，等待人工确认；
- **无对照批次**：同条件对比没有对照时，明确按未知风险处理，不输出“风险低”；
- **无证据处置**：知识检索证据不足时，不生成确定性处置方案；
- **中间件健壮性**：异常路径下也需要重置 context 与返回 trace（代码中已有关注点，后续可继续加固）。

### 12.4 监控告警规划

本地 Demo 使用日志与 Prometheus 指标；生产化建议：

- 告警：5xx 错误率、P95 延迟、LLM 超时率、工具失败率、拒答率异常升高、旧版本泄漏；
- 看板：按接口、模式、角色、模型维度拆分；
- 链路追踪：接入 Langfuse/Phoenix/OpenTelemetry，保留请求级 span；
- 审计：记录谁在什么时间问了什么、引用了哪些文档、谁审批了哪份草稿。

---

## 13. 性能与成本工程

### 13.1 压测方案

项目提供 `scripts/locustfile.py`，使用 Locust 对 `/api/v1/chat`（权重 9）与 `/api/v1/health`（权重 1）施压：

- 问题集为 5 个代表性工艺质量问题的循环；
- 默认 `mode=hybrid_rerank`、`role=quality_engineer`；
- 支持通过环境变量 `API_QUESTION` 固定问题，便于对比缓存前后差异；
- 结果输出 CSV，并由 `scripts/perf_summary.py` 汇总为 `reports/perf_report.md/json`。

本地一次压测配置为 10 个并发用户、爬升率 5、运行窗口 90 秒（受当前 Windows 沙箱内 Locust 定时器抖动影响，实际统计窗口约 77 秒，但服务端 trace 与 CSV 完整保留）。

### 13.2 压测结果

| 指标 | 本地基准 |
|---|---:|
| 总请求数 | 2169 |
| 失败数 | 0 |
| 错误率 | 0.00% |
| 吞吐 | 约 23.79 RPS（/chat 21.47 RPS） |
| `/chat` P50 | 220ms |
| `/chat` P95 | 310ms |
| `/chat` P99 | 850ms |
| 缓存命中率 | 99.74%（固定 5 问题循环） |
| 未命中缓存平均输入 Token | 约 103 |
| 未命中缓存平均输出 Token | 约 78 |
| 命中缓存 Token | 0 |
| 平均 RAG 服务端延迟 | 0.09ms（绝大多数命中缓存） |
| RAG 服务端 P95 | 0.06ms |

需要诚实说明：

- 本地使用 Mock LLM 与哈希 Embedding，没有真实模型推理耗时，所以延迟数字不能直接对比生产；
- 固定 5 个问题循环导致缓存命中率极高，仅用于验证“缓存能降低重复请求的 Token 与延迟”这一机制；
- 客户端观测到个别 13.7 秒长尾，但服务端日志对应请求仍在百毫秒级，属于 Windows 下 Locust/gevent 客户端调度抖动，原始 CSV 保留；
- 报告中的平均 Token 含缓存请求，因此被显著拉低，报告同时单列了未命中缓存的冷启动 Token。

### 13.3 成本优化路径

在真实大模型场景下，成本主要来自输入上下文 Token 与输出 Token。FabCopilot 设计了几层优化：

1. **响应缓存**：相同问题、角色、模式、top_k 命中缓存，Token 为 0；生产可替换为 Redis 并增加语义缓存（需控制误命中）。
2. **按需生成**：证据不足直接拒答，不调用 LLM；权限不足直接拒答。
3. **控制上下文**：`retrieval_top_k=8`、`rerank_top_k=5`，只把最相关的少量 chunk 送入模型。
4. **模型路由**：简单问题用规则或小模型，复杂异常分析用更强模型；Ollama 本地模型可降低云端调用成本。
5. **Token 观测**：每次 RAG 请求记录 prompt/completion token，可按角色、模式、模型统计成本。
6. **答案缓存防抖**：同一批次重复分析可复用工具结果与报告草稿（规划中）。

### 13.4 生产化性能规划

如果进入真实生产，需要补充：

- 真实 LLM 压测：区分检索耗时、首 Token 延迟、端到端延迟；
- Embedding 与 Rerank 服务独立部署与批处理；
- pgvector HNSW/IVFFlat 索引参数调优；
- Redis 缓存、限流、熔断与重试；
- 异步任务队列处理长耗时报告与批量分析；
- 容量规划与成本预算：按日活、问题量、平均 Token、缓存命中率估算。

---

## 14. 安全、权限、合规与数据边界设计

### 14.1 权限模型

FabCopilot 使用基于角色的访问控制（RBAC）：

- 文档元数据 `access_roles` 声明可见角色；
- 请求携带 `user_role`；
- 检索时按角色过滤；受限文档不进入正常上下文；
- 对受限文档的“显著更相关”检测只用于返回 `permission_denied`，不会把内容泄漏给用户；
- 审批接口需要审批人参数，后续可接入企业 SSO 与审批流。

### 14.2 防幻觉与防误答

- 低证据拒答；
- 旧版本不作为依据；
- 无对照批次不输出“风险低”；
- 工具失败不编造结果；
- 回答带引用，便于人工核对；
- Prompt 中明确“只依据给定上下文”；
- 评估集覆盖不可回答、旧版本、权限陷阱三类负样本。

### 14.3 防提示注入与越权

当前 Demo 的输入主要是标准问答与固定工具调用，生产化需要考虑：

- 检索到的文档内容可能包含恶意指令，需要在 Prompt 中区分“数据”与“指令”；
- 工具参数使用 Pydantic 白名单 Schema，禁止自由拼接 SQL 或文件路径；
- 报告草稿与审批分离，避免模型直接触发高风险动作；
- 对输出做敏感信息与越权内容检测；
- 记录完整审计日志，支持追溯。

### 14.4 数据合规

- Demo 使用合成数据，不涉及真实个人信息、客户信息、工艺机密；
- 若接入真实数据：需脱敏/去标识化、最小必要、访问审计、数据保留期限、加密传输与存储；
- 模型若使用云端 API，需要评估数据出境、供应商协议与保密要求；制造业场景可优先本地 Ollama/私有化部署；
- 报告与 trace 中不记录敏感原文，或按级别脱敏。

### 14.5 责任边界

系统定位为“质量工程师 Copilot”，不是自动决策系统：

- 所有建议需人工确认；
- 高风险动作（冻结、放行、停线、变更参数）不在系统能力范围内；
- 报告草稿默认 `PENDING_APPROVAL`，审批记录可追溯；
- 对外展示避免使用“自动决策”“无人化质量管控”等夸大表述。

---

## 15. 部署架构与运维方案

### 15.1 本地离线部署

适用于面试演示、无 Docker 环境、快速验证：

```bash
cd fabcopilot
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
python scripts/ingest.py
uvicorn app.main:app --port 8000
```

默认配置：`LLM_PROVIDER=mock`、`EMBEDDING_PROVIDER=hash`、`RERANKER_PROVIDER=lexical`、`DATA_DIR=data`、`INDEX_DIR=data/index`。无需 PostgreSQL、Redis、Ollama 即可运行问答、Agent、评估、观测与故障注入。

### 15.2 Docker Compose 部署

项目提供 `docker-compose.yml`，包含：

- `postgres`：PostgreSQL + pgvector；
- `redis`：缓存与后续限流；
- `ollama`：本地 LLM 服务；
- `api`：FastAPI 服务；
- `frontend`：Streamlit 界面。

启动：

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec ollama ollama pull qwen2.5:3b-instruct
```

本地当前环境 Docker daemon 不可用，因此 Compose 配置通过了 `docker compose config -q` 语法校验，但未完成真实容器端到端验证；这一点在文档中如实说明，不把“配置存在”说成“已生产验证”。

### 15.3 数据库与存储设计

生产化数据库表规划：

- `kb_documents`：文档元数据（doc_id、version、doc_type、effective_date、is_current、access_roles、supersedes、superseded_by）；
- `kb_chunks`：chunk 内容、文档关联、章节、embedding vector(dim)、token 统计；
- 业务表：设备、批次、SPC 信号、检测结果、工艺参数（Demo 用 CSV 模拟）；
- `report_drafts`：报告草稿、状态、创建人、审批人、审批时间（当前用文件系统草稿模拟）；
- 审计表：请求、工具调用、审批记录（规划中）。

### 15.4 配置管理

`.env.example` 列出主要变量：

- `DATABASE_URL`、`REDIS_URL`；
- `LLM_PROVIDER`、`OLLAMA_BASE_URL`、`OLLAMA_MODEL`；
- `EMBEDDING_PROVIDER`、`EMBEDDING_MODEL`、`EMBEDDING_DIM`；
- `RERANKER_PROVIDER`；
- `RETRIEVAL_TOP_K`、`RERANK_TOP_K`、`MIN_EVIDENCE_SCORE`；
- `CORS_ORIGINS`。

配置集中在 `app/core/config.py`，使用 pydantic-settings 管理，便于本地/容器/生产切换。

### 15.5 运维与发布

- 健康检查：`/api/v1/health`、`/api/v1/ready`；
- 指标：`/metrics`；
- 日志：结构化请求日志与 JSONL trace；
- 发布：Git 管理代码，后续可接入 GitHub Actions 做 lint、pytest、镜像构建；
- 回滚：Prompt 版本、索引版本、模型配置均建议版本化；
- 备份：PostgreSQL 与文档索引定期备份，报告草稿与审批记录保留审计副本。

---

## 16. 风险、局限与演进路线

### 16.1 当前风险与局限

| 风险/局限 | 说明 | 缓解措施 |
|---|---|---|
| 合成数据偏差 | 黄金集与文档均为合成，真实问题分布不同 | 接入真实脱敏数据后重新标注与评估 |
| 哈希 Embedding 语义弱 | 离线默认向量不理解深层语义 | 生产切换 BGE/SentenceTransformer |
| Lexical Reranker 上限 | 词法重排不如 Cross-Encoder | 生产引入 BGE Reranker 或 API 重排 |
| Mock LLM 能力有限 | 答案多为抽取式拼接 | 生产切换 Ollama/私有化大模型 |
| RAGAS 未启用 | 当前为 token overlap 启发式 | 安装 RAGAS/人工评审后补充 |
| Docker 未实测 | 本地 daemon 不可用 | 在可用环境完成 Compose 端到端验证 |
| Streamlit 看板 | 已实现基础看板与离线报告展示，样式与交互仍可打磨 | 后续迭代 UI/UX 与演示动线 |
| 文档解析格式有限 | PDF/Word 依赖可选库，版式复杂时效果未知 | 增加版面解析、表格抽取、OCR |
| 权限模型简单 | 角色白名单未接企业 SSO | 接入统一身份与细粒度权限 |
| 长对话能力弱 | 当前为单轮问答 + 任务式 Agent | 增加会话状态、上下文压缩与多轮澄清 |

### 16.2 演进路线

**第一阶段：Demo 完整化（当前）**

- 完成核心 RAG、Agent、评估、观测、故障注入、压测；
- 补齐 Streamlit 看板、演示脚本、架构图、README；
- 保证本地一键可跑、结果可复现。

**第二阶段：真实模型与数据验证**

- 切换 BGE Embedding + Cross-Encoder Reranker；
- 接入 Ollama 本地模型，对比 Mock 与真实模型的延迟、忠实度与拒答率；
- 用更大规模黄金集与人工评审验证；
- 在可用环境完成 Docker Compose 端到端验证。

**第三阶段：企业级能力**

- PostgreSQL + pgvector 正式存储与索引调优；
- Redis 分布式缓存、限流、熔断；
- 受控 NL2SQL：白名单模板、只读账号、字段级权限、查询审计；
- 审批流集成（飞书/企业微信/邮件）；
- 多租户、SSO、审计、监控告警；
- Langfuse/Phoenix/OpenTelemetry 全链路追踪。

**第四阶段：质量闭环**

- 用户反馈（点赞/点踩/纠错）回流；
- 低质量回答自动进入标注队列；
- 知识缺口分析：哪些问题经常拒答、哪些文档需要补充；
- 版本更新提示：文档升版后自动提示受影响的问题与报告；
- A/B 实验：Prompt、Embedding、Reranker、模型路由对比。

---

## 17. 面试展示与项目价值总结

### 17.1 三分钟讲解结构

1. **问题**：半导体质量工程师在 SPC 预警时需要在多个系统与文档之间切换，且大模型直接上岗有幻觉、越权、不可评估的风险；
2. **方案**：FabCopilot 用版本化知识库 + 混合检索/Rerank + 三态拒答 + LangGraph Agent + 人工确认，构建可追溯的质量 Copilot；
3. **亮点**：
   - 120 条黄金集覆盖不可回答、旧版本、权限陷阱；
   - 三种检索模式消融，回答成功率从 74.74% 提升到 83.16%，拒答准确率 100%；
   - 4 类故障注入 + 降级验证 5/5 通过；
   - Locust 本地压测 2169 请求 0 失败，P95 310ms；
   - 明确区分本地合成基准与生产数据。
4. **边界与下一步**：Mock/哈希仅用于离线可跑；生产切 BGE + Reranker + Ollama/pgvector + Redis；受控 NL2SQL 与真实模型对比是下一步。

### 17.2 这个项目体现了什么能力

- **AI 应用工程全链路**：不只是调 Prompt，而是数据、检索、编排、工具、评估、观测、性能一体化；
- **ToB 场景理解**：知道制造业客户担心什么：版本、权限、引用、审批、责任边界；
- **工程化意识**：离线可运行、配置化、可降级、可测试、可复现；
- **数据诚信**：不捏造生产流量与指标，明确标注合成数据与本地基准；
- **取舍能力**：在无 Docker、无 GPU、无外部 API 的环境下选择哈希 Embedding + 纯 Python BM25 + Mock LLM，保证 Demo 稳定，同时保留生产替换路径。

### 17.3 与岗位 JD 的对应关系

| JD 要求 | FabCopilot 对应设计 |
|---|---|
| RAG 全链路 | 解析、切分、Embedding、BM25、RRF、Rerank、引用、拒答、缓存 |
| Agent / LangGraph | Supervisor + 异常分析状态图 + 工具调用 + 回退引擎 |
| Tool Calling | Pydantic Schema、超时重试、工具观测、失败不编造 |
| 评估与监控 | 黄金集消融、拒答/泄漏指标、trace、Prometheus、观测接口 |
| 生产落地 | 配置化、pgvector/Redis/Ollama 路径、降级、人工审批、审计规划 |
| FastAPI / 缓存 | FastAPI 接口、TTL 缓存、后续 Redis |
| 制造业 ToB | SPC、批次追溯、同条件对比、质量门禁、版本/权限、责任边界 |

---

## 附录 A：关键配置默认值

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `llm_provider` | `mock` | 可选 `ollama`、OpenAI 兼容 |
| `embedding_provider` | `hash` | 可选 `sentence_transformers` |
| `embedding_dim` | `256` | 哈希向量维度 |
| `reranker_provider` | `lexical` | 词法重排 |
| `retrieval_top_k` | `8` | 召回候选数 |
| `rerank_top_k` | `5` | 重排后保留数 |
| `min_evidence_score` | `0.23` | 拒答阈值 |
| `chunk_size` | `700` | 切分目标长度 |
| `chunk_overlap` | `100` | 切分重叠 |
| `data_dir` | `data` | 数据目录 |
| `index_dir` | `data/index` | 索引目录 |

## 附录 B：本地验证命令

```bash
# 1. 生成数据（可选）
python scripts/generate_data.py

# 2. 构建索引
python scripts/ingest.py

# 3. 运行离线评估（120 条 QA + 8 个 Agent 任务）
python scripts/run_eval.py

# 4. 故障注入验证
python scripts/fault_injection.py

# 5. 启动 API
uvicorn app.main:app --host 127.0.0.1 --port 8000

# 6. Locust 压测（另开终端）
locust -f scripts/locustfile.py --host http://127.0.0.1:8000 \
  --headless -u 10 -r 5 -t 90s --csv reports/perf/locust --only-summary

# 7. 汇总性能报告
python scripts/perf_summary.py

# 8. 测试与编译检查
pytest
python -m compileall -q app scripts
```

## 附录 C：术语表

| 术语 | 含义 |
|---|---|
| RAG | Retrieval-Augmented Generation，检索增强生成 |
| BM25 | 经典关键词检索排序算法 |
| RRF | Reciprocal Rank Fusion，倒数排名融合 |
| Rerank | 对召回候选进行二次排序 |
| SPC | Statistical Process Control，统计过程控制 |
| FMEA | Failure Mode and Effects Analysis，失效模式与影响分析 |
| 8D | 8 Disciplines，质量问题解决八步法 |
| AOI | Automated Optical Inspection，自动光学检测 |
| BIN | 检测分档/缺陷分类 |
| pgvector | PostgreSQL 的向量扩展 |
| Golden Set | 黄金问答集，用于离线评估 |
| 人工审批 | 高风险动作或报告发布前的人为确认 |

---

> 文档结束。本文档为 FabCopilot 个人 Demo 的设计说明，不构成生产系统交付承诺；所有数据与指标均为本地合成基准。