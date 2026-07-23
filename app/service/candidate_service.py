import random
import time
import datetime

from app.models import User, ThirdPart, JobSeekerRealName
from app.models.candidate import (
    ThirdPartTypeEnum,
    RealNameStatusEnum,
    JobSeeker,
    CandidateResume,
    WorkHistory,
    Education,
    ProjectHistory,
    Skill,
    ResumeFile,
)
from app.utils.exceptions import LoginException, SendCodeException, RegisterException, RealNameException
from app.schemas.candidate import (
    CandidateLogin,
    SendCode,
    Register,
    CodeLogin,
    ForgotPassword,
    CandidateBasicInfoUpdate,
    ResumeSubItemBody,
    ResumeAttachmentRegister,
    WorkHistoryCreate,
    WorkHistoryUpdate,
)
from app.utils.jwt_util import generate_token
from app.core.logging import logger
from app.utils.response_util import success_response
from app.utils.passlib_util import content_hash, verify_password
from app.service.job_seeker_service import ensure_job_seeker, sync_candidate_resume_phone
from app.service.resume_completeness_service import compute_resume_completeness
from app.utils.aliyun_realname_util import AliyunRealNameTool
from app.config.setting import settings

_sms_redis_client = None


def _get_sms_redis():
    """惰性连接；模块 import 阶段不建连，避免 Redis 未启动时拖死整个进程。"""
    global _sms_redis_client
    if _sms_redis_client is None:
        import redis as redis_lib

        _sms_redis_client = redis_lib.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=settings.REDIS_DB,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
    return _sms_redis_client


def _user_type_text(user_type: int) -> str:
    if user_type == 1:
        return "company"
    return "job_seeker"

async def login(request: CandidateLogin):
    user = await User.filter(phone=request.phone, user_type=request.user_type).first()
    if not user:
        raise LoginException(message="用户不存在")
    if not user.password:
        raise LoginException(message="该账号尚未设置密码，请使用验证码或第三方登录")
    if not verify_password(request.password, user.password):
        raise LoginException(message="密码错误")
    # 登录成功,生成jwt
    token = generate_token(user.id, user.phone)
    logger.info(f"账号密码验证成功，生成token:{token}")
    return success_response(
        data={
            "token": token,
            "phone": user.phone,
            "candidate_id": user.id,
            "avatar": user.avatar
        },
        message="登录成功",
    )

async def send_code(request: SendCode):
    user_exists = await User.filter(phone=request.phone).exists()

    if request.scene == "register" and user_exists:
        register_exists_message="手机号已存在,不能注册"
        raise SendCodeException(message=register_exists_message)

    if request.scene == "login" and not user_exists:
        login_not_exists_message="手机号不存在,请先注册"
        raise SendCodeException(message=login_not_exists_message)

    if request.scene == "forget_password":
        if not await User.filter(phone=request.phone, user_type=request.user_type).exists():
            raise SendCodeException(message="手机号不存在,请先注册")

    if request.scene == "dingtalk_bind" and request.user_type != 0:
        raise SendCodeException(message="钉钉绑定仅支持求职者")
    user_type_text = _user_type_text(request.user_type)
    sms_code_key = f"bossprogram:{user_type_text}:{request.scene}:{request.phone}"
    sms_code_last_time_key = f"bossprogram:{user_type_text}:sms:last:time:{request.scene}:{request.phone}"
    last_time = _get_sms_redis().get(sms_code_last_time_key)
    now = time.time()
    if last_time and now - float(last_time) < 60:
        raise SendCodeException(message="请在60秒后重试")

    sms_code = _get_sms_redis().get(sms_code_key)
    if sms_code:
        logger.info(
            f"发送验证码(复用缓存): phone={request.phone}, user_type={user_type_text}, "
            f"scene={request.scene}, code={sms_code}"
        )
        return success_response(
            data={"phone": request.phone},
            message="发送验证码成功",
        )

    sms_code = "".join(random.choices('0123456789', k=4))
    _get_sms_redis().set(sms_code_key, sms_code, 60 * 5)
    _get_sms_redis().set(sms_code_last_time_key, now)
    logger.info(
        f"发送验证码: phone={request.phone}, user_type={user_type_text}, "
        f"scene={request.scene}, code={sms_code}"
    )
    return success_response(
        data={"phone": request.phone},
        message="发送验证码成功",
    )

