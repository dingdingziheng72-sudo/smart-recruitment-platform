from typing import Any

from app.utils.response_util import ResponseCode


class BaseAPIException(Exception):
    """
    自定义异常
    """
    def __init__(self, code: int, message: str, data: Any = None):
        self.code = code
        self.message = message
        self.data = data
        super().__init__(self.message)


class LoginException(BaseAPIException):
    """
    登录异常
    """
    def __init__(self, message: str = "登录失败", data: Any = None):
        super().__init__(code=ResponseCode.ERROR, message=message, data=data)

class SendCodeException(BaseAPIException):
    """
    登录异常
    """

    def __init__(self, message: str = "发送验证码失败", data: Any = None):
        super().__init__(code=ResponseCode.ERROR, message=message, data=data)


class RegisterException(BaseAPIException):
    """
    注册异常
    """

    def __init__(self, message: str = "注册失败", data: Any = None):
        super().__init__(code=ResponseCode.ERROR, message=message, data=data)
class TokenException(BaseAPIException):
    """
    Token获取异常
    """

    def __init__(self, message: str = "获取Token失败", data: Any = None):
        super().__init__(code=ResponseCode.UNAUTHORIZED, message=message, data=data)
class FileException(BaseAPIException):
    """
    文件上传异常
    """
    def __init__(self, message: str = "文件上传失败", data: Any = None):
        super().__init__(code=ResponseCode.ERROR, message=message, data=data)
class DingTalkException(BaseAPIException):
    """
    钉钉处理异常
    """
    def __init__(self, message: str = "钉钉登录失败", data: Any = None):
        super().__init__(code=ResponseCode.ERROR, message=message, data=data)


class RealNameException(BaseAPIException):
    """
    实名认证异常
    """
    def __init__(self, message: str = "实名认证失败", data: Any = None):
        super().__init__(code=ResponseCode.ERROR, message=message, data=data)