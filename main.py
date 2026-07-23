import asyncio
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from tortoise import Tortoise
from tortoise.exceptions import DBConnectionError, OperationalError

# 必须先注册 ORM 模型，再加载各 app.api.*，否则 candidate_service 等链式导入可能长时间阻塞
import app.models  # noqa: F401

from starlette.responses import JSONResponse

from app.api.chat_api import chat_router
from app.api.candidate_assistant_api import candidate_assistant_router
from app.api.company_rag_api import company_rag_router
from app.api.admin_api import admin_router
from app.api.company_api import company_auth_router
from app.api.candidate_jobs_api import candidate_jobs_router
from app.api.third_party import third_dingtalk_router
from app.api.upload_file_api import file_router
from app.core.logging import setup_tortoise_logging
from app.core.mq_context import bind_mq

from app.api.candidate_api import (user_router, user_sms_code_router,
                                   jobseeker_register_router,user_code_login_router,
                                   user_code_forgot_password_router, candidate_profile_router)
from app.config.setting import settings
from app.core.database import TORTOISE_ORM
from app.core.exception_handler import api_exception_handler, general_exception_handler
from app.core.middlewares import LoggingMiddleware
from app.core.logging import logger
from app.core.mongodb import connect_mongodb, close_mongodb
from app.core.rabbitmq import RabbitMQManager
from app.core.rabbitmq_consume import process_task, candidate_process_task, company_cert_ocr_task
from app.service.admin_service import ensure_admin_user
from app.core.company_cert_constants import COMPANY_CERT_OCR_QUEUE
from app.utils.exceptions import BaseAPIException
from app.utils.response_util import success_response, error_response, ResponseCode


rabbitmq = RabbitMQManager(
    url=settings.rabbitmq_url,
    connect_timeout=float(settings.rabbitmq_connect_timeout_seconds),
)


async def boss_request_validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """路径/Query/Body 校验失败时仍返回与前端约定一致的 JSON（HTTP 200 + code≠200），避免网关只显示「失败」。"""
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = " -> ".join(str(x) for x in first.get("loc", ()))
    tail = first.get("msg") or ""
    msg = (f"参数不合法：{loc} {tail}".strip() if loc or tail else "参数不合法")[:500]
    stamp = {"_boss": "bossprogram", "_handler": "validation", "_path": str(request.url.path)}
    payload = error_response(message=msg, code=ResponseCode.ERROR, data={**stamp, "errors": errors})
    return JSONResponse(
        status_code=200,
        content=payload.model_dump(mode="json"),
        headers={"X-Boss-Err": "validation"},
    )


def _boot_stderr(msg: str) -> None:
    """启动阶段写到 stderr，避免仅依赖 loguru 时控制台看不到进度。"""
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()