async def register(request: Register):
    #求职者注册逻辑
    if not all([request.confirm_password, request.password, request.phone, request.code]):
        raise RegisterException(message="参数不全")
    user_exists = await User.filter(phone=request.phone).exists()
    if user_exists:
        raise RegisterException(message="用户已存在")
    sms_code_key=f"bossprogram:job_seeker:register:{request.phone}"
    sms_code = _get_sms_redis().get(sms_code_key)
    if request.code != sms_code:
        raise RegisterException(message="验证码错误或过期")
    if request.password != request.confirm_password:
        raise RegisterException(message="密码不一致")

    username = f"{request.phone}"
    user = await User.create(
        username=username,
        avatar="",
        email="",
        phone=request.phone,
        password=content_hash(request.password),
        user_type=0,
    )
    await ensure_job_seeker(user)
    _get_sms_redis().delete(sms_code_key)
    return success_response(
        data={"phone": request.phone, "user_type": 0},
        message="注册成功",
    )

async def code_login(request: CodeLogin):
    user = await User.filter(phone=request.phone, user_type=request.user_type).first()
    if not user:
        raise LoginException(message="用户不存在，请先注册")
    user_type_text = _user_type_text(request.user_type)
    if request.code != _get_sms_redis().get(f"bossprogram:{user_type_text}:login:{request.phone}"):
        raise LoginException(message="验证码错误或过期")
    token = generate_token(user.id, user.phone)
    logger.info(f"手机号验证通过，生成token:{token}")
    return success_response(
        data={
            "token": token,
            "phone": user.phone,
            "candidate_id": user.id,
        },
        message="登录成功",
    )


async def forgot_password(request: ForgotPassword):
    user = await User.filter(phone=request.phone, user_type=request.user_type).first()
    if not user:
        raise LoginException(message="用户不存在，请先注册")
    if request.password != request.confirm_password:
        raise RegisterException(message="密码不一致")
    user_type_text = _user_type_text(request.user_type)
    if request.code != _get_sms_redis().get(f"bossprogram:{user_type_text}:forget_password:{request.phone}"):
        raise LoginException(message="验证码错误或过期")
    user.password = content_hash(request.password)
    await user.save()
    _get_sms_redis().delete(f"bossprogram:{user_type_text}:forget_password:{request.phone}")
    return success_response(
        data={"phone": request.phone},
        message="修改密码成功",
    )


async def get_current_candidate_profile(current_user: str):
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")

    third_part = await ThirdPart.get_or_none(
        user_id=user.id,
        third_type=ThirdPartTypeEnum.DINGTALK
    )
    job_seeker = await ensure_job_seeker(user)
    dingtalk_nickname = third_part.nickname if third_part else ""
    real_name = (job_seeker.real_name or "") if job_seeker else ""
    display_name = dingtalk_nickname or real_name or user.phone or "求职者"
    resume = await CandidateResume.filter(job_seeker_id=job_seeker.id).first() if job_seeker else None
    completeness = await compute_resume_completeness(user, job_seeker, resume)

    return success_response(
        data={
            "candidate_id": user.id,
            "phone": user.phone,
            "username": user.username or "",
            "avatar": user.avatar or "",
            "dingtalk_nickname": dingtalk_nickname,
            "display_name": display_name,
            "real_name": real_name,
            "sex": job_seeker.sex if job_seeker else 3,
            "age": job_seeker.age if job_seeker else None,
            "max_education": resume.max_education if resume else "",
            "expected_position": resume.expected_position if resume else "",
            "expected_city": resume.expected_city if resume else "",
            "expected_salary": resume.expected_salary if resume else "",
            **completeness,
        },
        message="获取求职者信息成功",
    )


