"""企业端团队管理：邀请成员自动创建 user_type=1 子账号，默认密码 123456。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.models import User, Company, CompanyTeamMember, CompanyQualification
from app.models.company import CompanyCertificationStatusEnum
from app.schemas.company_team import INVITE_ROLES, TEAM_ROLES, TeamMemberInvite, TeamMemberUpdate
from app.service.company_service import DEFAULT_COMPANY_PASSWORD
from app.utils.exceptions import RegisterException, TokenException
from app.utils.passlib_util import content_hash
from app.utils.response_util import success_response

_INVITE_ROLE_SET = set(INVITE_ROLES)


@dataclass
class CompanyTeamContext:
    user: User
    company: Company
    membership: CompanyTeamMember | None
    is_owner: bool


async def resolve_company_team_context(user: User) -> CompanyTeamContext:
    """解析当前登录用户所属已认证企业（主账号或团队成员）。"""
    company = await Company.get_or_none(user_id=user.id)
    membership: CompanyTeamMember | None = None
    if company:
        membership = await CompanyTeamMember.get_or_none(company_id=company.id, user_id=user.id)
        if not membership:
            membership = await ensure_owner_team_member(company)
        return CompanyTeamContext(
            user=user,
            company=company,
            membership=membership,
            is_owner=True,
        )
    membership = await CompanyTeamMember.get_or_none(user_id=user.id)
    if not membership:
        raise TokenException(message="未关联企业，无法访问团队管理")
    company = await Company.get_or_none(id=membership.company_id)
    if not company:
        raise TokenException(message="所属企业不存在")
    return CompanyTeamContext(
        user=user,
        company=company,
        membership=membership,
        is_owner=bool(membership.is_owner),
    )


def _require_company_approved(company: Company) -> None:
    st = company.certification_status
    val = st.value if hasattr(st, "value") else str(st)
    if val != CompanyCertificationStatusEnum.APPROVED.value:
        raise RegisterException(message="企业尚未通过认证，通过后可管理团队成员")


def _require_team_manage_permission(ctx: CompanyTeamContext) -> None:
    _require_company_approved(ctx.company)
    if ctx.is_owner:
        return
    role = (ctx.membership.role if ctx.membership else "") or ""
    if role in ("超级管理员", "HR 经理"):
        return
    raise RegisterException(message="仅超级管理员或 HR 经理可管理团队成员")


async def ensure_owner_team_member(company: Company) -> CompanyTeamMember:
    existing = await CompanyTeamMember.get_or_none(company_id=company.id, is_owner=True)
    if existing:
        return existing
    owner = await company.user
    qual = await CompanyQualification.get_or_none(user_id=owner.id)
    name = (qual.contact_name if qual else "") or owner.username or owner.phone or "管理员"
    return await CompanyTeamMember.create(
        company_id=company.id,
        user_id=owner.id,
        member_name=name.strip(),
        role="超级管理员",
        department="",
        is_owner=True,
    )


def _mask_phone(phone: str) -> str:
    p = (phone or "").strip()
    if len(p) == 11:
        return f"{p[:3]}****{p[7:]}"
    return p


def _mask_email(email: str) -> str:
    e = (email or "").strip()
    if "@" not in e:
        return e
    local, domain = e.split("@", 1)
    if len(local) <= 2:
        return f"{local[0]}***@{domain}"
    return f"{local[:2]}***@{domain}"


def _member_to_item(row: CompanyTeamMember, user: User) -> dict[str, Any]:
    enabled = bool(user.status) and not bool(user.is_delete)
    return {
        "id": row.id,
        "userId": user.id,
        "name": row.member_name or user.username or "",
        "phone": user.phone or "",
        "phoneMasked": _mask_phone(user.phone or ""),
        "email": user.email or "",
        "emailMasked": _mask_email(user.email or ""),
        "role": row.role,
        "department": row.department or "",
        "status": "正常" if enabled else "已禁用",
        "enabled": enabled,
        "isOwner": bool(row.is_owner),
        "joinDate": row.created_at.strftime("%Y-%m-%d") if row.created_at else "",
        "lastLogin": "",
        "positions": 0,
        "communicates": 0,
    }


async def list_team_members(
    ctx: CompanyTeamContext,
    *,
    keyword: str = "",
    role: str = "",
    status: str = "",
) -> Any:
    _require_company_approved(ctx.company)
    await ensure_owner_team_member(ctx.company)
    q = CompanyTeamMember.filter(company_id=ctx.company.id).order_by("-is_owner", "id")
    rows = await q.all()
    items: list[dict[str, Any]] = []
    kw = (keyword or "").strip().lower()
    for row in rows:
        u = await row.user
        if u.is_delete:
            continue
        item = _member_to_item(row, u)
        if role and item["role"] != role:
            continue
        if status == "正常" and not item["enabled"]:
            continue
        if status == "已禁用" and item["enabled"]:
            continue
        if kw:
            blob = f"{item['name']} {item['phone']} {item['email']}".lower()
            if kw not in blob:
                continue
        items.append(item)
    stats = {
        "total": len(items),
        "active": sum(1 for i in items if i["enabled"]),
        "disabled": sum(1 for i in items if not i["enabled"]),
    }
    return success_response(data={"list": items, "stats": stats, "roles": list(TEAM_ROLES)}, message="ok")


async def invite_team_member(ctx: CompanyTeamContext, body: TeamMemberInvite) -> Any:
    _require_team_manage_permission(ctx)
    if body.role not in _INVITE_ROLE_SET:
        raise RegisterException(message=f"邀请角色无效，可选：{', '.join(INVITE_ROLES)}")
    phone = body.phone.strip()
    email = body.email.strip()
    if await User.filter(phone=phone).exists():
        raise RegisterException(message="该手机号已注册，请更换手机号")
    if await CompanyTeamMember.filter(company_id=ctx.company.id).count() >= 200:
        raise RegisterException(message="团队成员数量已达上限")
    user = await User.create(
        username=phone,
        avatar="",
        email=email,
        phone=phone,
        password=content_hash(DEFAULT_COMPANY_PASSWORD),
        user_type=1,
        status=True,
        is_delete=False,
    )
    row = await CompanyTeamMember.create(
        company_id=ctx.company.id,
        user_id=user.id,
        member_name=body.name.strip(),
        role=body.role,
        department=(body.department or "").strip(),
        is_owner=False,
    )
    item = _member_to_item(row, user)
    return success_response(
        data=item,
        message=f"已创建成员账号，初始密码为 {DEFAULT_COMPANY_PASSWORD}，请通知成员使用手机号登录",
    )


async def update_team_member(ctx: CompanyTeamContext, member_id: int, body: TeamMemberUpdate) -> Any:
    _require_team_manage_permission(ctx)
    row = await _get_member_in_company(ctx.company.id, member_id)
    if row.is_owner and not ctx.is_owner:
        raise RegisterException(message="无权修改超级管理员")
    user = await row.user
    if body.name is not None:
        row.member_name = body.name.strip()
    if body.department is not None:
        row.department = (body.department or "").strip()
    if body.role is not None:
        if row.is_owner:
            raise RegisterException(message="不能修改企业主的超级管理员角色")
        if body.role not in _INVITE_ROLE_SET:
            raise RegisterException(message=f"角色无效，可选：{', '.join(INVITE_ROLES)}")
        row.role = body.role
    if body.email is not None:
        user.email = body.email.strip()
        await user.save(update_fields=["email"])
    await row.save()
    return success_response(data=_member_to_item(row, user), message="已更新成员信息")


async def set_team_member_status(
    ctx: CompanyTeamContext, member_id: int, *, enabled: bool
) -> Any:
    _require_team_manage_permission(ctx)
    row = await _get_member_in_company(ctx.company.id, member_id)
    if row.is_owner:
        raise RegisterException(message="不能禁用企业认证主账号")
    if row.user_id == ctx.user.id:
        raise RegisterException(message="不能禁用当前登录账号")
    user = await row.user
    user.status = enabled
    await user.save(update_fields=["status"])
    return success_response(
        data=_member_to_item(row, user),
        message="已启用成员" if enabled else "已禁用成员",
    )


async def delete_team_member(ctx: CompanyTeamContext, member_id: int) -> Any:
    _require_team_manage_permission(ctx)
    row = await _get_member_in_company(ctx.company.id, member_id)
    if row.is_owner:
        raise RegisterException(message="不能删除企业认证主账号")
    if row.user_id == ctx.user.id:
        raise RegisterException(message="不能删除当前登录账号")
    uid = int(row.user_id)
    await row.delete()
    await User.filter(id=uid, user_type=1).delete()
    return success_response(message="成员已删除")


async def _get_member_in_company(company_id: int, member_id: int) -> CompanyTeamMember:
    row = await CompanyTeamMember.get_or_none(id=member_id, company_id=company_id)
    if not row:
        raise RegisterException(message="成员不存在")
    return row
