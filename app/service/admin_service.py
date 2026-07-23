import datetime
from datetime import date, datetime as dt
from typing import Any

from app.models import User, Company, CompanyQualification
from app.models.company import CompanyCertificationStatusEnum
from app.schemas.admin import AdminLogin
from app.utils.exceptions import LoginException, RegisterException
from app.utils.jwt_util import generate_token
from app.utils.passlib_util import content_hash, verify_password
from app.utils.response_util import success_response
from app.core.logging import logger
from app.service.company_service import (
    _parse_ocr_compare_detail,
    remove_company_account_for_failed_certification,
)

# 预置管理员占位手机号（需全局唯一）
ADMIN_RESERVED_PHONE = "19900000000"


def parse_company_path_id(company_id: str) -> int:
    """路径中的企业主键必须为十进制正整数（避免「company_001」等演示 ID 在路由层直接 422/400）。"""
    s = (company_id or "").strip()
    if not s.isdigit():
        raise RegisterException(
            message="企业ID无效：请从侧栏「企业认证审核」列表打开真实企业（数字ID）。"
            "「企业管理」页当前为演示数据，无法打开审核。",
        )
    n = int(s)
    if n < 1:
        raise RegisterException(message="企业ID无效")
    return n


def _certification_status_str(company: Company) -> str:
    """DB 枚举异常或旧数据时避免读属性直接崩掉。"""
    try:
        cs = company.certification_status
        if hasattr(cs, "value"):
            return str(cs.value)
        return str(cs)
    except Exception:
        return "unknown"


def _ocr_auto_passed(company: Company) -> bool:
    """OCR 自动比对是否三项均通过（与是否人工通过认证无关）。"""
    return bool(getattr(company, "ocr_verification_passed", False))


def _ocr_stage_message(company: Company) -> str:
    st = _certification_status_str(company)
    auto_ok = _ocr_auto_passed(company)
    if st == CompanyCertificationStatusEnum.PENDING.value:
        return "已入队：RabbitMQ 将触发本地 Ollama OCR，比对营业执照与填报企业名称、统一社会信用代码、法人代表。"
    if st == CompanyCertificationStatusEnum.MANUAL_PENDING.value:
        detail = _parse_ocr_compare_detail(company)
        summary = (detail or {}).get("summary") or ""
        if auto_ok:
            return "OCR 自动比对已全部通过，请核对资质材料后点击「通过」或「拒绝」。"
        base = "OCR 自动比对存在不一致或异常，请结合下方明细人工裁定（通过 / 拒绝）。"
        return f"{base} {summary}".strip() if summary else base
    if st == CompanyCertificationStatusEnum.REJECTED.value:
        return "管理员已人工驳回本次认证。"
    if st == CompanyCertificationStatusEnum.APPROVED.value:
        return "管理员已人工通过；OCR 自动比对" + ("已通过。" if auto_ok else "存在不一致项（已人工放行）。")
    return ""


async def ensure_admin_user() -> None:
    """启动时确保存在 user_type=管理员、username=admin 的账号（密码 123456）。"""
    if await User.filter(username="admin", user_type=2).exists():
        return
    phone = ADMIN_RESERVED_PHONE
    n = 0
    while await User.filter(phone=phone).exists():
        n += 1
        phone = str(19900000000 + n)
        if n > 50:
            logger.error("无法为管理员分配唯一手机号，跳过创建 admin")
            return

    await User.create(
        username="admin",
        phone=phone,
        email="admin@local",
        password=content_hash("123456"),
        user_type=2,
        avatar="",
    )
    logger.info(f"已创建预置管理员 admin，手机号占位 {phone}")


async def admin_login(request: AdminLogin):
    user = await User.get_or_none(username=request.username.strip(), user_type=2)
    if not user:
        raise LoginException(message="账号或密码错误")
    if not user.password or not verify_password(request.password, user.password):
        raise LoginException(message="账号或密码错误")
    token = generate_token(user.id, user.username or "")
    return success_response(
        data={
            "token": token,
            "username": user.username,
            "admin_user_id": user.id,
        },
        message="登录成功",
    )