async def get_resume_completeness(current_user: str):
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")
    job_seeker = await ensure_job_seeker(user)
    resume = await CandidateResume.filter(job_seeker_id=job_seeker.id).first() if job_seeker else None
    data = await compute_resume_completeness(user, job_seeker, resume)
    return success_response(data=data, message="获取简历完善度成功")


async def update_candidate_basic_info(current_user: str, body: CandidateBasicInfoUpdate):
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")

    job_seeker = await ensure_job_seeker(user)
    if not job_seeker:
        raise LoginException(message="当前账号不是求职者")

    phone = body.phone.strip()
    if phone != user.phone:
        exists = await User.filter(phone=phone).exclude(id=user.id).exists()
        if exists:
            raise RegisterException(message="该手机号已被占用")
        user.phone = phone
        await user.save()
        await sync_candidate_resume_phone(user, job_seeker)

    job_seeker.real_name = (body.real_name or "").strip() or None
    job_seeker.sex = body.sex
    job_seeker.age = body.age
    await job_seeker.save()

    return await get_current_candidate_profile(current_user)


async def update_candidate_avatar(current_user: str, avatar: str):
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")
    user.avatar = avatar
    await user.save()
    return success_response(
        data={
            "candidate_id": user.id,
            "avatar": user.avatar or "",
        },
        message="头像更新成功",
    )


async def _candidate_resume_for_user(current_user: str) -> tuple[User, CandidateResume]:
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")
    job_seeker = await ensure_job_seeker(user)
    if not job_seeker:
        raise LoginException(message="当前账号不是求职者")
    resume = await CandidateResume.filter(job_seeker_id=job_seeker.id).first()
    if not resume:
        await sync_candidate_resume_phone(user, job_seeker)
        resume = await CandidateResume.filter(job_seeker_id=job_seeker.id).first()
    if not resume:
        raise LoginException(message="简历记录初始化失败")
    return user, resume


async def _list_resume_descriptions(current_user: str, model_cls: type) -> list[dict]:
    _, resume = await _candidate_resume_for_user(current_user)
    rows = await model_cls.filter(candidate_resume_id=resume.id).order_by("id")
    return [{"id": r.id, "description": r.description or ""} for r in rows]


async def _create_resume_description(current_user: str, body: ResumeSubItemBody, model_cls: type) -> dict:
    _, resume = await _candidate_resume_for_user(current_user)
    desc = body.description.strip()
    if not desc:
        raise RegisterException(message="描述不能为空")
    row = await model_cls.create(candidate_resume=resume, description=desc)
    return {"id": row.id, "description": row.description or ""}


async def _update_resume_description(
    current_user: str, item_id: int, body: ResumeSubItemBody, model_cls: type
) -> dict:
    _, resume = await _candidate_resume_for_user(current_user)
    row = await model_cls.get_or_none(id=item_id, candidate_resume_id=resume.id)
    if not row:
        raise LoginException(message="记录不存在")
    desc = body.description.strip()
    if not desc:
        raise RegisterException(message="描述不能为空")
    row.description = desc
    await row.save()
    return {"id": row.id, "description": row.description or ""}


async def _delete_resume_description(current_user: str, item_id: int, model_cls: type) -> None:
    _, resume = await _candidate_resume_for_user(current_user)
    row = await model_cls.get_or_none(id=item_id, candidate_resume_id=resume.id)
    if not row:
        raise LoginException(message="记录不存在")
    await row.delete()


async def list_work_histories(current_user: str):
    data = await _list_resume_descriptions(current_user, WorkHistory)
    return success_response(data=data, message="获取工作经历成功")


async def create_work_history(current_user: str, body: WorkHistoryCreate):
    row = await _create_resume_description(current_user, body, WorkHistory)
    return success_response(data=row, message="添加工作经历成功")


async def update_work_history(current_user: str, history_id: int, body: WorkHistoryUpdate):
    row = await _update_resume_description(current_user, history_id, body, WorkHistory)
    return success_response(data=row, message="更新工作经历成功")


async def delete_work_history(current_user: str, history_id: int):
    await _delete_resume_description(current_user, history_id, WorkHistory)
    return success_response(data={}, message="删除工作经历成功")


