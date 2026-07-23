import json
import os
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.config.setting import settings
from app.core.logging import logger
from app.models import User
from app.schemas.candidate_assistant import AssistantChatRequest
from app.utils.exceptions import RegisterException
from app.utils.response_util import success_response

_SYSTEM_PROMPT = """你是 Boss 招聘平台的「求职助手」，服务对象是求职者。
你可以帮助：简历撰写与优化、面试准备、职业规划、投递与沟通技巧、薪资谈判常识等。
要求：使用简体中文；回答简洁有条理；不编造具体企业内幕或未公开数据；涉及法律/医疗等专业问题请建议咨询专业人士。"""

_MAX_MESSAGES = 40


def _dashscope_config() -> tuple[str, str, str]:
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


async def _ensure_candidate_user(user_id: str) -> User:
    uid = (user_id or "").strip()
    if not uid.isdigit():
        raise RegisterException(message="token错误")
    user = await User.get_or_none(id=int(uid))
    if not user or int(user.user_type) != 0:
        raise RegisterException(message="仅求职者可使用求职助手")
    return user


def _validate_and_build_messages(body: AssistantChatRequest) -> list[dict[str, str]]:
    msgs = body.messages or []
    if not msgs:
        raise RegisterException(message="请至少发送一条消息")
    if len(msgs) > _MAX_MESSAGES:
        raise RegisterException(message=f"对话轮次过多，请清空后重试（最多 {_MAX_MESSAGES} 条）")
    payload_messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_PROMPT}]
    for item in msgs:
        payload_messages.append({"role": item.role, "content": item.content.strip()})
    return payload_messages


def _build_completion_payload(model: str, payload_messages: list[dict[str, str]], *, stream: bool) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": payload_messages,
        "temperature": 0.7,
    }
    if stream:
        payload["stream"] = True
    return payload


def _parse_upstream_sse_line(line: str) -> tuple[str | None, bool]:
    """返回 (delta 文本, 是否结束)。line 为上游单行。"""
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


def _sse_event(payload: dict[str, Any] | str) -> str:
    if isinstance(payload, str):
        body = payload
    else:
        body = json.dumps(payload, ensure_ascii=False)
    return f"data: {body}\n\n"


async def candidate_assistant_chat(user_id: str, body: AssistantChatRequest):
    await _ensure_candidate_user(user_id)
    payload_messages = _validate_and_build_messages(body)
    api_key, base_url, model = _dashscope_config()
    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = _build_completion_payload(model, payload_messages, stream=False)

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90.0)) as client:
            resp = await client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException:
        raise RegisterException(message="AI 服务响应超时，请稍后重试")
    except httpx.RequestError as e:
        logger.warning("DashScope request error: %s", e)
        raise RegisterException(message="无法连接 AI 服务，请检查网络或 API 配置")

    if resp.status_code != 200:
        detail = await _read_upstream_error(resp)
        logger.warning("DashScope HTTP %s: %s", resp.status_code, detail)
        raise RegisterException(message=detail)

    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise RegisterException(message="AI 未返回有效内容")
    message = choices[0].get("message") or {}
    reply = (message.get("content") or "").strip()
    if not reply:
        raise RegisterException(message="AI 返回内容为空")

    return success_response(
        data={
            "reply": reply,
            "model": data.get("model") or model,
            "usage": data.get("usage"),
        },
        message="ok",
    )


async def stream_candidate_assistant_chat(
    user_id: str,
    body: AssistantChatRequest,
) -> AsyncIterator[str]:
    """SSE 多智能体编排：meta / jobs / delta / error，结束 data: [DONE]。"""
    from app.agents.orchestrator import stream_multi_agent_chat

    async for chunk in stream_multi_agent_chat(user_id, body):
        yield chunk
