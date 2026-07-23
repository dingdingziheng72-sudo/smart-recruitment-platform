from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from app.core.logging import logger


class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        logger.info(f"请求:{request.method} {request.url}")
        response = await call_next(request)
        logger.info(f"响应:{response.status_code}")
        try:
            response.headers["X-Boss-Backend"] = "bossprogram"
        except Exception:
            pass
        return response