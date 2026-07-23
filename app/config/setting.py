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

    # MySQL 连接超时（秒）；过小易误判网络抖动，过大则数据库未启动时启动阶段长时间无响应
    db_connect_timeout: int = 10
    # generate_schemas 整体超时（秒）；表多、元数据锁或网络抖动时避免启动无限卡住
    db_schema_sync_timeout_seconds: int = 180
    # True 时启动不执行 Tortoise.generate_schemas（表结构请用 Aerich / 手工 SQL 维护）
    skip_generate_schemas: bool = False
    # True 时在 Tortoise 中注册 aerich.models（aerich migrate 等 CLI 需要；默认 False 避免 import aerich 整包拖慢启动）
    include_aerich_models: bool = False
    # Tortoise.init 整体超时（秒）
    db_init_timeout_seconds: int = 120

    # RabbitMQ：Docker 映射 5672 到宿主机时默认可用；其它主机/端口/账号用环境变量 RABBITMQ_URL 覆盖
    rabbitmq_url: str = "amqp://guest:guest@127.0.0.1:5672/"
    # aio_pika 底层 TCP/握手超时（秒）；未设置时 Windows 上无 MQ 可能卡数分钟且 asyncio.wait_for 难以打断
    rabbitmq_connect_timeout_seconds: float = 10.0
    # 启动阶段连接 MQ + 注册消费者的总超时（秒）；应大于 connect_timeout + 余量
    rabbitmq_startup_timeout_seconds: float = 25.0
    # True 时 lifespan 完全不连 RabbitMQ（仅调接口、或 MQ 不可达时临时用）
    rabbitmq_skip_startup: bool = False

    # MongoDB（企业与求职者聊天）
    mongodb_url: str = "mongodb://admin:YOUR_PASSWORD@127.0.0.1:27017/boss_chat?authSource=admin"
    mongodb_user: str = "admin"
    mongodb_password: str = "YOUR_MONGO_PASSWORD"
    mongodb_host: str = "127.0.0.1"
    mongodb_port: int = 27017
    mongodb_auth_source: str = "admin"
    mongodb_db_name: str = "boss_chat"
    mongodb_skip_startup: bool = False

    # 阿里云百炼 DashScope（OpenAI 兼容接口，求职者 AI 助手）
    dashscope_api_key: str = ""
    dashscope_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    dashscope_model: str = "qwen-plus"
    dashscope_embedding_model: str = "text-embedding-v3"

    # 企业 RAG 知识库
    rag_knowledge_dir: str = "data/knowledge"
    # 与 boss 后端 8000 错开；my-reranker-main 建议映射到 8002
    reranker_service_url: str = "http://127.0.0.1:8002"
    rag_rewrite_variants: int = 3
    rag_retrieve_top_k: int = 15
    rag_rerank_top_n: int = 5
    rag_skip_index_on_startup: bool = False

    # Milvus 向量库（企业 RAG）
    milvus_uri: str = "http://127.0.0.1:19530"
    milvus_token: str = ""
    milvus_collection: str = "boss_company_rag"
    milvus_knowledge_set: str = "default"
    # RAG 向量：ollama（bge-m3）| dashscope
    rag_embedding_provider: str = "ollama"
    ollama_embedding_model: str = "bge-m3"
    # RAG 问题改写：ollama（deepseek-r1）| reranker（my-reranker-main）
    rag_rewrite_provider: str = "ollama"
    ollama_rewrite_model: str = "deepseek-r1:8b"
    ollama_rag_timeout_seconds: int = 180

    # 通用配置
    app_title: str = "FastAPI 项目脚手架"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"
    app_description: str = "Boss项目的接口文档,包含求职者端,企业端,管理端"
    REALNAME_ALLOW_DEBUG_BYPASS: bool = False
    # CORS：开发常用 * + False；生产用具体域名时可 True
    cors_allow_credentials: bool = True
    # 未捕获异常时是否在 JSON 中返回简要错误（仅开发建议 True；生产务必 False）
    debug_mode: bool = False