async def list_educations(current_user: str):
    data = await _list_resume_descriptions(current_user, Education)
    return success_response(data=data, message="获取教育经历成功")


async def create_education(current_user: str, body: ResumeSubItemBody):
    row = await _create_resume_description(current_user, body, Education)
    return success_response(data=row, message="添加教育经历成功")


async def update_education(current_user: str, item_id: int, body: ResumeSubItemBody):
    row = await _update_resume_description(current_user, item_id, body, Education)
    return success_response(data=row, message="更新教育经历成功")


async def delete_education(current_user: str, item_id: int):
    await _delete_resume_description(current_user, item_id, Education)
    return success_response(data={}, message="删除教育经历成功")


async def list_project_histories(current_user: str):
    data = await _list_resume_descriptions(current_user, ProjectHistory)
    return success_response(data=data, message="获取项目经验成功")


async def create_project_history(current_user: str, body: ResumeSubItemBody):
    row = await _create_resume_description(current_user, body, ProjectHistory)
    return success_response(data=row, message="添加项目经验成功")


async def update_project_history(current_user: str, item_id: int, body: ResumeSubItemBody):
    row = await _update_resume_description(current_user, item_id, body, ProjectHistory)
    return success_response(data=row, message="更新项目经验成功")


async def delete_project_history(current_user: str, item_id: int):
    await _delete_resume_description(current_user, item_id, ProjectHistory)
    return success_response(data={}, message="删除项目经验成功")


async def list_skills(current_user: str):
    data = await _list_resume_descriptions(current_user, Skill)
    return success_response(data=data, message="获取技能特长成功")


async def create_skill(current_user: str, body: ResumeSubItemBody):
    row = await _create_resume_description(current_user, body, Skill)
    return success_response(data=row, message="添加技能特长成功")


async def update_skill(current_user: str, item_id: int, body: ResumeSubItemBody):
    row = await _update_resume_description(current_user, item_id, body, Skill)
    return success_response(data=row, message="更新技能特长成功")


async def delete_skill(current_user: str, item_id: int):
    await _delete_resume_description(current_user, item_id, Skill)
    return success_response(data={}, message="删除技能特长成功")


async def list_resume_attachments(current_user: str):
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")
    job_seeker = await ensure_job_seeker(user)
    if not job_seeker:
        raise LoginException(message="当前账号不是求职者")
    rows = await ResumeFile.filter(job_seeker_id=job_seeker.id).order_by("-id")
    return success_response(
        data=[{"id": r.id, "file_url": r.file or ""} for r in rows],
        message="获取简历附件列表成功",
    )


async def register_resume_attachment(current_user: str, body: ResumeAttachmentRegister):
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")
    job_seeker = await ensure_job_seeker(user)
    if not job_seeker:
        raise LoginException(message="当前账号不是求职者")
    url = body.file_url.strip()
    if not url:
        raise RegisterException(message="文件地址不能为空")
    row = await ResumeFile.create(job_seeker=job_seeker, file=url)
    return success_response(
        data={"id": row.id, "file_url": row.file or ""},
        message="简历附件已保存",
    )


async def delete_resume_attachment(current_user: str, attachment_id: int):
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")
    job_seeker = await ensure_job_seeker(user)
    if not job_seeker:
        raise LoginException(message="当前账号不是求职者")
    row = await ResumeFile.get_or_none(id=attachment_id, job_seeker_id=job_seeker.id)
    if not row:
        raise LoginException(message="附件不存在")
    await row.delete()
    return success_response(data={}, message="附件已删除")


def _mask_id_card(id_card: str | None) -> str:
    if not id_card:
        return ""
    if len(id_card) <= 8:
        return id_card
    return f"{id_card[:6]}********{id_card[-4:]}"


def _build_realname_status_payload(
    status: str,
    real_name: str = "",
    id_card_number: str = "",
    authenticated_at: str = "",
    is_verified: bool = False,
    reject_reason: str = "",
):
    return {
        "status": status,
        "real_name": real_name,
        "id_card_number": id_card_number,
        "authenticated_at": authenticated_at,
        "is_verified": is_verified,
        "reject_reason": reject_reason,
    }


