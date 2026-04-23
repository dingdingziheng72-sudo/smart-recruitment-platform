from starlette.requests import Request
from starlette.responses import JSONResponse

from app.utils.exceptions import BaseAPIException
from app.core.logging import logger
from app.utils.response_util import error_response, ResponseCode


def api_exception_handler(request: Request, exc: BaseAPIException) -> JSONResponse:
    """
    全局异常处理
    :param request:
    :param exc:
    :return:
    """

    logger.error(f"BaseAPIException异常:{exc.code},{exc.message}")
    payload = error_response(message=exc.message, code=exc.code, data=exc.data)
    return JSONResponse(
        status_code=200,
        content=payload.model_dump()
    )


def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    全局异常处理
    :param request:
    :param exc:
    :return:
    """

    logger.exception("Exception异常")
    payload = error_response(message="失败", code=ResponseCode.ERROR)
    return JSONResponse(
        status_code=500,
        content=payload.model_dump()
    )
