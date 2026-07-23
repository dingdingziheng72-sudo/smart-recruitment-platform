# BOSS直聘风格智能招聘平台

基于 FastAPI 构建的智能招聘平台，集成 RAG 知识库问答、多智能体协作、OCR 简历审核等功能。

## 技术栈

- **后端框架**: FastAPI + Tortoise ORM
- **数据库**: MySQL + MongoDB（文档存储）
- **向量数据库**: Milvus（RAG 检索）
- **消息队列**: RabbitMQ（异步任务）
- **大模型**: DashScope（通义千问）+ Ollama（本地模型）
- **AI 框架**: LangChain
- **OCR**: 简历解析与自动审核
- **其他**: JWT认证、钉钉机器人通知、高德地图、微信支付

## 功能模块

| 模块 | 说明 |
|------|------|
| api | REST API 路由层 |
| agents | 多智能体协作（岗位匹配、简历分析、面试建议） |
| rag | RAG 知识库（文档向量化、检索增强生成） |
| llm | 大模型调用封装（DashScope / Ollama） |
| mq | RabbitMQ 消息队列（异步 OCR 审核） |
| models | 数据模型定义 |
| schemas | Pydantic 请求/响应模型 |
| service | 业务逻辑层 |
| core | 中间件、异常处理、依赖注入 |
| config | 配置管理（pydantic-settings + .env） |
| utils | 工具函数 |

## 项目结构

```
├── app/
│   ├── api/            # API 路由
│   ├── agents/         # 多智能体模块
│   ├── rag/            # RAG 知识库
│   ├── llm/            # 大模型封装
│   ├── mq/             # 消息队列
│   ├── models/         # 数据模型
│   ├── schemas/        # 请求/响应模型
│   ├── service/        # 业务逻辑
│   ├── core/           # 中间件、异常处理
│   ├── config/         # 配置管理
│   └── utils/          # 工具函数
├── boss_vue/           # Vue 前端项目
├── data/               # 数据文件
├── tools/              # 辅助工具
├── main.py             # 应用入口
├── requirements.txt    # Python 依赖
├── .env.example        # 环境变量示例
└── .gitignore
```

## 核心特性

### RAG 知识库问答
- 文档向量化存储到 Milvus
- 检索增强生成，结合知识库内容回答用户问题
- 支持多种文档格式

### 多智能体协作
- 岗位智能匹配 Agent
- 简历分析 Agent
- 面试建议 Agent
- 多 Agent 协同工作，提供完整招聘流程支持

### OCR 简历异步审核
- 通过 RabbitMQ 实现异步处理
- 简历上传后自动解析、审核
- 审核结果通过钉钉机器人通知

## 快速开始

```bash
# 1. 克隆项目
git clone <repo-url>
cd bossprogram

# 2. 创建虚拟环境
python -m venv .venv
source .venv/Scripts/activate  # Windows

# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入你的真实配置

# 5. 启动服务
python main.py
# 或
uvicorn main:app --reload
```

## 环境变量

参考 `.env.example` 文件，主要配置项：

| 变量名 | 说明 |
|--------|------|
| DB_PASSWORD | MySQL 密码 |
| MONGODB_PASSWORD | MongoDB 密码 |
| DASHSCOPE_API_KEY | 阿里云 DashScope API Key |
| JWT_TOKEN_SECRET_KEY | JWT 签名密钥 |
| DINGTALK_APP_KEY | 钉钉应用 App Key |
| DINGTALK_APP_SECRET | 钉钉应用 App Secret |
| AMAP_SERVRER_KEY | 高德地图服务 Key |
| MCH_ID | 微信支付商户号 |

## 前端

Vue 项目位于 `boss_vue/` 目录，包含求职者端和企业端 UI。

## License

MIT
