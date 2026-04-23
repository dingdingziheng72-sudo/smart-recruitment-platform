from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")  # 加密密码
"""
pip install passlib
pip install bcrypt==4.0.1
"""


def content_hash(password: str):
    """
    加密
    :param password:
    :return:
    """
    hashed_password = pwd_context.hash(password)
    return hashed_password


def verify_password(plain_password, hashed_password):
    """
    验证密码
    :param plain_password:  明文
    :param hashed_password: 密文
    :return:
    """
    return pwd_context.verify(plain_password, hashed_password)


if __name__ == '__main__':
    #$2b$12$DiozZOhnUtGzLJAJKiPmp.9WlaSi5CcS513xDuKhc8uJq8rvwXLxq
    #$2b$12$HZtZ7oGkdFfdsG/igHbGreUG13OsAgYzbt5DuqE1B/.17iywjMuUG

    print(content_hash("ABC231"))

    #print(verify_password("1234561111", "$2b$12$01NdMLzlziNjL6UEobKYluG8ONaV6w8z.r.Po.gEsXKYUNDQHULlC"))
