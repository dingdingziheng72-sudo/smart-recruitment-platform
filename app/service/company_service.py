import asyncio
import datetime
import json
import re
from datetime import date, datetime as dt
from typing import Any

from fastapi import UploadFile
from tortoise.transactions import in_transaction

from app.models import User, Company, CompanyQualification, CompanyTeamMember
from app.models.company import CompanyCertificationStatusEnum
from app.schemas.company import CompanyLogin
from app.utils.exceptions import FileException, LoginException, RegisterException
from app.utils.jwt_util import generate_token
from app.utils.oss_util import AliyunOSSTool
from app.utils.passlib_util import content_hash, verify_password
from app.utils.response_util import success_response
from app.core.logging import logger
from app.core.mq_context import get_mq
from app.core.company_cert_constants import COMPANY_CERT_OCR_QUEUE

DEFAULT_COMPANY_PASSWORD = "123456"


def _parse_ocr_compare_detail(company: Company) -> dict[str, Any] | None:
    raw = getattr(company, "ocr_compare_detail", None)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None


def _ocr_debug_payload(company: Company) -> dict[str, Any]:
    detail = _parse_ocr_compare_detail(company)
    return {
        "ocrRawText": getattr(company, "ocr_raw_text", None) or "",
        "ocrCompareDetail": detail,
        "submittedInfo": {
            "companyName": company.company_name,
            "unifiedSocialCreditCode": company.unified_social_credit_code,
            "legalPerson": company.legal_person,
        },
    }


async def _run_company_cert_ocr_background(company_id: int) -> None:
    """MQ 不可用时的本进程后台 OCR（与队列消费者调用同一套逻辑）。"""
    try:
        from app.service.company_ocr_audit_service import process_company_certification_ocr

        await process_company_certification_ocr(company_id)
    except Exception:
        logger.exception("后台 OCR 任务异常 company_id=%s", company_id)


async def schedule_company_cert_ocr(company_id: int) -> None:
    """
    触发企业营业执照 OCR：优先 RabbitMQ；若 channel 未就绪或发布失败，则本进程 create_task 执行。
    避免「MQ 启动超时跳过消费者」时 status 长期卡在 pending。
    """
    payload = json.dumps({"company_id": company_id})
    try:
        mq = get_mq()
        if mq.channel is not None:
            await mq.publish(COMPANY_CERT_OCR_QUEUE, payload)
            logger.info("企业认证 OCR 已入队 RabbitMQ company_id=%s", company_id)
            return
    except Exception as e:
        logger.warning(
            "RabbitMQ 入队失败，改由本进程后台执行 OCR company_id=%s: %s",
            company_id,
            e,
        )
    asyncio.create_task(_run_company_cert_ocr_background(company_id))
    logger.info("企业认证 OCR 已提交本进程后台任务 company_id=%s", company_id)


def _fmt_dt(value: Any) -> str:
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


def _form_str(form: Any, key: str, default: str = "") -> str:
    v = form.get(key)
    if v is None:
        return default
    if hasattr(v, "read"):
        return default
    return str(v).strip()


def _parse_establishment_date(raw: str) -> datetime.date | None:
    if not raw:
        return None
    s = str(raw).strip()[:10]
    if len(s) < 10:
        return None
    try:
        return datetime.date.fromisoformat(s)
    except ValueError as e:
        raise RegisterException(message="成立日期格式不正确") from e


async def _upload_to_oss(oss: AliyunOSSTool, uf: UploadFile) -> str:
    content = await uf.read()
    if not content:
        raise FileException(message="文件内容为空")
    name = uf.filename or "file"
    ok, result = oss.upload_single_file(
        file_content=content,
        filename=name,
        oss_path="boss/company/",
        unique_filename=True,
    )
    if not ok:
        raise FileException(message="文件上传失败", data=result)
    url = result.get("access_url")
    if not url:
        raise FileException(message="上传成功但未返回访问地址")
    return url


