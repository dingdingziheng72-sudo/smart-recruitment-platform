from fastapi import APIRouter, Depends, Query

from app.core.depends import get_current_admin_user
from app.schemas.admin import AdminLogin, AdminRejectCertification
from app.service import admin_service
from app.utils.response_util import success_response

admin_router = APIRouter(tags=["管理端"])


@admin_router.get("/admin/ping", summary="管理端路由探针（无需登录）")
async def admin_ping():
    """用于确认 Vite /api 代理是否指向本仓库后端；勿依赖此接口做安全边界。"""
    return success_response(data={"app": "bossprogram", "scope": "admin"}, message="pong")


@admin_router.post("/admin/login", summary="管理员登录")
async def admin_login(request: AdminLogin):
    return await admin_service.admin_login(request)


@admin_router.get("/admin/company-certifications", summary="企业认证列表")
async def list_company_certifications(
    status: str | None = Query(None, description="pending/manual_pending/rejected/approved/all"),
    keyword: str | None = Query(None, description="企业名称模糊搜索"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    _admin: str = Depends(get_current_admin_user),
):
    return await admin_service.list_company_certifications(
        status=status, keyword=keyword, page=page, page_size=page_size
    )


@admin_router.get("/admin/company-certifications/{company_id}", summary="企业认证详情")
async def get_company_certification_detail(
    company_id: str,
    _admin: str = Depends(get_current_admin_user),
):
    return await admin_service.get_company_certification_detail(admin_service.parse_company_path_id(company_id))


@admin_router.post("/admin/company-certifications/{company_id}/approve", summary="企业认证人工通过")
async def approve_company_certification(
    company_id: str,
    _admin: str = Depends(get_current_admin_user),
):
    return await admin_service.approve_company_certification(admin_service.parse_company_path_id(company_id))


@admin_router.post("/admin/company-certifications/{company_id}/reject", summary="企业认证人工驳回")
async def reject_company_certification(
    company_id: str,
    body: AdminRejectCertification,
    _admin: str = Depends(get_current_admin_user),
):
    return await admin_service.reject_company_certification(admin_service.parse_company_path_id(company_id), body.reason)


@admin_router.post("/admin/company-certifications/{company_id}/retry-ocr", summary="重新触发企业认证 OCR")
async def retry_company_certification_ocr(
    company_id: str,
    _admin: str = Depends(get_current_admin_user),
):
    """pending 卡住时由管理员手动触发（MQ 或本进程后台 OCR）。"""
    return await admin_service.retry_company_certification_ocr(
        admin_service.parse_company_path_id(company_id)
    )
