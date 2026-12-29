---
{
  "doc_id": "FMEA-ETCH-001",
  "title": "刻蚀工序 FMEA",
  "version": "1.0",
  "doc_type": "FMEA",
  "department": "工艺部",
  "process": "刻蚀",
  "effective_date": "2025-02-01",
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
    "FMEA",
    "刻蚀不足",
    "过刻蚀",
    "颗粒污染",
    "RPN"
  ],
  "summary": "刻蚀主要失效模式、RPN 与探测措施。"
}
---

# 刻蚀工序 FMEA

## 1. 主要失效模式
| 失效模式 | 影响 | RPN | 探测措施 |
|---|---|---|---|
| 刻蚀不足 | 关键尺寸偏大 | 180 | 在线 CD 抽检 + SPC 监控 |
| 过刻蚀 | 线条损伤 | 210 | 终端检测 + 参数窗口监控 |
| 颗粒污染 | 表面缺陷 | 140 | 颗粒检测 + 腔体清洁记录 |

## 2. 高风险项
过刻蚀 RPN 最高，需优先控制射频功率和腔体温度，并保留参数曲线。

## 3. 措施
参数超窗批次按 BIN B40 隔离，触发工艺工程师复核。