def _fmt_dt(value: Any) -> str:
    """统一日期时间输出，避免 JSON 序列化或前端展示异常。"""
    if value is None:
        return ""
    if isinstance(value, dt):
        try:
            return value.isoformat(sep=" ")
        except TypeError:
            return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat(sep=" ")  # type: ignore[call-arg]
        except TypeError:
            try:
                return value.isoformat()
            except Exception:
                return str(value)
    return str(value)


async def _get_company_by_path_id(company_id: int) -> Company | None:
    """
    路径参数兼容：
    - 首选 enterprise_company 主键 id（列表页、规范调用）；
    - 若无记录再按 user_id 匹配（避免与注册返回的 company_user_id 混淆导致「企业不存在」）。
    """
    c = await Company.get_or_none(id=company_id)
    if c:
        return c
    return await Company.get_or_none(user_id=company_id)


def _company_to_list_item(c: Company) -> dict[str, Any]:
    return {
        "id": c.id,
        "company_name": c.company_name,
        "legal_person": c.legal_person,
        "unified_social_credit_code": c.unified_social_credit_code,
        "industry": c.industry,
        "certification_status": _certification_status_str(c),
        "submitted_at": _fmt_dt(c.submitted_at),
        "reject_reason": c.reject_reason or "",
    }


async def list_company_certifications(
    status: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 10,
):
    q = Company.all().order_by("-id")
    if status and status != "all":
        try:
            st = CompanyCertificationStatusEnum(status)
            q = q.filter(certification_status=st)
        except ValueError:
            pass
    kw = (keyword or "").strip()
    if kw:
        q = q.filter(company_name__icontains=kw)
    total = await q.count()
    offset = max(0, (page - 1) * page_size)
    rows = await q.offset(offset).limit(page_size)
    items = [_company_to_list_item(c) for c in rows]
    return success_response(
        data={"total": total, "list": items, "page": page, "page_size": page_size},
        message="ok",
    )


async def get_company_certification_detail(company_id: int):
    """管理员查看企业认证详情；内部异常转为 RegisterException，避免前端只看到「失败」。"""
    try:
        company = await _get_company_by_path_id(company_id)
        if not company:
            raise RegisterException(
                message=(
                    f"企业不存在（id={company_id}）：请先在 MySQL 执行 "
                    "SELECT id,company_name,certification_status FROM enterprise_company; "
                    "若无记录，说明尚未提交认证，或 OCR/人工驳回后账号已删除（注册未成功）。"
                    "请从侧栏「企业认证审核」列表点「审核」，勿手写 URL 中的 id。"
                )
            )
        uid = getattr(company, "user_id", None)
        if uid is None:
            raise RegisterException(message="企业数据缺少关联用户，无法展示详情")
        user = await User.get_or_none(id=int(uid))
        qual = await CompanyQualification.get_or_none(user_id=int(uid))
        data: dict[str, Any] = {
            "id": company.id,
            "company_name": company.company_name,
            "unified_social_credit_code": company.unified_social_credit_code,
            "legal_person": company.legal_person,
            "registered_capital": company.registered_capital,
            "establishment_date": _fmt_dt(company.establishment_date)
            if company.establishment_date
            else "",
            "registration_status": company.registration_status,
            "industry": company.industry,
            "company_size": company.company_size,
            "financing_stage": company.financing_stage or "",
            "headquarters": company.headquarters,
            "business_scope": company.business_scope,
            "website": company.website or "",
            "certification_status": _certification_status_str(company),
            "submitted_at": _fmt_dt(company.submitted_at),
            "reject_reason": company.reject_reason or "",
            "reviewed_at": _fmt_dt(company.reviewed_at),
            "contact_phone": (user.phone or "") if user else "",
            "ocr_verification_passed": _ocr_auto_passed(company),
            "ocr_verification_flag": _ocr_auto_passed(company),
            "ocr_stage_message": _ocr_stage_message(company),
            "ocr_raw_text": getattr(company, "ocr_raw_text", None) or "",
            "ocr_compare_detail": None,
            "qualification": None,
        }
        data["ocr_compare_detail"] = _parse_ocr_compare_detail(company)
        if qual:
            data["qualification"] = {
                "contact_name": qual.contact_name,
                "contact_phone": qual.contact_phone,
                "contact_email": qual.contact_email,
                "business_license_url": qual.business_license_url or "",
                "id_card_front_url": qual.id_card_front_url or "",
                "id_card_back_url": qual.id_card_back_url or "",
                "organization_code_url": qual.organization_code_url or "",
            }
        return success_response(data=data, message="ok")
    except RegisterException:
        raise
    except Exception as e:
        logger.exception(f"get_company_certification_detail 失败 company_id={company_id}")
        raise RegisterException(
            message=f"企业认证详情查询失败：{type(e).__name__}：{e}",
        ) from e