async def submit_company_certification(form: Any, oss: AliyunOSSTool):
    """
    企业「注册 + 认证申请」：填写企业信息 + 资质材料后一次性提交。
    以资质材料中的 contact_phone 作为登录账号（User.phone / User.username），默认密码 123456。
    """
    contact_phone = _form_str(form, "contactPhone")
    if not re.match(r"^1[3-9]\d{9}$", contact_phone):
        raise RegisterException(message="请输入正确的联系电话（登录账号）")

    if await User.filter(phone=contact_phone).exists():
        raise RegisterException(message="该手机号已注册，请直接登录")

    company_name = _form_str(form, "companyName")
    uscc = _form_str(form, "unifiedSocialCreditCode")
    if not company_name or not uscc:
        raise RegisterException(message="企业名称与统一社会信用代码不能为空")
    if not re.match(r"^[0-9A-HJ-NPQRTUWXY]{18}$", uscc):
        raise RegisterException(message="统一社会信用代码格式不正确")

    legal_person = _form_str(form, "legalPerson")
    registered_capital = _form_str(form, "registeredCapital")
    industry = _form_str(form, "industry")
    company_size = _form_str(form, "companySize")
    headquarters = _form_str(form, "headquarters")
    business_scope = _form_str(form, "businessScope")
    if not all(
        [legal_person, registered_capital, industry, company_size, headquarters, business_scope]
    ):
        raise RegisterException(message="请填写完整的企业信息")

    est_raw = _form_str(form, "establishmentDate")
    establishment_date = _parse_establishment_date(est_raw)
    if establishment_date is None:
        raise RegisterException(message="请选择成立日期")

    registration_status = _form_str(form, "registrationStatus") or "存续"
    financing_stage = _form_str(form, "financingStage") or None
    website = _form_str(form, "website") or None

    contact_name = _form_str(form, "contactName")
    contact_email = _form_str(form, "contactEmail")
    if not contact_name or not contact_email:
        raise RegisterException(message="请填写联系人姓名与联系邮箱")

    bl = form.get("business_license")
    front = form.get("id_card_front")
    back = form.get("id_card_back")
    org = form.get("organization_code")

    if not bl or not hasattr(bl, "read"):
        raise RegisterException(message="请上传营业执照")
    if not front or not hasattr(front, "read"):
        raise RegisterException(message="请上传法人身份证正面")
    if not back or not hasattr(back, "read"):
        raise RegisterException(message="请上传法人身份证反面")

    license_url = await _upload_to_oss(oss, bl)
    front_url = await _upload_to_oss(oss, front)
    back_url = await _upload_to_oss(oss, back)
    org_url = None
    if org and hasattr(org, "read"):
        org_url = await _upload_to_oss(oss, org)

    now = datetime.datetime.now()
    email_val = contact_email if contact_email else None

    qual: CompanyQualification | None = None
    user: User | None = None
    async with in_transaction():
        user = await User.create(
            username=contact_phone,
            avatar="",
            email=email_val,
            phone=contact_phone,
            password=content_hash(DEFAULT_COMPANY_PASSWORD),
            user_type=1,
        )
        company = await Company.create(
            user=user,
            company_name=company_name,
            unified_social_credit_code=uscc,
            legal_person=legal_person,
            registered_capital=registered_capital,
            establishment_date=establishment_date,
            registration_status=registration_status,
            industry=industry,
            company_size=company_size,
            financing_stage=financing_stage,
            headquarters=headquarters,
            business_scope=business_scope,
            website=website,
            certification_status=CompanyCertificationStatusEnum.PENDING,
            submitted_at=now,
        )
        qual = await CompanyQualification.create(
            user=user,
            contact_name=contact_name,
            contact_phone=contact_phone,
            contact_email=contact_email,
            business_license_url=license_url,
            id_card_front_url=front_url,
            id_card_back_url=back_url,
            organization_code_url=org_url,
        )

    assert user is not None and qual is not None
    await qual.sync_contact_to_user()

    await schedule_company_cert_ocr(company.id)

    token = generate_token(user.id, user.username or user.phone)
    logger.info(f"企业认证申请已提交并创建账号: user_id={user.id}, phone={contact_phone}")
    return success_response(
        data={
            "token": token,
            "phone": user.phone,
            "username": user.username or user.phone,
            "company_id": company.id,
            "company_user_id": user.id,
            "user_type": user.user_type,
            "avatar": user.avatar or "",
            "certification_status": CompanyCertificationStatusEnum.PENDING.value,
            "ocrVerificationPassed": False,
        },
        message="提交成功，已为您创建企业账号（初始密码 123456），请登录后尽快修改密码",
    )


