import os
from typing import Optional

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# 先加载基础 .env，让 FASTAPI_ENV 可被读取
load_dotenv(".env")


class BaseAppSettings(BaseSettings):
    """
    基础配置类（所有环境共享）
    """
    model_config = SettingsConfigDict(
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_file=".env",
    )

    # 通用配置
    app_title: str = "FastAPI 项目脚手架"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"
    app_description: str = "Boss项目的接口文档,包含求职者端,企业端,管理端"


class DevAppSettings(BaseAppSettings):
    """开发环境"""
    model_config = SettingsConfigDict(env_file=(".env", ".env.dev"))

    # 服务
    server_port: int = 8000
    debug_mode: bool = True

    # 数据库
    db_url: str = "mysql+pymysql://root:123456@localhost:3306/fastApiProject004"
    db_host: str = "localhost"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = "123456"
    db_name: str = "my-fastapi"
    db_echo: bool = True
    db_minsize: int = 10

    DEBUG: bool = True

    # 安全
    secret_key: str = "dev-secret-key-123456-pydantic"
    jwt_token_secret_key: str = "dhsjjdkfjdkfrjfrjgr-278783jkdsdhjdhjsds-dsdksjdkajskajieuiwueiwhdshmxzxno9iy"
    token_expire_minutes: int = 120
    cors_allow_origins: list[str] = ["*"]

    # 阿里云OSS
    ALIYUN_OSS_ACCESS_KEY_ID: str = "<KEY>"
    ALIYUN_OSS_ACCESS_KEY_SECRET: str = "<KEY>"
    ALIYUN_OSS_ENDPOINT: str = "oss-cn-beijing.aliyuncs.com"
    ALIYUN_OSS_BUCKET_NAME: str = "fastapi-project-004"

    # 钉钉
    DINGTALK_APP_KEY: str = "bf8ad584-a6d1-454d-8291-5e0158b4722b"
    DINGTALK_APP_SECRET: str = "aXcjO7PPZSp8cf-YiIq_98hciotFO6fh5l3VSupaNs7NKO2YpazRNv5h3ptd73a_"
    DINGTALK_REDIRECT_URI: str = "http://127.0.0.1:8000/third_party/dingtalk/login/callback"

    # 高德地图
    AMAP_SERVRER_KEY: str = "d0c0c0c0c0c0c0c0c0c0c0c0c0c0c0c0"

    # 微信支付 V3
    MCH_ID: str = "1558950191"
    MCH_SERIAL_NO: str = "34345964330B66427E0D3D28826C4993C77E631F"
    PRIVATE_KEY_PATH: str = "apiclient_key.pem"
    API_V3_KEY: str = "UDuLFDcmy5Eb6o0nTNZdu6ek4DDh4K8B"
    APP_ID: str = "wx74862e0dfcf69954"
    DOMAIN: str = "https://api.mch.weixin.qq.com"
    NOTIFY_DOMAIN: str = "https://xxx.ngrok.io"
    PARTNER_KEY: str = "T6m9iK73b0kn9g5v426MKfHQH7X8rKwb"

    @property
    def NATIVE_ORDER_URL(self):
        return f"{self.DOMAIN}/v3/pay/transactions/native"

    @property
    def QUERY_ORDER_URL(self):
        return f"{self.DOMAIN}/v3/pay/transactions/id/"

    @property
    def CLOSE_ORDER_URL(self):
        return f"{self.DOMAIN}/v3/pay/transactions/out-trade-no/%s/close"

    @property
    def REFUND_URL(self):
        return f"{self.DOMAIN}/v3/refund/domestic/refunds"

    @property
    def QUERY_REFUND_URL(self):
        return f"{self.DOMAIN}/v3/refund/domestic/refunds/%s"


class TestAppSettings(BaseAppSettings):
    """测试环境"""
    model_config = SettingsConfigDict(env_file=(".env", ".env.test"))

    server_port: int = 8001
    debug_mode: bool = False
    db_url: str = "mysql+pymysql://root:123456@localhost:3306/test_db"
    secret_key: str = "test-secret-key-789012-pydantic"
    cors_allow_origins: list[str] = ["https://test.yourdomain.com"]


class ProdAppSettings(BaseAppSettings):
    """
    生产环境：
    敏感配置 无默认值，必须从环境变量或 .env.prod 读取
    更安全、更规范
    """
    model_config = SettingsConfigDict(env_file=(".env", ".env.prod"))

    server_port: int = 80
    debug_mode: bool = False
    cors_allow_origins: list[str] = ["https://yourdomain.com"]

    # 生产必须配置，不能为空
    db_url: str
    secret_key: str
    jwt_token_secret_key: str
    db_host: str
    db_port: int
    db_user: str
    db_password: str
    db_name: str

    # 支付/OSS/第三方 全部从环境变量读取，不写死代码
    ALIYUN_OSS_ACCESS_KEY_ID: str
    ALIYUN_OSS_ACCESS_KEY_SECRET: str
    API_V3_KEY: str
    MCH_ID: str
    APP_ID: str


# 环境枚举
SUPPORTED_ENVS = ["dev", "test", "prod"]


def get_app_settings(env: Optional[str] = None) -> BaseAppSettings:
    """
    多环境配置工厂（标准写法）
    优先级：传入参数 > 系统环境变量 > 默认 dev
    """
    env = env or os.getenv("FASTAPI_ENV", "dev")

    if env not in SUPPORTED_ENVS:
        raise ValueError(f"环境错误，支持：{SUPPORTED_ENVS}")

    env_map = {
        "dev": DevAppSettings,
        "test": TestAppSettings,
        "prod": ProdAppSettings,
    }
    return env_map[env]()


# 全局唯一配置实例
settings = get_app_settings()