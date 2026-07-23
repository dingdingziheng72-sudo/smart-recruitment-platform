"""应用内 RabbitMQ 单例绑定，供 service 层发布消息（避免循环 import main）。"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.rabbitmq import RabbitMQManager

_mq: RabbitMQManager | None = None


def bind_mq(manager: RabbitMQManager) -> None:
    global _mq
    _mq = manager


def get_mq() -> RabbitMQManager:
    if _mq is None:
        raise RuntimeError("RabbitMQ 未绑定，请确认应用 lifespan 已执行 bind_mq")
    return _mq
