"""文档解析、切分、Embedding 入库与 BM25 索引初始化。

用法：
    python scripts/ingest.py
    python scripts/ingest.py --backend postgres
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings
from app.rag.bm25 import BM25Index
from app.rag.chunking import chunk_document
from app.rag.embedding import get_embedding_provider
from app.rag.parser import load_documents
from app.rag.store import resolve_path, save_chunks, save_json


def build_chunks() -> tuple[list[dict], BM25Index]:
    settings = get_settings()
    docs_dir = resolve_path(settings.data_dir) / "docs"
    docs = load_documents(docs_dir)
    chunks: list[dict] = []
    for doc in docs:
        chunks.extend(
            chunk_document(
                doc,
                max_chars=settings.chunk_size,
                overlap=settings.chunk_overlap,
            )
        )

    embedder = get_embedding_provider(
        provider=settings.embedding_provider,
        dim=settings.embedding_dim,
        model_name=settings.embedding_model,
    )
    embeddings = embedder.embed([chunk["search_text"] for chunk in chunks])
    for chunk, embedding in zip(chunks, embeddings):
        chunk["embedding"] = embedding
        chunk["embedding_dim"] = len(embedding)

    bm25 = BM25Index(chunks)
    return chunks, bm25


async def sync_postgres(chunks: list[dict], settings) -> None:
    import asyncpg

    dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    conn = await asyncpg.connect(dsn)
    try:
        await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS kb_documents (
                doc_key TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL,
                version TEXT NOT NULL,
                title TEXT NOT NULL,
                doc_type TEXT,
                department TEXT,
                process TEXT,
                effective_date TEXT,
                is_current BOOLEAN NOT NULL DEFAULT TRUE,
                supersedes TEXT,
                superseded_by TEXT,
                access_roles JSONB,
                keywords JSONB,
                summary TEXT,
                source_path TEXT
            )
            """
        )
        dim = len(chunks[0]["embedding"]) if chunks else settings.embedding_dim
        await conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS kb_chunks (
                chunk_id TEXT PRIMARY KEY,
                doc_key TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                version TEXT NOT NULL,
                chunk_index INTEGER NOT NULL,
                heading TEXT,
                content TEXT NOT NULL,
                search_text TEXT NOT NULL,
                embedding vector({dim}) NOT NULL,
                metadata JSONB
            )
            """
        )
        await conn.execute("CREATE INDEX IF NOT EXISTS idx_kb_chunks_doc_key ON kb_chunks(doc_key)")

        seen_docs: set[str] = set()
        for chunk in chunks:
            doc_key = f"{chunk['doc_id']}@{chunk['version']}"
            if doc_key not in seen_docs:
                seen_docs.add(doc_key)
                await conn.execute(
                    """
                    INSERT INTO kb_documents (
                        doc_key, doc_id, version, title, doc_type, department, process,
                        effective_date, is_current, supersedes, superseded_by,
                        access_roles, keywords, summary, source_path
                    ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12::jsonb,$13::jsonb,$14,$15)
                    ON CONFLICT (doc_key) DO UPDATE SET
                        title = EXCLUDED.title,
                        doc_type = EXCLUDED.doc_type,
                        department = EXCLUDED.department,
                        process = EXCLUDED.process,
                        effective_date = EXCLUDED.effective_date,
                        is_current = EXCLUDED.is_current,
                        supersedes = EXCLUDED.supersedes,
                        superseded_by = EXCLUDED.superseded_by,
                        access_roles = EXCLUDED.access_roles,
                        keywords = EXCLUDED.keywords,
                        summary = EXCLUDED.summary,
                        source_path = EXCLUDED.source_path
                    """,
                    doc_key,
                    chunk["doc_id"],
                    chunk["version"],
                    chunk["title"],
                    chunk["doc_type"],
                    chunk["department"],
                    chunk["process"],
                    chunk["effective_date"],
                    chunk["is_current"],
                    chunk["supersedes"],
                    chunk["superseded_by"],
                    json.dumps(chunk["access_roles"], ensure_ascii=False),
                    json.dumps(chunk["keywords"], ensure_ascii=False),
                    chunk["summary"],
                    chunk["source_path"],
                )

            metadata = {
                "title": chunk["title"],
                "doc_type": chunk["doc_type"],
                "process": chunk["process"],
                "keywords": chunk["keywords"],
                "is_current": chunk["is_current"],
            }
            embedding_text = "[" + ",".join(f"{v:.6f}" for v in chunk["embedding"]) + "]"
            await conn.execute(
                """
                INSERT INTO kb_chunks (
                    chunk_id, doc_key, doc_id, version, chunk_index, heading,
                    content, search_text, embedding, metadata
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9::text::vector,$10::jsonb)
                ON CONFLICT (chunk_id) DO UPDATE SET
                    content = EXCLUDED.content,
                    search_text = EXCLUDED.search_text,
                    embedding = EXCLUDED.embedding,
                    metadata = EXCLUDED.metadata
                """,
                chunk["chunk_id"],
                doc_key,
                chunk["doc_id"],
                chunk["version"],
                chunk["chunk_index"],
                chunk["heading"],
                chunk["content"],
                chunk["search_text"],
                embedding_text,
                json.dumps(metadata, ensure_ascii=False),
            )
    finally:
        await conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="FabCopilot 文档入库与索引初始化")
    parser.add_argument("--backend", choices=["json", "postgres"], default="json")
    args = parser.parse_args()

    settings = get_settings()
    chunks, bm25 = build_chunks()

    chunks_path = save_chunks(chunks, index_dir=settings.index_dir)
    bm25_path = save_json("bm25_stats.json", bm25.stats(), index_dir=settings.index_dir)

    doc_types = Counter(chunk["doc_type"] for chunk in chunks)
    current_docs = {f"{c['doc_id']}@{c['version']}" for c in chunks if c["is_current"]}
    all_docs = {f"{c['doc_id']}@{c['version']}" for c in chunks}
    summary = {
        "documents": len(all_docs),
        "current_documents": len(current_docs),
        "chunks": len(chunks),
        "doc_types": dict(doc_types),
        "embedding_provider": settings.embedding_provider,
        "embedding_dim": len(chunks[0]["embedding"]) if chunks else 0,
        "bm25": bm25.stats(),
    }
    save_json("index_meta.json", summary, index_dir=settings.index_dir)

    if args.backend == "postgres":
        asyncio.run(sync_postgres(chunks, settings))

    print(f"Chunks written: {chunks_path}")
    print(f"BM25 stats written: {bm25_path}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
