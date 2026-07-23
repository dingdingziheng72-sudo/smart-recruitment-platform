from pydantic import BaseModel, Field


class AdminRejectCertification(BaseModel):
    """管理员驳回企业认证。"""

    reason: str = Field(..., min_length=2, max_length=500, description="驳回原因")


class AdminLogin(BaseModel):
    """管理端登录：账号为 username（默认 admin）。"""

    username: str = Field(..., title="账号", min_length=3, max_length=20)
    password: str = Field(..., title="密码", min_length=6, max_length=20)
