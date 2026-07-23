from typing import Optional

from pydantic import BaseModel, Field


class CandidateLogin(BaseModel):#账密登录
    phone : str = Field(...,title="手机号",description="手机号",pattern=r"^1[3-9]\d{9}$")
    password : str = Field(...,title="密码",description="密码",min_length=6,max_length=20)
    user_type : int = Field(default=0,title="用户类型",description="用户类型",enum=[0,1,2])

class SendCode(BaseModel):
    phone : str = Field(...,title="手机号",description="手机号",pattern=r"^1[3-9]\d{9}$")
    scene : str = Field(...,title="场景",description="场景",enum=["login","register","forget_password","dingtalk_bind"])
    user_type: int = Field(default=0, title="用户类型", description="用户类型", enum=[0, 1, 2])

class Register(BaseModel):
    phone : str = Field(...,title="手机号",description="手机号",pattern=r"^1[3-9]\d{9}$")
    code : str = Field(...,title="验证码",description="验证码",min_length=4,max_length=4)
    password : str = Field(...,title="密码",description="密码",pattern=r'^[a-zA-Z0-9_-]{6,20}$')
    confirm_password : str = Field(...,title="再次确认密码",description="再次确认密码",min_length=6,max_length=20)

class CodeLogin(BaseModel):
    phone : str = Field(...,title="手机号",description="手机号",pattern=r"^1[3-9]\d{9}$")
    code : str = Field(...,title="验证码",description="验证码",min_length=4,max_length=4)
    user_type: int = Field(default=0, title="用户类型", description="用户类型", enum=[0, 1, 2])

class ForgotPassword(BaseModel):
    phone : str = Field(...,title="手机号",description="手机号",pattern=r"^1[3-9]\d{9}$")
    code : str = Field(...,title="验证码",description="验证码",min_length=4,max_length=4)
    password : str = Field(...,title="密码",description="密码",pattern=r'^[a-zA-Z0-9_-]{6,20}$')
    confirm_password : str = Field(...,title="再次确认密码",description="再次确认密码",min_length=6,max_length=20)
    user_type: int = Field(default=0, title="用户类型", description="用户类型", enum=[0, 1, 2])


class DingtalkBindPhone(BaseModel):
    open_id: str = Field(..., title="钉钉open_id", description="钉钉open_id")
    phone: str = Field(..., title="手机号", description="手机号", pattern=r"^1[3-9]\d{9}$")
    code: str = Field(..., title="验证码", description="验证码", min_length=4, max_length=4)


class CandidateAvatarUpdate(BaseModel):
    avatar: str = Field(..., title="头像地址", description="头像URL", min_length=1, max_length=255)


class CandidateBasicInfoUpdate(BaseModel):
    """求职者基本信息：JobSeeker（姓名/性别/年龄）+ User.phone"""

    real_name: str = Field("", title="姓名", description="真实姓名", max_length=20)
    sex: int = Field(..., title="性别", description="1男 2女 3未知", ge=1, le=3)
    age: Optional[int] = Field(None, title="年龄", ge=1, le=120)
    phone: str = Field(..., title="手机号", description="联系方式", pattern=r"^1[3-9]\d{9}$")


class ResumeSubItemBody(BaseModel):
    """简历子表条目：教育/项目/技能/工作经历等共用（仅有 description）"""

    description: str = Field(..., title="描述", max_length=32000)


# 与 ResumeSubItemBody 等价，便于 OpenAPI 区分语义
WorkHistoryCreate = ResumeSubItemBody
WorkHistoryUpdate = ResumeSubItemBody
EducationCreate = ResumeSubItemBody
EducationUpdate = ResumeSubItemBody
ProjectHistoryCreate = ResumeSubItemBody
ProjectHistoryUpdate = ResumeSubItemBody
SkillCreate = ResumeSubItemBody
SkillUpdate = ResumeSubItemBody


class ResumeAttachmentRegister(BaseModel):
    """上传成功后登记附件（file_url 来自 /upload_file 返回的 access_url）"""

    file_url: str = Field(..., title="文件访问地址", min_length=1, max_length=512)