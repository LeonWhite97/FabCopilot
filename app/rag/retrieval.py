"""RAG 检索：纯向量、BM25+向量+RRF、混合检索 + Rerank。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.config import get_settings
from app.observability.trace import get_fault_mode
from app.rag.bm25 import BM25Index
from app.rag.embedding import EmbeddingProvider, cosine_similarity, get_embedding_provider
from app.rag.store import load_chunks
from app.rag.text import tokenize


@dataclass
class EvidenceAssessment:
    sufficient: bool
    reason: str | None
    top_score: float


class LexicalReranker:
    """离线可用的轻量 Reranker：query 覆盖率 + 关键词/标题命中。"""

    def score(self, query: str, chunk: dict[str, Any]) -> float:
        query_tokens = [t for t in tokenize(query) if len(t) > 1 or t.isascii()]
        if not query_tokens:
            query_tokens = tokenize(query)
        q_terms = set(query_tokens)
        text = " ".join(
            [
                str(chunk.get("title", "")),
                str(chunk.get("heading", "")),
                " ".join(chunk.get("keywords") or []),
                str(chunk.get("search_text", "")),
                str(chunk.get("content", "")),
            ]
        )
        chunk_terms = set(tokenize(text))
        if not q_terms:
            return 0.0
        coverage = len(q_terms & chunk_terms) / len(q_terms)

        query_lower = query.lower()
        keywords = [str(k).lower() for k in (chunk.get("keywords") or [])]
        matched_keywords = [kw for kw in keywords if kw and kw in query_lower]
        specific_hits = [
            kw for kw in matched_keywords if len(kw) >= 3 or kw.isascii()
        ]
        if specific_hits:
            keyword_bonus = 0.20
        elif matched_keywords:
            keyword_bonus = 0.04
        else:
            keyword_bonus = 0.0

        heading = str(chunk.get("heading", "")).lower()
        heading_bonus = 1.0 if heading and any(tok in heading for tok in q_terms if len(tok) > 1) else 0.0

        title = str(chunk.get("title", "")).lower()
        title_bonus = 1.0 if title and any(tok in title for tok in q_terms if len(tok) > 1) else 0.0

        return round(
            0.55 * coverage + keyword_bonus + 0.10 * heading_bonus + 0.10 * title_bonus,
            4,
        )


class RetrievalIndex:
    def __init__(
        self,
        chunks: list[dict[str, Any]] | None = None,
        embedder: EmbeddingProvider | None = None,
        reranker: LexicalReranker | None = None,
    ) -> None:
        settings = get_settings()
        self.settings = settings
        self.chunks = chunks if chunks is not None else load_chunks(settings.index_dir)
        self.embedder = embedder or get_embedding_provider(
            provider=settings.embedding_provider,
            dim=settings.embedding_dim,
            model_name=settings.embedding_model,
        )
        self.reranker = reranker or LexicalReranker()

    def _filtered(
        self,
        user_role: str,
        include_history: bool = False,
        enforce_permission: bool = True,
        process: str | None = None,
        doc_type: str | None = None,
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for chunk in self.chunks:
            if not include_history and not chunk.get("is_current", True):
                continue
            if enforce_permission:
                roles = chunk.get("access_roles") or []
                if user_role not in roles and user_role != "admin":
                    continue
            if process and chunk.get("process") not in {process, "通用", "通用", ""}:
                continue
            if doc_type and chunk.get("doc_type") != doc_type:
                continue
            result.append(chunk)
        return result

    def vector_search(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []
        if get_fault_mode() == "vector_down":
            return []
        query_vector = self.embedder.embed_query(query)
        scored: list[tuple[float, dict[str, Any]]] = []
        for chunk in candidates:
            embedding = chunk.get("embedding") or []
            score = cosine_similarity(query_vector, embedding)
            if score > 0:
                scored.append((round(float(score), 6), chunk))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {"chunk": chunk, "score": score, "source": "vector"}
            for score, chunk in scored[:top_k]
        ]

    def bm25_search(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []
        index = BM25Index(candidates)
        hits = index.search(query, top_k=top_k)
        return [
            {"chunk": candidates[idx], "score": round(float(score), 6), "source": "bm25"}
            for idx, score in hits
        ]

    @staticmethod
    def rrf_fuse(
        ranked_lists: list[list[dict[str, Any]]],
        k: int = 60,
    ) -> list[dict[str, Any]]:
        fused: dict[str, dict[str, Any]] = {}
        for results in ranked_lists:
            for rank, item in enumerate(results, start=1):
                chunk = item["chunk"]
                chunk_id = chunk["chunk_id"]
                if chunk_id not in fused:
                    fused[chunk_id] = {
                        "chunk": chunk,
                        "score": 0.0,
                        "sources": {},
                    }
                fused[chunk_id]["score"] += 1.0 / (k + rank)
                fused[chunk_id]["sources"][item["source"]] = item["score"]
        output = list(fused.values())
        for item in output:
            item["score"] = round(item["score"], 6)
        output.sort(key=lambda item: item["score"], reverse=True)
        return output

    def rerank(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        scored = []
        for item in candidates:
            chunk = item["chunk"]
            score = self.reranker.score(query, chunk)
            enriched = dict(item)
            enriched["rerank_score"] = score
            scored.append(enriched)
        scored.sort(key=lambda item: item.get("rerank_score", 0.0), reverse=True)
        return scored[:top_k]

    def retrieve(
        self,
        query: str,
        mode: str = "hybrid_rerank",
        user_role: str = "quality_engineer",
        top_k: int | None = None,
    ) -> list[dict[str, Any]]:
        settings = self.settings
        top_k = top_k or settings.rerank_top_k
        candidates = self._filtered(user_role=user_role)
        if not candidates:
            return []

        if mode == "vector":
            results = self.vector_search(query, candidates, top_k=top_k)
            for item in results:
                item["rerank_score"] = self.reranker.score(query, item["chunk"])
            return results

        candidate_k = max(settings.retrieval_top_k * 3, top_k * 4)
        vector_results = self.vector_search(query, candidates, top_k=candidate_k)
        bm25_results = self.bm25_search(query, candidates, top_k=candidate_k)
        fused = self.rrf_fuse([vector_results, bm25_results])

        if mode == "hybrid":
            results = fused[:top_k]
            for item in results:
                item["rerank_score"] = self.reranker.score(query, item["chunk"])
            return results

        if get_fault_mode() == "rerank_timeout":
            degraded = fused[:top_k]
            for item in degraded:
                item["rerank_score"] = self.reranker.score(query, item["chunk"])
                item["rerank_fallback"] = True
            return degraded

        reranked = self.rerank(query, fused[:candidate_k], top_k=top_k)
        return reranked

    def assess_evidence(
        self,
        query: str,
        results: list[dict[str, Any]],
        user_role: str,
        min_score: float | None = None,
    ) -> EvidenceAssessment:
        threshold = min_score if min_score is not None else self.settings.min_evidence_score
        top_score = float(results[0].get("rerank_score", 0.0)) if results else 0.0

        if not results or top_score < threshold:
            # 判断是否只有历史版本满足问题
            history_candidates = self._filtered(
                user_role=user_role,
                include_history=True,
            )
            history_only = [c for c in history_candidates if not c.get("is_current", True)]
            if history_only:
                history_results = self.rerank(
                    query,
                    [{"chunk": c, "score": 0.0} for c in history_only],
                    top_k=1,
                )
                if history_results and history_results[0]["rerank_score"] >= threshold:
                    return EvidenceAssessment(False, "outdated_version", top_score)

            # 判断是否因权限过滤导致没有证据
            allowed = self._filtered(user_role=user_role)
            all_current = self._filtered(
                user_role=user_role,
                enforce_permission=False,
            )
            hidden = [c for c in all_current if c not in allowed]
            if hidden:
                hidden_results = self.rerank(
                    query,
                    [{"chunk": c, "score": 0.0} for c in hidden],
                    top_k=1,
                )
                hidden_score = hidden_results[0]["rerank_score"] if hidden_results else 0.0
                if hidden_score >= threshold:
                    return EvidenceAssessment(False, "permission_denied", hidden_score)

            return EvidenceAssessment(False, "no_evidence", top_score)

        # 权限冲突检测：受限文档明显更相关时，不能拿低相关度公开文档硬答
        if top_score < 0.55:
            allowed = self._filtered(user_role=user_role)
            all_current = self._filtered(user_role=user_role, enforce_permission=False)
            hidden = [c for c in all_current if c not in allowed]
            if hidden:
                hidden_results = self.rerank(
                    query,
                    [{"chunk": c, "score": 0.0} for c in hidden],
                    top_k=1,
                )
                hidden_score = hidden_results[0]["rerank_score"] if hidden_results else 0.0
                if hidden_score >= threshold and hidden_score > top_score + 0.15 and hidden_score >= 0.40:
                    return EvidenceAssessment(False, "permission_denied", hidden_score)

        # 旧版本已由版本过滤排除；Top-K 证据在业务上可并存，不再用文档数量做冲突判断
        return EvidenceAssessment(True, None, top_score)
