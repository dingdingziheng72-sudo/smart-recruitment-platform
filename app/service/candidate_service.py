import random
import time
import redis
from app.models import User
from app.utils.exceptions import LoginException, SendCodeException, RegisterException
from app.schemas.candidate import CandidateLogin, SendCode, Register, CodeLogin,ForgotPassword
from app.utils.jwt_util import generate_token
from app.core.logging import logger
from app.utils.response_util import success_response
from app.utils.passlib_util import content_hash, verify_password

redis =redis.Redis(
    host="localhost",
    port=6379,
    db=0,
    decode_responses=True
)

async def login(request: CandidateLogin):
    user = await User.filter(phone=request.phone, user_type=request.user_type).first()
    if not user:
        raise LoginException(message="用户不存在")
    if not verify_password(request.password, user.password):
        raise LoginException(message="密码错误")
    # 登录成功,生成jwt
    token = generate_token(user.id, user.phone)
    logger.info(f"账号密码验证成功，生成token:{token}")
    return success_response(
        data={
            "token": token,
            "phone": user.phone,
            "candidate_id": user.id,
        },
        message="登录成功",
    )

async def send_code(request: SendCode):
    user_exists = await User.filter(phone=request.phone).exists()

    if request.scene == "register" and user_exists:
        register_exists_message="手机号已存在,不能注册"
        raise SendCodeException(message=register_exists_message)

    if request.scene == "login" and not user_exists:
        login_not_exists_message="手机号不存在,请先注册"
        raise SendCodeException(message=login_not_exists_message)

    if request.scene == "forget_password" and not user_exists:
        forget_password_not_exists_message="手机号不存在,请先注册"
        raise SendCodeException(message=forget_password_not_exists_message)
    if request.user_type == 0:
        user_type_text = "job_seeker"
    if request.user_type == 1:
        user_type_text = "company"
    # if request.user_type == 2:
    #     user_type_text = "admin"

    sms_code_key=f"bossprogram:{user_type_text}:{request.scene}:{request.phone}"
    sms_code_last_time_key = f"bossprogram:{user_type_text}:sms:last:time:{request.scene}:{request.phone}"
    last_time = redis.get(sms_code_last_time_key)
    now = time.time()
    if last_time and now - float(last_time) < 60:
        raise SendCodeException(message="请在60秒后重试")

    sms_code = redis.get(sms_code_key)
    if sms_code:
        return success_response(
            data={"phone": request.phone, "code": sms_code},
            message="发送验证码成功",
        )

    sms_code = "".join(random.choices('0123456789', k=4))
    redis.set(sms_code_key, sms_code, 60 * 5)
    redis.set(sms_code_last_time_key, now)
    return success_response(
        data={"phone": request.phone, "code": sms_code},
        message="发送验证码成功",
    )

async def register(request: Register):
    #求职者注册逻辑
    if not all([request.confirm_password, request.password, request.phone, request.code]):
        raise RegisterException(message="参数不全")
    user_exists = await User.filter(phone=request.phone).exists()
    if user_exists:
        raise RegisterException(message="用户已存在")
    sms_code_key=f"bossprogram:job_seeker:register:{request.phone}"
    sms_code = redis.get(sms_code_key)
    if request.code != sms_code:
        raise RegisterException(message="验证码错误或过期")
    if request.password != request.confirm_password:
        raise RegisterException(message="密码不一致")

    username = f"{request.phone}"
    await User.create(
        username=username,
        avatar="",
        email="",
        phone=request.phone,
        password=content_hash(request.password),
        user_type=0,
    )
    redis.delete(sms_code_key)
    return success_response(
        data={"phone": request.phone, "user_type": 0},
        message="注册成功",
    )

async def code_login(request: CodeLogin):
    user = await User.filter(phone=request.phone, user_type=request.user_type).first()
    if not user:
        raise LoginException(message="用户不存在，请先注册")
    user_type_text = "job_seeker"
    if request.user_type == 1:
        user_type_text = "company"
    if request.code !=redis.get(f"bossprogram:{user_type_text}:login:{request.phone}"):
        raise LoginException(message="验证码错误或过期")
    if user:
        token = generate_token(user.id, user.phone)
        logger.info(f"手机号验证通过，生成token:{token}")
        return success_response(
            data={
                "token": token,
                "phone": user.phone,
                "candidate_id": user.id,
            },
            message="登录成功",
        )

async def forgot_password(request:ForgotPassword ):
    user = await User.filter(phone=request.phone, user_type=request.user_type).first()
    if not user:
        raise LoginException(message="用户不存在，请先注册")
    if request.password != request.confirm_password:
        raise RegisterException(message="密码不一致")
    if request.user_type == 0:
        user_type_text = "job_seeker"
    if request.user_type == 1:
        user_type_text = "company"
    if request.code !=redis.get(f"bossprogram:{user_type_text}:forget_password:{request.phone}"):
        raise LoginException(message="验证码错误或过期")
    user.password = content_hash(request.password)
    await user.save()
    redis.delete(f"bossprogram:{user_type_text}:forget_password:{request.phone}")
    return success_response(
        data={"phone": request.phone},
        message="修改密码成功",
    )
