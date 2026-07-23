from app.models.candidate import ThirdPartTypeEnum, ThirdPart, User
from app.service.job_seeker_service import ensure_job_seeker
from app.core.logging import logger
from app.utils.exceptions import DingTalkException, LoginException
from app.utils.jwt_util import generate_token
from app.utils.response_util import success_response
from app.utils.redis_util import get_redis_tool


def _redis():
    """惰性使用全局 Redis 工具（含 socket 超时），避免 import 阶段连接阻塞启动。"""
    return get_redis_tool()

async def dingding_is_bind(dingding_info: dict):
    openId = dingding_info.get("openId")
    unionId = dingding_info.get("unionId")
    querys = await ThirdPart.get_or_none(open_id=openId, third_type=ThirdPartTypeEnum.DINGTALK)
    # 没有查到,代表用户第一次使用钉钉登录,创建用户
    if not querys:
        logger.info("用户第一次使用钉钉登录,创建用户,提示前端要绑定手机号")
        third_part = await ThirdPart.create(
            open_id=openId,
            union_id=unionId,
            third_type=ThirdPartTypeEnum.DINGTALK,
            nickname=dingding_info.get("nick", ""),
            mobile="",
            avatar=dingding_info.get("avatarUrl", ""),
        )
        return False
    else:
        logger.info("用户已经存在,更新用户信息,然后判断有没有绑定过手机号")
        querys.open_id = openId
        querys.union_id = unionId
        querys.third_type = ThirdPartTypeEnum.DINGTALK
        querys.nickname = dingding_info.get("nick", "")
        querys.avatar = dingding_info.get("avatarUrl", "")
        await querys.save()
        if not querys.user:
            logger.info("用户已经存在,但是没有关联用户表,需要进入到绑定页面")
            # 之前登录过,但是没有关联求职者表,需要进入到绑定页面
            return False
        else:
            logger.info("用户已经存在,并且已经关联用户表,不需要进入到绑定页面")
            return True


async def bind_dingtalk_phone(open_id: str, phone: str, code: str):
    sms_code_key = f"bossprogram:job_seeker:dingtalk_bind:{phone}"
    cache_code = _redis().get(sms_code_key)
    if not cache_code or code != cache_code:
        raise LoginException(message="验证码错误或过期")

    third_part = await ThirdPart.get_or_none(open_id=open_id, third_type=ThirdPartTypeEnum.DINGTALK)
    if not third_part:
        raise DingTalkException(message="未找到钉钉登录信息，请先重新授权登录")

    user = await User.filter(phone=phone).first()
    if user and user.user_type != 0:
        raise DingTalkException(message="该手机号不是求职者账号，无法绑定")

    if not user:
        user = await User.create(
            username=phone,
            avatar=third_part.avatar or "",
            email="",
            phone=phone,
            password="",
            user_type=0,
        )

    third_part.user = user
    await third_part.save()

    await ensure_job_seeker(user)

    _redis().delete(sms_code_key)
    token = generate_token(user.id, user.phone)
    return success_response(
        data={
            "token": token,
            "phone": user.phone,
            "candidate_id": user.id,
            "open_id": third_part.open_id,
        },
        message="绑定成功",
    )


async def get_dingtalk_login_payload(open_id: str) -> dict:
    """
    钉钉已绑定用户直接登录：返回前端可用的登录信息。
    """
    third_part = await ThirdPart.get_or_none(open_id=open_id, third_type=ThirdPartTypeEnum.DINGTALK).prefetch_related("user")
    if not third_part or not third_part.user:
        return {}
    user = third_part.user
    token = generate_token(user.id, user.phone)
    return {
        "token": token,
        "phone": user.phone,
        "candidate_id": user.id,
        "open_id": third_part.open_id,
    }