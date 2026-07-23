"""企业端：当前登录用户信息与招聘管理首页概览。"""

from __future__ import annotations

from typing import Any

from app.models import CompanyPosition, PositionApplication, CompanyQualification
from app.models.company_position import CompanyPositionStatusEnum
from app.models.position_application import PositionApplicationStatusEnum
from app.service.company_position_service import _position_to_item, _status_val
from app.service.company_application_service import _application_to_company_item
from app.service.company_team_service import CompanyTeamContext, _require_company_approved
from app.utils.response_util import success_response


async def _qual_contact_name(ctx: CompanyTeamContext) -> str:
    qual = await CompanyQualification.get_or_none(user_id=ctx.company.user_id)
    if qual and (qual.contact_name or "").strip():
        return qual.contact_name.strip()
    return ""


async def _resolve_display_name(ctx: CompanyTeamContext) -> str:
    if ctx.membership and (ctx.membership.member_name or "").strip():
        return ctx.membership.member_name.strip()
    if ctx.is_owner:
        name = await _qual_contact_name(ctx)
        if name:
            return name
    user = ctx.user
    return (user.username or "").strip() or user.phone or "企业用户"


async def get_company_me(ctx: CompanyTeamContext) -> Any:
    user = ctx.user
    membership = ctx.membership
    company = ctx.company
    display_name = await _resolve_display_name(ctx)
    role = (membership.role if membership else "") or ("超级管理员" if ctx.is_owner else "")
    department = (membership.department if membership else "") or ""

    return success_response(
        data={
            "userId": user.id,
            "phone": user.phone or "",
            "username": user.username or "",
            "displayName": display_name,
            "avatar": user.avatar or "",
            "email": user.email or "",
            "companyId": company.id,
            "companyName": company.company_name or "",
            "role": role,
            "department": department,
            "isOwner": ctx.is_owner,
            "isTeamMember": not ctx.is_owner and membership is not None,
        },
        message="ok",
    )


async def get_company_dashboard_summary(ctx: CompanyTeamContext) -> Any:
    _require_company_approved(ctx.company)
    company = ctx.company
    company_name = company.company_name or ""

    rows = await CompanyPosition.filter(company_id=company.id, is_deleted=False).all()
    active_count = 0
    total_views = 0
    total_communicates = 0
    total_resumes = 0
    position_items: list[dict[str, Any]] = []
    for row in rows:
        st = _status_val(row.status)
        if st == CompanyPositionStatusEnum.ACTIVE.value:
            active_count += 1
        total_views += row.view_count or 0
        total_communicates += row.communicate_count or 0
        total_resumes += row.resume_count or 0
        position_items.append(_position_to_item(row, company_name=company_name))

    position_items.sort(key=lambda x: x.get("resumes", 0), reverse=True)
    top_positions = position_items[:10]

    pending_count = await PositionApplication.filter(
        company_id=company.id,
        status=PositionApplicationStatusEnum.APPLIED,
    ).count()

    recent_rows = (
        await PositionApplication.filter(company_id=company.id)
        .order_by("-id")
        .limit(8)
        .prefetch_related("position", "job_seeker", "user")
    )
    todos = []
    for row in recent_rows:
        item = await _application_to_company_item(row)
        todos.append(
            {
                "id": item["id"],
                "type": "resume",
                "title": f"简历 · {item.get('positionTitle') or '职位'}",
                "candidate": item.get("name") or "求职者",
                "time": item.get("deliveryTime") or "",
                "detail": f"{item.get('status') or ''} · {item.get('expectedPosition') or ''}".strip(" · "),
                "status": item.get("status"),
                "applicationId": item["id"],
            }
        )

    display_name = await _resolve_display_name(ctx)
    role = (ctx.membership.role if ctx.membership else "") or ("超级管理员" if ctx.is_owner else "")

    return success_response(
        data={
            "displayName": display_name,
            "companyName": company_name,
            "role": role,
            "overview": {
                "activePositions": active_count,
                "totalPositions": len(rows),
                "totalViews": total_views,
                "totalCommunicates": total_communicates,
                "totalResumes": total_resumes,
                "pendingApplications": pending_count,
            },
            "positions": top_positions,
            "todos": todos,
        },
        message="ok",
    )
