import json
import os
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.config.setting import settings
from app.core.logging import logger
from app.utils.exceptions import RegisterException


def dashscope_config() -> tuple[str, str, str]:
    api_key = (os.getenv("DASHSCOPE_API_KEY") or settings.dashscope_api_key or "").strip()
    base_url = (settings.dashscope_base_url or "").strip().rstrip("/")
    model = (settings.dashscope_model or "qwen-plus").strip()
    if not api_key:
        raise RegisterException(
            message="未配置 DASHSCOPE_API_KEY，请在服务端 .env 中设置后重启后端",
        )
    if not base_url:
        raise RegisterException(message="未配置 DashScope base_url")
    return api_key, base_url, model


def sse_event(payload: dict[str, Any] | str) -> str:
    if isinstance(payload, str):
        body = payload
    else:
        body = json.dumps(payload, ensure_ascii=False)
    return f"data: {body}\n\n"


async def _read_upstream_error(resp: httpx.Response) -> str:
    detail = ""
    try:
        raw = await resp.aread()
        err_body = json.loads(raw.decode("utf-8", errors="replace"))
        detail = (
            err_body.get("error", {}).get("message")
            or err_body.get("message")
            or str(err_body)[:200]
        )
    except Exception:
        detail = (resp.text or "")[:200]
    return detail or f"AI 服务错误（HTTP {resp.status_code}）"


def _parse_upstream_sse_line(line: str) -> tuple[str | None, bool]:
    if not line or not line.startswith("data:"):
        return None, False
    data = line[5:].strip()
    if data == "[DONE]":
        return None, True
    try:
        obj = json.loads(data)
    except json.JSONDecodeError:
        return None, False
    if obj.get("error"):
        err = obj["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise RegisterException(message=msg or "AI 服务错误")
    choices = obj.get("choices") or []
    if not choices:
        return None, False
    choice = choices[0] or {}
    if choice.get("finish_reason") == "stop":
        return None, True
    delta = choice.get("delta") or {}
    content = delta.get("content")
    if content:
        return str(content), False
    return None, False


async def chat_completion_text(
    *,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.2,
) -> str:
    """非流式短回复（意图分类等）。"""
    api_key, base_url, model = dashscope_config()
    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(30.0)) as client:
        resp = await client.post(url, headers=headers, json=payload)
    if resp.status_code != 200:
        raise RegisterException(message=await _read_upstream_error(resp))
    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        return ""
    return (choices[0].get("message") or {}).get("content") or ""


async def stream_chat_completion(
    *,
    messages: list[dict[str, str]],
    temperature: float = 0.7,
) -> AsyncIterator[str]:
    """流式输出文本增量。"""
    api_key, base_url, model = dashscope_config()
    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": True,
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0)) as client:
        async with client.stream("POST", url, headers=headers, json=payload) as resp:
            if resp.status_code != 200:
                raise RegisterException(message=await _read_upstream_error(resp))
            async for line in resp.aiter_lines():
                delta, done = _parse_upstream_sse_line(line)
                if delta:
                    yield delta
                if done:
                    break
