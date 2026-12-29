"""LLM 适配层：本地 Ollama、OpenAI 兼容接口与离线抽取式 Mock。"""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.rag.prompts import build_rag_messages
from app.rag.text import tokenize


class MockLLM:
    """无模型环境下的抽取式回答，保证 Demo 与测试可离线复跑。"""

    name = "mock"

    async def generate(self, question: str, results: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        if not results:
            return "", {"provider": "mock", "prompt_tokens": 0, "completion_tokens": 0}
        top = results[0]["chunk"]
        content = str(top.get("content", ""))
        sentences = [s.strip(" -\n\t") for s in re.split(r"[。！？\n]+", content) if s.strip()]
        query_terms = set(tokenize(question))
        ranked_sentences = sorted(
            sentences,
            key=lambda s: len(query_terms & set(tokenize(s))),
            reverse=True,
        )
        if ranked_sentences:
            best_sentence = "；".join(ranked_sentences[:2])
        else:
            best_sentence = content[:180]
        answer = f"据《{top.get('title', '')}》v{top.get('version', '')}“{top.get('heading', '')}”：{best_sentence}。 [1]"
        prompt_tokens = len(tokenize(question)) + len(tokenize(content))
        completion_tokens = len(tokenize(answer))
        return answer, {
            "provider": "mock",
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
        }


class OllamaLLM:
    name = "ollama"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def generate(self, question: str, results: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        messages = build_rag_messages(question, results)
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        payload = {
            "model": self.settings.ollama_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0},
        }
        async with httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
        answer = str(data.get("message", {}).get("content", "")).strip()
        usage = {
            "provider": "ollama",
            "prompt_tokens": int(data.get("prompt_eval_count", 0) or 0),
            "completion_tokens": int(data.get("eval_count", 0) or 0),
        }
        return answer, usage


class OpenAICompatibleLLM:
    name = "openai"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    async def generate(self, question: str, results: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
        messages = build_rag_messages(question, results)
        base_url = (self.settings.openai_base_url or "https://api.openai.com/v1").rstrip("/")
        url = f"{base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key or ''}"}
        payload = {
            "model": self.settings.ollama_model,
            "messages": messages,
            "temperature": 0,
        }
        async with httpx.AsyncClient(timeout=self.settings.llm_timeout_seconds) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
        answer = str(data["choices"][0]["message"]["content"]).strip()
        usage_raw = data.get("usage", {})
        usage = {
            "provider": "openai",
            "prompt_tokens": int(usage_raw.get("prompt_tokens", 0)),
            "completion_tokens": int(usage_raw.get("completion_tokens", 0)),
        }
        return answer, usage


def get_llm_client(settings: Settings | None = None):
    settings = settings or get_settings()
    provider = (settings.llm_provider or "mock").lower()
    if provider == "ollama":
        return OllamaLLM(settings)
    if provider in {"openai", "openai_compatible"}:
        return OpenAICompatibleLLM(settings)
    return MockLLM()