async def company_certification_status(user: User | None):
    """未登录或非企业 token：not_submitted；已登录企业：返回真实认证进度。"""
    empty: dict[str, Any] = {
        "status": "not_submitted",
        "submitTime": "",
        "approveTime": "",
        "rejectReason": "",
        "ocrVerificationPassed": False,
        "ocrVerificationMessage": "",
    }
    if not user:
        return success_response(data=empty, message="ok")
    company = await Company.get_or_none(user_id=user.id)
    membership = await CompanyTeamMember.get_or_none(user_id=user.id)
    is_team_member = False
    if not company and membership:
        company = await Company.get_or_none(id=membership.company_id)
        is_team_member = True
    elif company and membership:
        is_team_member = not bool(membership.is_owner)
    if not company:
        return success_response(data=empty, message="ok")

    st = company.certification_status
    val = st.value if hasattr(st, "value") else str(st)
    ocr_db = bool(getattr(company, "ocr_verification_passed", False))
    data = {
        **empty,
        "submitTime": _fmt_dt(company.submitted_at),
        "isTeamMember": is_team_member,
        "companyName": company.company_name or "",
        "teamRole": (membership.role if membership else "") or "",
    }

    if val == CompanyCertificationStatusEnum.PENDING.value:
        data["status"] = "pending"
        data["ocrVerificationPassed"] = False
        data["ocrVerificationMessage"] = (
            "已提交认证，系统正通过 RabbitMQ 消息队列调用本地 OCR 比对营业执照，请稍候刷新本页。"
        )
    elif val == CompanyCertificationStatusEnum.MANUAL_PENDING.value:
        data["status"] = "manual_pending"
        data["ocrVerificationPassed"] = ocr_db
        data["ocrVerificationMessage"] = (
            "OCR 自动比对已通过，请等待管理员终审"
            if ocr_db
            else "OCR 已完成（部分项未通过自动比对），请等待管理员人工审核"
        )
        data.update(_ocr_debug_payload(company))
    elif val == CompanyCertificationStatusEnum.REJECTED.value:
        data["status"] = "rejected"
        data["rejectReason"] = company.reject_reason or ""
        data["ocrVerificationPassed"] = False
        data["ocrVerificationMessage"] = "管理员已驳回本次认证申请"
        data.update(_ocr_debug_payload(company))
    elif val == CompanyCertificationStatusEnum.APPROVED.value:
        data["status"] = "approved"
        data["ocrVerificationPassed"] = True
        data["ocrVerificationMessage"] = (
            "所属企业已通过平台认证"
            if is_team_member
            else "OCR识别校验信息成功"
        )
        data["approveTime"] = _fmt_dt(company.reviewed_at)
    else:
        data["status"] = "not_submitted"

    # 团队成员无独立认证单：随所属企业状态，已通过则视为可进工作台
    if is_team_member and val != CompanyCertificationStatusEnum.APPROVED.value:
        if val == CompanyCertificationStatusEnum.REJECTED.value:
            data["status"] = "rejected"
            data["rejectReason"] = company.reject_reason or "所属企业认证未通过"
            data["ocrVerificationMessage"] = "所属企业未通过认证，成员暂无法使用系统"
        elif val == CompanyCertificationStatusEnum.PENDING.value:
            data["status"] = "pending"
            data["ocrVerificationMessage"] = "所属企业认证审核中，请稍后再试"
        elif val == CompanyCertificationStatusEnum.MANUAL_PENDING.value:
            data["status"] = "manual_pending"
            data["ocrVerificationMessage"] = "所属企业待平台终审，请稍后再试"
        else:
            data["status"] = "not_submitted"
            data["ocrVerificationMessage"] = "所属企业尚未完成认证"

    return success_response(data=data, message="ok")


async def save_company_ocr_for_manual_review(
    company: Company,
    *,
    auto_passed: bool,
    ocr_raw_text: str = "",
    ocr_compare_detail: dict[str, Any] | None = None,
) -> None:
    """
    OCR 跑完后一律进入待人工终审，不自动驳回；由管理员在管理端通过或驳回。
    auto_passed=True 表示三项自动比对均通过，False 表示存在不一致或引擎异常（详见明细）。
    """
    company.certification_status = CompanyCertificationStatusEnum.MANUAL_PENDING
    company.reject_reason = None
    company.reviewed_at = None
    company.ocr_verification_passed = bool(auto_passed)
    company.ocr_raw_text = ocr_raw_text or ""
    if ocr_compare_detail is not None:
        company.ocr_compare_detail = json.dumps(ocr_compare_detail, ensure_ascii=False)
    await company.save(
        update_fields=[
            "certification_status",
            "reject_reason",
            "reviewed_at",
            "ocr_verification_passed",
            "ocr_raw_text",
            "ocr_compare_detail",
            "updated_at",
        ]
    )
    logger.info(
        "OCR 完成，待管理员人工审核 company_id=%s auto_passed=%s",
        company.id,
        auto_passed,
    )


async def retry_company_certification_ocr_for_user(user: User):
    """
    OCR 自动驳回后，在不删账号的前提下重新排队识别（状态 pending + 触发 OCR）。
    人工驳回（ocr_verification_passed=True）不可使用本接口。
    """
    company = await Company.get_or_none(user_id=user.id)
    if not company:
        raise RegisterException(message="未找到企业认证记录")
    st = company.certification_status
    val = st.value if hasattr(st, "value") else str(st)
    if val != CompanyCertificationStatusEnum.REJECTED.value:
        raise RegisterException(message="仅认证未通过时可重新识别")
    if bool(getattr(company, "ocr_verification_passed", False)):
        raise RegisterException(message="人工驳回后请使用「重新申请」清除账号后再次注册")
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
    await schedule_company_cert_ocr(company.id)
    return success_response(
        data={"status": "pending"},
        message="已重新提交 OCR 识别，请在本页等待约 1～3 分钟",
    )


