"""按 Markdown 章节切分文档并构造可检索 Chunk。"""

from __future__ import annotations

import re
from typing import Any

from app.rag.parser import ParsedDocument

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)


def _split_sections(body: str) -> list[tuple[str, str]]:
    matches = list(_HEADING_RE.finditer(body))
    if not matches:
        return [("正文", body.strip())]

    sections: list[tuple[str, str]] = []
    for idx, match in enumerate(matches):
        heading = match.group(2).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        content = body[start:end].strip()
        if content:
            sections.append((heading, content))
    return sections or [("正文", body.strip())]


def _split_long_text(text: str, max_chars: int, overlap: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    pieces: list[str] = []
    current = ""
    for paragraph in paragraphs:
        candidate = f"{current}\n\n{paragraph}".strip()
        if len(candidate) <= max_chars or not current:
            current = candidate
            continue
        pieces.append(current)
        tail = current[-overlap:] if overlap > 0 else ""
        current = f"{tail}\n\n{paragraph}".strip()
    if current:
        pieces.append(current)

    # 单段仍然过长时，按固定长度硬切并保留 overlap
    final: list[str] = []
    for piece in pieces:
        if len(piece) <= max_chars:
            final.append(piece)
            continue
        start = 0
        while start < len(piece):
            end = min(start + max_chars, len(piece))
            final.append(piece[start:end])
            if end == len(piece):
                break
            start = max(end - overlap, start + 1)
    return final


def build_text_for_embedding(meta: dict[str, Any], heading: str, content: str) -> str:
    keywords = " ".join(meta.get("keywords") or [])
    return (
        f"文档：{meta.get('title', '')}（{meta.get('doc_id', '')} v{meta.get('version', '')}）\n"
        f"章节：{heading}\n"
        f"关键词：{keywords}\n"
        f"内容：{content}"
    )


def chunk_document(
    doc: ParsedDocument,
    max_chars: int = 700,
    overlap: int = 100,
) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    chunk_index = 0
    for heading, content in _split_sections(doc.body):
        for piece in _split_long_text(content, max_chars=max_chars, overlap=overlap):
            chunk_index += 1
            chunk_id = f"{doc.meta.get('doc_id')}@{doc.meta.get('version')}#{chunk_index:03d}"
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "doc_id": doc.meta.get("doc_id"),
                    "version": doc.meta.get("version"),
                    "title": doc.meta.get("title"),
                    "doc_type": doc.meta.get("doc_type", "OTHER"),
                    "department": doc.meta.get("department", ""),
                    "process": doc.meta.get("process", ""),
                    "effective_date": doc.meta.get("effective_date", ""),
                    "is_current": bool(doc.meta.get("is_current", True)),
                    "supersedes": doc.meta.get("supersedes"),
                    "superseded_by": doc.meta.get("superseded_by"),
                    "access_roles": doc.meta.get("access_roles", []),
                    "keywords": doc.meta.get("keywords", []),
                    "summary": doc.meta.get("summary", ""),
                    "heading": heading,
                    "content": piece,
                    "source_path": doc.source_path,
                    "chunk_index": chunk_index,
                    "search_text": build_text_for_embedding(doc.meta, heading, piece),
                }
            )
    return chunks
