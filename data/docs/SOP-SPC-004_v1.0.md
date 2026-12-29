---
{
  "doc_id": "SOP-SPC-004",
  "title": "批次冻结与人工审批流程",
  "version": "1.0",
  "doc_type": "SOP",
  "department": "质量部",
  "process": "通用",
  "effective_date": "2025-04-01",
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
    "批次冻结",
    "人工审批",
    "隔离",
    "超时升级"
  ],
  "summary": "高风险批次的冻结、隔离和人工审批要求。"
}
---

# 批次冻结与人工审批流程

## 1. 冻结触发
高风险 SPC 信号、关键缺陷、批次追溯异常或模型不可用时，系统自动冻结相关批次并隔离。

## 2. 审批权限
批次解冻或放行必须由质量经理审批；质量工程师可提交证据和处置建议，但不能单独放行。

## 3. 超时升级
冻结后 30 分钟通知当班工程师，2 小时升级质量值班，4 小时升级质量经理；无人响应时保持冻结，不得自动放行。

## 4. 记录
冻结、解冻、审批人和依据证据必须写入审计日志，且不可篡改。
