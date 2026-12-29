"""文档解析：Markdown（JSON front matter）、PDF、DOCX。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class ParsedDocument:
    source_path: str
    meta: dict[str, Any]
    body: str

    @property
    def document_key(self) -> str:
        return f"{self.meta.get('doc_id', 'UNKNOWN')}@{self.meta.get('version', '0')}"


def _parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    if lines[0].strip() != "---":
        return {}, text
    end_index = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_index = idx
            break
    if end_index is None:
        return {}, text
    raw_meta = "\n".join(lines[1:end_index]).strip()
    body = "\n".join(lines[end_index + 1 :]).lstrip("\n")
    if not raw_meta:
        return {}, body
    try:
        meta = json.loads(raw_meta)
    except json.JSONDecodeError:
        meta = {}
        for line in raw_meta.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                meta[key.strip()] = value.strip().strip('"').strip("'")
    return meta, body


def parse_markdown(path: Path) -> ParsedDocument:
    text = path.read_text(encoding="utf-8")
    meta, body = _parse_front_matter(text)
    meta.setdefault("doc_id", path.stem)
    meta.setdefault("version", "1.0")
    meta.setdefault("title", path.stem)
    meta.setdefault("is_current", True)
    meta.setdefault("access_roles", ["operator", "quality_engineer", "quality_manager", "admin"])
    return ParsedDocument(source_path=str(path), meta=meta, body=body)


def parse_pdf(path: Path) -> ParsedDocument:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - 依赖可选
        raise RuntimeError("解析 PDF 需要安装 pypdf") from exc
    reader = PdfReader(str(path))
    body = "\n\n".join((page.extract_text() or "") for page in reader.pages)
    meta = {
        "doc_id": path.stem,
        "version": "1.0",
        "title": path.stem,
        "is_current": True,
        "access_roles": ["operator", "quality_engineer", "quality_manager", "admin"],
    }
    return ParsedDocument(source_path=str(path), meta=meta, body=body)


def parse_docx(path: Path) -> ParsedDocument:
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover - 依赖可选
        raise RuntimeError("解析 DOCX 需要安装 python-docx") from exc
    document = Document(str(path))
    parts: list[str] = []
    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            parts.append(paragraph.text.strip())
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    meta = {
        "doc_id": path.stem,
        "version": "1.0",
        "title": path.stem,
        "is_current": True,
        "access_roles": ["operator", "quality_engineer", "quality_manager", "admin"],
    }
    return ParsedDocument(source_path=str(path), meta=meta, body="\n\n".join(parts))


def parse_document(path: Path) -> ParsedDocument:
    suffix = path.suffix.lower()
    if suffix in {".md", ".markdown", ".txt"}:
        return parse_markdown(path)
    if suffix == ".pdf":
        return parse_pdf(path)
    if suffix == ".docx":
        return parse_docx(path)
    raise ValueError(f"不支持的文档格式: {path.suffix}")


def load_documents(docs_dir: Path) -> list[ParsedDocument]:
    paths = sorted(
        p
        for p in docs_dir.iterdir()
        if p.is_file() and p.suffix.lower() in {".md", ".markdown", ".txt", ".pdf", ".docx"}
    )
    return [parse_document(p) for p in paths]
