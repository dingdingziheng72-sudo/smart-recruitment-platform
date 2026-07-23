"""企业端：查看职位投递的简历记录。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from tortoise.expressions import Q

from app.models import PositionApplication, CandidateResume
from app.models.position_application import PositionApplicationStatusEnum
from app.service.company_team_service import CompanyTeamContext, _require_company_approved
from app.utils.exceptions import RegisterException
from app.utils.response_util import success_response
from app.schemas.position_application import ApplicationStatusUpdate

_STATUS_LABEL = {
    PositionApplicationStatusEnum.APPLIED.value: "已投递",
    PositionApplicationStatusEnum.VIEWED.value: "已被查看",
    PositionApplicationStatusEnum.INTERESTED.value: "感兴趣",
    PositionApplicationStatusEnum.NOT_INTERESTED.value: "不合适",
    PositionApplicationStatusEnum.INTERVIEW.value: "待面试",
    PositionApplicationStatusEnum.OFFER.value: "已发 Offer",
    PositionApplicationStatusEnum.ACCEPTED.value: "已接受",
}

_STATUS_FROM_LABEL = {v: k for k, v in _STATUS_LABEL.items()}


def _fmt_dt(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


async def list_company_applications(
    ctx: CompanyTeamContext,
    *,
    keyword: str = "",
    position_id: int | None = None,
    status: str = "",
    page: int = 1,
    page_size: int = 10,
) -> Any:
    _require_company_approved(ctx.company)
    filters = Q(company_id=ctx.company.id)
    if position_id:
        filters &= Q(position_id=position_id)
    kw = (keyword or "").strip()
    if status:
        code = _STATUS_FROM_LABEL.get(status)
        if code:
            try:
                filters &= Q(status=PositionApplicationStatusEnum(code))
            except ValueError:
                pass
    q = PositionApplication.filter(filters).order_by("-id")
    if kw:
        q = PositionApplication.filter(filters).order_by("-id")
        rows_all = await q.prefetch_related("position", "job_seeker", "user")
        items_raw = []
        for row in rows_all:
            item = await _application_to_company_item(row)
            blob = f"{item.get('name','')} {item.get('expectedPosition','')}".lower()
            if kw.lower() in blob:
                items_raw.append(item)
        total = len(items_raw)
        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        start = (page - 1) * page_size
        items = items_raw[start : start + page_size]
        return success_response(
            data={"list": items, "total": total, "page": page, "pageSize": page_size},
            message="ok",
        )

    total = await q.count()
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    rows = await q.offset((page - 1) * page_size).limit(page_size).prefetch_related(
        "position", "job_seeker", "user"
    )
    items = []
    for row in rows:
        items.append(await _application_to_company_item(row))
    return success_response(
        data={"list": items, "total": total, "page": page, "pageSize": page_size},
        message="ok",
    )


async def get_company_application_detail(ctx: CompanyTeamContext, application_id: int) -> Any:
    _require_company_approved(ctx.company)
    row = await PositionApplication.get_or_none(
        id=application_id,
        company_id=ctx.company.id,
    ).prefetch_related("position", "job_seeker", "user")
    if not row:
        raise RegisterException(message="投递记录不存在")
    data = await _application_to_company_item(row, detail=True)
    if row.status == PositionApplicationStatusEnum.APPLIED:
        row.status = PositionApplicationStatusEnum.VIEWED
        await row.save(update_fields=["status", "updated_at"])
        data["status"] = _STATUS_LABEL[PositionApplicationStatusEnum.VIEWED.value]
        data["statusCode"] = PositionApplicationStatusEnum.VIEWED.value
    return success_response(data=data, message="ok")


async def update_application_status(
    ctx: CompanyTeamContext, application_id: int, body: ApplicationStatusUpdate
) -> Any:
    _require_company_approved(ctx.company)
    row = await PositionApplication.get_or_none(
        id=application_id,
        company_id=ctx.company.id,
    )
    if not row:
        raise RegisterException(message="投递记录不存在")
    code = (body.status or "").strip().lower()
    try:
        row.status = PositionApplicationStatusEnum(code)
    except ValueError:
        raise RegisterException(message="状态无效")
    if body.remark is not None:
        row.company_remark = (body.remark or "").strip()[:500]
    await row.save(update_fields=["status", "company_remark", "updated_at"])
    row = await PositionApplication.get(id=row.id).prefetch_related("position", "job_seeker", "user")
    return success_response(
        data=await _application_to_company_item(row),
        message="状态已更新",
    )


async def _application_to_company_item(
    row: PositionApplication, *, detail: bool = False
) -> dict[str, Any]:
    js = row.job_seeker
    user = row.user
    pos = row.position
    resume = await CandidateResume.filter(job_seeker_id=js.id).first() if js else None

    name = (js.real_name if js else "") or (user.username if user else "") or "求职者"
    st = row.status.value if hasattr(row.status, "value") else str(row.status)

    item = {
        "id": row.id,
        "userId": user.id if user else None,
        "name": name,
        "avatar": (user.avatar if user else "") or "",
        "phone": (user.phone if user else "") or "",
        "age": js.age if js else None,
        "education": (resume.max_education if resume else "") or "",
        "experience": "",
        "expectedPosition": (resume.expected_position if resume else "") or (pos.title if pos else ""),
        "expectedCity": (resume.expected_city if resume else "") or "",
        "expectedSalary": (resume.expected_salary if resume else "") or "",
        "currentCompany": "",
        "status": _STATUS_LABEL.get(st, st),
        "statusCode": st,
        "deliveryTime": _fmt_dt(row.created_at),
        "deliveryTimeMs": int(row.created_at.timestamp() * 1000) if row.created_at else 0,
        "matchRate": 0,
        "positionId": pos.id if pos else None,
        "positionTitle": pos.title if pos else "",
        "resumeFileUrl": row.resume_file_url or "",
        "resumeFileName": row.resume_file_name or "",
        "companyRemark": row.company_remark or "",
        "feedback": row.company_remark or "",
    }
    if detail:
        item["email"] = (user.email if user else "") or ""
        item["sex"] = js.sex if js else 3
        item["description"] = (resume and "") or ""
    return item
