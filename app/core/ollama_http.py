"""Ollama HTTP 客户端：直连本机，不走系统 HTTP 代理（避免 Clash 等对 11434 返回 502）。"""

from __future__ import annotations

import httpx


def ollama_async_client(**kwargs) -> httpx.AsyncClient:
    """访问 127.0.0.1:11434 时必须 trust_env=False，否则易被系统代理劫持。"""
    return httpx.AsyncClient(trust_env=False, **kwargs)


def format_ollama_error(exc: Exception, base_url: str) -> str:
    base = (base_url or "").strip() or "http://127.0.0.1:11434"
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code == 502:
            return (
                f"访问 Ollama 返回 502，多为系统代理（Clash/VPN）劫持了 {base}。"
                "请关闭代理对本地端口的转发，或在本机执行 ollama serve 后重试。"
            )
        return f"Ollama HTTP {code}（{base}）: {(exc.response.text or '')[:120]}"
    if isinstance(exc, httpx.ConnectError):
        return (
            f"无法连接 Ollama（{base}）。请在终端执行：ollama serve；"
            f"并确认已 pull 模型（bge-m3、deepseek-r1 等）。原始错误: {exc}"
        )
    if isinstance(exc, httpx.TimeoutException):
        return f"Ollama 请求超时（{base}），首跑模型较慢可增大 OLLAMA_RAG_TIMEOUT_SECONDS"
    return f"Ollama 请求失败（{base}）: {exc}"
