---
{
  "doc_id": "MANUAL-SPC-001",
  "title": "SPC 规则引擎操作手册",
  "version": "1.0",
  "doc_type": "MANUAL",
  "department": "质量部",
  "process": "通用",
  "effective_date": "2025-05-10",
  "is_current": true,
  "supersedes": null,
  "superseded_by": null,
  "access_roles": [
    "operator",
    "quality_engineer",
    "quality_manager",
    "admin"
  ],
  "keywords": [
    "SPC",
    "规则引擎",
    "判异",
    "告警",
    "8秒",
    "基线"
  ],
  "summary": "SPC 规则引擎功能、判异规则和性能要求。"
}
---

# SPC 规则引擎操作手册

## 1. 功能范围
规则引擎支持控制图判异、基线期管理、告警分级和人工确认，告警响应时间不超过 8 秒。

## 2. 判异规则
支持超控制限、连续单侧、持续趋势和周期性波动等规则；控制限与规格限分开管理。

## 3. 告警处置
告警先进入待确认队列，由工艺或质量人员确认；高风险告警必须人工确认后才能关闭。

## 4. 数据要求
基线期需覆盖稳定生产窗口，I-MR 图建议不少于 100 个点；异常点剔除必须有原因记录。
