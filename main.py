from contextlib import asynccontextmanager

from fastapi import FastAPI
from tortoise import Tortoise

from app.api.candidate_api import (user_router, user_sms_code_router,
                                   jobseeker_register_router,user_code_login_router,
                                   user_code_forgot_password_router)
from app.config.setting import settings
from app.core.database import TORTOISE_ORM
from app.core.exception_handler import api_exception_handler, general_exception_handler
from app.core.logging import logger
from app.utils.exceptions import BaseAPIException


# 定义 lifespan 生命周期函数
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    使用 lifespan 管理应用的生命周期。
    在应用启动时初始化数据库连接，在应用关闭时释放连接。
    这是 FastAPI 推荐的最佳实践。
    """
    # 启动时执行的代码

    logger.info("正在初始化 Tortoise-ORM...")
    # 启动阶段：初始化 Tortoise-ORM 连接
    await Tortoise.init(config=TORTOISE_ORM)
    # 根据已注册模型自动创建缺失表（开发环境使用）
    await Tortoise.generate_schemas(safe=True)
    # safe=True：表已存在就跳过，不会强行重建（更安全）
    logger.info("数据库连接初始化完成")


    yield  # 应用运行阶段

    # 关闭阶段：销毁数据库连接
    await Tortoise.close_connections()
    logger.info("数据库连接已关闭")


app = FastAPI(
    title=settings.app_title,
    version=settings.app_version,
    description=settings.app_description,
    lifespan=lifespan,
)
app.add_exception_handler(BaseAPIException, api_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)

app.include_router(user_router)
app.include_router(user_sms_code_router)
app.include_router(jobseeker_register_router)
app.include_router(user_code_login_router)
app.include_router(user_code_forgot_password_router)

@app.get("/")
async def root():
    return {"message": "Hello World"}


@app.get("/hello/{name}")
async def say_hello(name: str):
    return {"message": f"Hello {name}"}
