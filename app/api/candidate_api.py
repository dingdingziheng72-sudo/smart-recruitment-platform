from fastapi import APIRouter

from app.schemas.candidate import CandidateLogin, SendCode, Register, CodeLogin,ForgotPassword
from app.service import candidate_service

user_router=APIRouter(
    tags=["用户账号密码登录"],

)
user_sms_code_router=APIRouter(
    tags=["用户发送验证码"],
)
jobseeker_register_router=APIRouter(
    tags=["求职者端注册"],
)
user_code_login_router=APIRouter(
    tags=["用户手机号验证码登录"],
)
user_code_forgot_password_router=APIRouter(
    tags=["用户忘记密码"],
)
@user_router.post("/login",summary="用户账号密码登录",description="用户账号密码登录")
async def login(request: CandidateLogin):
    """
    用户账号密码登录
    """
    return await candidate_service.login(request)

@user_sms_code_router.post("/send_code",summary="用户发送验证码",description="用户发送验证码")
async def send_code(request: SendCode):
    """
    用户发送验证码
    """
    return await candidate_service.send_code(request)

@jobseeker_register_router.post("/register",summary="求职者注册",description="求职者注册")
async def register(request: Register):
    """
    求职者注册
    """
    return await candidate_service.register(request)

@user_code_login_router.post("/code_login",summary="用户手机号验证码登录",description="用户验证码登录")
async def code_login(request: CodeLogin):
    """
    用户手机号验证码登录
    """
    return await candidate_service.code_login(request)

@user_code_forgot_password_router.patch("/forgot_password",summary="用户忘记密码",description="用户忘记密码")
async def forgot_password(request: ForgotPassword):
    """
    用户忘记密码
    """
    return await candidate_service.forgot_password(request)



