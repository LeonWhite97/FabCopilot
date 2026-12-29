import os

import httpx
import streamlit as st

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")

st.set_page_config(page_title="FabCopilot", layout="wide")

st.title("FabCopilot 半导体工艺质量智能助手")
st.caption("个人 Demo：RAG 知识问答 + SPC 异常分析 Agent + 评估监控。数据为合成模拟数据，不代表真实产线。")

with st.sidebar:
    st.header("服务状态")
    try:
        response = httpx.get(f"{API_BASE_URL}/api/v1/health", timeout=2)
        if response.status_code == 200:
            payload = response.json()
            st.success(f"API 正常：{payload.get('service')} / {payload.get('env')}")
        else:
            st.error(f"API 返回异常：HTTP {response.status_code}")
    except Exception as exc:
        st.error(f"API 不可达：{exc}")

    st.divider()
    st.subheader("当前阶段")
    st.write("项目骨架已初始化；数据、RAG、Agent、评估模块将在后续任务接入。")

tab_qa, tab_agent, tab_eval = st.tabs(["知识问答（待接入）", "异常分析（待接入）", "评估看板（待接入）"])

with tab_qa:
    st.info("后续接入：混合检索（BM25 + 向量 + RRF）、Rerank、引用与低证据拒答。")
    st.text_area("示例问题", "某工序出现连续单侧判异，SOP 对停线和加严检验怎么规定？", height=80)

with tab_agent:
    st.info("后续接入：LangGraph 编排 SPC 查询、批次追溯、同条件对比、知识检索与报告草稿。")
    st.text_area("示例任务", "A 批次昨天在 B 设备触发 SPC 预警，帮我查原因和影响范围。", height=80)

with tab_eval:
    st.info("后续接入：120 条黄金问答集、三组检索消融实验、P95/Token 成本与故障降级统计。")
    st.write("计划展示：纯向量、混合检索、混合 + Rerank 的 recall@5、MRR、faithfulness 和延迟对比。")
