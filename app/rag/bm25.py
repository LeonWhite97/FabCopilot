"""轻量 BM25 倒排索引，不依赖外部分词器。"""

from __future__ import annotations

import math
from collections import Counter
from typing import Any

from app.rag.text import tokenize


class BM25Index:
    def __init__(self, chunks: list[dict[str, Any]], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1 = k1
        self.b = b
        self.doc_tokens: list[list[str]] = [
            tokenize(chunk.get("search_text") or chunk.get("content", "")) for chunk in chunks
        ]
        self.doc_freqs: list[Counter[str]] = [Counter(tokens) for tokens in self.doc_tokens]
        self.doc_lengths = [len(tokens) for tokens in self.doc_tokens]
        self.avgdl = sum(self.doc_lengths) / len(self.doc_lengths) if self.doc_lengths else 0.0
        self.idf: dict[str, float] = {}
        self._build_idf()

    def _build_idf(self) -> None:
        n = len(self.chunks)
        if n == 0:
            return
        df: Counter[str] = Counter()
        for tokens in self.doc_tokens:
            for token in set(tokens):
                df[token] += 1
        for token, freq in df.items():
            self.idf[token] = math.log(1 + (n - freq + 0.5) / (freq + 0.5))

    def search(self, query: str, top_k: int = 8) -> list[tuple[int, float]]:
        query_tokens = tokenize(query)
        if not query_tokens or not self.chunks:
            return []
        scores: list[tuple[int, float]] = []
        for idx, freqs in enumerate(self.doc_freqs):
            score = 0.0
            dl = self.doc_lengths[idx] or 1
            for token in query_tokens:
                tf = freqs.get(token, 0)
                if tf == 0:
                    continue
                idf = self.idf.get(token, 0.0)
                score += idf * (tf * (self.k1 + 1)) / (
                    tf + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1))
                )
            if score > 0:
                scores.append((idx, score))
        scores.sort(key=lambda item: item[1], reverse=True)
        return scores[:top_k]

    def stats(self) -> dict[str, Any]:
        return {
            "doc_count": len(self.chunks),
            "avg_doc_length": round(self.avgdl, 4),
            "vocabulary_size": len(self.idf),
        }
