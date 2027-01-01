# FabCopilot 简历项目描述与面试表达

> 定位：**个人 Demo 项目**（合成/脱敏数据，本地基准），不是公司生产项目。简历与面试中必须与真实工作经历（如芯聚能数据服务平台、AOI 质检、CAD-to-Robot）明确区分。

## 1. 一句话版本

FabCopilot：面向半导体工艺质量场景的 RAG + LangGraph 智能助手 Demo，支持版本/权限感知的带引用问答、低证据拒答、SPC 异常分析与报告草稿人工确认，配套离线评估、可观测性与故障降级验证。

## 2. 简历项目条目（可直接复制，按篇幅取舍）

**FabCopilot 半导体工艺质量智能助手｜个人 Demo 项目**

- 设计并实现 RAG 全链路：Markdown/JSON front matter 元数据解析、章节切分、BM25 + 向量 + RRF 混合检索、Lexical Rerank、引用生成、TTL 响应缓存；支持 `vector`、`hybrid`、`hybrid_rerank` 三种模式。
- 针对制造质量场景实现版本/权限与拒答机制：仅检索现行版本、按角色过滤、识别过期版本与无权限文档，拒答原因区分 `no_evidence` / `outdated_version` / `permission_denied`。
- 基于 LangGraph 实现 Supervisor 编排的异常分析 Agent，封装 `query_spc`、`trace_batch`、`compare_batches`、`search_knowledge`、`create_report_draft` 等工具；报告草稿默认 `PENDING_APPROVAL`，人工确认后才归档，AI 不执行冻结/放行/停线。
- 构建 120 条黄金问答集（80 可回答、20 不可回答、10 旧版本、10 权限陷阱）与 8 个 Agent 任务，完成三组检索消融；本地合成数据基准下回答成功率从 74.74%（vector）提升至 83.16%（hybrid_rerank），Hit@5 100%，拒答准确率 100%，旧版本/权限泄漏均为 0。
- 实现可观测性与稳定性：`X-Request-ID`/trace_id、JSONL trace、Prometheus `/metrics`、观测汇总接口；通过 `X-Fault-Mode` 注入 `vector_down`、`rerank_timeout`、`llm_timeout`、`tool_timeout` 四类故障，本地验证 5/5 通过。
- 编写 Locust 压测与性能汇总脚本：本地 Mock 模式下 2169 请求 0 失败，`/api/v1/chat` P50 220ms、P95 310ms，固定问题集缓存命中率 99.74%，并明确标注本地基准不代表生产。
- 技术栈：Python、FastAPI、Pydantic v2、LangGraph、PostgreSQL/pgvector（可选）、Redis（规划）、Streamlit、Docker Compose、Prometheus、structlog。

## 3. 更短版本（简历空间紧张时）

**FabCopilot 半导体工艺质量智能助手｜个人 Demo**

- 独立完成 RAG + LangGraph Agent Demo：版本/权限感知混合检索（BM25+向量+RRF+Rerank）、引用与三态拒答；
- 异常分析 Agent 编排 SPC 查询、批次追溯、同条件对比、知识检索与报告草稿，报告默认 `PENDING_APPROVAL`，不执行高风险动作；
- 120 条黄金集消融：回答成功率 74.74% → 83.16%，Hit@5 100%，拒答准确率 100%；
- 实现 trace/Prometheus 观测与 4 类故障注入降级（5/5 通过），Locust 本地压测 2169 请求 0 失败，P95 310ms。

## 4. STAR 表达

- **S（背景）**：半导体质量工程师处理 SPC 预警时需要在 SOP、FMEA、8D、设备手册、SPC、批次、检测、工艺参数多个系统之间切换；直接用大模型存在幻觉、引用过期规范、越权和不可评估的问题。
- **T（任务）**：在个人 Demo 中验证一套可落地思路：让模型基于现行有效知识回答、证据不足会拒答、异常分析可编排、高风险动作人工确认，并且效果可评估、运行可观测、依赖故障可降级。
- **A（行动）**：构造 20 篇带版本/权限元数据的合成文档、5 张业务表和 120 条黄金集；实现混合检索/Rerank/证据评估/拒答；用 LangGraph 编排工具链并生成待审批草稿；补充故障注入、Prometheus/trace 和 Locust 压测。
- **R（结果）**：本地合成数据基准下回答成功率 74.74% → 83.16%，Hit@5 100%，拒答准确率 100%，故障降级 5/5 通过，压测 2169 请求 0 失败；形成了可复现、可演示、边界清晰的完整 Demo。

## 5. 面试官可能追问

**问：这是公司项目还是个人 Demo？**

答：是个人 Demo。里面的文档、业务表、问答集都是合成/脱敏的，指标是本地基准；我之前在芯聚能等企业项目里负责的是生产数据服务平台/制造系统落地，这两段要分开讲，不能把 Demo 数字说成生产效果。

**问：为什么用哈希 Embedding 和 Mock LLM？**

答：为了保证面试现场和无 Docker、无 GPU 环境也能一键复现全链路。Embedding、LLM、Reranker 都做了 provider 抽象，生产可以切 BGE/SentenceTransformer、Ollama 或兼容 API；本地指标只用于验证链路和策略是否正确，不用于证明语义上限。

**问：为什么拒答准确率能做到 100%？是不是太理想？**

答：这是 120 条合成黄金集上的结果，不是真实分布。关键不是“100%”这个数字，而是把拒答拆成 `no_evidence`、`outdated_version`、`permission_denied` 三类，并构造了对应的陷阱样本。过程中也踩过坑：关键词权重过宽导致不可回答问题被误答，后来收紧关键词加分并把阈值调到 0.23，才消除误答；真实数据上仍需重新标注和校准。

**问：Agent 怎么保证不闯祸？**

答：三层：工具参数用 Pydantic Schema 受控；报告草稿状态默认 `PENDING_APPROVAL`，必须人工确认；系统不做冻结、放行、停线、改参数动作。工具失败时不编造，输出“证据缺失，按未知风险人工确认”。

**问：如果一个依赖挂了怎么办？**

答：四种故障都有降级：向量库挂了纯向量拒答、混合模式退化 BM25；Rerank 超时回退 RRF；LLM 超时回退抽取式 Mock；工具超时重试后失败转人工。降级会在 `degradations` 字段中透出，并用 trace 记录。

**问：下一步怎么生产化？**

答：① 换 BGE Embedding + Cross-Encoder Rerank + Ollama/私有模型；② 用真实脱敏数据重标黄金集，接入 RAGAS/人工评审；③ 补 Redis 缓存限流、pgvector 调优、SSO 与审计；④ 完成 Docker Compose 端到端验证；⑤ 完善 Streamlit 看板和演示脚本。

## 6. 面试表达注意事项

- 明确说“个人 Demo / 合成数据 / 本地基准”，不捏造生产流量、并发或日均调用量；
- 讲数字时带上口径：120 条黄金集、Mock LLM、哈希 Embedding、固定 5 问题循环的 99.74% 缓存命中率；
- 主动讲边界与踩坑，比只报喜更能体现工程判断；
- 与真实工作经历分开：芯聚能数据服务平台的生产指标只能引用真实做过的部分。
