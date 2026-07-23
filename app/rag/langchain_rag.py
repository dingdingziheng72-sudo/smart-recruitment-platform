"""企业 RAG：LangChain 编排（Ollama 向量/改写 + Milvus + DashScope 生成）。"""

from __future__ import annotations

import asyncio
import os
import warnings
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_milvus import Milvus
from langchain_ollama import OllamaEmbeddings
from langchain_openai import ChatOpenAI

from app.agents.llm_client import sse_event
from app.config.setting import settings
from app.core.logging import logger
from app.rag import milvus_store
from app.rag.chunker import chunk_text
from app.rag.document_loader import load_knowledge_docx_files
from app.rag.reranker_client import rerank_documents, rewrite_query
from app.utils.exceptions import RegisterException

try:
    from pymilvus.decorators import PyMilvusDeprecationWarning
except ImportError:
    PyMilvusDeprecationWarning = None  # type: ignore[misc, assignment]

# langchain-milvus 仍走 Collection ORM；PyMilvus 3.1 将移除，上游未迁移前仅抑制告警
if PyMilvusDeprecationWarning is not None:
    warnings.filterwarnings("ignore", category=PyMilvusDeprecationWarning)

RAG_FRAMEWORK = "langchain"

_RAG_SYSTEM_TEMPLATE = """你是企业 HR 政策智能助手，仅根据「参考资料」回答关于公司考核制度、绩效流程等问题。

要求：
1. 只使用参考资料中的事实，不要编造制度条款；资料未提及则说明「知识库中未找到相关规定」。
2. 回答用简体中文，条理清晰，可引用章节名称。
3. 若问题与考核制度无关，礼貌说明本助手仅解答企业制度知识库范围内的问题。
4. 结尾简要列出依据的章节（如有）。

参考资料：
{context}
"""

_vector_store: Milvus | None = None


def _milvus_connection_args() -> dict[str, str]:
    args: dict[str, str] = {
        "uri": (settings.milvus_uri or "http://127.0.0.1:19530").strip(),
    }
    token = (settings.milvus_token or "").strip()
    if token:
        args["token"] = token
    return args


def _ensure_milvus_orm_connection(connection_args: dict[str, str]) -> None:
    """LangChain Milvus 内部用 ORM Collection，需与 MilvusClient 同 alias 注册连接。"""
    from pymilvus import MilvusClient, connections
    from pymilvus.exceptions import ConnectionNotExistException

    client = MilvusClient(**connection_args)
    alias = client._using
    try:
        connections._fetch_handler(alias)
    except ConnectionNotExistException:
        connections.connect(alias=alias, **connection_args)


def _knowledge_set() -> str:
    return (settings.milvus_knowledge_set or "default").strip()


def _milvus_filter_expr() -> str:
    ks = _knowledge_set().replace('"', '\\"')
    return f'knowledge_set == "{ks}"'


def _get_embeddings() -> OllamaEmbeddings:
    return OllamaEmbeddings(
        base_url=settings.ollama_base_url.rstrip("/"),
        model=settings.ollama_embedding_model or "bge-m3",
    )


def _get_chat_llm() -> ChatOpenAI:
    api_key = (os.getenv("DASHSCOPE_API_KEY") or settings.dashscope_api_key or "").strip()
    if not api_key:
        raise RegisterException(message="未配置 DASHSCOPE_API_KEY，无法生成回答")
    return ChatOpenAI(
        model=settings.dashscope_model or "qwen-plus",
        openai_api_key=api_key,
        openai_api_base=(settings.dashscope_base_url or "").strip().rstrip("/"),
        temperature=0.3,
        streaming=True,
    )


def _chunks_to_documents(chunks: list[dict]) -> list[Document]:
    ks = _knowledge_set()
    docs: list[Document] = []
    for i, ch in enumerate(chunks):
        section = ch.get("section") or ""
        text = ch.get("text") or ""
        page = f"【{section}】\n{text}" if section else text
        source = ch.get("source") or ""
        docs.append(
            Document(
                page_content=page,
                metadata={
                    "source": source,
                    "section": section,
                    "knowledge_set": ks,
                    "chunk_key": f"{ks}_{source}_{i}",
                },
            )
        )
    return docs


