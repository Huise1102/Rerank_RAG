import json
import logging
from datetime import datetime
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from src.core.config import settings

logger = logging.getLogger(__name__)
_client: Redis | None = None


def get_client() -> Redis:
    """返回共享 Redis 客户端，连接参数来自环境变量。"""
    global _client
    if _client is None:
        _client = Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_timeout=0.5,
            socket_connect_timeout=0.5,
        )
    return _client


async def ping() -> bool:
    """探测 Redis 是否可用，不可用时缓存整体降级。"""
    try:
        return bool(await get_client().ping())
    except (RedisError, OSError):
        return False


async def get_json(key: str) -> dict[str, Any] | None:
    try:
        raw = await get_client().get(key)
    except (RedisError, OSError) as exc:
        logger.warning("读取缓存失败：%s", exc)
        return None
    if not raw:
        return None
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


async def set_json(key: str, value: dict[str, Any], ttl_seconds: int) -> bool:
    try:
        await get_client().set(key, json.dumps(value, ensure_ascii=False), ex=max(ttl_seconds, 1))
        return True
    except (RedisError, OSError) as exc:
        logger.warning("写入缓存失败：%s", exc)
        return False


async def delete(key: str) -> None:
    try:
        await get_client().delete(key)
    except (RedisError, OSError):
        return


async def scan_keys(pattern: str, batch: int = 200) -> list[str]:
    keys: list[str] = []
    try:
        async for key in get_client().scan_iter(match=pattern, count=batch):
            keys.append(key)
    except (RedisError, OSError):
        return []
    return keys


SAMPLE_KEY = "rag:cache:samples"
SAMPLE_LIMIT = 100


def _current_month() -> str:
    return datetime.utcnow().strftime("%Y-%m")


def _normalize_month(rows: list[dict[str, Any]], month: str) -> None:
    for row in rows:
        if row.get("month") != month:
            row["month"] = month
            row["hits"] = 0


async def _read_samples(client: Redis) -> list[dict[str, Any]]:
    rows = await client.lrange(SAMPLE_KEY, 0, -1)
    samples: list[dict[str, Any]] = []
    for row in rows:
        try:
            value = json.loads(row)
        except (TypeError, ValueError):
            continue
        if isinstance(value, dict):
            samples.append(value)
    return samples


async def _rewrite_samples(client: Redis, samples: list[dict[str, Any]]) -> None:
    pipe = client.pipeline()
    pipe.delete(SAMPLE_KEY)
    if samples:
        pipe.rpush(SAMPLE_KEY, *[json.dumps(row, ensure_ascii=False) for row in samples])
    await pipe.execute()


def _sort_key(row: dict[str, Any]) -> tuple[int, str]:
    return (
        int(row.get("hits") or 0),
        str(row.get("last_hit_at") or row.get("created_at") or ""),
    )


async def push_sample(key: str, value: dict[str, Any], limit: int = SAMPLE_LIMIT) -> None:
    try:
        client = get_client()
        month = _current_month()
        samples = await _read_samples(client)
        _normalize_month(samples, month)
        existing = next((row for row in samples if row.get("key") == key), None)
        if existing is None:
            samples.append(
                {
                    "key": key,
                    **value,
                    "hits": 0,
                    "month": month,
                    "last_hit_at": None,
                    "flagged": False,
                }
            )
        else:
            existing.update(value)
            existing["key"] = key
            existing.setdefault("hits", 0)
            existing.setdefault("month", month)
            existing.setdefault("last_hit_at", None)
            existing.setdefault("flagged", False)
        samples.sort(key=_sort_key, reverse=True)
        await _rewrite_samples(client, samples[:limit])
    except (RedisError, OSError):
        return


async def record_sample_hit(key: str, value: dict[str, Any], limit: int = SAMPLE_LIMIT) -> None:
    """记录一次缓存命中，用于统计近一个月刷新次数最多的缓存样本。"""
    try:
        client = get_client()
        month = _current_month()
        now = datetime.utcnow().isoformat(timespec="seconds")
        samples = await _read_samples(client)
        _normalize_month(samples, month)
        existing = next((row for row in samples if row.get("key") == key), None)
        if existing is None:
            samples.append(
                {
                    "key": key,
                    **value,
                    "hits": 1,
                    "month": month,
                    "last_hit_at": now,
                    "flagged": False,
                }
            )
        else:
            existing.update({k: v for k, v in value.items() if v is not None})
            existing["key"] = key
            existing["hits"] = int(existing.get("hits") or 0) + 1
            existing["month"] = month
            existing["last_hit_at"] = now
            existing.setdefault("flagged", False)
        samples.sort(key=_sort_key, reverse=True)
        await _rewrite_samples(client, samples[:limit])
    except (RedisError, OSError):
        return


async def list_samples(limit: int = 20) -> list[dict[str, Any]]:
    try:
        client = get_client()
        samples = await _read_samples(client)
        _normalize_month(samples, _current_month())
        samples.sort(key=_sort_key, reverse=True)
        return samples[: max(limit, 0)]
    except (RedisError, OSError):
        return []


async def mark_sample_flagged(key: str) -> bool:
    """在样本列表中标记指定缓存键为误答，缓存值本身保留便于排查。"""
    try:
        client = get_client()
        samples = await _read_samples(client)
        for row in samples:
            if row.get("key") == key:
                row["flagged"] = True
                await _rewrite_samples(client, samples)
                return True
    except (RedisError, OSError):
        return False
    return False


async def close() -> None:
    global _client
    if _client is not None:
        try:
            await _client.aclose()
        except (RedisError, OSError):
            pass
        _client = None
