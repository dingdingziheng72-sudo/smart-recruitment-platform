import datetime

from jose import jwt
from jose.exceptions import JWTClaimsError

from app.config.setting import settings

"""

pip install python-jose
生成token
"""
def generate_token(user_id: str, username: str | None) -> str:
    # 准备Payload数据
    payload = {
        # python-jose 会校验 sub 必须是字符串，统一转成 str
        "sub": str(user_id),  # subject，通常是用户ID
        "name": username,
        "iat": datetime.datetime.now(datetime.UTC),  # issued at，签发时间
        "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=settings.token_expire_minutes)
        # expiration，过期时间
    }

    # 4. 生成Token
    token = jwt.encode(payload, settings.secret_key, algorithm="HS256")
    return token


"""
解析token
"""


def decode_token(token: str) -> str:
    """解析 JWT 的 sub；非法/过期/缺字段时返回空串（由业务侧转为「token错误」），避免未捕获异常导致 HTTP 500。"""
    if not (token or "").strip():
        return ""
    try:
        try:
            payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        except JWTClaimsError:
            # 兼容历史 token 里 sub 类型与校验不一致的情况
            payload = jwt.decode(
                token,
                settings.secret_key,
                algorithms=["HS256"],
                options={"verify_sub": False},
            )
        sub = payload.get("sub")
        if sub is None:
            return ""
        return str(sub).strip()
    except Exception:
        # jose 可能抛出 JWTError / 过期 / 签名错误等，统一视为无效 token
        return ""


if __name__ == '__main__':
    #token = generate_token("1", "admin")
    #print(token)
    token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIiwibmFtZSI6ImFkbWluIiwiaWF0IjoxNzc2OTA1ODU2LCJleHAiOjE3NzY5MTMwNTZ9.Y1k7GC8suJwHEXixdiQtNSuXODh1_nn47fBaOYtncIA"

    print(decode_token(token))
