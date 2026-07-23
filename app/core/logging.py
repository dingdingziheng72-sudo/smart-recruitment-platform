# app/core/logging.py
from loguru import logger
import sys
import logging
from pathlib import Path

from app.config.setting import settings

# 移除默认处理器
logger.remove()

# 控制台输出（开发环境）
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    level="DEBUG" if settings.DEBUG else "INFO",
    colorize=True
)

# 创建日志目录
log_dir = Path("logs")
log_dir.mkdir(exist_ok=True)

# INFO 级别及以上日志文件
logger.add(
    log_dir / "info_{time:YYYY-MM-DD}.log",
    rotation="00:00",  # 每天午夜轮转
    retention="30 days",  # 保留 30 天
    compression="zip",  # 压缩旧日志
    level="INFO",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
    encoding="utf-8",
    filter=lambda record: record["level"].name == "INFO",
    enqueue=True,
)

# WARNING 级别日志文件
logger.add(
    log_dir / "warning_{time:YYYY-MM-DD}.log",
    rotation="00:00",  # 每天午夜轮转
    retention="30 days",  # 保留 30 天
    compression="zip",  # 压缩旧日志
    level="WARNING",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
    encoding="utf-8",
    filter=lambda record: record["level"].name == "WARNING",
    enqueue=True,
)

# ERROR 级别及以上日志文件
logger.add(
    log_dir / "error_{time:YYYY-MM-DD}.log",
    rotation="00:00",  # 每天午夜轮转
    retention="90 days",  # 保留 90 天，错误日志保留更长时间
    compression="zip",  # 压缩旧日志
    level="ERROR",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
    encoding="utf-8",
    filter=lambda record: record["level"].name in ["ERROR", "CRITICAL"],
    enqueue=True,
)

# 全量日志文件（包含所有级别）
logger.add(
    log_dir / "all_{time:YYYY-MM-DD}.log",
    rotation="00:00",  # 每天午夜轮转
    retention="7 days",  # 保留 7 天
    compression="zip",  # 压缩旧日志
    level="DEBUG",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
    encoding="utf-8",
    enqueue=True,
)


# SQL 日志文件（专门记录数据库 SQL 语句）
def sql_filter(record):
    """过滤 SQL 相关的日志"""
    name = record["name"].lower()
    message = record["message"].lower()
    # 捕获 tortoise 后端相关的日志，特别是包含 SQL 语句的日志
    return (
            "tortoise.backends" in name or
            "sql" in message or
            "select" in message or
            "insert" in message or
            "update" in message or
            "delete" in message or
            "create" in message or
            "alter" in message
    )


logger.add(
    log_dir / "sql_{time:YYYY-MM-DD}.log",
    rotation="00:00",  # 每天午夜轮转
    retention="30 days",  # 保留 30 天
    compression="zip",  # 压缩旧日志
    level="DEBUG",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name} - {message}",
    encoding="utf-8",
    filter=sql_filter,
    enqueue=True,
)


# 配置标准 logging 模块，将 Tortoise ORM 的日志转发到 loguru
class InterceptHandler(logging.Handler):
    """拦截标准 logging 的输出，转发到 loguru"""

    def emit(self, record):
        # 获取对应的 loguru 级别
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # 找到调用者信息
        frame, depth = sys._getframe(6), 6
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())


# 配置 Tortoise ORM 的 logger
def setup_tortoise_logging():
    """配置 Tortoise ORM 的日志输出"""
    # 拦截所有 tortoise 相关的 logger
    logging_loggers = [
        "tortoise",
        "tortoise.backends",
        "tortoise.backends.mysql",
        "tortoise.backends.asyncpg",
        "tortoise.backends.sqlite",
    ]

    for logger_name in logging_loggers:
        logging_logger = logging.getLogger(logger_name)
        logging_logger.handlers = [InterceptHandler()]
        logging_logger.setLevel(logging.DEBUG if settings.db_echo else logging.INFO)
        logging_logger.propagate = False


# 初始化 Tortoise 日志配置
if settings.db_echo:
    setup_tortoise_logging()

# 导出 logger
__all__ = ["logger", "setup_tortoise_logging"]
