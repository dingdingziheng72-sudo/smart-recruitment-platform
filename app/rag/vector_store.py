"""企业 RAG 索引入口（LangChain 实现，见 langchain_rag.py）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.rag import langchain_rag


async def build_index(knowledge_dir: Path) -> dict[str, Any]:
    manifest = await langchain_rag.build_index(knowledge_dir)
    return {
        "version": 3,
        "vector_store": "milvus",
        "rag_framework": langchain_rag.RAG_FRAMEWORK,
        "built_from": manifest.get("built_from") or [],
        "chunk_count": manifest.get("chunk_count", 0),
        "chunks": [{"id": i} for i in range(int(manifest.get("chunk_count") or 0))],
    }


def load_index(knowledge_dir: Path) -> dict[str, Any] | None:
    return langchain_rag.load_index_summary(knowledge_dir)


async def ensure_index(knowledge_dir: Path, *, force: bool = False) -> dict[str, Any]:
    return await langchain_rag.ensure_index(knowledge_dir, force=force)
