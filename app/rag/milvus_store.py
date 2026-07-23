"""Milvus 向量存储（企业 RAG 知识库）。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from pymilvus import MilvusClient

from app.config.setting import settings
from app.core.logging import logger
from app.utils.exceptions import RegisterException

_manifest_name = "rag_manifest.json"


def _manifest_path(knowledge_dir: Path) -> Path:
    return knowledge_dir / _manifest_name


def _run_sync(fn, *args, **kwargs):
    return fn(*args, **kwargs)


async def _async_call(fn, *args, **kwargs):
    return await asyncio.to_thread(_run_sync, fn, *args, **kwargs)


def _get_client() -> MilvusClient:
    uri = (settings.milvus_uri or "http://127.0.0.1:19530").strip()
    token = (settings.milvus_token or "").strip() or None
    return MilvusClient(uri=uri, token=token)


def _collection_name() -> str:
    return (settings.milvus_collection or "boss_company_rag").strip()


def _knowledge_set() -> str:
    return (settings.milvus_knowledge_set or "default").strip()


def load_manifest(knowledge_dir: Path) -> dict[str, Any] | None:
    fp = _manifest_path(knowledge_dir)
    if not fp.is_file():
        return None
    try:
        return json.loads(fp.read_text(encoding="utf-8"))
    except Exception:
        return None


def _save_manifest(knowledge_dir: Path, payload: dict[str, Any]) -> None:
    knowledge_dir.mkdir(parents=True, exist_ok=True)
    _manifest_path(knowledge_dir).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _doc_files_set(knowledge_dir: Path) -> set[str]:
    if not knowledge_dir.is_dir():
        return set()
    return {p.name for p in knowledge_dir.glob("*.docx")}


def needs_rebuild(knowledge_dir: Path) -> bool:
    manifest = load_manifest(knowledge_dir)
    if not manifest:
        return True
    docs = _doc_files_set(knowledge_dir)
    built = set(manifest.get("built_from") or [])
    if not docs:
        return False
    from app.config.setting import settings

    embed_tag = (
        f"{settings.rag_embedding_provider}:{settings.ollama_embedding_model}"
        if (settings.rag_embedding_provider or "").lower() == "ollama"
        else f"dashscope:{settings.dashscope_embedding_model}"
    )
    if manifest.get("embedding_provider") != embed_tag:
        return True
    if manifest.get("rag_framework") != "langchain":
        return True
    return docs != built or not manifest.get("chunk_count")


def _ensure_collection_sync(client: MilvusClient, dim: int) -> None:
    name = _collection_name()
    if client.has_collection(name):
        desc = client.describe_collection(name)
        existing_dim = None
        for field in desc.get("fields") or []:
            if field.get("name") == "vector":
                params = field.get("params") or {}
                existing_dim = int(params.get("dim") or 0)
                break
        if existing_dim and existing_dim != dim:
            logger.warning(
                "Milvus 集合 %s 维度 %s != %s，将 drop 后重建",
                name,
                existing_dim,
                dim,
            )
            client.drop_collection(name)
        else:
            return
    client.create_collection(
        collection_name=name,
        dimension=dim,
        metric_type="COSINE",
        auto_id=True,
        enable_dynamic_field=True,
    )
    logger.info("Milvus 集合已创建: %s dim=%s", name, dim)


def _drop_knowledge_set_sync(client: MilvusClient) -> None:
    name = _collection_name()
    ks = _knowledge_set()
    if not client.has_collection(name):
        return
    try:
        client.delete(collection_name=name, filter=f'knowledge_set == "{ks}"')
    except Exception as e:
        logger.warning("Milvus delete by filter failed, drop collection: %s", e)
        client.drop_collection(name)


def _insert_chunks_sync(
    client: MilvusClient,
    chunks: list[dict],
    vectors: list[list[float]],
) -> int:
    name = _collection_name()
    ks = _knowledge_set()
    rows = []
    for i, (ch, vec) in enumerate(zip(chunks, vectors)):
        text = (ch.get("text") or "")[:6000]
        section = (ch.get("section") or "")[:512]
        source = (ch.get("source") or "")[:256]
        rows.append(
            {
                "vector": vec,
                "knowledge_set": ks,
                "chunk_key": f"{ks}_{source}_{i}",
                "source": source,
                "section": section,
                "text": text,
            }
        )
    batch = 50
    total = 0
    for start in range(0, len(rows), batch):
        part = rows[start : start + batch]
        client.insert(collection_name=name, data=part)
        total += len(part)
    return total


def _search_sync(client: MilvusClient, query_vector: list[float], top_k: int) -> list[dict]:
    name = _collection_name()
    ks = _knowledge_set()
    if not client.has_collection(name):
        return []
    results = client.search(
        collection_name=name,
        data=[query_vector],
        filter=f'knowledge_set == "{ks}"',
        limit=top_k,
        output_fields=["chunk_key", "source", "section", "text"],
    )
    hits: list[dict] = []
    for group in results or []:
        for item in group:
            entity = item.get("entity") or {}
            distance = float(item.get("distance", 1.0))
            # COSINE 距离越小越相似
            score = max(0.0, 1.0 - distance)
            hits.append(
                {
                    "id": entity.get("chunk_key") or str(item.get("id")),
                    "source": entity.get("source") or "",
                    "section": entity.get("section") or "",
                    "text": entity.get("text") or "",
                    "retrieve_score": score,
                }
            )
    return hits


def _count_sync(client: MilvusClient) -> int:
    name = _collection_name()
    ks = _knowledge_set()
    if not client.has_collection(name):
        return 0
    try:
        res = client.query(
            collection_name=name,
            filter=f'knowledge_set == "{ks}"',
            output_fields=["chunk_key"],
            limit=16384,
        )
        return len(res or [])
    except Exception:
        return 0


async def upsert_knowledge_index(
    knowledge_dir: Path,
    chunks: list[dict],
    vectors: list[list[float]],
    *,
    built_from: list[str],
) -> dict[str, Any]:
    if not chunks:
        _save_manifest(
            knowledge_dir,
            {
                "vector_store": "milvus",
                "rag_framework": "langchain",
                "built_from": built_from,
                "chunk_count": 0,
            },
        )
        return {"chunk_count": 0, "built_from": built_from}

    dim = len(vectors[0])
    client = _get_client()
    await _async_call(_drop_knowledge_set_sync, client)
    await _async_call(_ensure_collection_sync, client, dim)
    inserted = await _async_call(_insert_chunks_sync, client, chunks, vectors)
    from app.config.setting import settings

    embed_tag = (
        f"{settings.rag_embedding_provider}:{settings.ollama_embedding_model}"
        if (settings.rag_embedding_provider or "").lower() == "ollama"
        else f"dashscope:{settings.dashscope_embedding_model}"
    )
    manifest = {
        "vector_store": "milvus",
        "built_from": built_from,
        "chunk_count": inserted,
        "embedding_dim": dim,
        "embedding_provider": embed_tag,
        "collection": _collection_name(),
        "knowledge_set": _knowledge_set(),
    }
    _save_manifest(knowledge_dir, manifest)
    return manifest


async def search_vectors(query_vector: list[float], *, top_k: int = 15) -> list[dict]:
    client = _get_client()
    try:
        return await _async_call(_search_sync, client, query_vector, top_k)
    except Exception as e:
        logger.exception("Milvus search failed: %s", e)
        raise RegisterException(message=f"Milvus 检索失败：{e}") from e


async def get_index_stats(knowledge_dir: Path) -> dict[str, Any]:
    client = _get_client()
    manifest = load_manifest(knowledge_dir) or {}
    try:
        count = await _async_call(_count_sync, client)
    except Exception as e:
        logger.warning("Milvus stats: %s", e)
        count = int(manifest.get("chunk_count") or 0)
    return {
        "vectorStore": "milvus",
        "milvusUri": settings.milvus_uri,
        "collection": _collection_name(),
        "knowledgeSet": _knowledge_set(),
        "chunkCount": count or manifest.get("chunk_count", 0),
        "manifest": manifest,
    }


async def ping_milvus() -> bool:
    try:
        client = _get_client()
        await _async_call(client.list_collections)
        return True
    except Exception as e:
        logger.warning("Milvus ping failed: %s", e)
        return False
