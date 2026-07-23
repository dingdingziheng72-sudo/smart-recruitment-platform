from __future__ import annotations

import asyncio
from typing import Any

from app.core.logging import logger


class RabbitMQManager:
    """
    RabbitMQ 异步管理器：
    - 维护一个长连接和一个信道
    - 提供 publish 方法，用于发送消息
    - 提供 consume 方法，用于注册消费者
    """

    def __init__(
        self,
        url: str = "amqp://guest:guest@127.0.0.1:5672/",
        *,
        connect_timeout: float = 10.0,
    ):
        self.url = url
        self._connect_timeout = float(connect_timeout)
        self.connection: Any = None
        self.channel: Any = None

    async def connect(self):
        """建立连接并创建信道"""
        import aio_pika

        # 使用 connect 而非 connect_robust：robust 在后台 __connection_factory 里重连，
        # Windows 上底层 TCP 挂起时 await connect_robust() 可能长时间不返回；connect + timeout 更可控。
        self.connection = await aio_pika.connect(
            self.url,
            timeout=self._connect_timeout,
        )
        _ch_timeout = min(30.0, self._connect_timeout + 15.0)
        self.channel = await asyncio.wait_for(
            self.connection.channel(),
            timeout=_ch_timeout,
        )
        logger.info("RabbitMQ 连接成功")

    async def close(self):
        """关闭连接（各步带超时，避免半成品连接在 shutdown 时永久阻塞）"""
        _close_timeout = 4.0

        ch, conn = self.channel, self.connection
        self.channel = None
        self.connection = None

        if ch is not None:
            try:
                await asyncio.wait_for(ch.close(), timeout=_close_timeout)
            except (asyncio.TimeoutError, Exception):
                pass
        if conn is not None:
            try:
                await asyncio.wait_for(conn.close(), timeout=_close_timeout)
            except (asyncio.TimeoutError, Exception):
                pass
        logger.info("RabbitMQ 连接已关闭")

    async def publish(self, queue_name: str, message: str, durable: bool = True):
        """
        向指定队列发布一条消息
        :param queue_name: 目标队列
        :param message: 消息体（字符串）
        :param durable: 队列是否持久化（默认为是）
        """
        import aio_pika

        if not self.channel:
            raise RuntimeError("RabbitMQ channel 未初始化，请先调用 connect()")

        # 声明队列（如果队列不存在则创建），保证消息可达
        queue = await self.channel.declare_queue(queue_name, durable=durable)

        # 通过默认交换机发送消息，routing_key 即为队列名
        await self.channel.default_exchange.publish(
            aio_pika.Message(
                body=message.encode(),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT  # 消息持久化
            ),
            routing_key=queue_name,
        )
        logger.info(f"消息已发布到 {queue_name}: {message}")

    async def start_consumer(self, queue_name: str, callback, durable: bool = True, prefetch_count: int = 1):
        """
        启动一个消费者，监听指定队列
        :param queue_name: 监听队列
        :param callback: 异步回调函数 (message: aio_pika.IncomingMessage) -> None
        :param durable: 队列持久化
        :param prefetch_count: 预取数量
        """
        if not self.channel:
            raise RuntimeError("RabbitMQ channel 未初始化")

        # 声明队列
        queue = await self.channel.declare_queue(queue_name, durable=durable)

        # 设置 QoS
        await self.channel.set_qos(prefetch_count=prefetch_count)

        # 开始消费，设置 no_ack=False 开启手动 ACK 模式
        await queue.consume(callback, no_ack=False)
        logger.info(f"消费者已启动，监听队列: {queue_name} (手动 ACK 模式)")