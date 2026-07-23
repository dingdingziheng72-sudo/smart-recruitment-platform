from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from app.config.setting import settings
from app.rag import langchain_rag, milvus_store
from app.rag.langchain_rag import RAG_FRAMEWORK
from app.rag.vector_store import ensure_index
from app.schemas.company_rag import CompanyRagChatRequest
from app.service.company_team_service import CompanyTeamContext
from app.utils.exceptions import RegisterException


def _knowledge_dir() -> Path:
    root = Path(__file__).resolve().parents[2]
    rel = (settings.rag_knowledge_dir or "data/knowledge").strip()
    p = Path(rel)
    return p if p.is_absolute() else root / p


def _last_user_message(body: CompanyRagChatRequest) -> str:
    for m in reversed(body.messages or []):
        if m.role == "user":
            return m.content.strip()
    return ""


async def stream_company_rag_chat(
    ctx: CompanyTeamContext,
    body: CompanyRagChatRequest,
) -> AsyncIterator[str]:
    msgs = body.messages or []
    if not msgs:
        raise RegisterException(message="请至少发送一条消息")

    query = _last_user_message(body)
    if not query:
        raise RegisterException(message="请输入问题")

    knowledge_dir = _knowledge_dir()
    await ensure_index(knowledge_dir)
    stats = await milvus_store.get_index_stats(knowledge_dir)
    if not stats.get("chunkCount"):
        raise RegisterException(
            message="知识库为空，请将 Word 文档放入 data/knowledge 后调用重建索引接口",
        )

    dialog = [{"role": m.role, "content": m.content.strip()} for m in msgs]
    async for event in langchain_rag.stream_rag_chat(
        query=query,
        dialog_messages=dialog,
        company_id=ctx.company.id,
    ):
        yield event


async def rebuild_knowledge_index() -> dict[str, Any]:
    knowledge_dir = _knowledge_dir()
    if not await milvus_store.ping_milvus():
        raise RegisterException(
            message="无法连接 Milvus，请确认 Docker 中 Milvus 已启动（默认 19530 端口）",
        )
    index = await ensure_index(knowledge_dir, force=True)
    stats = await milvus_store.get_index_stats(knowledge_dir)
    return {
        "chunkCount": stats.get("chunkCount") or index.get("chunk_count", 0),
        "documents": index.get("built_from") or [],
        "vectorStore": "milvus",
        "ragFramework": RAG_FRAMEWORK,
        "milvusUri": settings.milvus_uri,
        "collection": settings.milvus_collection,
    }


async def rag_status() -> dict[str, Any]:
    knowledge_dir = _knowledge_dir()
    docx_files = [p.name for p in knowledge_dir.glob("*.docx")] if knowledge_dir.is_dir() else []
    milvus_ok = await milvus_store.ping_milvus()
    stats = await milvus_store.get_index_stats(knowledge_dir) if milvus_ok else {}
    chunk_count = stats.get("chunkCount", 0)
    manifest = stats.get("manifest") or {}
    return {
        "knowledgeDir": str(knowledge_dir),
        "documents": docx_files,
        "vectorStore": "milvus",
        "ragFramework": manifest.get("rag_framework", RAG_FRAMEWORK),
        "milvusUri": settings.milvus_uri,
        "milvusConnected": milvus_ok,
        "collection": settings.milvus_collection,
        "indexed": bool(chunk_count),
        "chunkCount": chunk_count,
        "rerankerUrl": settings.reranker_service_url,
        "embeddingProvider": settings.rag_embedding_provider,
        "ollamaEmbeddingModel": settings.ollama_embedding_model,
        "rewriteProvider": settings.rag_rewrite_provider,
        "ollamaRewriteModel": settings.ollama_rewrite_model,
        "ollamaBaseUrl": settings.ollama_base_url,
    }
