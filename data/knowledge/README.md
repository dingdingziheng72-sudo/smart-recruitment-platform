# 企业 RAG 知识库目录

将 `.docx` 制度文档放在此目录。向量索引存储在 **Milvus**（非本地 JSON）。

## Milvus

默认连接：`http://127.0.0.1:19530`，集合名 `boss_company_rag`。

## 本地 Ollama（默认）

| 环节 | 模型 |
|------|------|
| 向量化 | `bge-m3` |
| 问题改写 | `deepseek-r1:8b` |
| 最终回答 | DashScope `qwen-plus`（需 `DASHSCOPE_API_KEY`） |

```bash
ollama pull bge-m3
ollama pull deepseek-r1:8b
```

`.env.dev` 示例：

```env
MILVUS_URI=http://127.0.0.1:19530
OLLAMA_BASE_URL=http://127.0.0.1:11434
RAG_EMBEDDING_PROVIDER=ollama
OLLAMA_EMBEDDING_MODEL=bge-m3
RAG_REWRITE_PROVIDER=ollama
OLLAMA_REWRITE_MODEL=deepseek-r1:8b
DASHSCOPE_API_KEY=sk-xxx
```

启动后端时会自动比对 manifest 与 docx 文件，必要时重建索引。

手动重建：`POST /company/rag/reindex`（企业端登录）

状态：`GET /company/rag/status`

## 样例文档

`公司考核制度.docx` — 生成命令：

```bash
python tools/generate_company_policy_docx.py
```

## 重排序服务（可选）

`RERANKER_SERVICE_URL=http://127.0.0.1:8002`（my-reranker-main，端口勿与 8000 冲突）
