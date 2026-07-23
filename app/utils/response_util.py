"""
统一响应结果集工具模块
{
"code":1/0,
"message":"成功/失败"
"data":{},[{}],""
}


提供标准化的 API 响应格式：{code, message, data}
"""
from typing import Optional, Generic, TypeVar, Any

from pydantic import BaseModel


# 定义响应状态码常量
class ResponseCode:
    """响应状态码常量"""
    SUCCESS = 200  # 成功
    CREATED = 201  # 创建成功
    ERROR = 400  # 业务错误（与 HTTP 400 无必然对应，见各接口约定）
    UNAUTHORIZED = 401  # 未授权/登录过期


# 定义响应消息常量
class ResponseMessage:
    """响应消息常量"""
    SUCCESS = "成功"
    CREATED = "创建成功"
    # 勿用「失败」二字：与历史裸 error_response 默认值混淆，且不利于前端区分
    ERROR = "业务未通过"


# 定义泛型类型变量，用于响应数据的类型
T = TypeVar('T')


class ApiResponse(BaseModel, Generic[T]):
    """
    统一 API 响应模型

    username : str|None = None
    user:Optional[str]

    示例:
        {
            "code": 200,
            "message": "操作成功",
            "data": {...}
        }
    """
    code: int = ResponseCode.SUCCESS
    message: str = ResponseMessage.SUCCESS
    data: Optional[T] = None

    class Config:
        json_schema_extra = {
            "example": {
                "code": 200,
                "message": "操作成功",
                "data": None
            }
        }


def success_response(
        data: Optional[T] = None,
        message: str = ResponseMessage.SUCCESS,
        code: int = ResponseCode.SUCCESS
) -> ApiResponse[T]:
    """
    成功响应

    Args:
        data: 响应数据，可以是任何类型（字典、列表、对象等）
        message: 响应消息，默认为"操作成功"
        code: 响应状态码，默认为 200

    Returns:
        ApiResponse: 统一格式的响应对象

    Example:
        >>> success_response({"id": 1, "name": "张三"})
        ApiResponse(code=200, message="操作成功", data={"id": 1, "name": "张三"})

        >>> success_response([1, 2, 3], "查询成功")
        ApiResponse(code=200, message="查询成功", data=[1, 2, 3])
    """
    return ApiResponse(code=code, message=message, data=data)


def error_response(
        message: str = ResponseMessage.ERROR,
        code: int = ResponseCode.ERROR,
        data: Optional[T] = None
) -> ApiResponse:
    """
    错误响应

    Args:
        message: 错误消息
        code: 错误状态码，默认为 400
        data: 可选的错误详情数据

    Returns:
        ApiResponse: 统一格式的响应对象

    Example:
        >>> error_response("用户不存在", ResponseCode.NOT_FOUND)
        ApiResponse(code=404, message="用户不存在", data=None)
    """
    # 兼容历史/其它进程仍写入字面「失败」；统一替换，避免前端无从区分是否加载了新代码
    if isinstance(message, str) and message.strip() == "失败":
        message = "业务未通过（请确认仅启动本仓库 uvicorn，并删除 app 下 __pycache__ 后重启）"
    return ApiResponse(code=code, message=message, data=data)
