"""企业 RAG：本地 Ollama 向量（bge-m3）与问题改写（deepseek-r1）。"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import httpx

from app.config.setting import settings
from app.core.logging import logger
from app.core.ollama_http import format_ollama_error, ollama_async_client
from app.utils.exceptions import RegisterException


def _strip_think(text: str) -> str:
    """去掉 deepseek-r1 等模型的思考链，只保留最终可见回答。"""
    if not text:
        return ""
    t = text
    think_close = "</" + "think" + ">"
    redacted_close = "</" + "redacted_reasoning" + ">"
    redacted_open = "<" + "redacted_reasoning" + ">"
    if think_close in t:
        t = t.split(think_close, 1)[-1]
    if redacted_close in t:
        t = t.split(redacted_close, 1)[-1]
    if redacted_open in t:
        t = t.split(redacted_open, 1)[0]
    return t.strip()


def _ollama_timeout() -> httpx.Timeout:
    sec = float(getattr(settings, "ollama_rag_timeout_seconds", 180) or 180)
    return httpx.Timeout(connect=15.0, read=sec, write=60.0, pool=10.0)


async def _list_model_names(client: httpx.AsyncClient, base: str) -> list[str]:
    r = await client.get(f"{base}/api/tags", timeout=15.0)
    r.raise_for_status()
    models = r.json().get("models") or []
    return [str(m["name"]) for m in models if isinstance(m, dict) and m.get("name")]


def _resolve_model(requested: str, available: list[str]) -> str:
    if not available:
        return requested
    if requested in available:
        return requested
    base = requested.split(":")[0]
    for name in available:
        if name == base or name.startswith(f"{base}:"):
            return name
    return requested


async def ollama_embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    base = settings.ollama_base_url.rstrip("/")
    requested = (settings.ollama_embedding_model or "bge-m3").strip()
    sem = asyncio.Semaphore(4)

    async def _one(client: httpx.AsyncClient, model: str, text: str) -> list[float]:
        async with sem:
            r = await client.post(
                f"{base}/api/embeddings",
                json={"model": model, "prompt": text},
            )
            if r.status_code != 200:
                raise RegisterException(
                    message=f"Ollama Embedding 失败（HTTP {r.status_code}）: {(r.text or '')[:200]}",
                )
            data = r.json()
            if data.get("error"):
                raise RegisterException(message=f"Ollama Embedding 错误: {data['error']}")
            emb = data.get("embedding")
            if not emb:
                raise RegisterException(message="Ollama Embedding 返回为空")
            return emb

    async with ollama_async_client(timeout=_ollama_timeout()) as client:
        try:
            available = await _list_model_names(client, base)
        except Exception as e:
            raise RegisterException(message=format_ollama_error(e, base)) from e
        model = _resolve_model(requested, available)
        logger.info("Ollama embed model=%s count=%s", model, len(texts))
        tasks = [_one(client, model, t) for t in texts]
        return await asyncio.gather(*tasks)


def _parse_rewrite_json(content: str) -> list[str]:
    text = _strip_think(content)
    if not text:
        return []
    try:
        data = json.loads(text)
        if isinstance(data, list):
            return [str(x).strip() for x in data if str(x).strip()]
    except json.JSONDecodeError:
        pass
    m = re.search(r"\[[\s\S]*\]", text)
    if m:
        try:
            data = json.loads(m.group())
            if isinstance(data, list):
                return [str(x).strip() for x in data if str(x).strip()]
        except json.JSONDecodeError:
            pass
    lines = [ln.strip().strip('"').strip("'") for ln in text.splitlines() if ln.strip()]
    return [ln for ln in lines if ln and not ln.startswith("{")]


async def ollama_rewrite_query(query: str, *, num_variants: int = 3) -> list[str]:
    q = (query or "").strip()
    if not q:
        return [q]
    base = settings.ollama_base_url.rstrip("/")
    requested = (settings.ollama_rewrite_model or "deepseek-r1:8b").strip()
    system = (
        "你是企业制度文档检索助手。将用户问题改写为多个语义相近的中文检索问句。"
        "只输出 JSON 数组，例如 [\"问句1\",\"问句2\"]，不要 markdown、不要解释。"
    )
    user = f"原问题：{q}\n请生成 {num_variants} 个改写问句。"

    async with ollama_async_client(timeout=_ollama_timeout()) as client:
        try:
            available = await _list_model_names(client, base)
        except Exception as e:
            logger.warning("Ollama rewrite unavailable: %s", format_ollama_error(e, base))
            return [q]
        model = _resolve_model(requested, available)
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
        }
        logger.info("Ollama rewrite model=%s", model)
        try:
            r = await client.post(f"{base}/api/chat", json=payload)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            logger.warning("Ollama rewrite failed: %s", e)
            return [q]
        if data.get("error"):
            logger.warning("Ollama rewrite error: %s", data["error"])
            return [q]
        msg = data.get("message") or {}
        content = (msg.get("content") or "").strip()
        variants = _parse_rewrite_json(content)
        out = [q]
        for v in variants:
            if v and v not in out:
                out.append(v)
        return out[: max(1, num_variants + 1)]
