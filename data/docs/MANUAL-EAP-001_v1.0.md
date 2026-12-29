---
{
  "doc_id": "MANUAL-EAP-001",
  "title": "EAP 数据采集规范",
  "version": "1.0",
  "doc_type": "MANUAL",
  "department": "设备部",
  "process": "通用",
  "effective_date": "2025-01-15",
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
    "EAP",
    "数据采集",
    "时间同步",
    "1Hz",
    "缺失值"
  ],
  "summary": "EAP 采集频率、时间同步、字段和缺失值处理规范。"
}
---

# EAP 数据采集规范

## 1. 采集要求
设备参数采集频率为 1 Hz；关键状态变化事件需立即上报。

## 2. 时间同步
EAP 与 MES 时间偏差不得超过 ±1 秒；设备时钟每日自动校准一次。

## 3. 字段要求
每条记录必须包含设备号、批次号、参数名、参数值、单位、采集时间和程序版本。

## 4. 缺失处理
连续缺失超过 30 秒时标记数据缺口并触发告警；网络恢复后自动补传。
