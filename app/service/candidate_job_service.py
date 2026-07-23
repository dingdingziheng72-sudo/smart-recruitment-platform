"""求职者端：浏览在招职位、投递简历附件。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from tortoise.expressions import Q

from app.models import (
    User,
    JobSeeker,
    Company,
    CompanyPosition,
    ResumeFile,
    PositionApplication,
    CandidateResume,
)
from app.models.company import CompanyCertificationStatusEnum
from app.models.company_position import CompanyPositionStatusEnum
from app.models.position_application import PositionApplicationStatusEnum
from app.schemas.position_application import JobApplyRequest
from app.service.job_seeker_service import ensure_job_seeker
from app.utils.exceptions import LoginException, RegisterException
from app.utils.response_util import success_response

_STATUS_LABEL = {
    PositionApplicationStatusEnum.APPLIED.value: "已投递",
    PositionApplicationStatusEnum.VIEWED.value: "已被查看",
    PositionApplicationStatusEnum.INTERESTED.value: "感兴趣",
    PositionApplicationStatusEnum.NOT_INTERESTED.value: "不合适",
    PositionApplicationStatusEnum.INTERVIEW.value: "待面试",
    PositionApplicationStatusEnum.OFFER.value: "已发 Offer",
    PositionApplicationStatusEnum.ACCEPTED.value: "已接受",
}


def _parse_tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def _fmt_dt(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def _job_card(row: CompanyPosition, company: Company) -> dict[str, Any]:
    pub = row.published_at or row.created_at
    return {
        "id": row.id,
        "title": row.title,
        "companyId": company.id,
        "companyName": company.company_name or "",
        "salaryMin": row.salary_min,
        "salaryMax": row.salary_max,
        "salaryMonth": row.salary_month,
        "city": row.city or "",
        "district": row.district or "",
        "experience": row.experience or "",
        "education": row.education or "",
        "tags": _parse_tags(row.tags),
        "industry": company.industry or "",
        "scale": company.company_size or "",
        "publishedAt": int(pub.timestamp() * 1000) if pub else 0,
        "hot": row.view_count > 100,
    }


async def list_public_jobs(
    *,
    keyword: str = "",
    city: str = "",
    page: int = 1,
    page_size: int = 20,
) -> Any:
    filters = Q(is_deleted=False, status=CompanyPositionStatusEnum.ACTIVE)
    kw = (keyword or "").strip()
    if kw:
        filters &= Q(title__icontains=kw) | Q(department__icontains=kw)
    if city:
        filters &= Q(city=city)
    q = (
        CompanyPosition.filter(filters)
        .filter(company__certification_status=CompanyCertificationStatusEnum.APPROVED)
        .order_by("-published_at", "-id")
    )
    total = await q.count()
    page = max(1, page)
    page_size = min(max(1, page_size), 50)
    rows = await q.offset((page - 1) * page_size).limit(page_size).prefetch_related("company")
    items = []
    for row in rows:
        company = row.company
        if company:
            items.append(_job_card(row, company))
    return success_response(
        data={"list": items, "total": total, "page": page, "pageSize": page_size},
        message="ok",
    )


async def get_public_job_detail(position_id: int) -> Any:
    row = await CompanyPosition.get_or_none(
        id=position_id,
        is_deleted=False,
        status=CompanyPositionStatusEnum.ACTIVE,
    ).prefetch_related("company")
    if not row or not row.company:
        raise RegisterException(message="职位不存在或已下线")
    company = row.company
    if _cert_str(company) != CompanyCertificationStatusEnum.APPROVED.value:
        raise RegisterException(message="职位不存在或已下线")
    pub = row.published_at or row.created_at
    desc = (row.description or "").strip()
    req = (row.requirements or "").strip()
    full_desc = desc
    if req:
        full_desc = f"{desc}\n\n任职要求：\n{req}" if desc else f"任职要求：\n{req}"
    owner_user = await company.user
    hr_user_id = row.publisher_id or (owner_user.id if owner_user else None)
    return success_response(
        data={
            "id": row.id,
            "title": row.title,
            "companyId": company.id,
            "companyName": company.company_name or "",
            "hrUserId": hr_user_id,
            "salaryMin": row.salary_min,
            "salaryMax": row.salary_max,
            "salaryMonth": row.salary_month,
            "city": row.city or "",
            "district": row.district or "",
            "address": f"{row.city or ''}{row.district or ''}",
            "experience": row.experience or "",
            "education": row.education or "",
            "industry": company.industry or "",
            "scale": company.company_size or "",
            "stage": company.financing_stage or "",
            "description": full_desc,
            "requirements": req,
            "welfare": _parse_tags(row.tags),
            "tags": _parse_tags(row.tags),
            "publishedAt": int(pub.timestamp() * 1000) if pub else 0,
            "views": row.view_count,
        },
        message="ok",
    )


def _cert_str(company: Company) -> str:
    cs = company.certification_status
    return cs.value if hasattr(cs, "value") else str(cs)


async def apply_job(current_user: str, position_id: int, body: JobApplyRequest) -> Any:
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="请先登录")
    job_seeker = await ensure_job_seeker(user)
    if not job_seeker:
        raise LoginException(message="当前账号不是求职者")

    position = await CompanyPosition.get_or_none(
        id=position_id,
        is_deleted=False,
        status=CompanyPositionStatusEnum.ACTIVE,
    ).prefetch_related("company")
    if not position or not position.company:
        raise RegisterException(message="职位不存在或已停止招聘")
    company = position.company
    if _cert_str(company) != CompanyCertificationStatusEnum.APPROVED.value:
        raise RegisterException(message="该企业暂未通过认证，无法投递")

    resume_row = await ResumeFile.get_or_none(
        id=body.resume_file_id,
        job_seeker_id=job_seeker.id,
    )
    if not resume_row or not (resume_row.file or "").strip():
        raise RegisterException(message="请先在我的简历页上传并选择有效的简历附件")

    exists = await PositionApplication.get_or_none(
        position_id=position.id,
        job_seeker_id=job_seeker.id,
    )
    if exists:
        raise RegisterException(message="您已投递过该职位，可在「投递记录」查看进度")

    file_url = resume_row.file.strip()
    file_name = file_url.split("/")[-1] if "/" in file_url else file_url

    app_row = await PositionApplication.create(
        company_id=company.id,
        position_id=position.id,
        job_seeker_id=job_seeker.id,
        user_id=user.id,
        resume_file_id=resume_row.id,
        resume_file_url=file_url,
        resume_file_name=file_name[:255],
        status=PositionApplicationStatusEnum.APPLIED,
    )
    position.resume_count += 1
    await position.save(update_fields=["resume_count", "updated_at"])

    return success_response(
        data=_application_to_candidate_item(app_row, position, company),
        message="投递成功，企业 HR 将尽快查看您的简历",
    )


async def list_my_applications(current_user: str) -> Any:
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="请先登录")
    job_seeker = await ensure_job_seeker(user)
    if not job_seeker:
        raise LoginException(message="当前账号不是求职者")

    rows = (
        await PositionApplication.filter(job_seeker_id=job_seeker.id)
        .order_by("-id")
        .prefetch_related("position", "company")
    )
    items = []
    for row in rows:
        pos = row.position
        comp = row.company
        if pos and comp:
            items.append(_application_to_candidate_item(row, pos, comp))
    return success_response(data={"list": items}, message="ok")


def _application_to_candidate_item(
    row: PositionApplication, position: CompanyPosition, company: Company
) -> dict[str, Any]:
    st = row.status.value if hasattr(row.status, "value") else str(row.status)
    pub = position.published_at or position.created_at
    return {
        "id": row.id,
        "jobId": position.id,
        "companyId": company.id,
        "positionTitle": position.title,
        "companyName": company.company_name or "",
        "industry": company.industry or "",
        "scale": company.company_size or "",
        "city": position.city or "",
        "district": position.district or "",
        "salaryMin": position.salary_min,
        "salaryMax": position.salary_max,
        "salaryMonth": position.salary_month,
        "status": _STATUS_LABEL.get(st, st),
        "statusCode": st,
        "deliverTime": int(row.created_at.timestamp() * 1000) if row.created_at else 0,
        "feedback": row.company_remark or "",
        "resumeFileUrl": row.resume_file_url or "",
    }
