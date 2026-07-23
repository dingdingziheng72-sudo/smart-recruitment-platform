"""企业端职位管理。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from app.models import CompanyPosition
from app.models.company_position import CompanyPositionStatusEnum
from app.schemas.company_position import (
    CompanyPositionCreate,
    CompanyPositionStatusBody,
    CompanyPositionUpdate,
)
from app.service.company_team_service import CompanyTeamContext, _require_company_approved
from app.utils.exceptions import RegisterException
from app.utils.response_util import success_response

_STATUS_LABEL = {
    CompanyPositionStatusEnum.DRAFT.value: "草稿",
    CompanyPositionStatusEnum.ACTIVE.value: "招聘中",
    CompanyPositionStatusEnum.PAUSED.value: "暂停招聘",
    CompanyPositionStatusEnum.CLOSED.value: "已关闭",
}

_STATUS_FROM_LABEL = {v: k for k, v in _STATUS_LABEL.items()}


def _status_val(st: Any) -> str:
    if hasattr(st, "value"):
        return str(st.value)
    return str(st)


def _parse_tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def _dump_tags(tags: list[str] | None) -> str | None:
    if not tags:
        return None
    return json.dumps(tags, ensure_ascii=False)


def _fmt_dt(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def _position_to_item(row: CompanyPosition, *, company_name: str = "") -> dict[str, Any]:
    st = _status_val(row.status)
    pub = row.published_at or row.created_at
    return {
        "id": row.id,
        "title": row.title,
        "department": row.department or "",
        "city": row.city or "",
        "district": row.district or "",
        "salaryMin": row.salary_min,
        "salaryMax": row.salary_max,
        "salaryMonth": row.salary_month,
        "experience": row.experience or "",
        "education": row.education or "",
        "gender": row.gender or "不限",
        "number": row.headcount,
        "tags": _parse_tags(row.tags),
        "description": row.description or "",
        "requirements": row.requirements or "",
        "status": _STATUS_LABEL.get(st, st),
        "statusCode": st,
        "views": row.view_count,
        "communicates": row.communicate_count,
        "resumes": row.resume_count,
        "publishDate": pub.strftime("%Y-%m-%d %H:%M:%S") if pub else "",
        "updateDate": _fmt_dt(row.updated_at),
        "companyName": company_name,
        "publisherUserId": row.publisher_id,
    }


async def list_company_positions(
    ctx: CompanyTeamContext,
    *,
    keyword: str = "",
    status: str = "",
    city: str = "",
    page: int = 1,
    page_size: int = 10,
) -> Any:
    _require_company_approved(ctx.company)
    from tortoise.expressions import Q

    kw = (keyword or "").strip()
    filters = Q(company_id=ctx.company.id, is_deleted=False)
    if kw:
        filters &= Q(title__icontains=kw) | Q(department__icontains=kw)
    if city:
        filters &= Q(city=city)
    if status:
        code = _STATUS_FROM_LABEL.get(status)
        if code:
            try:
                filters &= Q(status=CompanyPositionStatusEnum(code))
            except ValueError:
                pass
    q = CompanyPosition.filter(filters).order_by("-id")
    total = await q.count()
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    rows = await q.offset((page - 1) * page_size).limit(page_size)
    company_name = ctx.company.company_name or ""
    items = [_position_to_item(r, company_name=company_name) for r in rows]
    return success_response(
        data={
            "list": items,
            "total": total,
            "page": page,
            "pageSize": page_size,
        },
        message="ok",
    )


async def get_company_position_detail(ctx: CompanyTeamContext, position_id: int) -> Any:
    _require_company_approved(ctx.company)
    row = await _get_position(ctx, position_id)
    return success_response(
        data=_position_to_item(row, company_name=ctx.company.company_name or ""),
        message="ok",
    )


async def create_company_position(ctx: CompanyTeamContext, body: CompanyPositionCreate) -> Any:
    _require_company_approved(ctx.company)
    if body.salary_min > body.salary_max:
        raise RegisterException(message="最低薪资不能高于最高薪资")
    st_code = (body.status or "active").strip().lower()
    if st_code not in ("active", "draft"):
        st_code = "active"
    try:
        enum_st = CompanyPositionStatusEnum(st_code)
    except ValueError:
        enum_st = CompanyPositionStatusEnum.ACTIVE
    now = datetime.now()
    row = await CompanyPosition.create(
        company_id=ctx.company.id,
        publisher_id=ctx.user.id,
        title=body.title.strip(),
        department=body.department.strip(),
        city=body.city.strip(),
        district=(body.district or "").strip(),
        salary_min=body.salary_min,
        salary_max=body.salary_max,
        salary_month=body.salary_month,
        experience=body.experience.strip(),
        education=body.education.strip(),
        gender=(body.gender or "不限").strip(),
        headcount=body.number,
        tags=_dump_tags(body.tags),
        description=body.description.strip(),
        requirements=body.requirements.strip(),
        status=enum_st,
        published_at=now if enum_st == CompanyPositionStatusEnum.ACTIVE else None,
    )
    return success_response(
        data=_position_to_item(row, company_name=ctx.company.company_name or ""),
        message="职位发布成功",
    )


async def update_company_position(
    ctx: CompanyTeamContext, position_id: int, body: CompanyPositionUpdate
) -> Any:
    _require_company_approved(ctx.company)
    row = await _get_position(ctx, position_id)
    if body.salary_min is not None:
        row.salary_min = body.salary_min
    if body.salary_max is not None:
        row.salary_max = body.salary_max
    if row.salary_min > row.salary_max:
        raise RegisterException(message="最低薪资不能高于最高薪资")
    if body.title is not None:
        row.title = body.title.strip()
    if body.department is not None:
        row.department = body.department.strip()
    if body.city is not None:
        row.city = body.city.strip()
    if body.district is not None:
        row.district = body.district.strip()
    if body.salary_month is not None:
        row.salary_month = body.salary_month
    if body.experience is not None:
        row.experience = body.experience.strip()
    if body.education is not None:
        row.education = body.education.strip()
    if body.gender is not None:
        row.gender = body.gender.strip()
    if body.number is not None:
        row.headcount = body.number
    if body.tags is not None:
        row.tags = _dump_tags(body.tags)
    if body.description is not None:
        row.description = body.description.strip()
    if body.requirements is not None:
        row.requirements = body.requirements.strip()
    await row.save()
    return success_response(
        data=_position_to_item(row, company_name=ctx.company.company_name or ""),
        message="已更新职位",
    )


async def set_company_position_status(
    ctx: CompanyTeamContext, position_id: int, body: CompanyPositionStatusBody
) -> Any:
    _require_company_approved(ctx.company)
    row = await _get_position(ctx, position_id)
    code = (body.status or "").strip().lower()
    if code not in (
        CompanyPositionStatusEnum.ACTIVE.value,
        CompanyPositionStatusEnum.PAUSED.value,
        CompanyPositionStatusEnum.CLOSED.value,
    ):
        raise RegisterException(message="状态无效，可选：active、paused、closed")
    enum_st = CompanyPositionStatusEnum(code)
    row.status = enum_st
    if enum_st == CompanyPositionStatusEnum.ACTIVE and not row.published_at:
        row.published_at = datetime.now()
    await row.save()
    return success_response(
        data=_position_to_item(row, company_name=ctx.company.company_name or ""),
        message="状态已更新",
    )


async def delete_company_position(ctx: CompanyTeamContext, position_id: int) -> Any:
    _require_company_approved(ctx.company)
    row = await _get_position(ctx, position_id)
    row.is_deleted = True
    row.status = CompanyPositionStatusEnum.CLOSED
    await row.save()
    return success_response(message="职位已删除")


async def _get_position(ctx: CompanyTeamContext, position_id: int) -> CompanyPosition:
    row = await CompanyPosition.get_or_none(id=position_id, company_id=ctx.company.id, is_deleted=False)
    if not row:
        raise RegisterException(message="职位不存在")
    return row
