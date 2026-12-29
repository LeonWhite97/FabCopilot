---
{
  "doc_id": "FMEA-BOND-001",
  "title": "键合工序 FMEA",
  "version": "1.0",
  "doc_type": "FMEA",
  "department": "工艺部",
  "process": "键合",
  "effective_date": "2025-02-15",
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
    "虚焊",
    "拉力不足",
    "焊点偏移",
    "RPN"
  ],
  "summary": "键合主要失效模式与 RPN。"
}
---

# 键合工序 FMEA

## 1. 主要失效模式
| 失效模式 | 影响 | RPN | 探测措施 |
|---|---|---|---|
| 虚焊 | 电性开路 | 240 | 拉力测试 + 电测 |
| 拉力不足 | 连接强度不够 | 200 | 拉力抽测 + 参数监控 |
| 焊点偏移 | 位置超差 | 150 | 视觉检测 |

## 2. 高风险项
虚焊 RPN 为 240，是键合工序最高风险项，重点监控键合压力和温度曲线。

## 3. 措施
拉力低于 5 N 判不合格，隔离批次并排查压力传感器漂移。
