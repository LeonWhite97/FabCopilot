"""RAG 问答服务：检索、证据判断、拒答、引用和 LLM 生成。"""

from __future__ import annotations

import hashlib
import time
from typing import Any

from app.core.config import Settings, get_settings
from app.observability.metrics import record_rag
from app.observability.trace import get_fault_mode, record_event
from app.observability.tracing import span
from app.rag.cache import build_cache
from app.rag.llm import MockLLM, get_llm_client
from app.rag.prompts import PROMPT_VERSION, REFUSAL_MESSAGES
from app.rag.retrieval import RetrievalIndex


class RAGService:
    def __init__(
        self,
        settings: Settings | None = None,
        index: RetrievalIndex | None = None,
        llm=None,
    ) -> None:
        self.settings = settings or get_settings()
        self.index = index or RetrievalIndex()
        self.llm = llm or get_llm_client(self.settings)
        self.cache = build_cache(self.settings)

    @staticmethod
    def build_citations(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        citations: list[dict[str, Any]] = []
        for idx, item in enumerate(results, start=1):
            chunk = item["chunk"]
            citations.append(
                {
                    "index": idx,
                    "chunk_id": chunk.get("chunk_id"),
                    "doc_id": chunk.get("doc_id"),
                    "version": chunk.get("version"),
                    "title": chunk.get("title"),
                    "heading": chunk.get("heading"),
                    "effective_date": chunk.get("effective_date"),
                    "doc_type": chunk.get("doc_type"),
                    "score": item.get("rerank_score", item.get("score", 0.0)),
                }
            )
        return citations

    async def ask(
        self,
        question: str,
        user_role: str = "quality_engineer",
        mode: str = "hybrid_rerank",
        top_k: int | None = None,
        return_debug: bool = False,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        fault_mode = get_fault_mode()
        degradations: list[str] = []
        if fault_mode in {"vector_down", "rerank_timeout"}:
            degradations.append(fault_mode)
        cache_key = hashlib.sha256(
            f"{question}|{user_role}|{mode}|{top_k}|{return_debug}|{fault_mode}".encode("utf-8")
        ).hexdigest()
        if fault_mode in {"", "llm_timeout"}:
            cached = self.cache.get(cache_key)
            if cached is not None:
                cached_payload = dict(cached)
                cached_payload["cache_hit"] = True
                cached_payload["latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
                record_rag(mode=mode, refused=bool(cached_payload["refused"]), prompt_tokens=0, completion_tokens=0)
                record_event(
                    "rag",
                    mode=mode,
                    refused=bool(cached_payload["refused"]),
                    refusal_reason=cached_payload.get("refusal_reason"),
                    latency_ms=cached_payload["latency_ms"],
                    retrieval_score=cached_payload.get("retrieval_score", 0.0),
                    prompt_tokens=0,
                    completion_tokens=0,
                    citation_count=len(cached_payload.get("citations", [])),
                    degradations=cached_payload.get("degradations", []),
                    cache_hit=True,
                )
                return cached_payload
        with span("rag.retrieve", mode=mode, user_role=user_role, top_k=top_k or self.settings.rerank_top_k):
            results = self.index.retrieve(
                query=question,
                mode=mode,
                user_role=user_role,
                top_k=top_k,
            )
        assessment = self.index.assess_evidence(question, results, user_role=user_role)

        if not assessment.sufficient:
            reason = assessment.reason or "no_evidence"
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            payload = {
                "answer": REFUSAL_MESSAGES.get(reason, REFUSAL_MESSAGES["no_evidence"]),
                "refused": True,
                "refusal_reason": reason,
                "citations": [],
                "retrieval_mode": mode,
                "retrieval_score": assessment.top_score,
                "prompt_version": PROMPT_VERSION,
                "model": getattr(self.llm, "name", "unknown"),
                "llm_fallback": False,
                "degradations": degradations,
                "cache_hit": False,
                "cache_backend": getattr(self.cache, "backend", "memory"),
                "token_usage": {"prompt_tokens": 0, "completion_tokens": 0},
                "latency_ms": elapsed_ms,
            }
            record_rag(mode=mode, refused=True, prompt_tokens=0, completion_tokens=0)
            record_event(
                "rag",
                mode=mode,
                refused=True,
                refusal_reason=reason,
                latency_ms=elapsed_ms,
                retrieval_score=assessment.top_score,
                prompt_tokens=0,
                completion_tokens=0,
                citation_count=0,
                degradations=degradations,
                cache_hit=False,
            )
            if return_debug:
                payload["retrieved_chunks"] = self._debug_results(results)
            if fault_mode == "" and not degradations:
                self.cache.set(cache_key, dict(payload))
            return payload

        llm_fallback = False
        with span(
            "rag.generate",
            model=getattr(self.llm, "name", "unknown"),
            fault_mode=fault_mode or "none",
            evidence_score=assessment.top_score,
            citation_candidates=len(results),
        ):
            try:
                if fault_mode == "llm_timeout":
                    raise TimeoutError("injected llm timeout")
                answer, usage = await self.llm.generate(question, results)
            except Exception:
                fallback = MockLLM()
                answer, usage = await fallback.generate(question, results)
                usage["provider"] = "mock_fallback"
                llm_fallback = True
                degradations.append("llm_fallback")

        citations = self.build_citations(results)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        prompt_tokens = int(usage.get("prompt_tokens", 0))
        completion_tokens = int(usage.get("completion_tokens", 0))
        payload = {
            "answer": answer,
            "refused": False,
            "refusal_reason": None,
            "citations": citations,
            "retrieval_mode": mode,
            "retrieval_score": assessment.top_score,
            "prompt_version": PROMPT_VERSION,
            "model": usage.get("provider", getattr(self.llm, "name", "unknown")),
            "llm_fallback": llm_fallback,
            "degradations": degradations,
            "cache_hit": False,
            "cache_backend": getattr(self.cache, "backend", "memory"),
            "token_usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            },
            "latency_ms": elapsed_ms,
        }
        record_rag(
            mode=mode,
            refused=False,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        record_event(
            "rag",
            mode=mode,
            refused=False,
            refusal_reason=None,
            latency_ms=elapsed_ms,
            retrieval_score=assessment.top_score,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            citation_count=len(citations),
            degradations=degradations,
            cache_hit=False,
        )
        if return_debug:
            payload["retrieved_chunks"] = self._debug_results(results)
        if fault_mode == "" and not degradations:
            self.cache.set(cache_key, dict(payload))
        return payload

    @staticmethod
    def _debug_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        debug = []
        for item in results:
            chunk = item["chunk"]
            debug.append(
                {
                    "chunk_id": chunk.get("chunk_id"),
                    "doc_id": chunk.get("doc_id"),
                    "version": chunk.get("version"),
                    "heading": chunk.get("heading"),
                    "score": item.get("score"),
                    "rerank_score": item.get("rerank_score"),
                    "sources": item.get("sources", {}),
                }
            )
        return debug
