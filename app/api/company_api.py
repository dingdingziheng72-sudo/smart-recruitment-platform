from fastapi import APIRouter, Depends, Query, Request

from app.core.depends import get_current_company_team_context, get_oss_tool, get_optional_company_user
from app.models import User
from app.schemas.company import CompanyLogin
from app.schemas.company_team import TeamMemberInvite, TeamMemberStatusUpdate, TeamMemberUpdate
from app.service import company_service
from app.schemas.company_position import (
    CompanyPositionCreate,
    CompanyPositionStatusBody,
    CompanyPositionUpdate,
)
from app.schemas.position_application import ApplicationStatusUpdate
from app.service import company_team_service
from app.service import company_application_service
from app.service import company_position_service
from app.service import company_profile_service
from app.service.company_team_service import CompanyTeamContext
from app.utils.exceptions import TokenException
from app.utils.oss_util import AliyunOSSTool

company_auth_router = APIRouter(tags=["企业端账号"])


@company_auth_router.get("/company/certification/status", summary="企业认证状态")
async def company_certification_status(company_user: User | None = Depends(get_optional_company_user)):
    """
    未登录：返回 not_submitted。
    已登录企业账号：返回 enterprise_company 认证状态（含 OCR 队列 / 待人工终审 等）。
    """
    return await company_service.company_certification_status(company_user)


@company_auth_router.post("/company/certification/apply", summary="企业认证申请（注册）")
async def company_certification_apply(
    request: Request,
    oss: AliyunOSSTool = Depends(get_oss_tool),
):
    """
    multipart/form-data：与 boss-company-ui Certification 表单字段一致（camelCase 文本字段 +
    business_license / id_card_front / id_card_back / organization_code 文件）。
    创建 User（默认密码 123456）+ Company + CompanyQualification，返回 token 便于前端自动登录。
    """
    form = await request.form()
    return await company_service.submit_company_certification(form, oss)


@company_auth_router.post("/company/certification/retry-ocr", summary="重新触发 OCR（不删账号）")
async def company_certification_retry_ocr(company_user: User | None = Depends(get_optional_company_user)):
    """OCR 自动驳回后重新识别，保留已填资料。"""
    if not company_user:
        raise TokenException(message="请先登录后再操作")
    return await company_service.retry_company_certification_ocr_for_user(company_user)


@company_auth_router.post("/company/certification/abandon", summary="放弃本次认证并清除账号（重新申请）")
async def company_certification_abandon(company_user: User | None = Depends(get_optional_company_user)):
    """OCR/人工驳回后用户点击「重新申请」：删除当前企业账号，便于同手机号再次注册。"""
    if not company_user:
        raise TokenException(message="请先登录后再操作")
    return await company_service.abandon_company_certification(company_user)


@company_auth_router.post("/company/login", summary="企业账号密码登录")
async def company_login(request: CompanyLogin):
    """手机号 + 密码，仅 user_type=企业 可登录。"""
    return await company_service.company_login(request)


@company_auth_router.get("/company/me", summary="当前登录企业用户信息")
async def company_me(ctx: CompanyTeamContext = Depends(get_current_company_team_context)):
    return await company_profile_service.get_company_me(ctx)


@company_auth_router.get("/company/dashboard/summary", summary="招聘管理首页概览")
async def company_dashboard_summary(ctx: CompanyTeamContext = Depends(get_current_company_team_context)):
    return await company_profile_service.get_company_dashboard_summary(ctx)


@company_auth_router.get("/company/team/members", summary="团队成员列表")
async def company_team_members_list(
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
    keyword: str = Query("", description="姓名/手机号/邮箱"),
    role: str = Query("", description="角色"),
    status: str = Query("", description="正常/已禁用"),
):
    return await company_team_service.list_team_members(
        ctx, keyword=keyword, role=role, status=status
    )


@company_auth_router.post("/company/team/members", summary="邀请成员（创建子账号）")
async def company_team_members_invite(
    body: TeamMemberInvite,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_team_service.invite_team_member(ctx, body)


@company_auth_router.put("/company/team/members/{member_id}", summary="更新成员信息")
async def company_team_members_update(
    member_id: int,
    body: TeamMemberUpdate,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_team_service.update_team_member(ctx, member_id, body)


@company_auth_router.patch("/company/team/members/{member_id}/status", summary="启用/禁用成员")
async def company_team_members_status(
    member_id: int,
    body: TeamMemberStatusUpdate,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_team_service.set_team_member_status(ctx, member_id, enabled=body.enabled)


@company_auth_router.delete("/company/team/members/{member_id}", summary="删除成员")
async def company_team_members_delete(
    member_id: int,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_team_service.delete_team_member(ctx, member_id)


@company_auth_router.get("/company/positions", summary="职位列表")
async def company_positions_list(
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
    keyword: str = Query("", description="职位名称/部门"),
    status: str = Query("", description="招聘中/暂停招聘/已关闭"),
    city: str = Query("", description="城市"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
):
    return await company_position_service.list_company_positions(
        ctx, keyword=keyword, status=status, city=city, page=page, page_size=page_size
    )


@company_auth_router.get("/company/positions/{position_id}", summary="职位详情")
async def company_positions_detail(
    position_id: int,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_position_service.get_company_position_detail(ctx, position_id)


@company_auth_router.post("/company/positions", summary="发布职位")
async def company_positions_create(
    body: CompanyPositionCreate,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_position_service.create_company_position(ctx, body)


@company_auth_router.put("/company/positions/{position_id}", summary="更新职位")
async def company_positions_update(
    position_id: int,
    body: CompanyPositionUpdate,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_position_service.update_company_position(ctx, position_id, body)


@company_auth_router.patch("/company/positions/{position_id}/status", summary="更新职位状态")
async def company_positions_status(
    position_id: int,
    body: CompanyPositionStatusBody,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_position_service.set_company_position_status(ctx, position_id, body)


@company_auth_router.delete("/company/positions/{position_id}", summary="删除职位")
async def company_positions_delete(
    position_id: int,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_position_service.delete_company_position(ctx, position_id)


@company_auth_router.get("/company/applications", summary="收到的简历投递列表")
async def company_applications_list(
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
    keyword: str = Query("", description="姓名/期望职位"),
    position_id: int | None = Query(None, description="按职位筛选"),
    status: str = Query("", description="投递状态"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
):
    return await company_application_service.list_company_applications(
        ctx,
        keyword=keyword,
        position_id=position_id,
        status=status,
        page=page,
        page_size=page_size,
    )


@company_auth_router.get("/company/applications/{application_id}", summary="投递详情")
async def company_applications_detail(
    application_id: int,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_application_service.get_company_application_detail(ctx, application_id)


@company_auth_router.patch("/company/applications/{application_id}/status", summary="更新投递状态")
async def company_applications_status(
    application_id: int,
    body: ApplicationStatusUpdate,
    ctx: CompanyTeamContext = Depends(get_current_company_team_context),
):
    return await company_application_service.update_application_status(ctx, application_id, body)