class DevAppSettings(BaseAppSettings):
    """开发环境"""
    model_config = SettingsConfigDict(env_file=(".env", ".env.dev"))

    # 服务
    server_port: int = 8000
    debug_mode: bool = True

    # 数据库
    db_url: str = "mysql+pymysql://root:YOUR_PASSWORD@localhost:3306/fastApiProject004"
    # Windows 下 localhost 常解析为 ::1，若 MySQL 只监听 127.0.0.1 会长时间连不上；开发环境默认用 IPv4
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = "YOUR_DB_PASSWORD"
    db_name: str = "boss-api"
    db_echo: bool = True
    db_minsize: int = 10

    REDIS_HOST :str= "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB : int= 0

    DEBUG: bool = True

    # 安全
    secret_key: str = "dev-secret-key-CHANGE_ME"
    jwt_token_secret_key: str = "YOUR_JWT_SECRET_KEY"
    token_expire_minutes: int = 120
    cors_allow_origins: list[str] = ["*"]
    cors_allow_credentials: bool = False

    # 阿里云OSS
    ALIYUN_OSS_ACCESS_KEY_ID: str = "<KEY>"
    ALIYUN_OSS_ACCESS_KEY_SECRET: str = "<KEY>"
    ALIYUN_OSS_ENDPOINT: str = "oss-cn-beijing.aliyuncs.com"
    ALIYUN_OSS_BUCKET_NAME: str = "fastapi-project-004"

    # 钉钉
    DINGTALK_APP_KEY: str = "YOUR_DINGTALK_APP_KEY"
    DINGTALK_APP_SECRET: str = "YOUR_DINGTALK_APP_SECRET"
    DINGTALK_REDIRECT_URI: str = "http://127.0.0.1:8000/third_party/dingtalk/login/callback"
    DINGTALK_CLIENT_ID: str = ""
    DINGTALK_CLIENT_SECRET: str = ""
    ALIYUN_REALNAME_APP_CODE: str = ""
    ALIYUN_REALNAME_OCR_URL: str = "https://dm-51.data.aliyun.com/rest/160601/ocr/ocr_idcard.json"
    ALIYUN_REALNAME_TIMEOUT_SECONDS: int = 15
    ALIYUN_FACE_VERIFY_APP_CODE: str = ""
    ALIYUN_FACE_VERIFY_URL: str = "https://faceidcardb.shumaidata.com/getfaceidb_qfz"
    ALIYUN_FACE_VERIFY_TIMEOUT_SECONDS: int = 15
    ALIYUN_FACE_VERIFY_THRESHOLD: float = 700
    REALNAME_LIVENESS_REQUIRED: bool = True
    REALNAME_FAIL_MAX_RETRY: int = 3
    REALNAME_AUDIT_LOG_ENABLED: bool = True

    # 高德地图
    AMAP_SERVRER_KEY: str = "YOUR_AMAP_KEY"

    # 本地 Ollama（企业营业执照 OCR）
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_ocr_model: str = "deepseek-ocr"
    ollama_ocr_timeout_seconds: int = 180

    # 微信支付 V3
    MCH_ID: str = "YOUR_MCH_ID"
    MCH_SERIAL_NO: str = "YOUR_MCH_SERIAL_NO"
    PRIVATE_KEY_PATH: str = "apiclient_key.pem"
    API_V3_KEY: str = "YOUR_API_V3_KEY"
    APP_ID: str = "YOUR_APP_ID"
    DOMAIN: str = "https://api.mch.weixin.qq.com"
    NOTIFY_DOMAIN: str = "https://xxx.ngrok.io"
    PARTNER_KEY: str = "YOUR_PARTNER_KEY"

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
    db_url: str = "mysql+pymysql://root:YOUR_PASSWORD@localhost:3306/test_db"
    secret_key: str = "test-secret-key-CHANGE_ME"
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
    ALIYUN_REALNAME_APP_CODE: str = ""
    ALIYUN_REALNAME_OCR_URL: str = ""
    ALIYUN_REALNAME_TIMEOUT_SECONDS: int = 15
    ALIYUN_FACE_VERIFY_APP_CODE: str = ""
    ALIYUN_FACE_VERIFY_URL: str = ""
    ALIYUN_FACE_VERIFY_TIMEOUT_SECONDS: int = 15
    ALIYUN_FACE_VERIFY_THRESHOLD: float = 700
    REALNAME_LIVENESS_REQUIRED: bool = True
    REALNAME_FAIL_MAX_RETRY: int = 3
    REALNAME_AUDIT_LOG_ENABLED: bool = True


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