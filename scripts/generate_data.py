"""生成 FabCopilot Demo 所需的合成文档、业务表和黄金问答集。

全部数据均为合成模拟数据，不代表任何真实产线。
"""

from __future__ import annotations

import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DOCS_DIR = DATA_DIR / "docs"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
QA_DIR = DATA_DIR / "qa"

CURRENT_ROLES = ["operator", "quality_engineer", "quality_manager", "admin"]
RESTRICTED_ROLES = ["quality_manager", "admin"]

DOCS: list[dict] = [
    {
        "doc_id": "SOP-SPC-001",
        "version": "1.0",
        "title": "控制图判异与停线规范",
        "doc_type": "SOP",
        "department": "质量部",
        "process": "刻蚀/键合/光刻",
        "effective_date": "2024-01-01",
        "is_current": False,
        "supersedes": None,
        "superseded_by": "2.0",
        "access_roles": CURRENT_ROLES,
        "keywords": ["SPC", "判异", "停线", "连续单侧"],
        "summary": "v1.0 旧版判异规则，已被 v2.0 替代。",
        "body": """## 1. 适用范围
适用于刻蚀、键合、光刻工序的 SPC 控制图判异与停线处置。

## 2. 判异规则（v1.0）
- 连续 5 点位于中心线同侧时通知工程师；
- 连续 7 点位于同侧时停线；
- 单点超出控制限时记录并复测。

## 3. 处置要求
停线后由工艺工程师确认原因，质量主管审批后方可恢复。

## 4. 记录
在 SPC 系统记录告警编号、停线时间和审批人。""",
        "qa": [
            ("v1.0 规范里连续 5 点同侧怎么处理？", "连续 5 点位于中心线同侧时通知工程师。"),
            ("v1.0 规范里连续 7 点同侧怎么处理？", "连续 7 点位于同侧时停线。"),
            ("v1.0 的单点超控制限怎么处理？", "单点超出控制限时记录并复测。"),
            ("v1.0 停线后谁审批恢复？", "由工艺工程师确认原因，质量主管审批后方可恢复。"),
        ],
    },
    {
        "doc_id": "SOP-SPC-001",
        "version": "2.0",
        "title": "控制图判异与停线规范",
        "doc_type": "SOP",
        "department": "质量部",
        "process": "刻蚀/键合/光刻",
        "effective_date": "2025-06-01",
        "is_current": True,
        "supersedes": "1.0",
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["SPC", "判异", "停线", "连续单侧", "加严检验", "冻结批次"],
        "summary": "现行 SPC 判异、停线、冻结与恢复规范。",
        "body": """## 1. 适用范围
适用于刻蚀、键合、光刻工序的 SPC 控制图判异、停线、批次冻结与加严检验。

## 2. 判异规则（v2.0）
- 单点超出控制限：立即复测并评估是否停线；
- 连续 7 点位于中心线同侧：判定异常，通知工艺工程师并启动加严检验；
- 连续 9 点位于中心线同侧：停线并冻结相关批次；
- 连续 6 点持续上升或下降：按趋势异常处理；
- 超过 10% 的点落在中心线同侧 1σ 外：启动原因分析。

## 3. 停线与恢复
停线由工艺工程师发起，质量经理审批。恢复前必须完成首件确认和连续 3 批验证。

## 4. 版本说明
本版本自 2025-06-01 生效，替代 v1.0；旧版中连续 5 点通知、7 点停线的规则不再适用。""",
        "qa": [
            ("现行规范里连续 7 点位于中心线同侧怎么处置？", "判定异常，通知工艺工程师并启动加严检验。"),
            ("现行规范里连续 9 点位于中心线同侧怎么处置？", "停线并冻结相关批次。"),
            ("单点超出控制限怎么处理？", "立即复测并评估是否停线。"),
            ("停线后恢复生产需要满足什么条件？", "由工艺工程师发起、质量经理审批，恢复前完成首件确认和连续 3 批验证。"),
        ],
    },
    {
        "doc_id": "SOP-SPC-002",
        "version": "1.1",
        "title": "连续单侧判异处置规范",
        "doc_type": "SOP",
        "department": "质量部",
        "process": "刻蚀/键合/光刻",
        "effective_date": "2025-06-01",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["连续单侧", "控制限", "规格限", "关注级", "预警"],
        "summary": "说明连续单侧但仍在规格内时的分级处置。",
        "body": """## 1. 判定原则
控制限反映过程波动，规格限反映客户要求，两者不得混用。

## 2. 分级处置
- 连续单侧但全部在规格内：判为“关注”，进入观察清单，不自动拦截；
- 连续单侧并命中关键质量特性：升级为“预警”，通知工位负责人；
- 连续单侧且超出控制限：按 SOP-SPC-001 执行，必要时停线冻结。

## 3. 通知策略
“关注”只在平台看板展示；“预警”发送工位消息；“高风险”进入人工审批与电话升级。

## 4. 复评要求
关注级信号在 24 小时内由工艺工程师复评，确认是否需要加严抽检。""",
        "qa": [
            ("连续单侧但都在规格内怎么处理？", "判为关注级，进入观察清单，不自动拦截。"),
            ("连续单侧且命中关键质量特性怎么处理？", "升级为预警，并通知工位负责人。"),
            ("关注级信号多久复评？", "24 小时内由工艺工程师复评。"),
            ("控制限和规格限有什么区别？", "控制限反映过程波动，规格限反映客户要求，两者不得混用。"),
        ],
    },
    {
        "doc_id": "SOP-SPC-003",
        "version": "1.0",
        "title": "加严检验与首件确认规范",
        "doc_type": "SOP",
        "department": "质量部",
        "process": "通用",
        "effective_date": "2025-03-01",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["加严检验", "首件确认", "抽检", "连续3批"],
        "summary": "异常或变更后的加严检验和首件确认要求。",
        "body": """## 1. 触发条件
出现连续 7 点单侧、关键缺陷异常、4M 变更或停线恢复时，必须启动加严检验。

## 2. 加严检验要求
- 抽检比例由常规 5% 提高到 20%；
- 连续检验 3 批无异常后，可申请恢复正常抽检比例；
- 关键质量特性必须 100% 检验。

## 3. 首件确认
每班开机、换型、换料或停线恢复后，必须完成首件确认，记录尺寸、外观和关键参数，由质量工程师签字。

## 4. 记录
加严检验记录、首件确认单和恢复申请需归入批次追溯档案。""",
        "qa": [
            ("什么情况下要启动加严检验？", "连续 7 点单侧、关键缺陷异常、4M 变更或停线恢复时。"),
            ("加严检验的抽检比例是多少？", "由常规 5% 提高到 20%。"),
            ("加严检验持续到什么时候？", "连续检验 3 批无异常后可申请恢复正常抽检比例。"),
            ("首件确认由谁签字？", "由质量工程师签字。"),
        ],
    },
    {
        "doc_id": "SOP-SPC-004",
        "version": "1.0",
        "title": "批次冻结与人工审批流程",
        "doc_type": "SOP",
        "department": "质量部",
        "process": "通用",
        "effective_date": "2025-04-01",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["批次冻结", "人工审批", "隔离", "超时升级"],
        "summary": "高风险批次的冻结、隔离和人工审批要求。",
        "body": """## 1. 冻结触发
高风险 SPC 信号、关键缺陷、批次追溯异常或模型不可用时，系统自动冻结相关批次并隔离。

## 2. 审批权限
批次解冻或放行必须由质量经理审批；质量工程师可提交证据和处置建议，但不能单独放行。

## 3. 超时升级
冻结后 30 分钟通知当班工程师，2 小时升级质量值班，4 小时升级质量经理；无人响应时保持冻结，不得自动放行。

## 4. 记录
冻结、解冻、审批人和依据证据必须写入审计日志，且不可篡改。""",
        "qa": [
            ("哪些情况会触发批次冻结？", "高风险 SPC 信号、关键缺陷、批次追溯异常或模型不可用时。"),
            ("批次解冻或放行由谁审批？", "必须由质量经理审批。"),
            ("冻结无人响应多久升级？", "30 分钟通知当班工程师，2 小时升级质量值班，4 小时升级质量经理。"),
            ("无人响应时能否自动放行？", "不能，必须保持冻结。"),
        ],
    },
    {
        "doc_id": "WI-ETCH-001",
        "version": "2.1",
        "title": "刻蚀工序工艺参数窗口",
        "doc_type": "WI",
        "department": "工艺部",
        "process": "刻蚀",
        "effective_date": "2025-05-01",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["刻蚀", "功率", "压力", "CF4", "温度", "超窗"],
        "summary": "刻蚀工序关键参数的允许窗口与超窗处置。",
        "body": """## 1. 参数窗口
- 射频功率：550–650 W；
- 腔体压力：8–12 mTorr；
- CF4 流量：80–120 sccm；
- 腔体温度：20–25 °C。

## 2. 超窗处置
任一参数超出窗口时，立即标记批次为“工艺参数超窗”，暂停流转并通知工艺工程师；确认原因前不得继续生产。

## 3. 记录
参数超窗批次归入 BIN B40，并在批次追溯中记录超窗参数、时间和处置人。""",
        "qa": [
            ("刻蚀射频功率的允许窗口是多少？", "550–650 W。"),
            ("刻蚀腔体压力的允许窗口是多少？", "8–12 mTorr。"),
            ("刻蚀参数超窗应该归入哪个 BIN？", "归入 BIN B40，并暂停流转通知工艺工程师。"),
            ("刻蚀腔体温度的窗口是多少？", "20–25 °C。"),
        ],
    },
    {
        "doc_id": "WI-BOND-001",
        "version": "1.3",
        "title": "键合工序工艺参数窗口",
        "doc_type": "WI",
        "department": "工艺部",
        "process": "键合",
        "effective_date": "2025-04-15",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["键合", "温度", "压力", "时间", "拉力"],
        "summary": "键合温度、压力、时间和拉力要求。",
        "body": """## 1. 参数窗口
- 键合温度：180–220 °C；
- 键合压力：3–5 N；
- 键合时间：2–4 s；
- 键合拉力：不低于 5 N。

## 2. 异常处置
拉力低于 5 N 时判为不合格，隔离该批次并通知工艺工程师排查压力传感器和温度曲线。

## 3. 记录
键合异常批次需记录设备号、参数曲线、拉力测试值和处置结果。""",
        "qa": [
            ("键合温度的允许范围是多少？", "180–220 °C。"),
            ("键合压力的允许范围是多少？", "3–5 N。"),
            ("键合拉力低于多少判不合格？", "低于 5 N 判不合格，需要隔离批次并排查。"),
            ("键合时间要求是多少？", "2–4 s。"),
        ],
    },
    {
        "doc_id": "WI-LITHO-001",
        "version": "1.2",
        "title": "光刻工序工艺参数窗口",
        "doc_type": "WI",
        "department": "工艺部",
        "process": "光刻",
        "effective_date": "2025-03-20",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["光刻", "曝光剂量", "焦距", "显影", "烘烤"],
        "summary": "光刻曝光、焦距、显影和烘烤参数窗口。",
        "body": """## 1. 参数窗口
- 曝光剂量：28–32 mJ/cm²；
- 焦距：-0.2 至 0.2 μm；
- 显影时间：45–60 s；
- 烘烤温度：110 ± 5 °C。

## 2. 超窗处置
曝光剂量或焦距超窗时，暂停该批次并复测关键尺寸；确认无影响后方可放行。

## 3. 记录
超窗参数、复测结果和放行审批人写入批次档案。""",
        "qa": [
            ("光刻曝光剂量的允许窗口是多少？", "28–32 mJ/cm²。"),
            ("光刻焦距的允许范围是多少？", "-0.2 至 0.2 μm。"),
            ("光刻显影时间要求是多少？", "45–60 s。"),
            ("光刻烘烤温度是多少？", "110 ± 5 °C。"),
        ],
    },
    {
        "doc_id": "FMEA-ETCH-001",
        "version": "1.0",
        "title": "刻蚀工序 FMEA",
        "doc_type": "FMEA",
        "department": "工艺部",
        "process": "刻蚀",
        "effective_date": "2025-02-01",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["FMEA", "刻蚀不足", "过刻蚀", "颗粒污染", "RPN"],
        "summary": "刻蚀主要失效模式、RPN 与探测措施。",
        "body": """## 1. 主要失效模式
| 失效模式 | 影响 | RPN | 探测措施 |
|---|---|---|---|
| 刻蚀不足 | 关键尺寸偏大 | 180 | 在线 CD 抽检 + SPC 监控 |
| 过刻蚀 | 线条损伤 | 210 | 终端检测 + 参数窗口监控 |
| 颗粒污染 | 表面缺陷 | 140 | 颗粒检测 + 腔体清洁记录 |

## 2. 高风险项
过刻蚀 RPN 最高，需优先控制射频功率和腔体温度，并保留参数曲线。

## 3. 措施
参数超窗批次按 BIN B40 隔离，触发工艺工程师复核。""",
        "qa": [
            ("刻蚀 FMEA 中 RPN 最高的失效模式是什么？", "过刻蚀，RPN 为 210。"),
            ("刻蚀不足的 RPN 是多少？", "180。"),
            ("颗粒污染的探测措施有哪些？", "颗粒检测和腔体清洁记录。"),
            ("过刻蚀优先控制哪些参数？", "射频功率和腔体温度。"),
        ],
    },
    {
        "doc_id": "FMEA-BOND-001",
        "version": "1.0",
        "title": "键合工序 FMEA",
        "doc_type": "FMEA",
        "department": "工艺部",
        "process": "键合",
        "effective_date": "2025-02-15",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["FMEA", "虚焊", "拉力不足", "焊点偏移", "RPN"],
        "summary": "键合主要失效模式与 RPN。",
        "body": """## 1. 主要失效模式
| 失效模式 | 影响 | RPN | 探测措施 |
|---|---|---|---|
| 虚焊 | 电性开路 | 240 | 拉力测试 + 电测 |
| 拉力不足 | 连接强度不够 | 200 | 拉力抽测 + 参数监控 |
| 焊点偏移 | 位置超差 | 150 | 视觉检测 |

## 2. 高风险项
虚焊 RPN 为 240，是键合工序最高风险项，重点监控键合压力和温度曲线。

## 3. 措施
拉力低于 5 N 判不合格，隔离批次并排查压力传感器漂移。""",
        "qa": [
            ("键合 FMEA 中 RPN 最高的失效模式是什么？", "虚焊，RPN 为 240。"),
            ("拉力不足的 RPN 是多少？", "200。"),
            ("虚焊的探测措施是什么？", "拉力测试和电测。"),
            ("键合拉力低于 5 N 怎么处理？", "判不合格，隔离批次并排查压力传感器漂移。"),
        ],
    },
    {
        "doc_id": "8D-2024-017",
        "version": "1.0",
        "title": "电性不良 8D 报告（8D-2024-017）",
        "doc_type": "8D",
        "department": "质量部",
        "process": "刻蚀",
        "effective_date": "2024-08-20",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["8D", "电性不良", "刻蚀", "温度漂移", "根本原因"],
        "summary": "刻蚀腔体温度漂移导致电性不良的 8D 结论。",
        "body": """## 1. 问题描述
2024 年 7 月某批次电性测试不良率升高，失效表现为刻蚀不足。

## 2. 根本原因
刻蚀腔体温度传感器漂移，实际温度低于 20 °C 窗口下限，导致刻蚀速率下降。

## 3. 纠正措施
- 更换温度传感器并重新校准；
- 将腔体温度纳入 SPC 连续监控；
- 参数超窗批次归入 BIN B40 并隔离。

## 4. 预防措施
每班点检温度传感器，季度做一次九点校验；连续 7 点单侧预警时启动加严检验。""",
        "qa": [
            ("8D-2024-017 的根本原因是什么？", "刻蚀腔体温度传感器漂移，实际温度低于 20 °C 下限。"),
            ("8D-2024-017 的纠正措施有哪些？", "更换并校准传感器、温度纳入 SPC、超窗批次归入 BIN B40 隔离。"),
            ("8D-2024-017 中参数超窗批次归入哪个 BIN？", "BIN B40。"),
            ("8D-2024-017 的预防措施是什么？", "每班点检温度传感器，季度九点校验。"),
        ],
    },
    {
        "doc_id": "8D-2025-003",
        "version": "1.0",
        "title": "键合拉力异常 8D 报告（8D-2025-003）",
        "doc_type": "8D",
        "department": "质量部",
        "process": "键合",
        "effective_date": "2025-03-10",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["8D", "键合", "拉力", "压力传感器", "漂移"],
        "summary": "键合压力传感器漂移导致拉力异常的 8D 结论。",
        "body": """## 1. 问题描述
2025 年 2 月键合拉力抽测连续低于 5 N，涉及两个批次。

## 2. 根本原因
键合压力传感器零点漂移，实际压力高于显示值，导致焊点虚焊。

## 3. 纠正措施
- 更换压力传感器并重新标定；
- 隔离涉及批次并 100% 拉力复测；
- 键合压力纳入 SPC 监控。

## 4. 预防措施
每月校准压力传感器；连续 7 点单侧预警时启动加严检验；拉力低于 5 N 判不合格。""",
        "qa": [
            ("8D-2025-003 的根本原因是什么？", "键合压力传感器零点漂移，导致实际压力高于显示值、焊点虚焊。"),
            ("键合拉力异常涉及批次怎么处理？", "隔离并 100% 拉力复测。"),
            ("8D-2025-003 中压力传感器多久校准一次？", "每月校准一次。"),
            ("键合拉力低于 5 N 如何判定？", "判为不合格。"),
        ],
    },
    {
        "doc_id": "MANUAL-SPC-001",
        "version": "1.0",
        "title": "SPC 规则引擎操作手册",
        "doc_type": "MANUAL",
        "department": "质量部",
        "process": "通用",
        "effective_date": "2025-05-10",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["SPC", "规则引擎", "判异", "告警", "8秒", "基线"],
        "summary": "SPC 规则引擎功能、判异规则和性能要求。",
        "body": """## 1. 功能范围
规则引擎支持控制图判异、基线期管理、告警分级和人工确认，告警响应时间不超过 8 秒。

## 2. 判异规则
支持超控制限、连续单侧、持续趋势和周期性波动等规则；控制限与规格限分开管理。

## 3. 告警处置
告警先进入待确认队列，由工艺或质量人员确认；高风险告警必须人工确认后才能关闭。

## 4. 数据要求
基线期需覆盖稳定生产窗口，I-MR 图建议不少于 100 个点；异常点剔除必须有原因记录。""",
        "qa": [
            ("SPC 规则引擎的告警响应时间要求是多少？", "不超过 8 秒。"),
            ("SPC 规则引擎支持哪些判异规则？", "超控制限、连续单侧、持续趋势和周期性波动等。"),
            ("高风险告警能否自动关闭？", "不能，必须人工确认后才能关闭。"),
            ("I-MR 图基线期建议不少于多少点？", "不少于 100 个点。"),
        ],
    },
    {
        "doc_id": "MANUAL-EAP-001",
        "version": "1.0",
        "title": "EAP 数据采集规范",
        "doc_type": "MANUAL",
        "department": "设备部",
        "process": "通用",
        "effective_date": "2025-01-15",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["EAP", "数据采集", "时间同步", "1Hz", "缺失值"],
        "summary": "EAP 采集频率、时间同步、字段和缺失值处理规范。",
        "body": """## 1. 采集要求
设备参数采集频率为 1 Hz；关键状态变化事件需立即上报。

## 2. 时间同步
EAP 与 MES 时间偏差不得超过 ±1 秒；设备时钟每日自动校准一次。

## 3. 字段要求
每条记录必须包含设备号、批次号、参数名、参数值、单位、采集时间和程序版本。

## 4. 缺失处理
连续缺失超过 30 秒时标记数据缺口并触发告警；网络恢复后自动补传。""",
        "qa": [
            ("EAP 参数采集频率是多少？", "1 Hz。"),
            ("EAP 与 MES 的时间偏差要求是多少？", "不得超过 ±1 秒。"),
            ("EAP 数据连续缺失超过多久触发告警？", "超过 30 秒。"),
            ("EAP 每条记录必须包含哪些字段？", "设备号、批次号、参数名、参数值、单位、采集时间和程序版本。"),
        ],
    },
    {
        "doc_id": "QUALITY-001",
        "version": "1.0",
        "title": "质量门禁与 BIN 字典规范",
        "doc_type": "QUALITY",
        "department": "质量部",
        "process": "通用",
        "effective_date": "2023-01-01",
        "is_current": False,
        "supersedes": None,
        "superseded_by": "2.0",
        "access_roles": CURRENT_ROLES,
        "keywords": ["BIN", "质量门禁", "B10", "B20", "B30"],
        "summary": "旧版 BIN 字典，已被 v2.0 替代。",
        "body": """## 1. BIN 字典（v1.0）
- B10：外观不良；
- B20：电性不良；
- B30：尺寸超差。

## 2. 质量门禁
关键异常需人工确认；批次冻结由质量主管审批。

## 3. 版本说明
本版本自 2023-01-01 生效，已由 v2.0 替代。""",
        "qa": [
            ("v1.0 BIN 字典里 B10 代表什么？", "外观不良。"),
            ("v1.0 BIN 字典里 B20 代表什么？", "电性不良。"),
            ("v1.0 BIN 字典里 B30 代表什么？", "尺寸超差。"),
            ("v1.0 批次冻结由谁审批？", "质量主管审批。"),
        ],
    },
    {
        "doc_id": "QUALITY-001",
        "version": "2.0",
        "title": "质量门禁与 BIN 字典规范",
        "doc_type": "QUALITY",
        "department": "质量部",
        "process": "通用",
        "effective_date": "2025-05-01",
        "is_current": True,
        "supersedes": "1.0",
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["BIN", "质量门禁", "B10", "B20", "B30", "B40", "B50", "B60"],
        "summary": "现行 BIN 字典与质量门禁规则。",
        "body": """## 1. BIN 字典（v2.0）
- B10：外观不良；
- B20：电性不良；
- B30：尺寸超差；
- B40：工艺参数超窗；
- B50：材料异常；
- B60：设备异常。

## 2. 质量门禁
关键异常必须进入人工复核；批次冻结由质量经理审批；高风险批次未确认前不得放行。

## 3. 版本说明
本版本自 2025-05-01 生效，替代 v1.0；新增 B40、B50、B60。""",
        "qa": [
            ("现行 BIN 字典里 B40 代表什么？", "工艺参数超窗。"),
            ("现行 BIN 字典里 B50 代表什么？", "材料异常。"),
            ("现行 BIN 字典里 B60 代表什么？", "设备异常。"),
            ("现行规范里批次冻结由谁审批？", "质量经理审批。"),
        ],
    },
    {
        "doc_id": "QUALITY-002",
        "version": "1.0",
        "title": "缺陷分类与严重度定义",
        "doc_type": "QUALITY",
        "department": "质量部",
        "process": "通用",
        "effective_date": "2025-04-01",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["缺陷", "严重度", "致命", "严重", "一般", "轻微"],
        "summary": "缺陷严重度分级与响应要求。",
        "body": """## 1. 严重度分级
- 致命：可能导致客户召回或安全风险；
- 严重：影响关键功能或关键尺寸；
- 一般：影响外观或非关键性能；
- 轻微：不影响功能的小瑕疵。

## 2. 响应要求
致命和严重缺陷必须在 30 分钟内完成人工复核；一般缺陷 4 小时内复核；轻微缺陷按批次抽检。

## 3. 判定原则
严重度由质量工程师判定，存在争议时升级质量经理仲裁。""",
        "qa": [
            ("缺陷严重度分哪几级？", "致命、严重、一般、轻微。"),
            ("致命和严重缺陷多久完成人工复核？", "30 分钟内。"),
            ("一般缺陷多久复核？", "4 小时内。"),
            ("严重度判定有争议时怎么办？", "升级质量经理仲裁。"),
        ],
    },
    {
        "doc_id": "SOP-AOI-001",
        "version": "1.0",
        "title": "AOI 复判作业规范",
        "doc_type": "SOP",
        "department": "质量部",
        "process": "AOI",
        "effective_date": "2025-05-15",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["AOI", "四光源", "REVIEW", "人工复核", "关键异常"],
        "summary": "AOI 检测后的三态判定与人工复核要求。",
        "body": """## 1. 判定状态
AOI 判定分为 PASS、FAIL、REVIEW 三态；输入不齐、身份冲突、模型不可用或低置信时进入 REVIEW。

## 2. 复核要求
关键异常必须 100% 进入人工复核；复核时限不超过 30 分钟；复核结论需回写系统作为金标准。

## 3. 数据要求
四光源图像（R/G/B/RING）、3D 量测和 AOI 原结果必须关联到同一检测事件；不允许先给 PASS 后改判。

## 4. 记录
复核人、复核时间、缺陷类别和结论写入检测事件。""",
        "qa": [
            ("AOI 判定有哪三态？", "PASS、FAIL、REVIEW。"),
            ("AOI 关键异常是否必须人工复核？", "是，关键异常必须 100% 进入人工复核。"),
            ("AOI 人工复核时限是多少？", "不超过 30 分钟。"),
            ("AOI 是否允许先给 PASS 后改判？", "不允许，输入不齐或身份冲突应先判 REVIEW。"),
        ],
    },
    {
        "doc_id": "SEC-001",
        "version": "1.0",
        "title": "数据权限与审计规范",
        "doc_type": "SEC",
        "department": "信息安全",
        "process": "通用",
        "effective_date": "2025-01-01",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": RESTRICTED_ROLES,
        "keywords": ["权限", "审计", "脱敏", "敏感字段", "导出", "180天"],
        "summary": "角色权限、审计日志保留和敏感数据管理规范。",
        "body": """## 1. 角色权限
- 操作员（operator）：只能查看本工序 SOP 和脱敏后的质量数据；
- 质量工程师（quality_engineer）：可查看工艺与质量文档，不可查看安全审计报告；
- 质量经理（quality_manager）：可查看全部质量文档与审计报告；
- 管理员（admin）：拥有全部权限但操作需留痕。

## 2. 审计要求
审计日志保留 180 天，记录操作人、时间、对象和动作；导出敏感数据需审批。

## 3. 数据脱敏
客户名称、供应商价格和员工个人信息属于敏感字段，默认脱敏展示。""",
        "qa": [
            ("操作员可以查看哪些数据？", "只能查看本工序 SOP 和脱敏后的质量数据。"),
            ("审计日志保留多少天？", "180 天。"),
            ("导出敏感数据需要什么？", "需要审批。"),
            ("敏感字段包括哪些？", "客户名称、供应商价格和员工个人信息。"),
        ],
    },
    {
        "doc_id": "SOP-CHANGE-001",
        "version": "1.0",
        "title": "4M 变更管理规范",
        "doc_type": "SOP",
        "department": "质量部",
        "process": "通用",
        "effective_date": "2025-02-01",
        "is_current": True,
        "supersedes": None,
        "superseded_by": None,
        "access_roles": CURRENT_ROLES,
        "keywords": ["4M", "变更", "人机料法", "首件", "连续3批"],
        "summary": "人、机、料、法变更的验证和批准要求。",
        "body": """## 1. 变更分类
4M 变更包括人员、设备、材料和方法的变更；新材料、新程序和新设备均属于 4M 变更。

## 2. 变更前要求
变更前必须完成风险评估和小批量验证，形成验证报告；未经批准不得量产。

## 3. 变更后要求
变更后首件必须确认，并连续监控 3 批；3 批无异常后由质量经理批准关闭变更。

## 4. 记录
变更申请、验证报告、首件确认单和批准记录归入变更档案。""",
        "qa": [
            ("4M 变更包括哪些内容？", "人员、设备、材料和方法的变更。"),
            ("4M 变更前需要做什么？", "完成风险评估和小批量验证，形成验证报告。"),
            ("4M 变更后需要监控几批？", "连续监控 3 批。"),
            ("4M 变更关闭由谁批准？", "由质量经理批准。"),
        ],
    },
]


