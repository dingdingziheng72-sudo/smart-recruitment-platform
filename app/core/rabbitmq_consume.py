from __future__ import annotations

import asyncio
import json
from typing import Any

from app.core.logging import logger
from app.utils.redis_util import get_redis_tool


async def company_cert_ocr_task(message: Any):
    """企业营业执照 OCR 异步审核（Ollama + 与注册信息比对）。"""
    try:
        body = message.body.decode()
        logger.info(f"企业认证 OCR 队列收到消息: {body}")
        data = json.loads(body)
        company_id = data.get("company_id")
        if not company_id:
            await message.ack()
            return
        from app.service.company_ocr_audit_service import process_company_certification_ocr

        await process_company_certification_ocr(int(company_id))
        await message.ack()
    except Exception as e:
        logger.exception(f"企业认证 OCR 任务失败: {e}")
        await message.nack(requeue=False)


async def process_task(message: Any):
    """
    实际处理消息的回调，支持异步操作
    """
    try:
        body = message.body.decode()
        logger.info(f"收到消息: {body}")
        # 模拟耗时任务
        await asyncio.sleep(1)
        # 这里可以调用真实业务逻辑
        logger.info(f"任务处理完成: {body}")

        # 业务处理成功，手动发送 ACK
        await message.ack()
    except Exception as e:
        logger.error(f"任务处理失败: {e}")
        # 业务处理失败，手动发送 NACK (requeue=True 表示重新入队)
        await message.nack(requeue=True)


_redis_tool = None


def _redis():
    """惰性初始化，避免 import main 时即建连 Redis。"""
    global _redis_tool
    if _redis_tool is None:
        _redis_tool = get_redis_tool()
    return _redis_tool


async def candidate_process_task(message: Any):
    """
    实际处理消息的回调，支持异步操作
    """
    try:
        body = message.body.decode()
        logger.info(f"收到消息: {body}")
        data = json.loads(body)
        user_id = data.get("user_id")
        job_id = data.get("job_id")

        # 把当前的这次查看次数,存到redis中
        job_view_count_key = f"boss:job_view_count:{job_id}"
        job_view_count = _redis().get(job_view_count_key)
        # 处理 Redis 返回 None 的情况
        job_view_count = int(job_view_count) + 1 if job_view_count else 1
        _redis().set(job_view_count_key, job_view_count)

        logger.info(f"任务处理完成: {body}")
        # 业务处理成功，手动发送 ACK
        await message.ack()
    except Exception as e:
        logger.error(f"任务处理失败: {e}")
        # 业务处理失败，手动发送 NACK
        await message.nack(requeue=True)