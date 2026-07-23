"""MongoDB（Motor）连接，用于企业与求职者即时消息。"""

from __future__ import annotations

from urllib.parse import quote_plus

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.config.setting import settings
from app.core.logging import logger

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None
_mongo_ready: bool = False


def is_mongo_ready() -> bool:
    return _mongo_ready


def _build_mongodb_uri() -> str:
    explicit = (settings.mongodb_url or "").strip()
    user = (getattr(settings, "mongodb_user", None) or "").strip()
    password = (getattr(settings, "mongodb_password", None) or "").strip()
    if user and password:
        host = getattr(settings, "mongodb_host", "127.0.0.1")
        port = int(getattr(settings, "mongodb_port", 27017))
        db_name = settings.mongodb_db_name or "boss_chat"
        auth_source = getattr(settings, "mongodb_auth_source", "admin") or "admin"
        return (
            f"mongodb://{quote_plus(user)}:{quote_plus(password)}"
            f"@{host}:{port}/{db_name}?authSource={auth_source}"
        )
    return explicit


def _reset_mongo_state() -> None:
    global _client, _db, _mongo_ready
    if _client is not None:
        _client.close()
    _client = None
    _db = None
    _mongo_ready = False


def get_mongo_db() -> AsyncIOMotorDatabase:
    if not _mongo_ready or _db is None:
        raise RuntimeError(
            "MongoDB 未就绪，请确认 Docker 已启动且 .env 中 MONGODB_URL 或 "
            "MONGODB_USER/MONGODB_PASSWORD 配置正确，然后重启后端"
        )
    return _db


async def connect_mongodb() -> None:
    global _client, _db, _mongo_ready
    _reset_mongo_state()

    url = _build_mongodb_uri()
    if not url:
        logger.warning("mongodb_url 为空，聊天功能不可用")
        return

    try:
        _client = AsyncIOMotorClient(url, serverSelectionTimeoutMS=8000)
        _db = _client.get_database(settings.mongodb_db_name)
        # 必须在业务库上校验读写；无账号时 ping 有时仍会通过
        await _db.command("ping")
        await _db.chat_sessions.find_one({})
        try:
            await _ensure_indexes(_db)
        except Exception as e:
            logger.warning("MongoDB 索引创建跳过（无权限或已存在）: %s", e)
        _mongo_ready = True
        logger.info("MongoDB 已连接 database=%s", settings.mongodb_db_name)
    except Exception:
        _reset_mongo_state()
        raise


async def _ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    await db.chat_sessions.create_index([("company_id", 1), ("last_message_at", -1)])
    await db.chat_sessions.create_index([("candidate_user_id", 1), ("last_message_at", -1)])
    await db.chat_messages.create_index([("session_id", 1), ("created_at", 1)])


async def close_mongodb() -> None:
    _reset_mongo_state()
    logger.info("MongoDB 连接已关闭")
