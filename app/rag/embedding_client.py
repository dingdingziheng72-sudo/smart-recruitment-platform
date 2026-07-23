from __future__ import annotations

import os
from typing import Any

import httpx

from app.config.setting import settings
from app.utils.exceptions import RegisterException


def _embedding_provider() -> str:
    return (getattr(settings, "rag_embedding_provider", None) or "ollama").strip().lower()


def _dashscope_api_key() -> str:
    key = (os.getenv("DASHSCOPE_API_KEY") or settings.dashscope_api_key or "").strip()
    if not key:
        raise RegisterException(message="未配置 DASHSCOPE_API_KEY，无法生成向量")
    return key


async def _embed_texts_dashscope(texts: list[str]) -> list[list[float]]:
    base = (settings.dashscope_base_url or "").strip().rstrip("/")
    model = (settings.dashscope_embedding_model or "text-embedding-v3").strip()
    url = f"{base}/embeddings"
    headers = {
        "Authorization": f"Bearer {_dashscope_api_key()}",
        "Content-Type": "application/json",
    }
    batch_size = 10
    all_vectors: list[list[float]] = []
    async with httpx.AsyncClient(timeout=httpx.Timeout(60.0)) as client:
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            payload: dict[str, Any] = {
                "model": model,
                "input": batch,
                "encoding_format": "float",
            }
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code != 200:
                raise RegisterException(
                    message=f"Embedding 失败（HTTP {resp.status_code}）",
                )
            data = resp.json()
            items = sorted(data.get("data") or [], key=lambda x: x.get("index", 0))
            for item in items:
                all_vectors.append(item.get("embedding") or [])
    if len(all_vectors) != len(texts):
        raise RegisterException(message="Embedding 返回数量与输入不一致")
    return all_vectors


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """默认使用本地 Ollama bge-m3；rag_embedding_provider=dashscope 时走百炼。"""
    if not texts:
        return []
    if _embedding_provider() == "dashscope":
        return await _embed_texts_dashscope(texts)
    from app.rag.ollama_client import ollama_embed_texts

    return await ollama_embed_texts(texts)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)
