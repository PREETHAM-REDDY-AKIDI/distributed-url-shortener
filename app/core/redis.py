"""
Async Redis connection pool for caching and rate limiting.
"""

import redis.asyncio as aioredis

from app.core.config import settings

# Global Redis connection pool (initialized at startup)
redis_pool: aioredis.Redis | None = None


async def init_redis() -> aioredis.Redis:
    """Initialize the Redis connection pool. Called at application startup."""
    global redis_pool
    redis_pool = aioredis.from_url(
        settings.REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
        max_connections=50,
    )
    # Verify connectivity
    await redis_pool.ping()
    return redis_pool


async def close_redis() -> None:
    """Close the Redis connection pool. Called at application shutdown."""
    global redis_pool
    if redis_pool:
        await redis_pool.close()
        redis_pool = None


async def get_redis() -> aioredis.Redis:
    """
    FastAPI dependency that provides the Redis connection pool.
    Raises RuntimeError if Redis has not been initialized.
    """
    if redis_pool is None:
        raise RuntimeError("Redis pool has not been initialized. Call init_redis() first.")
    return redis_pool
