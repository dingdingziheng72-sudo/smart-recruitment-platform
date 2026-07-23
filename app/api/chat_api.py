from fastapi import APIRouter, Depends, Query

from app.core.depends import get_current_user
from app.core.depends import get_current_company_team_context
from app.schemas.chat import ChatSendBody
from app.service import chat_service
from app.service.company_team_service import CompanyTeamContext

chat_router = APIRouter(tags=["即时消息"])


@chat_router.get("/company/chat/conversations", summary="企业端会话列表")
async def company_chat_conversations(
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
    keyword: str = Query("", description="搜索候选人/消息"),
):
    return await chat_service.list_company_conversations(ctx, keyword=keyword)


@chat_router.get(
    "/company/chat/conversations/{candidate_user_id}/messages",
    summary="企业端与求职者的消息记录",
)
async def company_chat_messages(
    candidate_user_id: int,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await chat_service.get_company_messages(ctx, candidate_user_id)


@chat_router.post(
    "/company/chat/conversations/{candidate_user_id}/messages",
    summary="企业端发送消息",
)
async def company_chat_send(
    candidate_user_id: int,
    body: ChatSendBody,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await chat_service.send_company_message(ctx, candidate_user_id, body)


@chat_router.get("/candidate/chat/conversations", summary="求职者会话列表")
async def candidate_chat_conversations(
    current_user: str = Depends(get_current_user),
    keyword: str = Query("", description="搜索 HR/企业/消息"),
):
    return await chat_service.list_candidate_conversations(current_user, keyword=keyword)


@chat_router.get(
    "/candidate/chat/conversations/{company_user_id}/messages",
    summary="求职者与企业 HR 的消息记录",
)
async def candidate_chat_messages(
    company_user_id: int,
    current_user: str = Depends(get_current_user),
):
    return await chat_service.get_candidate_messages(current_user, company_user_id)


@chat_router.post(
    "/candidate/chat/conversations/{company_user_id}/messages",
    summary="求职者发送消息",
)
async def candidate_chat_send(
    company_user_id: int,
    body: ChatSendBody,
    current_user: str = Depends(get_current_user),
):
    return await chat_service.send_candidate_message(current_user, company_user_id, body)
