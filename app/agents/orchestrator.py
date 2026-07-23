"""多智能体编排：意图路由 → MCP 工具 → 专精 Agent 流式回复。"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from app.agents.intent_router import (
    AGENT_LABELS,
    INTENT_GENERAL,
    INTENT_JOB_RECOMMEND,
    INTENT_RESUME_ENRICH,
    INTENT_SELF_INTRO,
    detect_intent,
)
from app.agents.llm_client import sse_event, stream_chat_completion
from app.agents.mcp_tools import tool_get_resume_snapshot, tool_search_matching_jobs
from app.agents.resume_context import resume_snapshot_to_text
from app.core.logging import logger
from app.schemas.candidate_assistant import AssistantChatRequest
from app.service.candidate_assistant_service import (
    _ensure_candidate_user,
    _validate_and_build_messages,
)
from app.utils.exceptions import RegisterException

import httpx


_PROMPT_RESUME = """你是「简历优化」专精 Agent。根据简历快照，帮用户把简略条目扩写成专业、可粘贴到招聘 App 的完整描述。

要求：
1. 按模块输出：工作经历、教育经历、项目经验、技能特长（无数据的模块可跳过）
2. 对图中式单行简述（如「工程师」「vue」）扩写成含时间、职责、成果的描述（合理推断须标注「建议补充」）
3. 使用 Markdown 小标题与列表，中文，务实不夸大
4. 末尾给 2～3 条「还可补充的信息」提示

简历快照：
{resume}
"""

_PROMPT_JOB = """你是「岗位推荐」专精 Agent。已用 MCP 工具 `search_matching_jobs` 从数据库检索到在招职位，请结合求职者简历做解读。

要求：
1. 先简要说明匹配思路（技能/期望城市等）
2. 逐条点评推荐岗位（职位名、公司、薪资、城市、匹配理由）
3. 给投递与简历优化建议
4. 若职位与背景偏差大，诚实说明并建议调整关键词

简历快照：
{resume}

检索关键词：{keyword}

在招职位 JSON：
{jobs}
"""

_PROMPT_INTRO = """你是「自我介绍」专精 Agent。根据简历快照生成可直接用于招聘 App 的自我介绍（150～280 字）。

要求：
1. 第三人称或第一人称均可，语气专业真诚
2. 覆盖：背景、核心技能、代表项目/经历、求职意向
3. 不要编造未出现的学校公司；简略条目可概括性表述
4. 输出一段完整正文，可附「精简版（80字内）」

简历快照：
{resume}
"""

_PROMPT_GENERAL = """你是 Boss 招聘平台求职助手。可解答简历、面试、职业规划、沟通技巧等。
若用户明显需要「扩写简历 / 推荐岗位 / 写自我介绍」，可提示其直接说「帮我优化简历」「推荐岗位」「写自我介绍」。
"""


async def stream_multi_agent_chat(
    user_id: str,
    body: AssistantChatRequest,
) -> AsyncIterator[str]:
    await _ensure_candidate_user(user_id)
    msgs = body.messages or []
    _validate_and_build_messages(body)

    intent = await detect_intent(msgs, intent_hint=body.intent_hint)

    yield sse_event({
        "meta": {
            "intent": intent,
            "agent": AGENT_LABELS.get(intent, "求职助手"),
        },
    })

    tool_ctx: dict = {}
    try:
        resume_tool = await tool_get_resume_snapshot(user_id)
        resume_text = resume_tool["text"]
        tool_ctx["resume"] = resume_tool["snapshot"]

        if intent == INTENT_JOB_RECOMMEND:
            job_tool = await tool_search_matching_jobs(user_id, limit=8)
            tool_ctx["jobs"] = job_tool["jobs"]
            tool_ctx["keyword"] = job_tool["keyword"]
            yield sse_event({"jobs": job_tool["jobs"]})

        if intent == INTENT_RESUME_ENRICH:
            system = _PROMPT_RESUME.format(resume=resume_text)
        elif intent == INTENT_JOB_RECOMMEND:
            system = _PROMPT_JOB.format(
                resume=resume_text,
                keyword=tool_ctx.get("keyword", ""),
                jobs=json.dumps(tool_ctx.get("jobs") or [], ensure_ascii=False, indent=2),
            )
        elif intent == INTENT_SELF_INTRO:
            system = _PROMPT_INTRO.format(resume=resume_text)
        else:
            system = _PROMPT_GENERAL

        dialog = [{"role": m.role, "content": m.content.strip()} for m in msgs]
        payload = [{"role": "system", "content": system}, *dialog]

        async for delta in stream_chat_completion(messages=payload, temperature=0.7):
            yield sse_event({"delta": delta})

    except RegisterException as e:
        yield sse_event({"error": e.message})
    except httpx.TimeoutException:
        yield sse_event({"error": "AI 服务响应超时，请稍后重试"})
    except httpx.RequestError as e:
        logger.warning("multi-agent stream error: %s", e)
        yield sse_event({"error": "无法连接 AI 服务，请检查网络或 API 配置"})
    except Exception as e:
        logger.exception("multi-agent unexpected: %s", e)
        yield sse_event({"error": "服务异常，请稍后重试"})
    finally:
        yield sse_event("[DONE]")
