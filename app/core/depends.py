from fastapi import Header

from app.core.logging import logger
from app.models import User
from app.utils.exceptions import TokenException
from app.utils.jwt_util import decode_token
from app.utils.oss_util import AliyunOSSTool


def get_current_user(authorization: str | None = Header(None)) -> str:
    logger.info(f"请求头:{authorization}")
    if not authorization:
        raise TokenException(message="token不存在")

    token = authorization.replace("Bearer ", "")

    try:
        token_res = decode_token(token)
    except Exception:
        raise TokenException(message="token错误")

    if token_res == "":
        raise TokenException(message="token错误")

    return token_res


def _parse_user_pk(uid: str) -> int:
    """JWT sub 必须为十进制用户主键，否则与 int() 解包失败一样视为非法 token。"""
    s = (uid or "").strip()
    if not s.isdigit():
        raise TokenException(message="token错误")
    return int(s)


async def get_current_admin_user(authorization: str | None = Header(None)) -> str:
    """校验 JWT 且必须为管理员 user_type=2；返回管理员用户主键字符串。"""
    if not authorization:
        raise TokenException(message="token不存在")
    token = authorization.replace("Bearer ", "", 1).strip()
    uid_str = decode_token(token)
    if not uid_str.isdigit():
        raise TokenException(message="token错误")
    user = await User.get_or_none(id=int(uid_str))
    if not user or int(user.user_type) != 2:
        raise TokenException(message="无管理员权限")
    return uid_str


def get_oss_tool() -> AliyunOSSTool:
    return AliyunOSSTool()


async def get_optional_company_user(authorization: str | None = Header(None)) -> User | None:
    """
    解析 Bearer JWT；若缺失、非法或非企业账号（user_type≠1）则返回 None。
    用于企业认证状态等「可匿名访问、登录后返回更多信息」的接口。
    """
    if not authorization or not str(authorization).strip():
        return None
    token = str(authorization).replace("Bearer ", "", 1).strip()
    if not token:
        return None
    try:
        uid_str = decode_token(token)
    except Exception:
        return None
    if not uid_str or not str(uid_str).strip().isdigit():
        return None
    user = await User.get_or_none(id=int(uid_str))
    if not user or int(user.user_type) != 1:
        return None
    return user


async def get_current_company_team_context(
    authorization: str | None = Header(None),
):
    """企业端团队管理等：须为已认证企业的主账号或团队成员。"""
    from app.service.company_team_service import CompanyTeamContext, resolve_company_team_context

    user = await get_optional_company_user(authorization)
    if not user:
        raise TokenException(message="请先登录")
    return await resolve_company_team_context(user)