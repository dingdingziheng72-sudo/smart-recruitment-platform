from __future__ import annotations

import httpx

from app.config.setting import settings
from app.core.logging import logger


def _rewrite_provider() -> str:
    return (getattr(settings, "rag_rewrite_provider", None) or "ollama").strip().lower()


async def _rewrite_via_reranker_service(query: str, *, num_variants: int = 3) -> list[str]:
    base = (settings.reranker_service_url or "").strip().rstrip("/")
    if not base:
        return [query]
    url = f"{base}/rewrite"
    async with httpx.AsyncClient(timeout=httpx.Timeout(60.0)) as client:
        resp = await client.post(
            url,
            json={"query": query, "num_variants": num_variants},
        )
    if resp.status_code != 200:
        logger.warning("rewrite HTTP %s", resp.status_code)
        return [query]
    data = resp.json()
    variants = data.get("rewritten_queries") or []
    out = [query]
    for v in variants:
        s = (v or "").strip()
        if s and s not in out:
            out.append(s)
    return out[: max(1, num_variants + 1)]


async def rewrite_query(query: str, *, num_variants: int = 3) -> list[str]:
    """默认 Ollama deepseek-r1；rag_rewrite_provider=reranker 时走 my-reranker 服务。"""
    q = (query or "").strip()
    if not q:
        return [q]
    if _rewrite_provider() == "reranker":
        try:
            return await _rewrite_via_reranker_service(q, num_variants=num_variants)
        except Exception as e:
            logger.warning("reranker rewrite unavailable: %s", e)
            return [q]
    from app.rag.ollama_client import ollama_rewrite_query

    return await ollama_rewrite_query(q, num_variants=num_variants)


async def rerank_documents(
    query: str,
    candidates: list[str],
    *,
    top_n: int = 5,
) -> list[tuple[float, str]]:
    if not candidates:
        return []
    base = (settings.reranker_service_url or "").strip().rstrip("/")
    if not base:
        return [(1.0, c) for c in candidates[:top_n]]
    url = f"{base}/rerank"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90.0)) as client:
            resp = await client.post(
                url,
                json={"query": query, "candidates": candidates, "max_length": 512},
            )
        if resp.status_code != 200:
            logger.warning("rerank HTTP %s", resp.status_code)
            return [(1.0, c) for c in candidates[:top_n]]
        data = resp.json()
        ranked = data.get("ranked_results") or []
        result = [(float(r.get("score", 0)), r.get("text", "")) for r in ranked]
        return result[:top_n]
    except Exception as e:
        logger.warning("rerank unavailable: %s", e)
        return [(1.0, c) for c in candidates[:top_n]]