def _doc_hit_key(doc: Document) -> str:
    meta = doc.metadata or {}
    return str(meta.get("chunk_key") or meta.get("source", "") + doc.page_content[:80])


def _invalidate_vector_store() -> None:
    global _vector_store
    _vector_store = None


def _create_milvus_store(*, drop_old: bool = False) -> Milvus:
    conn = _milvus_connection_args()
    _ensure_milvus_orm_connection(conn)
    return Milvus(
        embedding_function=_get_embeddings(),
        collection_name=(settings.milvus_collection or "boss_company_rag").strip(),
        connection_args=conn,
        index_params={"metric_type": "COSINE"},
        text_field="text",
        auto_id=True,
        enable_dynamic_field=True,
        drop_old=drop_old,
    )


def get_vector_store(*, force_new: bool = False) -> Milvus:
    global _vector_store
    if _vector_store is not None and not force_new:
        return _vector_store
    _vector_store = _create_milvus_store()
    return _vector_store


async def build_index(knowledge_dir: Path) -> dict[str, Any]:
    """LangChain：加载 docx → 切片 → OllamaEmbeddings → Milvus.from_documents。"""
    docs_files = load_knowledge_docx_files(knowledge_dir)
    all_chunks: list[dict] = []
    for filename, text in docs_files:
        all_chunks.extend(chunk_text(text, source=filename))
    built_from = [d[0] for d in docs_files]
    lc_docs = _chunks_to_documents(all_chunks)

    client = milvus_store._get_client()  # noqa: SLF001 — 复用 Milvus 连接
    name = (settings.milvus_collection or "boss_company_rag").strip()

    def _drop_collection():
        if client.has_collection(name):
            client.drop_collection(name)

    await milvus_store._async_call(_drop_collection)
    _invalidate_vector_store()

    if not lc_docs:
        manifest = {
            "vector_store": "milvus",
            "rag_framework": RAG_FRAMEWORK,
            "built_from": built_from,
            "chunk_count": 0,
        }
        milvus_store._save_manifest(knowledge_dir, manifest)
        return manifest

    embeddings = _get_embeddings()
    conn = _milvus_connection_args()

    def _build_vs():
        _ensure_milvus_orm_connection(conn)
        return Milvus.from_documents(
            lc_docs,
            embedding=embeddings,
            collection_name=name,
            connection_args=conn,
            index_params={"metric_type": "COSINE"},
            text_field="text",
            auto_id=True,
            enable_dynamic_field=True,
            drop_old=False,
        )

    vs = await asyncio.to_thread(_build_vs)
    global _vector_store
    _vector_store = vs

    dim = len(await asyncio.to_thread(embeddings.embed_query, "dimension_probe"))
    embed_tag = (
        f"{settings.rag_embedding_provider}:{settings.ollama_embedding_model}"
        if (settings.rag_embedding_provider or "").lower() == "ollama"
        else f"dashscope:{settings.dashscope_embedding_model}"
    )
    manifest = {
        "vector_store": "milvus",
        "rag_framework": RAG_FRAMEWORK,
        "built_from": built_from,
        "chunk_count": len(lc_docs),
        "embedding_dim": dim,
        "embedding_provider": embed_tag,
        "collection": settings.milvus_collection,
        "knowledge_set": _knowledge_set(),
    }
    milvus_store._save_manifest(knowledge_dir, manifest)
    logger.info("LangChain RAG index built: %s chunks", len(lc_docs))
    return manifest


def load_index_summary(knowledge_dir: Path) -> dict[str, Any] | None:
    manifest = milvus_store.load_manifest(knowledge_dir)
    if not manifest:
        return None
    return {
        "version": 3,
        "vector_store": "milvus",
        "rag_framework": manifest.get("rag_framework", RAG_FRAMEWORK),
        "built_from": manifest.get("built_from") or [],
        "chunk_count": int(manifest.get("chunk_count") or 0),
        "chunks": [{"id": i} for i in range(int(manifest.get("chunk_count") or 0))],
    }


