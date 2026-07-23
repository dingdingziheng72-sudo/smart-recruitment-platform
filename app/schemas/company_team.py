from pydantic import BaseModel, Field


TEAM_ROLES = ("超级管理员", "HR 经理", "招聘专员", "实习 HR")
INVITE_ROLES = ("HR 经理", "招聘专员", "实习 HR")


class TeamMemberInvite(BaseModel):
    name: str = Field(..., min_length=1, max_length=64, description="姓名")
    phone: str = Field(..., pattern=r"^1[3-9]\d{9}$", description="手机号（登录账号）")
    email: str = Field(..., min_length=3, max_length=255, description="邮箱")
    role: str = Field(..., description="角色")
    department: str = Field("", max_length=64, description="部门")


class TeamMemberUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=64)
    email: str | None = Field(None, min_length=3, max_length=255)
    role: str | None = None
    department: str | None = Field(None, max_length=64)


class TeamMemberStatusUpdate(BaseModel):
    enabled: bool = Field(..., description="True=正常 False=已禁用")
