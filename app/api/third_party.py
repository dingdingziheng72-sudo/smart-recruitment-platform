import json

from loguru import logger
from starlette.responses import HTMLResponse

from app.schemas.candidate import DingtalkBindPhone
from app.service.third_party_service import dingding_is_bind, bind_dingtalk_phone, get_dingtalk_login_payload
from app.utils.exceptions import DingTalkException
from app.config.setting import settings
from fastapi import APIRouter


third_dingtalk_router = APIRouter(
    tags=["第三方钉钉登录"],
)

DINGTALK_CLIENT_ID=settings.DINGTALK_CLIENT_ID
DINGTALK_CLIENT_SECRET=settings.DINGTALK_CLIENT_SECRET

# 与 settings.DINGTALK_REDIRECT_URI 保持一致的回调路径
@third_dingtalk_router.get("/third_party/dingtalk/login/callback",summary="钉钉登录",description="钉钉登录")
async def dingtalk_login(code:str):
    """
    钉钉登录，code来自钉钉 OAuth 授权回调
    """
    logger.info(f"钉钉回调, code: {code}")
    import httpx

    #1.换取access_token
    token_url = "https://api.dingtalk.com/v1.0/oauth2/userAccessToken"
    token_payload = {
        "clientId": DINGTALK_CLIENT_ID,
        "clientSecret": DINGTALK_CLIENT_SECRET,
        "code": code,
        "grantType": "authorization_code",
        # 首次换取不需要refreshToken，删除该字段
    }
    #httpx异步调接口，request同步调接口
    async with httpx.AsyncClient() as client:
        try:
            token_res = await client.post(token_url, json=token_payload)
            token_res.raise_for_status()
        except Exception as e:
            logger.error(f"钉钉登录获取Token失败, {str(e)}")
            raise DingTalkException(message="钉钉异常,获取Token失败")
        token_data = token_res.json()
        logger.info(f"钉钉登录获取Token成功, {token_data}")
        access_token = token_data.get("access_token") or token_data.get("accessToken")
        if not access_token:
            logger.error(f"钉钉Token返回异常, {token_data}")
            err_code = token_data.get("errcode") or token_data.get("code") or token_data.get("errorCode")
            err_msg = token_data.get("errmsg") or token_data.get("message") or token_data.get("errorMessage")
            request_id = token_data.get("request_id") or token_data.get("requestId")
            raise DingTalkException(
                message=f"钉钉换取Token失败: code={err_code}, msg={err_msg}, request_id={request_id}"
            )
        #2.获取用户信息
        user_url = "https://api.dingtalk.com/v1.0/contact/users/me"
        hearders ={
            "x-acs-dingtalk-access-token": access_token
        }
        try:
            user_res = await client.get(user_url, headers=hearders)
            user_res.raise_for_status()
        except Exception as e:
            logger.error(f"钉钉登录获取用户信息失败, {str(e)}")
            raise DingTalkException(message="钉钉异常,获取用户信息失败")
        #3.返回用户信息,构造返回给父窗口的HTML通知页
        user_data = user_res.json()
        logger.info(f"钉钉登录获取用户信息成功, {user_data}")
        user_info = {
            "nick": user_data.get("nick", ""),
            "avatarUrl": user_data.get("avatarUrl", ""),
            "openId": user_data.get("openId", ""),
            "unionId": user_data.get("unionId", ""),
            "mobile": user_data.get("mobile", ""),
        }
        # 判断用户是否已经绑定
        bool = await dingding_is_bind(user_data)
        login_payload = {}
        if bool:
            login_payload = await get_dingtalk_login_payload(user_info.get("openId", ""))
        # 通过postMessage将数据传递给打开此窗口的父页面，然后关闭自身
        html_content = f"""
           <html>
           <body>
           <script>
               (function() {{
                   var messageData = {{
                       type: 'dingtalk_callback',
                       code: '{code}',
                       is_bind: {json.dumps(bool)},
                       userInfo: {json.dumps(user_info)},
                       loginData: {json.dumps(login_payload)}
                   }};
                   try {{
                       window.opener.postMessage(messageData, '*');
                       console.log('postMessage sent successfully');
                   }} catch (e) {{
                       console.error('postMessage failed', e);
                   }}
                   // 延迟关闭，确保父页面有机会接收消息
                   setTimeout(function() {{
                       window.close();
                   }}, 500);
               }})();
           </script>
           </body>
           </html>
           """
        return HTMLResponse(content=html_content)


@third_dingtalk_router.post("/third_party/dingtalk/bind_phone", summary="钉钉绑定手机号")
async def dingtalk_bind_phone(request: DingtalkBindPhone):
    """
    钉钉登录后绑定手机号：
    - 校验短信验证码（scene=dingtalk_bind）
    - 绑定 third_part 到 all_user
    - 返回登录态 token
    """
    return await bind_dingtalk_phone(
        open_id=request.open_id,
        phone=request.phone,
        code=request.code,
    )