# 定义 lifespan 生命周期函数
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    使用 lifespan 管理应用的生命周期。
    先初始化数据库与预置管理员，再连接 RabbitMQ 并启动消费者（含企业营业执照 OCR 审核队列）。
    """
    logger.info(
        "lifespan startup：子进程开始初始化（若使用 uvicorn --reload，上面几条 INFO 来自父进程；"
        "本条及之后为工作进程日志）"
    )
    logger.info("正在初始化 Tortoise-ORM（加载模型与连接配置）...")
    try:
        _boot_stderr("[boss] Tortoise.init() starting…")
        await asyncio.wait_for(
            Tortoise.init(config=TORTOISE_ORM),
            timeout=float(settings.db_init_timeout_seconds),
        )
        _boot_stderr("[boss] Tortoise.init() finished")
        logger.info("Tortoise.init 已完成（配置与模型注册）")
    except asyncio.TimeoutError as e:
        logger.error(
            "Tortoise.init 在 %s 秒内未完成（检查 MySQL、模型包、或增大 db_init_timeout_seconds）",
            settings.db_init_timeout_seconds,
        )
        raise RuntimeError(
            "Tortoise.init 超时：请确认 MySQL 可连；若与 Aerich 相关，请保持 include_aerich_models=false（默认）"
        ) from e
    except (DBConnectionError, OperationalError, OSError) as e:
        logger.error(
            "无法连接或初始化数据库：请确认 MySQL 已启动，且配置正确。"
            " host=%s port=%s database=%s user=%s connect_timeout=%ss。原始错误：%s",
            settings.db_host,
            settings.db_port,
            settings.db_name,
            settings.db_user,
            settings.db_connect_timeout,
            e,
        )
        raise RuntimeError(
            "数据库初始化失败：请检查 MySQL 是否运行、账号库名是否正确，"
            "开发环境建议 db_host 使用 127.0.0.1 以避免 Windows 上 localhost 解析异常"
        ) from e

    try:
        if settings.skip_generate_schemas:
            logger.warning(
                "已跳过 generate_schemas（settings.skip_generate_schemas=True 或环境变量覆盖）；"
                "请确认表结构已由 Aerich 迁移或手工同步"
            )
        else:
            logger.info(
                "开始 generate_schemas(safe=True)：将首次连接 MySQL 并检查/创建表，表多或库锁时可能较慢…"
            )
            _boot_stderr("[boss] generate_schemas() starting…")
            await asyncio.wait_for(
                Tortoise.generate_schemas(safe=True),
                timeout=float(settings.db_schema_sync_timeout_seconds),
            )
            _boot_stderr("[boss] generate_schemas() finished")
            logger.info("generate_schemas 已完成")
    except asyncio.TimeoutError as e:
        logger.error(
            "generate_schemas 在 %s 秒内未完成（MySQL 慢/锁等待/表多）。"
            "可在 .env 设置 skip_generate_schemas=true 跳过，或增大 db_schema_sync_timeout_seconds。",
            settings.db_schema_sync_timeout_seconds,
        )
        raise RuntimeError(
            "generate_schemas 超时：请检查 MySQL 锁与性能，或设置 skip_generate_schemas=true（仅开发）"
        ) from e
    except (DBConnectionError, OperationalError, OSError) as e:
        logger.error("generate_schemas 失败: %s", e)
        raise
    logger.info("数据库连接与表结构检查完成")
    logger.info(
        "BOSS_API_FINGERPRINT=v2-20260512（错误 JSON 若无 _boss 字段，说明未命中本仓库当前进程）"
    )

    _boot_stderr("[boss] ensure_admin_user() starting…")
    await ensure_admin_user()
    _boot_stderr("[boss] ensure_admin_user() done")

    if not settings.rag_skip_index_on_startup:
        try:
            from app.service.company_rag_service import rebuild_knowledge_index

            _boot_stderr("[boss] RAG knowledge index …")
            rag_info = await rebuild_knowledge_index()
            _boot_stderr(
                f"[boss] RAG index done chunks={rag_info.get('chunkCount', 0)}"
            )
        except Exception as e:
            logger.warning(
                "RAG 知识库索引构建失败（可稍后 POST /company/rag/reindex）: %s", e
            )

    if settings.mongodb_skip_startup:
        logger.warning("已跳过 MongoDB 启动（mongodb_skip_startup=True）；聊天接口不可用")
    else:
        try:
            _boot_stderr("[boss] MongoDB connect() …")
            await asyncio.wait_for(connect_mongodb(), timeout=10.0)
            _boot_stderr("[boss] MongoDB connect() done")
        except Exception as e:
            from app.core.mongodb import close_mongodb

            await close_mongodb()
            logger.warning("MongoDB 连接失败，聊天功能不可用: %s", e)
            _boot_stderr(f"[boss] MongoDB connect failed: {e}")

    bind_mq(rabbitmq)

    _mq_timeout = float(settings.rabbitmq_startup_timeout_seconds)

    if settings.rabbitmq_skip_startup:
        logger.warning(
            "已跳过 RabbitMQ 启动（rabbitmq_skip_startup=True）；发布/消费队列不可用。"
        )
    else:
        logger.info(
            "开始连接 RabbitMQ 并注册消费者（MQ 不可达时约 {:.0f}s 超时后继续启动 HTTP）…",
            _mq_timeout,
        )
        # 避免在 connect() 内首次 import aio_pika 时长时间无日志；全仓库 --reload 时 WatchFiles 易拖慢事件循环
        _boot_stderr("[boss] preload aio_pika（首次略慢属正常）…")
        import aio_pika  # noqa: F401

        async def _start_rabbitmq() -> None:
            _boot_stderr("[boss] RabbitMQ connect() …")
            await rabbitmq.connect()
            _boot_stderr("[boss] RabbitMQ start_consumer task_queue …")
            await rabbitmq.start_consumer("task_queue", process_task)
            _boot_stderr("[boss] RabbitMQ start_consumer candidate_task_queue …")
            await rabbitmq.start_consumer("candidate_task_queue", candidate_process_task)
            _boot_stderr("[boss] RabbitMQ start_consumer company_cert_ocr …")
            await rabbitmq.start_consumer(COMPANY_CERT_OCR_QUEUE, company_cert_ocr_task)

        try:
            await asyncio.wait_for(_start_rabbitmq(), timeout=_mq_timeout)
            logger.info("RabbitMQ 与消费者启动完成")
        except asyncio.TimeoutError:
            _boot_stderr(
                f"[boss] RabbitMQ startup timed out after {_mq_timeout}s (closing with timeout)…"
            )
            logger.warning(
                "RabbitMQ 在 {:.0f}s 内未完成连接与消费者注册，已跳过队列启动（HTTP 接口仍可用）。"
                "请确认 Docker 已映射 5672、或在 .env.dev 设置 RABBITMQ_URL；"
                "若使用 uvicorn --reload 且监视了整个项目目录，请改用 .\\run_backend.ps1 -HotReload（仅监视 app），"
                "否则事件循环易被 WatchFiles 拖慢、表现为长时间停在本处。"
                "临时可先设 rabbitmq_skip_startup=true。",
                _mq_timeout,
            )
            try:
                await asyncio.wait_for(rabbitmq.close(), timeout=8.0)
            except Exception:
                pass
        except Exception as e:
            logger.warning(f"RabbitMQ 启动失败: {e}")
            try:
                await asyncio.wait_for(rabbitmq.close(), timeout=8.0)
            except Exception:
                pass

    yield  # 应用运行阶段

    try:
        await asyncio.wait_for(rabbitmq.close(), timeout=12.0)
    except Exception:
        pass
    try:
        await close_mongodb()
    except Exception:
        pass
    await Tortoise.close_connections()
    logger.info("数据库连接已关闭")


setup_tortoise_logging()
app = FastAPI(
    title=settings.app_title,
    version=settings.app_version,
    description=settings.app_description,
    lifespan=lifespan
)
app.add_middleware(LoggingMiddleware)


async def boss_build_probe():
    """用于确认浏览器/代理是否连到本仓库正在运行的 uvicorn。"""
    from app.core.mongodb import is_mongo_ready

    return success_response(
        data={
            "app": "bossprogram",
            "build": "v2-20260512-chat",
            "mongoReady": is_mongo_ready(),
        },
        message="bossprobe-ok",
    )


for _boss_build_path in (
    "/__boss/build",
    "/__boss/build/",
    "/api/__boss/build",
    "/api/__boss/build/",
    # 部分环境对路径中的「__」不友好；以下路径经 /api 代理 strip 后命中后端
    "/bossprogram/probe",
    "/bossprogram/probe/",
    "/api/bossprogram/probe",
    "/api/bossprogram/probe/",
):
    app.add_api_route(
        _boss_build_path,
        boss_build_probe,
        methods=["GET"],
        include_in_schema=False,
    )


app.add_exception_handler(RequestValidationError, boss_request_validation_handler)
app.add_exception_handler(BaseAPIException, api_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)


def _include_router_bare_and_api(router) -> None:
    """
    同时挂载「无前缀」与「/api 前缀」两套路由：
    - Vite 开发代理会把 /api 剥掉再转发到 uvicorn，命中无前缀路径；
    - 浏览器直连 http://127.0.0.1:8000/api/... 时仍须能访问（否则会得到 FastAPI 默认 404 detail）。
    """
    app.include_router(router)
    app.include_router(router, prefix="/api")


_include_router_bare_and_api(user_router)
_include_router_bare_and_api(user_sms_code_router)
_include_router_bare_and_api(jobseeker_register_router)
_include_router_bare_and_api(user_code_login_router)
_include_router_bare_and_api(user_code_forgot_password_router)
_include_router_bare_and_api(candidate_profile_router)
_include_router_bare_and_api(file_router)
_include_router_bare_and_api(company_auth_router)
_include_router_bare_and_api(candidate_jobs_router)
_include_router_bare_and_api(admin_router)
_include_router_bare_and_api(third_dingtalk_router)
_include_router_bare_and_api(chat_router)
_include_router_bare_and_api(candidate_assistant_router)
_include_router_bare_and_api(company_rag_router)