async def _mark_realname_rejected(realname_auth: JobSeekerRealName, reason: str, failed_at: datetime.datetime):
    realname_auth.status = RealNameStatusEnum.REJECTED
    realname_auth.retry_count += 1
    realname_auth.last_fail_reason = reason
    realname_auth.last_failed_at = failed_at
    await realname_auth.save()


def _resolve_face_threshold(face_score: float, configured_threshold: float) -> float:
    # 兼容不同服务商分数量纲：有的返回 0-100，有的返回 0-1000
    if face_score <= 100 < configured_threshold:
        return configured_threshold / 10
    if face_score > 100 and configured_threshold <= 100:
        return configured_threshold * 10
    return configured_threshold


async def get_realname_status(current_user: str):
    user = await User.get_or_none(id=int(current_user), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")

    job_seeker = await ensure_job_seeker(user)
    if not job_seeker:
        raise LoginException(message="当前账号不是求职者")

    realname_auth = await JobSeekerRealName.get_or_none(job_seeker_id=job_seeker.id)

    if realname_auth:
        verified_at_text = realname_auth.verified_at.strftime("%Y-%m-%d %H:%M:%S") if realname_auth.verified_at else ""
        return success_response(
            data=_build_realname_status_payload(
                status=realname_auth.status.value if hasattr(realname_auth.status, "value") else str(realname_auth.status),
                real_name=realname_auth.real_name or "",
                id_card_number=_mask_id_card(realname_auth.id_card),
                authenticated_at=verified_at_text,
                is_verified=realname_auth.status == RealNameStatusEnum.APPROVED,
                reject_reason=realname_auth.last_fail_reason or "",
            ),
            message="获取实名认证状态成功",
        )

    if job_seeker.is_verified:
        verified_at_text = job_seeker.verified_at.strftime("%Y-%m-%d %H:%M:%S") if job_seeker.verified_at else ""
        return success_response(
            data=_build_realname_status_payload(
                status=RealNameStatusEnum.APPROVED.value,
                real_name=job_seeker.real_name or "",
                id_card_number=_mask_id_card(job_seeker.id_card),
                authenticated_at=verified_at_text,
                is_verified=True,
            ),
            message="获取实名认证状态成功",
        )

    return success_response(
        data=_build_realname_status_payload(status=RealNameStatusEnum.NOT_SUBMITTED.value),
        message="获取实名认证状态成功",
    )


async def submit_realname(
    user_id: str,
    real_name: str,
    id_card_number: str,
    id_card_front: bytes,
    id_card_back: bytes,
    selfie: bytes,
):
    user = await User.get_or_none(id=int(user_id), user_type=0)
    if not user:
        raise LoginException(message="用户不存在")

    job_seeker = await ensure_job_seeker(user)
    if not job_seeker:
        raise LoginException(message="当前账号不是求职者")

    if not all([real_name, id_card_number, id_card_front, id_card_back, selfie]):
        raise RealNameException(message="实名认证参数不完整")

    if len(id_card_number.strip()) != 18:
        raise RealNameException(message="身份证号格式错误")

    normalized_real_name = real_name.strip()
    normalized_id_card = id_card_number.strip().upper()
    now = datetime.datetime.now()
    realname_auth = await JobSeekerRealName.get_or_none(job_seeker_id=job_seeker.id)
    if not realname_auth:
        realname_auth = await JobSeekerRealName.create(
            job_seeker=job_seeker,
            real_name=normalized_real_name,
            id_card=normalized_id_card,
            status=RealNameStatusEnum.PENDING,
            retry_count=0,
        )
    else:
        realname_auth.real_name = normalized_real_name
        realname_auth.id_card = normalized_id_card
        realname_auth.status = RealNameStatusEnum.PENDING
        realname_auth.last_fail_reason = ""
        realname_auth.last_failed_at = None
        await realname_auth.save()

    has_ocr_config = bool(getattr(settings, "ALIYUN_REALNAME_APP_CODE", "").strip())
    has_face_config = bool(getattr(settings, "ALIYUN_FACE_VERIFY_APP_CODE", "").strip())
    allow_debug_bypass = bool(getattr(settings, "REALNAME_ALLOW_DEBUG_BYPASS", False))
    face_score = 0.0

    if has_ocr_config and has_face_config:
        realname_tool = AliyunRealNameTool()
        try:
            await realname_tool.verify_realname(
                real_name=real_name,
                id_card_number=id_card_number,
                id_card_front=id_card_front,
                id_card_back=id_card_back,
            )
            face_result = await realname_tool.verify_face_with_idcard(
                real_name=real_name,
                id_card_number=id_card_number,
                selfie=selfie,
            )
            face_score = float(face_result.get("score", 0) or 0)
            threshold = float(getattr(settings, "ALIYUN_FACE_VERIFY_THRESHOLD", 700))
            effective_threshold = _resolve_face_threshold(face_score, threshold)

            incorrect = int(face_result.get("incorrect", 1) or 1)
            provider_msg = str(face_result.get("provider_msg") or "")
            result_msg = str(face_result.get("result_msg") or "")
            face_judgement_text = f"{provider_msg} {result_msg}"
            same_person_hint = any(token in face_judgement_text for token in ["同一人", "一致", "通过", "匹配成功"])
            not_same_person_hint = any(token in face_judgement_text for token in ["非同一人", "不是同一人", "不一致", "不同人"])

            # 某些供应商字段语义与命名不一致，优先按结果文案判定是否同一人
            if not_same_person_hint:
                raise RealNameException(
                    message=f"人证比对失败(错误码={incorrect})，请确认自拍照清晰且为本人。"
                            f"供应商信息: {result_msg or provider_msg or '无'}"
                )
            if incorrect != 0 and not same_person_hint:
                raise RealNameException(
                    message=f"人证比对失败(错误码={incorrect})，请确认自拍照清晰且为本人。"
                            f"供应商信息: {result_msg or provider_msg or '无'}"
                )
            if face_score < effective_threshold:
                raise RealNameException(
                    message=f"人证比对分数不足(当前={face_score:.2f}, 需要>={effective_threshold:.2f})，"
                            f"请在光线充足环境下正对镜头重试。"
                )
        except RealNameException as e:
            if allow_debug_bypass:
                logger.warning(f"已开启REALNAME_ALLOW_DEBUG_BYPASS，忽略实名认证校验失败: {e.message}")
            else:
                await _mark_realname_rejected(realname_auth, e.message, now)
                raise
    else:
        missing_configs = []
        if not has_ocr_config:
            missing_configs.append("ALIYUN_REALNAME_APP_CODE")
        if not has_face_config:
            missing_configs.append("ALIYUN_FACE_VERIFY_APP_CODE")
        missing_text = ",".join(missing_configs)
        if allow_debug_bypass:
            logger.warning(f"已开启REALNAME_ALLOW_DEBUG_BYPASS，实名配置缺失({missing_text})，跳过认证校验")
        else:
            reason = f"实名认证服务配置不完整: {missing_text}"
            await _mark_realname_rejected(realname_auth, reason, now)
            raise RealNameException(message=reason)

    realname_auth.real_name = normalized_real_name
    realname_auth.id_card = normalized_id_card
    realname_auth.status = RealNameStatusEnum.APPROVED
    realname_auth.verified_at = now
    realname_auth.provider_score = face_score
    realname_auth.last_fail_reason = ""
    realname_auth.last_failed_at = None
    await realname_auth.save()

    # 同步 job_seeker 关键实名字段（冗余存储，便于查询兼容）
    job_seeker.real_name = normalized_real_name
    job_seeker.id_card = normalized_id_card
    job_seeker.is_verified = True
    job_seeker.verified_at = now
    await job_seeker.save()

    return success_response(
        data=_build_realname_status_payload(
            status=RealNameStatusEnum.APPROVED.value,
            real_name=job_seeker.real_name or "",
            id_card_number=_mask_id_card(job_seeker.id_card),
            authenticated_at=job_seeker.verified_at.strftime("%Y-%m-%d %H:%M:%S"),
            is_verified=True,
        ),
        message="实名认证成功",
    )

