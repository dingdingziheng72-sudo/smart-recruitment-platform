from pydantic import BaseModel, Field


class CandidateLogin(BaseModel):#账密登录
    phone : str = Field(...,title="手机号",description="手机号",pattern=r"^1[3-9]\d{9}$")
    password : str = Field(...,title="密码",description="密码",min_length=6,max_length=20)
    user_type : int = Field(default=0,title="用户类型",description="用户类型",enum=[0,1,2])

class SendCode(BaseModel):
    phone : str = Field(...,title="手机号",description="手机号",pattern=r"^1[3-9]\d{9}$")
    scene : str = Field(...,title="场景",description="场景",enum=["login","register","forget_password"])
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