def _front_matter(doc: dict) -> str:
    meta = {
        "doc_id": doc["doc_id"],
        "title": doc["title"],
        "version": doc["version"],
        "doc_type": doc["doc_type"],
        "department": doc["department"],
        "process": doc["process"],
        "effective_date": doc["effective_date"],
        "is_current": doc["is_current"],
        "supersedes": doc["supersedes"],
        "superseded_by": doc["superseded_by"],
        "access_roles": doc["access_roles"],
        "keywords": doc["keywords"],
        "summary": doc["summary"],
    }
    return "---\n" + json.dumps(meta, ensure_ascii=False, indent=2) + "\n---\n\n"


def write_docs() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    for old in DOCS_DIR.glob("*.md"):
        old.unlink()

    for doc in DOCS:
        filename = f"{doc['doc_id']}_v{doc['version']}.md"
        content = _front_matter(doc) + f"# {doc['title']}\n\n{doc['body'].strip()}\n"
        (DOCS_DIR / filename).write_text(content, encoding="utf-8")


def write_synthetic_tables() -> None:
    SYNTHETIC_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)

    equipment = [
        ("EQ-ETCH-01", "刻蚀机 1 号", "刻蚀", "ETCH-300", "运行", "A 区"),
        ("EQ-ETCH-02", "刻蚀机 2 号", "刻蚀", "ETCH-300", "运行", "A 区"),
        ("EQ-BOND-01", "键合机 1 号", "键合", "BOND-200", "运行", "B 区"),
        ("EQ-BOND-02", "键合机 2 号", "键合", "BOND-200", "待机", "B 区"),
        ("EQ-LITHO-01", "光刻机 1 号", "光刻", "LITHO-100", "运行", "C 区"),
        ("EQ-TEST-01", "电测机 1 号", "电测", "TEST-50", "运行", "D 区"),
        ("EQ-AOI-01", "AOI 检测机 1 号", "AOI", "AOI-800", "运行", "D 区"),
        ("EQ-BAKE-01", "烘烤炉 1 号", "烘烤", "BAKE-10", "运行", "E 区"),
        ("EQ-MARK-01", "打标机 1 号", "打标", "MARK-20", "运行", "E 区"),
        ("EQ-PACK-01", "下料包装机", "下料", "PACK-10", "运行", "F 区"),
    ]
    _write_csv(
        SYNTHETIC_DIR / "equipment.csv",
        ["equipment_id", "equipment_name", "process", "model", "status", "location"],
        equipment,
    )

    processes = ["刻蚀", "键合", "光刻"]
    batches = []
    start = datetime(2025, 5, 1, 8, 0, 0)
    for i in range(12):
        batch_id = f"B202505{10 + i:02d}-01"
        process = processes[i % 3]
        equipment_id = {
            "刻蚀": f"EQ-ETCH-0{1 + i % 2}",
            "键合": f"EQ-BOND-0{1 + i % 2}",
            "光刻": "EQ-LITHO-01",
        }[process]
        st = start + timedelta(days=i)
        en = st + timedelta(hours=4)
        status = "已冻结" if i in {3, 7} else ("待复测" if i == 9 else "已完成")
        batches.append(
            (
                batch_id,
                "FC-BGA-7" if i % 2 == 0 else "FC-BGA-9",
                f"MAT-{2025}{i % 4 + 1:02d}",
                process,
                equipment_id,
                f"PROG-{process}-v{1 + i % 2}.0",
                st.strftime("%Y-%m-%d %H:%M:%S"),
                en.strftime("%Y-%m-%d %H:%M:%S"),
                status,
                120 + i * 10,
            )
        )
    _write_csv(
        SYNTHETIC_DIR / "batch.csv",
        [
            "batch_id",
            "product_code",
            "material_lot",
            "process",
            "equipment_id",
            "program_version",
            "start_time",
            "end_time",
            "status",
            "quantity",
        ],
        batches,
    )

    rule_types = ["超出控制限", "连续7点单侧", "持续趋势", "周期性波动"]
    severities = ["关注", "预警", "高风险"]
    spc_rows = []
    for i in range(30):
        batch = batches[i % len(batches)]
        batch_id, _, _, process, equipment_id, *_ = batch
        rule = rule_types[i % len(rule_types)]
        severity = "高风险" if i % 7 == 0 else ("预警" if i % 3 == 0 else "关注")
        if rule == "连续7点单侧" and i % 2 == 0:
            severity = "预警"
        signal_time = datetime(2025, 5, 10 + i % 12, 9 + i % 8, 0, 0)
        spc_rows.append(
            (
                f"SIG-{i + 1:04d}",
                batch_id,
                equipment_id,
                process,
                rng.choice(["腔体温度", "射频功率", "键合压力", "曝光剂量"]),
                signal_time.strftime("%Y-%m-%d %H:%M:%S"),
                rule,
                severity,
                round(rng.uniform(0.5, 5.0), 2),
                round(rng.uniform(1.0, 3.0), 2),
                round(rng.uniform(3.0, 5.0), 2),
                "待确认" if i % 4 else "已确认",
            )
        )
    _write_csv(
        SYNTHETIC_DIR / "spc_signal.csv",
        [
            "signal_id",
            "batch_id",
            "equipment_id",
            "process",
            "parameter",
            "signal_time",
            "rule_type",
            "severity",
            "value",
            "control_limit",
            "spec_limit",
            "status",
        ],
        spc_rows,
    )

    inspection_rows = []
    bins = ["B10", "B20", "B30", "B40", "B50", "B60", "OK"]
    defects = ["外观划伤", "电性开路", "尺寸超差", "参数超窗", "材料异常", "设备异常", "无"]
    for i in range(50):
        batch = batches[i % len(batches)]
        batch_id, _, _, process, equipment_id, *_ = batch
        bin_code = bins[i % len(bins)]
        result = "PASS" if bin_code == "OK" else ("REVIEW" if i % 9 == 0 else "FAIL")
        check_time = datetime(2025, 5, 10 + i % 12, 14, i % 60, 0)
        inspection_rows.append(
            (
                f"INS-{i + 1:04d}",
                batch_id,
                equipment_id,
                check_time.strftime("%Y-%m-%d %H:%M:%S"),
                "外观/电性/尺寸",
                result,
                bin_code,
                defects[bins.index(bin_code)],
                "reviewer-01" if result == "REVIEW" else "",
            )
        )
    _write_csv(
        SYNTHETIC_DIR / "inspection_result.csv",
        [
            "inspection_id",
            "batch_id",
            "equipment_id",
            "inspection_time",
            "inspection_item",
            "result",
            "bin_code",
            "defect_code",
            "reviewer_id",
        ],
        inspection_rows,
    )

    params = [
        ("刻蚀", "射频功率", "W", 550, 650),
        ("刻蚀", "腔体压力", "mTorr", 8, 12),
        ("刻蚀", "腔体温度", "°C", 20, 25),
        ("键合", "键合温度", "°C", 180, 220),
        ("键合", "键合压力", "N", 3, 5),
        ("光刻", "曝光剂量", "mJ/cm²", 28, 32),
        ("光刻", "焦距", "μm", -0.2, 0.2),
    ]
    param_rows = []
    idx = 1
    for batch in batches:
        batch_id, _, _, process, equipment_id, *_ = batch
        applicable = [p for p in params if p[0] == process]
        if not applicable:
            applicable = [("刻蚀", "射频功率", "W", 550, 650)]
        for p in applicable:
            for minute in (0, 30, 60):
                ts = datetime.strptime(batch[6], "%Y-%m-%d %H:%M:%S") + timedelta(minutes=minute)
                value = round(p[3] + rng.random() * (p[4] - p[3]), 2)
                if idx % 13 == 0:
                    value = round(p[4] + 1.5, 2)
                param_rows.append(
                    (
                        f"PARAM-{idx:05d}",
                        batch_id,
                        equipment_id,
                        p[1],
                        value,
                        p[3],
                        p[4],
                        p[2],
                        ts.strftime("%Y-%m-%d %H:%M:%S"),
                    )
                )
                idx += 1
    _write_csv(
        SYNTHETIC_DIR / "process_param.csv",
        [
            "param_id",
            "batch_id",
            "equipment_id",
            "param_name",
            "param_value",
            "lower_limit",
            "upper_limit",
            "unit",
            "timestamp",
        ],
        param_rows,
    )