async def approve_company_certification(company_id: int):
    """人工通过企业认证；非业务异常转为 RegisterException，便于前端展示原因。"""
    try:
        company = await _get_company_by_path_id(company_id)
        if not company:
            raise RegisterException(message="企业不存在")
        st = _certification_status_str(company)
        if st != CompanyCertificationStatusEnum.MANUAL_PENDING.value:
            raise RegisterException(
                message="仅「待人工终审」状态可通过（需先完成 OCR 并查看比对明细）"
            )
        company.certification_status = CompanyCertificationStatusEnum.APPROVED
        company.reviewed_at = datetime.datetime.now()
        company.reject_reason = None
        await company.save(
            update_fields=["certification_status", "reviewed_at", "reject_reason", "updated_at"]
        )
        return success_response(data={"id": company.id}, message="已通过企业认证")
    except RegisterException:
        raise
    except Exception as e:
        logger.exception(f"approve_company_certification 失败 company_id={company_id}")
        raise RegisterException(
            message=f"企业认证审核通过失败：{type(e).__name__}：{e}",
        ) from e


async def retry_company_certification_ocr(company_id: int):
    """对待 OCR（pending）或待人工终审（manual_pending）重新触发 OCR。"""
    company = await _get_company_by_path_id(company_id)
    if not company:
        raise RegisterException(message="企业不存在")
    st = _certification_status_str(company)
    if st == CompanyCertificationStatusEnum.REJECTED.value:
        raise RegisterException(message="已人工驳回，请让企业端重新申请注册")
    if st == CompanyCertificationStatusEnum.MANUAL_PENDING.value:
        company.certification_status = CompanyCertificationStatusEnum.PENDING
        company.reject_reason = None
        company.ocr_verification_passed = False
        company.ocr_raw_text = None
        company.ocr_compare_detail = None
        company.reviewed_at = None
        await company.save(
            update_fields=[
                "certification_status",
                "reject_reason",
                "ocr_verification_passed",
                "ocr_raw_text",
                "ocr_compare_detail",
                "reviewed_at",
                "updated_at",
            ]
        )
    elif st != CompanyCertificationStatusEnum.PENDING.value:
        raise RegisterException(message="仅「待 OCR」或「待人工终审」可重新触发识别")
    from app.service.company_service import schedule_company_cert_ocr

    await schedule_company_cert_ocr(company.id)
    return success_response(
        data={"id": company.id},
        message="已触发 OCR，请查看后端日志；约 1～3 分钟后刷新本页或列表",
    )


async def reject_company_certification(company_id: int, reason: str):
    """管理员人工驳回（仅待人工终审）；标记驳回原因后删除企业账号。"""
    try:
        company = await _get_company_by_path_id(company_id)
        if not company:
            raise RegisterException(message="企业不存在")
        st = _certification_status_str(company)
        if st == CompanyCertificationStatusEnum.APPROVED.value:
            raise RegisterException(message="已通过的企业不能驳回")
        if st == CompanyCertificationStatusEnum.REJECTED.value:
            raise RegisterException(message="该企业已处于驳回状态")
        if st != CompanyCertificationStatusEnum.MANUAL_PENDING.value:
            raise RegisterException(message="仅「待人工终审」状态可人工驳回（请先等待 OCR 完成）")
        text = (reason or "").strip()
        if len(text) < 2:
            raise RegisterException(message="请填写驳回原因（至少 2 个字）")
        uid = int(company.user_id)
        logger.warning("管理员驳回企业认证 company_id=%s user_id=%s: %s", company.id, uid, text[:400])
        await remove_company_account_for_failed_certification(uid, text)
        return success_response(data={"id": company.id}, message="已驳回企业认证，该企业账号已从系统中移除")
    except RegisterException:
        raise
    except Exception as e:
        logger.exception(f"reject_company_certification 失败 company_id={company_id}")
        raise RegisterException(
            message=f"企业认证驳回失败：{type(e).__name__}：{e}",
        ) from e
