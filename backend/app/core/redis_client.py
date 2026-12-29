"""Redis 客户端：配置 redis_url 时连 DCS Redis，未配置或不可达时返回 None，业务回退内存实现。"""
from functools import lru_cache

from app.core.config import get_settings


@lru_cache
def get_redis():
    settings = get_settings()
    if not settings.redis_url:
        return None
    try:
        from redis import Redis
        client = Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_timeout=2,
            socket_connect_timeout=2,
            health_check_interval=30,
        )
        client.ping()
        return client
    except Exception:
        return None


def _key(suffix: str) -> str:
    return f"{get_settings().redis_key_prefix}:{suffix}"