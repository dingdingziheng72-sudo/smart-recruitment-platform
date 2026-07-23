from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.core.depends import get_current_company_team_context
from app.schemas.company_rag import CompanyRagChatRequest
from app.service import company_rag_service
from app.service.company_team_service import CompanyTeamContext
from app.utils.response_util import success_response

company_rag_router = APIRouter(tags=["企业端-RAG知识库"])

_STREAM_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


@company_rag_router.get("/company/rag/status", summary="RAG 知识库状态")
async def company_rag_status(
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    _ = ctx
    data = await company_rag_service.rag_status()
    return success_response(data=data, message="ok")


@company_rag_router.post("/company/rag/reindex", summary="重建知识库向量索引")
async def company_rag_reindex(
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    _ = ctx
    data = await company_rag_service.rebuild_knowledge_index()
    return success_response(data=data, message="索引已重建")


@company_rag_router.post(
    "/company/rag/chat/stream",
    summary="企业制度知识库问答（RAG + SSE）",
)
async def company_rag_chat_stream(
    body: CompanyRagChatRequest,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return StreamingResponse(
        company_rag_service.stream_company_rag_chat(ctx, body),
        media_type="text/event-stream",
        headers=_STREAM_HEADERS,
    )
