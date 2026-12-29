"""Prompt 模板与版本管理。"""

from __future__ import annotations

PROMPT_VERSION = "rag-v1.0"

SYSTEM_PROMPT = """你是半导体制造工艺质量助手，只能依据提供的【证据】回答。
要求：
1. 每个结论后用 [编号] 标注引用；
2. 证据不足时明确说“证据不足”，不要猜测；
3. 不得引用证据之外的数字、日期或规范；
4. 涉及批次冻结、停线、放行等高风险动作，只给建议，必须提示人工确认。"""

REFUSAL_MESSAGES = {
    "no_evidence": "知识库中没有足够证据回答该问题。已检索到的内容不足以支持结论，建议补充文档或转人工确认。",
    "outdated_version": "只检索到已被替代的历史版本文档，不能作为现行依据。请确认现行版本或联系文档管理员。",
    "permission_denied": "当前角色无权访问回答该问题所需的文档，请联系质量经理或管理员。",
    "conflicting_evidence": "检索到的证据存在冲突，无法给出确定结论，建议人工复核。",
}


def build_context_block(results: list[dict]) -> str:
    blocks: list[str] = []
    for idx, result in enumerate(results, start=1):
        chunk = result.get("chunk", result)
        blocks.append(
            f"[{idx}] 《{chunk.get('title', '')}》v{chunk.get('version', '')} "
            f"{chunk.get('heading', '')}\n{chunk.get('content', '')}"
        )
    return "\n\n".join(blocks)


def build_rag_messages(question: str, results: list[dict]) -> list[dict[str, str]]:
    context = build_context_block(results)
    user_prompt = (
        f"【证据】\n{context}\n\n"
        f"【问题】\n{question}\n\n"
        "请基于证据回答，并保留引用编号。"
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
