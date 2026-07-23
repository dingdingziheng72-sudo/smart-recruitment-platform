"""
检查本机到 RabbitMQ 的连通性（与后端加载相同 .env / .env.dev）。

用法（在项目根目录）:
  .\\.venv\\Scripts\\python.exe tools\\check_rabbitmq.py
  .\\.venv\\Scripts\\python.exe tools\\check_rabbitmq.py --no-amqp   # 只做 TCP，不 import aio_pika
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_env() -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    load_dotenv(ROOT / ".env.dev", override=True)


def _say(msg: str) -> None:
    print(msg, flush=True)


async def tcp_probe(host: str, port: int, timeout: float = 4.0) -> tuple[bool, str | None]:
    try:
        _reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
            timeout=timeout,
        )
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return True, None
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


# AMQP 0-9-1 客户端应先发送的 8 字节协议头（不是 HTTP）
_AMQP_PROTOCOL_HEADER = b"AMQP\x00\x00\x09\x01"


async def raw_amqp_protocol_probe(host: str, port: int, timeout: float = 6.0) -> tuple[bool, str | None]:
    """
    不 import aio_pika：只验证 5672 上是否是 AMQP 服务。
    若 Rabbit 日志出现 bad_header <<\"GET / HT\"，说明曾有 HTTP 打到本端口，与本步发送的二进制头无关。
    """
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
            timeout=timeout,
        )
        writer.write(_AMQP_PROTOCOL_HEADER)
        await asyncio.wait_for(writer.drain(), timeout=timeout)
        first = await asyncio.wait_for(reader.read(16384), timeout=timeout)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        if not first:
            return False, "已发送 AMQP 协议头，但服务端未返回任何字节（连接可能被立刻关闭）。"
        if first.lstrip().startswith(b"HTTP/") or first[:12].upper().startswith(b"GET "):
            return False, "收到 HTTP 风格响应：该端口上不是 AMQP（或前面有 HTTP 代理把流量转错了）。"
        return True, None
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


async def amqp_probe(url: str, timeout: float = 8.0) -> None:
    _say("    … 正在 import aio_pika（首次可能较慢）")
    import aio_pika

    _say("    … import 完成，开始 aio_pika.connect（真实 AMQP 登录）")
    conn = await aio_pika.connect(url, timeout=timeout)
    _say("    … connect 成功，正在关闭")
    await conn.close()


def _mask_url(url: str) -> str:
    try:
        from yarl import URL

        u = URL(url)
        if u.password:
            return str(u.with_password("***"))
    except Exception:
        pass
    return url


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--no-amqp",
        action="store_true",
        help="跳过 AMQP（不 import aio_pika），仅测 TCP",
    )
    args = parser.parse_args()

    _load_env()

    from app.config.setting import settings
    from yarl import URL

    raw = settings.rabbitmq_url
    u = URL(raw)
    host = u.host or "127.0.0.1"
    port = u.port or 5672

    print("=== RabbitMQ 排查 ===\n")
    print(f"rabbitmq_url（脱敏）: {_mask_url(raw)}")
    print(f"解析为 TCP 目标: {host}:{port}\n")

    print(
        "【对照服务端日志】\n"
        "  · bad_header <<\"GET / HT\" …>>  → 有人用「浏览器/HTTP」访问了 5672；"
        "5672 只走 AMQP，管理网页请用 http://127.0.0.1:15672 。\n"
        "  · HTTP access denied user 'guest'/'admin'  → 这是「15672 网页管理界面」登录失败，"
        "不是 5672 上的 AMQP 密码；请用 rabbitmqctl list_users / 改密码 或检查 Docker 创建容器时的默认用户环境变量。\n"
    )

    print("[步骤 1] TCP 能否连上（与是否 AMQP 无关）…")
    ok, err = await tcp_probe(host, port)
    if ok:
        print("  结果: 成功 — 说明本机到该端口有进程在监听（Docker 映射通常正常）。")
    else:
        print(f"  结果: 失败 — {err}")
        print("  建议: 确认容器运行、`docker port` 或 Desktop 里是否有 5672:5672。")
        return 1

    if args.no_amqp:
        print("\n已跳过 AMQP（--no-amqp）。若要测真实协议，请去掉该参数再运行。")
        return 0

    print("\n[步骤 2a] 原生 AMQP 协议头探测（不加载 aio_pika）…")
    ok_raw, err_raw = await raw_amqp_protocol_probe(host, port)
    if ok_raw:
        print("  结果: 成功 — 5672 上确实是 AMQP 服务在响应。")
    else:
        print(f"  结果: 失败 — {err_raw}")
        print("  建议: 先排除 5672 被其它程序占用、或浏览器/代理向 5672 发 HTTP。")
        return 2

    print("\n[步骤 2b] 完整登录与信道（aio_pika，与后端一致）…")
    try:
        await asyncio.wait_for(amqp_probe(raw, 10.0), timeout=25.0)
        print("  结果: 成功 — 与后端使用同一配置时应能连上。")
    except asyncio.TimeoutError:
        print("  结果: 超时 — aio_pika 长时间未完成（若 2a 已成功，多为库/环境卡住，可试升级 aio-pika 或看任务管理器是否杀毒扫描 Python）。")
        print("  常见原因: 仍有 HTTP 打到 5672、或认证失败反复重试；请同时 tail 容器日志。")
        return 2
    except Exception as e:
        print(f"  结果: 失败 — {type(e).__name__}: {e}")
        print(
            "  认证类错误: 用 docker exec <容器名> rabbitmqctl list_users 核对用户；"
            "管理页 15672 的密码与 AMQP 通常一致（除非单独改过）。"
        )
        return 2

    print("\n结论: TCP + 原生 AMQP 头 + aio_pika 均正常，后端仍失败时请对比 RABBITMQ_URL 与启动日志。")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
