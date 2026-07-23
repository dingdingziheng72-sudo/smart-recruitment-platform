from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.core.depends import get_current_user
from app.schemas.candidate_assistant import AssistantChatRequest
from app.agents.mcp_tools import MCP_TOOL_DEFINITIONS
from app.service import candidate_assistant_service

candidate_assistant_router = APIRouter(tags=["求职者-AI助手"])

_STREAM_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


@candidate_assistant_router.get(
    "/candidate/assistant/mcp/tools",
    summary="MCP 工具列表（多智能体）",
)
async def list_mcp_tools():
    from app.utils.response_util import success_response

    return success_response(data=MCP_TOOL_DEFINITIONS, message="ok")


@candidate_assistant_router.post(
    "/candidate/assistant/chat",
    summary="求职者多轮对话（DashScope，非流式）",
)
async def candidate_assistant_chat(
    body: AssistantChatRequest,
    current_user: str = Depends(get_current_user),
):
    return await candidate_assistant_service.candidate_assistant_chat(current_user, body)


@candidate_assistant_router.post(
    "/candidate/assistant/chat/stream",
    summary="求职者多轮对话（DashScope SSE 流式）",
)
async def candidate_assistant_chat_stream(
    body: AssistantChatRequest,
    current_user: str = Depends(get_current_user),
):
    return StreamingResponse(
        candidate_assistant_service.stream_candidate_assistant_chat(current_user, body),
        media_type="text/event-stream",
        headers=_STREAM_HEADERS,
    )
