"""离线评估指标：检索、生成、拒答与引用。"""

from __future__ import annotations

import math
from collections import Counter

from app.rag.text import tokenize


def token_f1(prediction: str, reference: str) -> float:
    pred_tokens = Counter(tokenize(prediction))
    ref_tokens = Counter(tokenize(reference))
    if not pred_tokens or not ref_tokens:
        return 0.0
    common = sum((pred_tokens & ref_tokens).values())
    if common == 0:
        return 0.0
    precision = common / sum(pred_tokens.values())
    recall = common / sum(ref_tokens.values())
    return round(2 * precision * recall / (precision + recall), 4)


def token_recall(prediction: str, reference: str) -> float:
    pred_tokens = set(tokenize(prediction))
    ref_tokens = set(tokenize(reference))
    if not ref_tokens:
        return 0.0
    return round(len(pred_tokens & ref_tokens) / len(ref_tokens), 4)


def answer_faithfulness(answer: str, context_texts: list[str]) -> float:
    """答案 token 落在引用上下文中的比例（离线启发式）。"""
    answer_tokens = [t for t in tokenize(answer) if len(t) > 1 or t.isascii()]
    if not answer_tokens:
        return 0.0
    context_tokens = set()
    for text in context_texts:
        context_tokens.update(tokenize(text))
    covered = sum(1 for token in answer_tokens if token in context_tokens)
    return round(covered / len(answer_tokens), 4)


def ndcg_at_k(ranked_relevant: list[int], k: int = 5) -> float:
    dcg = 0.0
    for idx, rel in enumerate(ranked_relevant[:k], start=1):
        if rel:
            dcg += 1.0 / math.log2(idx + 1)
    ideal_hits = min(sum(ranked_relevant), k)
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    return round(dcg / idcg, 4) if idcg else 0.0


def first_relevant_rank(retrieved_doc_ids: list[str], gold_doc_ids: set[str]) -> int | None:
    for idx, doc_id in enumerate(retrieved_doc_ids, start=1):
        if doc_id in gold_doc_ids:
            return idx
    return None