async def ensure_index(knowledge_dir: Path, *, force: bool = False) -> dict[str, Any]:
    if not force and not milvus_store.needs_rebuild(knowledge_dir):
        existing = load_index_summary(knowledge_dir)
        if existing and existing.get("chunk_count"):
            get_vector_store()
            return existing
    return await build_index(knowledge_dir)


async def _similarity_search(query: str, top_k: int) -> list[tuple[Document, float]]:
    vs = get_vector_store()

    def _search():
        try:
            return vs.similarity_search_with_score(
                query,
                k=top_k,
                expr=_milvus_filter_expr(),
            )
        except TypeError:
            return vs.similarity_search_with_score(query, k=top_k)

    return await asyncio.to_thread(_search)


async def retrieve_context(query: str) -> tuple[str, list[dict], list[str]]:
    variants = await rewrite_query(query, num_variants=settings.rag_rewrite_variants)
    logger.info("LangChain RAG rewrite variants: %s", variants)

    merged: dict[str, tuple[Document, float]] = {}
    for q in variants:
        pairs = await _similarity_search(q, settings.rag_retrieve_top_k)
        for doc, score in pairs:
            key = _doc_hit_key(doc)
            if key not in merged or score > merged[key][1]:
                merged[key] = (doc, score)

    if not merged:
        return "", [], variants

    candidates = []
    hit_list = list(merged.values())
    for doc, _sc in hit_list:
        meta = doc.metadata or {}
        candidates.append(
            f"【{meta.get('section', '')} | {meta.get('source', '')}】\n{doc.page_content}"
        )

    ranked = await rerank_documents(query, candidates, top_n=settings.rag_rerank_top_n)
    context_parts: list[str] = []
    sources: list[dict] = []
    for score, text in ranked:
        context_parts.append(text)
        sources.append({"score": round(score, 4), "excerpt": text[:200]})

    context = "\n\n---\n\n".join(context_parts)
    return context, sources, variants


def _to_langchain_messages(messages: list[dict[str, str]]) -> list:
    lc_msgs = []
    for m in messages:
        role = m.get("role")
        content = (m.get("content") or "").strip()
        if not content:
            continue
        if role == "user":
            lc_msgs.append(HumanMessage(content=content))
        elif role == "assistant":
            lc_msgs.append(AIMessage(content=content))
    return lc_msgs


async def stream_answer(
    *,
    context: str,
    dialog_messages: list[dict[str, str]],
) -> AsyncIterator[str]:
    """LangChain 流式生成（DashScope OpenAI 兼容接口）。"""
    llm = _get_chat_llm()
    system_text = _RAG_SYSTEM_TEMPLATE.format(
        context=context or "（未检索到相关内容）"
    )
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", system_text),
            MessagesPlaceholder("history"),
            ("human", "{input}"),
        ]
    )
    history = _to_langchain_messages(dialog_messages[:-1]) if len(dialog_messages) > 1 else []
    last_user = dialog_messages[-1]["content"] if dialog_messages else ""
    chain = prompt | llm

    async for chunk in chain.astream({"history": history, "input": last_user}):
        text = ""
        if hasattr(chunk, "content"):
            raw = chunk.content
            text = raw if isinstance(raw, str) else str(raw or "")
        elif isinstance(chunk, str):
            text = chunk
        if text:
            yield text


async def stream_rag_chat(
    *,
    query: str,
    dialog_messages: list[dict[str, str]],
    company_id: int,
) -> AsyncIterator[str]:
    """完整 RAG SSE 流（meta + delta + DONE）。"""
    try:
        context, sources, rewritten = await retrieve_context(query)
        yield sse_event({
            "meta": {
                "agent": "制度知识库助手",
                "companyId": company_id,
                "rewrittenQueries": rewritten,
                "sources": sources,
                "ragFramework": RAG_FRAMEWORK,
            },
        })
        async for delta in stream_answer(context=context, dialog_messages=dialog_messages):
            yield sse_event({"delta": delta})
    except RegisterException as e:
        yield sse_event({"error": e.message})
    except Exception as e:
        logger.exception("LangChain RAG stream error: %s", e)
        yield sse_event({"error": "知识库问答失败，请稍后重试"})
    finally:
        yield sse_event("[DONE]")
