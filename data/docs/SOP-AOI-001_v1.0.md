---
{
  "doc_id": "SOP-AOI-001",
  "title": "AOI 复判作业规范",
  "version": "1.0",
  "doc_type": "SOP",
  "department": "质量部",
  "process": "AOI",
  "effective_date": "2025-05-15",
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
    "AOI",
    "四光源",
    "REVIEW",
    "人工复核",
    "关键异常"
  ],
  "summary": "AOI 检测后的三态判定与人工复核要求。"
}
---

# AOI 复判作业规范

## 1. 判定状态
AOI 判定分为 PASS、FAIL、REVIEW 三态；输入不齐、身份冲突、模型不可用或低置信时进入 REVIEW。

## 2. 复核要求
关键异常必须 100% 进入人工复核；复核时限不超过 30 分钟；复核结论需回写系统作为金标准。

## 3. 数据要求
四光源图像（R/G/B/RING）、3D 量测和 AOI 原结果必须关联到同一检测事件；不允许先给 PASS 后改判。

## 4. 记录
复核人、复核时间、缺陷类别和结论写入检测事件。
