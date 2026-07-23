
"""
数据库配置文件
这个文件定义了 Tortoise-ORM 连接 MySQL 数据库所需的所有配置信息
"""

from app.config.setting import settings

# 业务模型；aerich 内置模型仅在 include_aerich_models=True 时注册（避免 import aerich 整包拖慢/卡死启动）
_MODEL_MODULES: list[str] = ["app.models"]
if settings.include_aerich_models:
    _MODEL_MODULES.append("aerich.models")

# TORTOISE_ORM 是 Tortoise-ORM 规定的配置字典变量名
# 后面用 register_tortoise 或 Aerich 时都会引用这个字典
TORTOISE_ORM = {
    # 1. 连接配置 —— 定义数据库连接信息
    "connections": {
        # "default" 是默认连接的名字，必须有一个 default
        "default": {
            # engine：指定数据库后端引擎，MySQL 使用 tortoise.backends.mysql
            "engine": "tortoise.backends.mysql",

            # credentials：数据库连接凭证，包含主机、端口、用户名、密码等
            "credentials": {
                "host": settings.db_host,  # MySQL 服务器地址
                "port": settings.db_port,  # MySQL 端口，默认 3306
                "user": settings.db_user,  # 数据库用户名
                "password": settings.db_password,  # 数据库密码
                "database": settings.db_name,  # 数据库名称
                "minsize": 1,  # 连接池最小连接数
                "maxsize": 5,  # 连接池最大连接数
                "charset": "utf8mb4",  # 字符集，支持 emoji
                "echo": settings.db_echo,  # 是否打印 SQL 语句（开发环境建议开启）
                # 避免 MySQL 未启动时 Tortoise.init 长时间阻塞（asyncmy 会传给连接层）
                "connect_timeout": settings.db_connect_timeout,
            }
        }
    },

    # 2. 应用配置 —— 指定模型所在的模块
    "apps": {
        # "models" 是应用的名字，可以自定义，但 Aerich 需要使用这个名字
        "models": {
            # models 列表：指定包含 Tortoise 模型类的 Python 模块路径
            # aerich.models 见 settings.include_aerich_models（默认不加载，执行 aerich 命令时可打开）
            "models": _MODEL_MODULES,

            # default_connection：指定这个应用使用哪个数据库连接
            "default_connection": "default",
        }
    },

    # 3. 时区配置
    "use_tz": False,  # 是否使用时区
    "timezone": "Asia/Shanghai",  # 时区设置
    "echo": settings.db_echo
}