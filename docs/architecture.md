# FabCopilot 架构图

> 所有数据为合成/脱敏模拟数据，指标为本地基准，不代表真实产线。

## 1. 总体架构

```mermaid
flowchart TB
    U["用户 / 面试演示者"] --> FE["Streamlit 看板<br/>知识问答 / 异常分析 / 评估监控"]
    U --> API["FastAPI 接口<br/>/chat /agent/run /agent/approve"]
    FE --> API

    API --> MW["请求中间件<br/>X-Request-ID / X-Trace-ID / X-Fault-Mode"]
    MW --> RAG["RAG 服务<br/>检索 → 证据评估 → 生成/拒答 → 引用"]
    MW --> AG["LangGraph Agent<br/>Supervisor 状态图"]
    MW --> OBS["可观测性<br/>JSONL trace / Prometheus /metrics"]

    RAG --> RET["检索层<br/>版本/权限过滤 + BM25 + 向量 + RRF + Rerank"]
    RET --> DATA[("数据层<br/>合成文档 / JSON 索引 / CSV 业务表")]
    RAG --> LLM["LLM 层<br/>Mock / Ollama / OpenAI 兼容"]
    RAG --> CACHE["响应缓存<br/>TTL 缓存（可替换 Redis）"]

    AG --> TOOLS["受控工具集<br/>query_spc / trace_batch / compare_batches<br/>search_knowledge / create_report_draft"]
    TOOLS --> DATA
    TOOLS --> RAG
    TOOLS --> DRAFT["报告草稿<br/>PENDING_APPROVAL → 人工确认"]

    OBS --> REPORT["评估与监控报告<br/>eval / fault_injection / perf"]
```

## 2. RAG 问答与拒答流程

```mermaid
flowchart LR
    Q["用户问题 + user_role + mode"] --> F["版本过滤 is_current=true<br/>权限过滤 access_roles"]
    F --> V["向量检索"]
    F --> B["BM25 检索"]
    V --> RRF["RRF 融合 k=60"]
    B --> RRF
    RRF --> RR["Lexical Rerank<br/>覆盖率 + 关键词 + 标题"]
    RR --> E{"证据评估<br/>assess_evidence"}

    E -->|"证据充分"| G["LLM 生成<br/>可回退 Mock"]
    G --> C["引用列表<br/>doc_id / version / heading / score"]
    E -->|"无证据"| R1["拒答 no_evidence"]
    E -->|"仅旧版本"| R2["拒答 outdated_version"]
    E -->|"受限文档更相关"| R3["拒答 permission_denied"]

    C --> OUT["ChatResponse<br/>answer / citations / degradations / token_usage"]
    R1 --> OUT
    R2 --> OUT
    R3 --> OUT
```

关键点：

- **先过滤再检索**：旧版本、无权限文档不进入正常上下文；
- **三态拒答**：`no_evidence`、`outdated_version`、`permission_denied` 分别对应不同业务含义；
- **降级透明**：`vector_down` 时纯向量拒答、混合模式退化 BM25；`rerank_timeout` 回退 RRF 排序；`llm_timeout` 回退抽取式 Mock；
- **缓存优化**：相同问题/角色/模式/top_k 命中 TTL 缓存，Token 为 0。

## 3. LangGraph 异常分析工作流

```mermaid
stateDiagram-v2
    [*] --> Supervisor
    Supervisor --> QA: knowledge_qa
    Supervisor --> Clarify: clarify
    Supervisor --> SPC: anomaly_analysis

    QA --> [*]
    Clarify --> [*]
    SPC --> Trace: query_spc
    Trace --> Compare: trace_batch
    Compare --> Knowledge: compare_batches
    Knowledge --> Report: search_knowledge
    Report --> Approval: create_report_draft
    Approval --> [*]: pending_approval / approved

    note right of SPC
      工具调用带 Schema 校验、
      超时重试与 trace 记录
    end note
    note right of Approval
      草稿默认 PENDING_APPROVAL
      不执行冻结/放行/停线
    end note
```

## 4. 评估与可观测性闭环

```mermaid
flowchart TB
    GOLD["120 条黄金集<br/>80 可回答 / 20 不可回答<br/>10 旧版本 / 10 权限"] --> EVAL["scripts/run_eval.py<br/>三组检索消融 + Agent 任务评测"]
    EVAL --> EVAL_R["reports/eval_report.md/json"]
    FAULT["scripts/fault_injection.py<br/>4 类故障模式"] --> FAULT_R["reports/fault_injection.json"]
    LOCUST["scripts/locustfile.py<br/>Locust 压测"] --> PERF["scripts/perf_summary.py<br/>reports/perf_report.md/json"]

    API["FastAPI"] --> TRACE["reports/traces.jsonl"]
    API --> PROM["/metrics Prometheus"]
    TRACE --> SUMMARY["/api/v1/observability/summary"]
    PROM --> SUMMARY

    EVAL_R --> DASH["Streamlit 评估与监控看板"]
    FAULT_R --> DASH
    PERF --> DASH
    SUMMARY --> DASH
```

## 5. 设计约束

| 约束 | 落地方式 |
|---|---|
| 可追溯 | 回答带引用；请求带 trace_id；Agent 记录每一步工具调用 |
| 不编造 | 低证据拒答；旧版本拒答；无对照批次不输出“风险低”；工具失败转人工 |
| 不越权 | 文档 `access_roles` 与用户角色匹配；权限冲突返回 `permission_denied` |
| 可人工确认 | 报告草稿 `PENDING_APPROVAL`，审批接口记录审批人 |
| 可降级 | `X-Fault-Mode` 触发 4 类故障，本地验证 5/5 通过 |
| 可离线演示 | 默认哈希 Embedding + 纯 Python BM25 + Mock LLM + JSON 索引 |
| 可生产演进 | pgvector、Redis、Ollama/BGE、RAGAS、Langfuse 均为可替换路径 |
