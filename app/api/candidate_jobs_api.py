"""求职者端职位浏览与投递（列表/详情可匿名，投递需登录）。"""

from fastapi import APIRouter, Depends, Query

from app.core.depends import get_current_user
from app.schemas.position_application import JobApplyRequest
from app.service import candidate_job_service

candidate_jobs_router = APIRouter(tags=["求职者职位"])


@candidate_jobs_router.get("/candidate/jobs", summary="在招职位列表（公开）")
async def list_jobs(
    keyword: str = Query("", description="职位/公司关键字"),
    city: str = Query("", description="城市"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=50),
):
    return await candidate_job_service.list_public_jobs(
        keyword=keyword, city=city, page=page, page_size=page_size
    )


@candidate_jobs_router.get("/candidate/jobs/{position_id}", summary="职位详情（公开）")
async def job_detail(position_id: int):
    return await candidate_job_service.get_public_job_detail(position_id)


@candidate_jobs_router.post("/candidate/jobs/{position_id}/apply", summary="投递简历附件")
async def apply_job(
    position_id: int,
    body: JobApplyRequest,
    current_user: str = Depends(get_current_user),
):
    return await candidate_job_service.apply_job(current_user, position_id, body)


@candidate_jobs_router.get("/candidate/applications", summary="我的投递记录")
async def my_applications(current_user: str = Depends(get_current_user)):
    return await candidate_job_service.list_my_applications(current_user)