async def abandon_company_certification(user: User):
    """用户在企业端点击「重新申请」：删除企业账号及关联数据。"""
    await remove_company_account_for_failed_certification(int(user.id), "用户重新申请")
    return success_response(message="已清除本次认证记录，请重新填写并提交")


async def remove_company_account_for_failed_certification(user_id: int, log_reason: str | None = None) -> None:
    """
    企业认证未通过（OCR 或人工驳回）：删除 User 表中企业账号。
    Company / CompanyQualification 随外键级联删除，等价于「注册未成功、无企业账号」。
    """
    try:
        rid = int(user_id)
    except (TypeError, ValueError):
        return
    if rid < 1:
        return
    summary = (log_reason or "").strip() or "(无)"
    logger.warning("企业认证未通过，删除企业账号 user_id=%s，原因: %s", rid, summary[:400])
    deleted = await User.filter(id=rid, user_type=1).delete()
    if not deleted:
        logger.warning("删除企业账号时未找到记录 user_id=%s（可能已删除）", rid)


async def company_login(request: CompanyLogin):
    user = await User.filter(phone=request.phone, user_type=1).first()
    if not user:
        raise LoginException(message="用户不存在或不是企业账号，请先完成企业认证注册")
    if not user.password:
        raise LoginException(message="该账号尚未设置密码，请联系管理员")
    if not verify_password(request.password, user.password):
        raise LoginException(message="密码错误")

    company_row = await Company.get_or_none(user_id=user.id)
    team_membership = await CompanyTeamMember.get_or_none(user_id=user.id)
    if not company_row and team_membership:
        company_row = await Company.get_or_none(id=team_membership.company_id)
    is_team_sub_account = company_row is not None and await Company.get_or_none(user_id=user.id) is None

    if company_row:
        cs = company_row.certification_status
        cert_st = cs.value if hasattr(cs, "value") else str(cs)
        if is_team_sub_account:
            if cert_st != CompanyCertificationStatusEnum.APPROVED.value:
                raise LoginException(message="所属企业尚未通过平台认证，成员账号暂无法登录")
            if not user.status:
                raise LoginException(message="您的账号已被禁用，请联系企业管理员")
        elif cert_st == CompanyCertificationStatusEnum.REJECTED.value:
            tip = (company_row.reject_reason or "认证未通过").strip()
            raise LoginException(
                message=f"企业认证未通过：{tip}。请从登录页进入「立即注册/企业认证」查看详情并重新申请。"
            )
        elif cert_st not in (
            CompanyCertificationStatusEnum.APPROVED.value,
            CompanyCertificationStatusEnum.MANUAL_PENDING.value,
        ):
            if cert_st == CompanyCertificationStatusEnum.PENDING.value:
                raise LoginException(message="企业认证审核中，请稍后在企业认证页查看进度")
            raise LoginException(message="请先完成企业认证并通过审核后再登录")
    elif team_membership:
        raise LoginException(message="所属企业不存在，请联系管理员")
    else:
        raise LoginException(message="用户不存在或不是企业账号，请先完成企业认证注册")

    token = generate_token(user.id, user.username or user.phone)
    cert_status = ""
    company_pk: int | None = None
    ocr_ok = False
    member_role = ""
    display_name = user.username or user.phone or ""
    department = ""
    if company_row:
        cs = company_row.certification_status
        cert_status = cs.value if hasattr(cs, "value") else str(cs)
        company_pk = company_row.id
        ocr_ok = bool(getattr(company_row, "ocr_verification_passed", False))
    if team_membership:
        member_role = team_membership.role or ""
        department = team_membership.department or ""
        if (team_membership.member_name or "").strip():
            display_name = team_membership.member_name.strip()
    elif company_row and not is_team_sub_account:
        qual = await CompanyQualification.get_or_none(user_id=user.id)
        if qual and (qual.contact_name or "").strip():
            display_name = qual.contact_name.strip()
    logger.info(f"企业账号登录成功: user_id={user.id}")
    return success_response(
        data={
            "token": token,
            "phone": user.phone,
            "username": user.username or user.phone,
            "company_user_id": user.id,
            "company_id": company_pk,
            "user_type": user.user_type,
            "avatar": user.avatar or "",
            "certification_status": cert_status,
            "ocrVerificationPassed": ocr_ok,
            "teamRole": member_role,
            "displayName": display_name,
            "department": department,
            "isTeamMember": is_team_sub_account,
            "companyName": company_row.company_name if company_row else "",
        },
        message="登录成功",
    )

