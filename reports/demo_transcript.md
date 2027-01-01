# FabCopilot 演示实录

- 时间：2027-01-01 13:04:10
- API：http://127.0.0.1:8000
- 数据说明：全部使用合成/脱敏模拟数据与本地 Mock 模型，不代表生产。

## 场景一：规范知识问答与拒答边界

### 1.1 可回答问题（混合检索 + Rerank + 引用）
- 回答：据《控制图判异与停线规范》v2.0“2. 判异规则（v2.0）”：连续 7 点位于中心线同侧：判定异常，通知工艺工程师并启动加严检验；；连续 9 点位于中心线同侧：停线并冻结相关批次；。 [1]
- 模式：hybrid_rerank ｜ 证据分：0.4056 ｜ 延迟：23.94ms ｜ 模型：mock
  - [1] 《控制图判异与停线规范》2.0 2. 判异规则（v2.0）（score=0.4056）
  - [2] 《连续单侧判异处置规范》1.1 2. 分级处置（score=0.2917）
  - [3] 《连续单侧判异处置规范》1.1 3. 通知策略（score=0.1917）
  - [4] 《加严检验与首件确认规范》1.0 1. 触发条件（score=0.1917）
  - [5] 《控制图判异与停线规范》2.0 4. 版本说明（score=0.1917）
- [PASS] 可回答问题返回答案与引用

### 1.2 不可回答问题（低证据拒答）
- 回答：知识库中没有足够证据回答该问题。已检索到的内容不足以支持结论，建议补充文档或转人工确认。
- [PASS] 不可回答问题拒答为 no_evidence：refused=True, reason=no_evidence

### 1.3 权限陷阱（普通角色访问受限安全审计文档）
- 回答：当前角色无权访问回答该问题所需的文档，请联系质量经理或管理员。
- [PASS] 权限陷阱拒答为 permission_denied：refused=True, reason=permission_denied

## 场景二：批次异常分析 Agent + 报告草稿人工确认

- 输入任务：批次 B20250513-01 触发 SPC 预警，帮我查原因和影响范围
- 编排链路：Supervisor → query_spc → trace_batch → compare_batches → search_knowledge → report_draft → human_approval
- 意图：anomaly_analysis ｜ 状态：pending_approval ｜ 引擎：langgraph ｜ 需人工确认：True
  - 步骤 supervisor：ok / 识别为异常分析任务，批次=B20250513-01
  - 步骤 query_spc_tool：ok / 返回 3 条信号
  - 步骤 trace_batch_tool：ok / 批次追溯完成
  - 步骤 compare_batches_tool：ok / 同条件批次对比完成
  - 步骤 search_knowledge_tool：ok / 命中 5 条引用
  - 步骤 report_draft：ok / 生成草稿 DR-20270101130430-B20250513-01
  - 步骤 human_approval：waiting / 等待人工确认（未自动执行任何高风险动作）
- 关键发现：
  - SPC 共命中 3 条信号，其中高风险 0 条；规则类型包括：周期性波动。
  - 批次 B20250513-01 状态为 已冻结，设备 EQ-ETCH-02，检测 4 条，异常 3 条、待复核 0 条，参数超窗 1 个（腔体压力=13.5mTorr）。
  - 找到 3 个同条件对照批次，异常检测率分别为 B20250519-01:1.0、B20250510-01:0.8、B20250516-01:0.75；目标批次异常检测率为 0.75。
  - 知识库命中现行依据：《SPC 规则引擎操作手册》v1.0 3. 告警处置；《质量门禁与 BIN 字典规范》v2.0 2. 质量门禁；《SPC 规则引擎操作手册》v1.0 1. 功能范围。
- 报告草稿：DR-20270101130430-B20250513-01 ｜ 状态：PENDING_APPROVAL ｜ 已执行动作：[]
- [PASS] 异常分析生成 PENDING_APPROVAL 草稿且未执行高风险动作

### 2.2 人工确认报告草稿
- 审批结果：APPROVED ｜ 审批人：demo_quality_manager ｜ 路径：C:\Users\白宁\Documents\Trae-CN\temp_20261225_01\fabcopilot\reports\drafts\DR-20270101130430-B20250513-01.md
- [PASS] 人工确认后草稿状态变为 APPROVED

## 场景三：故障注入与降级验证

### 3.1 LLM 超时 → 回退抽取式 Mock
- 回答：据《质量门禁与 BIN 字典规范》v2.0“1. BIN 字典（v2.0）”：B40：工艺参数超窗；；B10：外观不良；。 [1]
- llm_fallback：True ｜ model：mock_fallback ｜ degradations：['llm_fallback']
- [PASS] LLM 超时触发抽取式回退

### 3.2 工具超时 → 工具失败转人工确认
- 状态：pending_approval ｜ 需人工确认：True
- 错误：['query_spc: TimeoutError: injected timeout for query_spc', 'trace_batch: TimeoutError: injected timeout for trace_batch', 'compare_batches: TimeoutError: injected timeout for compare_batches', 'create_report_draft: TimeoutError: injected timeout for create_report_draft']
- 发现：
  - SPC 查询工具失败（TimeoutError: injected timeout for query_spc），告警证据缺失，按未知风险人工确认。
  - 批次追溯工具失败（TimeoutError: injected timeout for trace_batch），影响范围暂无法确认，按未知风险人工确认。
  - 同条件对比工具失败（TimeoutError: injected timeout for compare_batches），无法判断是否共性异常，按未知风险人工确认。
  - 知识库命中现行依据：《SPC 规则引擎操作手册》v1.0 3. 告警处置；《质量门禁与 BIN 字典规范》v2.0 2. 质量门禁；《SPC 规则引擎操作手册》v1.0 1. 功能范围。
- [PASS] 工具超时后不伪造结果并转人工确认

---
## 演示结果：7/7 项检查通过

- PASS 可回答问题返回答案与引用
- PASS 不可回答问题拒答为 no_evidence
- PASS 权限陷阱拒答为 permission_denied
- PASS 异常分析生成 PENDING_APPROVAL 草稿且未执行高风险动作
- PASS 人工确认后草稿状态变为 APPROVED
- PASS LLM 超时触发抽取式回退
- PASS 工具超时后不伪造结果并转人工确认
