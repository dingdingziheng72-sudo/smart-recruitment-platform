import datetime

from jose import jwt

from app.config.setting import settings

"""

pip install python-jose
生成token
"""
def generate_token(user_id: str, username: str | None) -> str:
    # 准备Payload数据
    payload = {
        "sub": user_id,  # subject，通常是用户ID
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


def decode_token(token: str)->str:
    # 1. 解密Token
    payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    return payload["sub"]


if __name__ == '__main__':
    #token = generate_token("1", "admin")
    #print(token)
    token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIiwibmFtZSI6ImFkbWluIiwiaWF0IjoxNzc2OTA1ODU2LCJleHAiOjE3NzY5MTMwNTZ9.Y1k7GC8suJwHEXixdiQtNSuXODh1_nn47fBaOYtncIA"

    print(decode_token(token))
