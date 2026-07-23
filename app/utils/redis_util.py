import redis as redis_lib
from typing import Optional, Union

from app.config.setting import settings


class RedisTool(redis_lib.Redis):
    """

    pip install redis

    Redis 工具类
    通过继承 redis.Redis 提供统一的连接管理
    """

    _instance = None

    def __new__(cls, *args, **kwargs):
        """单例模式，确保全局只有一个 Redis 连接实例"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(
            self,
            host: Optional[str] = None,
            port: Optional[int] = None,
            db: Optional[int] = None,
            max_connections: int = 50
    ):
        """
        初始化 Redis 连接

        注意：由于采用了单例模式，__init__ 会在每次实例化时被调用，
        因此需要检查是否已经初始化过连接池，避免重复创建。
        """
        if hasattr(self, 'connection_pool'):
            return

        # 优化：使用 is None 判断，避免 port=0 或 db=0 时被错误覆盖
        host = host if host is not None else settings.REDIS_HOST
        port = port if port is not None else settings.REDIS_PORT
        db = db if db is not None else settings.REDIS_DB

        # 创建连接池
        redis_pool = redis_lib.ConnectionPool(
            host=host,
            port=port,
            db=db,
            decode_responses=True,
            max_connections=max_connections,
            socket_connect_timeout=5,
            socket_timeout=5
        )

        # 调用父类初始化
        super().__init__(connection_pool=redis_pool)


def get_redis_tool() -> RedisTool:
    """
    获取 Redis 工具类实例
    用于 FastAPI 依赖注入
    """
    return RedisTool()