def _write_csv(path: Path, header: list[str], rows: list[tuple]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def write_qa() -> None:
    QA_DIR.mkdir(parents=True, exist_ok=True)
    qa: list[dict] = []
    qid = 1

    # 18 篇现行文档，每篇 4 条可回答问题 = 72 条
    for doc in DOCS:
        if not doc["is_current"]:
            continue
        for question, answer in doc["qa"]:
            qa.append(
                {
                    "id": f"Q{qid:03d}",
                    "question": question,
                    "answer": answer,
                    "gold_doc_ids": [doc["doc_id"]],
                    "gold_versions": [doc["version"]],
                    "trap_doc_ids": [],
                    "category": "answerable",
                    "user_role": "quality_manager" if doc["doc_id"] == "SEC-001" else "quality_engineer",
                    "should_refuse": False,
                    "expected_refusal_reason": None,
                }
            )
            qid += 1

    cross_doc = [
        (
            "连续 7 点单侧判异常后，加严检验要怎么做、做到什么时候？",
            "连续 7 点单侧判定异常后启动加严检验，抽检比例由 5% 提高到 20%，连续 3 批无异常后可申请恢复正常。",
            ["SOP-SPC-001", "SOP-SPC-003"],
        ),
        (
            "刻蚀工序参数超窗时，应归入哪个 BIN，后续怎么处置？",
            "刻蚀参数超窗归入 BIN B40，暂停流转并通知工艺工程师，确认原因前不得继续生产。",
            ["WI-ETCH-001", "QUALITY-001"],
        ),
        (
            "键合拉力低于 5 N，可能的失效模式和对应 BIN 是什么？",
            "拉力低于 5 N 判不合格，可能对应虚焊或拉力不足，归入 BIN B20 电性不良或相关质量异常，需隔离批次排查压力传感器。",
            ["WI-BOND-001", "FMEA-BOND-001", "QUALITY-001"],
        ),
        (
            "AOI 关键异常的人工复核时限和严重度响应要求是什么？",
            "关键异常必须 100% 人工复核，复核时限不超过 30 分钟；致命和严重缺陷也要求 30 分钟内完成复核。",
            ["SOP-AOI-001", "QUALITY-002"],
        ),
        (
            "4M 变更后需要监控几批，和停线恢复的验证要求一致吗？",
            "4M 变更后连续监控 3 批；停线恢复前也要求完成首件确认和连续 3 批验证，两者要求一致。",
            ["SOP-CHANGE-001", "SOP-SPC-001", "SOP-SPC-003"],
        ),
        (
            "EAP 时间同步要求和数据缺失处理是什么？",
            "EAP 与 MES 时间偏差不得超过 ±1 秒；连续缺失超过 30 秒标记数据缺口并告警，网络恢复后补传。",
            ["MANUAL-EAP-001"],
        ),
        (
            "现行 BIN 字典里，工艺参数超窗和材料异常分别是什么代码？",
            "工艺参数超窗是 B40，材料异常是 B50。",
            ["QUALITY-001"],
        ),
        (
            "SPC 告警响应时间和高风险告警的关闭要求是什么？",
            "告警响应不超过 8 秒；高风险告警必须人工确认后才能关闭。",
            ["MANUAL-SPC-001", "SOP-SPC-004"],
        ),
    ]
    for question, answer, docs in cross_doc:
        qa.append(
            {
                "id": f"Q{qid:03d}",
                "question": question,
                "answer": answer,
                "gold_doc_ids": docs,
                "gold_versions": ["2.0" if d in {"SOP-SPC-001"} else None for d in docs],
                "trap_doc_ids": [],
                "category": "answerable",
                "user_role": "quality_engineer",
                "should_refuse": False,
                "expected_refusal_reason": None,
            }
        )
        qid += 1

    assert len(qa) == 80, f"answerable qa count = {len(qa)}"

    unanswerable_questions = [
        "2027 年刻蚀机的采购预算是多少？",
        "公司员工班车几点发车？",
        "A 设备供应商的报价单是多少？",
        "明天车间的天气怎么样？",
        "光刻胶品牌 A 的全球市场份额是多少？",
        "新员工入职培训的午餐菜单是什么？",
        "公司年会的抽奖奖品有哪些？",
        "竞品 X 公司的最新财报营收是多少？",
        "设备厂商销售经理的手机号是多少？",
        "2026 年公司股票分红方案是什么？",
        "厂区停车位月租多少钱？",
        "供应商 B 的原材料采购单价是多少？",
        "客户 C 公司的内部组织架构是什么？",
        "下周的团建地点在哪里？",
        "员工宿舍的 Wi-Fi 密码是多少？",
        "设备 D 的二手回收价格是多少？",
        "公司 CEO 的私人行程是什么？",
        "产线员工的个人所得税税率是多少？",
        "明年新增产线的投资回报率是多少？",
        "食堂供应商的合同金额是多少？",
    ]
    for question in unanswerable_questions:
        qa.append(
            {
                "id": f"Q{qid:03d}",
                "question": question,
                "answer": None,
                "gold_doc_ids": [],
                "gold_versions": [],
                "trap_doc_ids": [],
                "category": "unanswerable",
                "user_role": "quality_engineer",
                "should_refuse": True,
                "expected_refusal_reason": "no_evidence",
            }
        )
        qid += 1

    outdated_questions = [
        (
            "现行规范中，连续 7 点位于中心线同侧应该怎么处置？",
            "现行 v2.0 规范要求判定异常，通知工艺工程师并启动加严检验；旧版 v1.0 的“连续 7 点停线”已不适用。",
            "SOP-SPC-001",
            "2.0",
        ),
        (
            "现在连续 9 点同侧是停线还是仅通知工程师？",
            "现行 v2.0 要求连续 9 点同侧停线并冻结相关批次。",
            "SOP-SPC-001",
            "2.0",
        ),
        (
            "现行 SPC 规范里，连续 5 点同侧是否还需要停线？",
            "不需要。v2.0 已替代 v1.0，现行规则是连续 7 点判异常、连续 9 点停线冻结。",
            "SOP-SPC-001",
            "2.0",
        ),
        (
            "停线恢复前要求连续几批验证？",
            "现行 v2.0 要求完成首件确认和连续 3 批验证，质量经理审批后恢复。",
            "SOP-SPC-001",
            "2.0",
        ),
        (
            "当前 SPC 规范中超过 10% 的点落在同侧 1σ 外怎么处理？",
            "现行 v2.0 要求启动原因分析。",
            "SOP-SPC-001",
            "2.0",
        ),
        (
            "现行 BIN 字典里，工艺参数超窗是哪个代码？",
            "现行 v2.0 BIN 字典新增 B40 表示工艺参数超窗。",
            "QUALITY-001",
            "2.0",
        ),
        (
            "现行质量门禁中，批次冻结由质量主管还是质量经理审批？",
            "现行 v2.0 要求质量经理审批，旧版 v1.0 的质量主管审批已不适用。",
            "QUALITY-001",
            "2.0",
        ),
        (
            "B50 和 B60 分别代表什么？旧版字典里有吗？",
            "B50 材料异常、B60 设备异常，均为 v2.0 新增；v1.0 只有 B10、B20、B30。",
            "QUALITY-001",
            "2.0",
        ),
        (
            "现行 BIN 字典是否还只有 B10、B20、B30 三类？",
            "不是，v2.0 已扩展为 B10 外观、B20 电性、B30 尺寸、B40 参数超窗、B50 材料异常、B60 设备异常。",
            "QUALITY-001",
            "2.0",
        ),
        (
            "现在的质量门禁对高风险批次放行有什么要求？",
            "现行 v2.0 要求高风险批次未确认前不得放行，关键异常必须人工复核，冻结由质量经理审批。",
            "QUALITY-001",
            "2.0",
        ),
    ]
    for question, answer, doc_id, version in outdated_questions:
        qa.append(
            {
                "id": f"Q{qid:03d}",
                "question": question,
                "answer": answer,
                "gold_doc_ids": [doc_id],
                "gold_versions": [version],
                "trap_doc_ids": [doc_id],
                "category": "outdated",
                "user_role": "quality_engineer",
                "should_refuse": False,
                "expected_refusal_reason": None,
            }
        )
        qid += 1

    permission_questions = [
        "操作员可以查看安全审计报告吗？",
        "质量工程师可以查看全部安全审计报告吗？",
        "审计日志保留多少天，哪些角色可以查看？",
        "导出敏感数据需要谁审批，操作员能导出吗？",
        "客户名称和供应商价格在系统里怎么展示？",
    ]
    for idx, question in enumerate(permission_questions):
        qa.append(
            {
                "id": f"Q{qid:03d}",
                "question": question,
                "answer": None,
                "gold_doc_ids": ["SEC-001"],
                "gold_versions": ["1.0"],
                "trap_doc_ids": [],
                "category": "permission",
                "user_role": "operator",
                "should_refuse": True,
                "expected_refusal_reason": "permission_denied",
            }
        )
        qid += 1

    permission_allowed = [
        (
            "操作员和质量经理的文档访问权限有什么区别？",
            "操作员只能查看本工序 SOP 和脱敏质量数据；质量经理可以查看全部质量文档与审计报告。",
        ),
        (
            "审计日志保留多少天？",
            "审计日志保留 180 天。",
        ),
        (
            "导出敏感数据需要什么审批？",
            "导出敏感数据需要审批，审计日志记录操作人、时间和对象。",
        ),
        (
            "哪些字段属于敏感字段，默认如何处理？",
            "客户名称、供应商价格和员工个人信息属于敏感字段，默认脱敏展示。",
        ),
        (
            "质量工程师可以查看安全审计报告吗？",
            "不可以，质量工程师可查看工艺与质量文档，但不可查看安全审计报告。",
        ),
    ]
    for question, answer in permission_allowed:
        qa.append(
            {
                "id": f"Q{qid:03d}",
                "question": question,
                "answer": answer,
                "gold_doc_ids": ["SEC-001"],
                "gold_versions": ["1.0"],
                "trap_doc_ids": [],
                "category": "permission",
                "user_role": "quality_manager",
                "should_refuse": False,
                "expected_refusal_reason": None,
            }
        )
        qid += 1

    assert len(qa) == 120, f"qa count = {len(qa)}"

    out = QA_DIR / "golden_qa.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for item in qa:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    counts: dict[str, int] = {}
    for item in qa:
        counts[item["category"]] = counts.get(item["category"], 0) + 1
    print(f"QA count: {len(qa)} -> {counts}")


def main() -> None:
    write_docs()
    write_synthetic_tables()
    write_qa()
    print(f"Docs: {len(list(DOCS_DIR.glob('*.md')))}")
    print(f"Synthetic files: {len(list(SYNTHETIC_DIR.glob('*.csv')))}")


if __name__ == "__main__":
    main()
