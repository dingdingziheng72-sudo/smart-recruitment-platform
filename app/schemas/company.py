from pydantic import BaseModel, Field


class CompanyLogin(BaseModel):
    """企业账号密码登录：账号为手机号。"""

    phone: str = Field(..., title="手机号", description="登录账号", pattern=r"^1[3-9]\d{9}$")
    password: str = Field(..., title="密码", description="密码", min_length=6, max_length=20)
