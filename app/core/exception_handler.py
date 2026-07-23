import sys
import traceback

from starlette.requests import Request
from starlette.responses import JSONResponse

from app.config.setting import settings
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

    raw_msg = exc.message
    msg = (raw_msg or "").strip() or type(exc).__name__
    # 仅替换「空」与历史字面「失败」；勿用 msg == ResponseMessage.ERROR（默认文案会用于正常业务封装）
    if msg in ("", "失败"):
        msg = type(exc).__name__
    logger.error(f"BaseAPIException异常:{exc.code},{raw_msg!r} -> 响应:{msg!r}")
    # 凡走本处理器，data 必带指纹；若你仍看到 data=null，说明响应不是本进程/本仓库代码发出
    _stamp = {"_boss": "bossprogram", "_handler": "base-api", "_path": str(request.url.path)}
    if exc.data is None:
        merged = _stamp
    elif isinstance(exc.data, dict):
        merged = {**exc.data, **_stamp}
    else:
        merged = {"_payload": exc.data, **_stamp}
    payload = error_response(message=msg, code=exc.code, data=merged)
    try:
        body = payload.model_dump(mode="json")
    except Exception as enc_e:
        logger.error("api_exception_handler JSON 序列化失败: {}", enc_e)
        # 与正常分支一致带上指纹，避免前端只看到 data=null、message 含糊
        body = {
            "code": exc.code,
            "message": msg if msg not in ("", "失败") else type(exc).__name__,
            "data": {**_stamp, "_note": "model_dump_failed"},
        }
    return JSONResponse(
        status_code=200,
        content=body,
        headers={"X-Boss-Err": "base-api"},
    )


def _pymongo_auth_failure_handler(request: Request, exc: Exception) -> JSONResponse | None:
    """MongoDB 未认证时返回明确提示，避免笼统的 OperationFailure。"""
    name = type(exc).__name__
    text = str(exc).lower()
    if name not in ("OperationFailure", "ConfigurationError") and "authentication" not in text:
        return None
    msg = (
        "MongoDB 认证失败，请确认 .env 中 MONGODB_USER=admin、MONGODB_PASSWORD=YOUR_PASSWORD "
        "后执行 stop_backend 再 run_backend 重启"
    )
    payload = error_response(message=msg, code=ResponseCode.ERROR, data={"path": str(request.url.path)})
    return JSONResponse(status_code=200, content=payload.model_dump(mode="json"), headers={"X-Boss-Err": "mongo-auth"})


def general_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    全局异常处理
    :param request:
    :param exc:
    :return:
    """
    mongo_resp = _pymongo_auth_failure_handler(request, exc)
    if mongo_resp is not None:
        return mongo_resp

    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    # 勿仅用 logger.exception("...")：此处不在 except 块内，默认不会附带堆栈
    logger.error("Unhandled exception path={} {}\n{}", request.url.path, exc, tb)
    sys.stderr.write(f"[boss] Unhandled API exception {request.url.path}: {exc!r}\n{tb}")
    sys.stderr.flush()

    _show_detail = getattr(settings, "debug_mode", False) or getattr(settings, "DEBUG", False)
    # 任意环境 message 为异常类型名；data 始终带 path/exc_type（便于区分旧部署与代理/mock）
    msg = type(exc).__name__
    err_data: dict = {
        "path": str(request.url.path),
        "exc_type": type(exc).__name__,
        "_boss": "bossprogram",
        "_handler": "unhandled",
    }
    if _show_detail:
        msg = f"{type(exc).__name__}: {exc}"
        err_data["detail"] = str(exc)

    payload = error_response(message=msg, code=ResponseCode.ERROR, data=err_data)
    try:
        body = payload.model_dump(mode="json")
    except Exception as enc_e:
        logger.error("general_exception_handler JSON 序列化失败: {}", enc_e)
        body = {"code": ResponseCode.ERROR, "message": msg, "data": err_data}
    return JSONResponse(
        status_code=500,
        content=body,
        headers={"X-Boss-Err": "unhandled"},
    )
