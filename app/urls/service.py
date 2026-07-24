"""
URL service: business logic for shortening, redirecting, and managing URLs.
"""

import uuid
from datetime import datetime, timezone
from math import ceil

import redis.asyncio as aioredis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.base62 import encode as base62_encode
from app.core.config import settings
from app.core.snowflake import snowflake_generator
from app.urls.models import ClickEvent, URL
from app.urls.schemas import URLCreateRequest, URLUpdateRequest


async def _redis_set(redis: aioredis.Redis | None, key: str, value: str, ex: int | None = None):
    if redis:
        try:
            await redis.set(key, value, ex=ex)
        except Exception:
            pass


async def _redis_delete(redis: aioredis.Redis | None, *keys: str):
    if redis:
        try:
            await redis.delete(*keys)
        except Exception:
            pass


async def _redis_get(redis: aioredis.Redis | None, key: str) -> str | None:
    if redis:
        try:
            return await redis.get(key)
        except Exception:
            pass
    return None


async def create_short_url(
    db: AsyncSession,
    redis: aioredis.Redis,
    data: URLCreateRequest,
    owner_id: uuid.UUID | None = None,
) -> URL:
    """
    Create a new shortened URL.

    Flow:
    1. Validate and check for duplicate (same owner + same URL).
    2. If custom alias provided, validate uniqueness.
    3. Insert into DB to get auto-increment ID.
    4. Encode ID to Base62 for the short code (if no custom alias).
    5. Cache the mapping in Redis.
    """
    original_url_str = str(data.original_url)

    # Check for duplicate: same owner + same URL
    if owner_id:
        existing = await db.execute(
            select(URL).where(
                URL.owner_id == owner_id,
                URL.original_url == original_url_str,
                URL.is_active == True,  # noqa: E712
            )
        )
        existing_url = existing.scalar_one_or_none()
        if existing_url:
            return existing_url

    # If custom alias, check uniqueness
    if data.custom_alias:
        alias_exists = await db.execute(
            select(URL).where(URL.short_code == data.custom_alias)
        )
        if alias_exists.scalar_one_or_none():
            raise ValueError(f"The alias '{data.custom_alias}' is already taken.")

    # Generate 64-bit Snowflake ID and Base62 short code if no custom alias
    if not data.custom_alias:
        snowflake_id = await snowflake_generator.generate_id()
        short_code = base62_encode(snowflake_id)
    else:
        short_code = data.custom_alias

    # Create the URL record
    url = URL(
        original_url=original_url_str,
        custom_alias=data.custom_alias,
        short_code=short_code,
        owner_id=owner_id,
        expires_at=data.expires_at,
    )
    db.add(url)
    await db.flush()
    await db.refresh(url)

    # Cache in Redis
    await _redis_set(
        redis,
        f"url:{url.short_code}",
        original_url_str,
        ex=settings.REDIS_URL_CACHE_TTL,
    )

    return url


async def get_url_by_short_code(
    db: AsyncSession,
    short_code: str,
) -> URL | None:
    """Fetch a URL by its short code."""
    result = await db.execute(
        select(URL).where(URL.short_code == short_code)
    )
    return result.scalar_one_or_none()


async def resolve_redirect(
    db: AsyncSession,
    redis: aioredis.Redis,
    short_code: str,
) -> tuple[str, int] | None:
    """
    Resolve a short code to its original URL for redirection.
    Uses Redis cache first, falls back to database.

    Returns:
        Tuple of (original_url, url_id) or None if not found/expired/blocked.
    """
    # 1. Check Redis cache
    cached_url = await _redis_get(redis, f"url:{short_code}")
    if cached_url:
        # Still need url_id for click tracking — check a secondary key
        url_id_str = await _redis_get(redis, f"url_id:{short_code}")
        if url_id_str:
            return cached_url, int(url_id_str)

    # 2. Cache miss — query database
    url = await get_url_by_short_code(db, short_code)
    if url is None:
        return None

    # 3. Check if active, not blocked, and not expired
    if not url.is_active or url.is_blocked or url.is_expired:
        return None

    # 4. Populate cache
    await _redis_set(
        redis,
        f"url:{short_code}",
        url.original_url,
        ex=settings.REDIS_URL_CACHE_TTL,
    )
    await _redis_set(
        redis,
        f"url_id:{short_code}",
        str(url.id),
        ex=settings.REDIS_URL_CACHE_TTL,
    )

    return url.original_url, url.id


async def record_click(
    db: AsyncSession,
    redis: aioredis.Redis,
    url_id: int,
    ip_address: str | None,
    user_agent: str | None,
    browser: str | None,
    device_type: str | None,
    os: str | None,
    country: str | None,
    city: str | None,
    referer: str | None,
) -> None:
    """
    Record a click event for analytics (run as a background task).
    Also increments the denormalized click_count on the URL record.
    """
    click = ClickEvent(
        url_id=url_id,
        ip_address=ip_address,
        user_agent=user_agent,
        browser=browser,
        device_type=device_type,
        os=os,
        country=country,
        city=city,
        referer=referer,
    )
    db.add(click)

    # Increment denormalized click counter
    url = await db.get(URL, url_id)
    if url:
        url.click_count += 1

    await db.commit()


async def get_user_urls(
    db: AsyncSession,
    owner_id: uuid.UUID,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[URL], int]:
    """
    Get paginated list of URLs for a specific user.

    Returns:
        Tuple of (url_list, total_count).
    """
    # Count total
    count_result = await db.execute(
        select(func.count()).select_from(URL).where(URL.owner_id == owner_id)
    )
    total = count_result.scalar_one()

    # Fetch page
    offset = (page - 1) * page_size
    result = await db.execute(
        select(URL)
        .where(URL.owner_id == owner_id)
        .order_by(URL.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    urls = list(result.scalars().all())

    return urls, total


async def update_url(
    db: AsyncSession,
    redis: aioredis.Redis,
    url: URL,
    data: URLUpdateRequest,
) -> URL:
    """Update a URL's destination, expiry, or active state."""
    if data.original_url is not None:
        url.original_url = str(data.original_url)
        # Invalidate Redis cache
        await _redis_delete(redis, f"url:{url.short_code}")
        # Re-cache with new URL
        await _redis_set(
            redis,
            f"url:{url.short_code}",
            url.original_url,
            ex=settings.REDIS_URL_CACHE_TTL,
        )

    if data.expires_at is not None:
        url.expires_at = data.expires_at

    if data.is_active is not None:
        url.is_active = data.is_active
        if not data.is_active:
            # Remove from cache if deactivated
            await _redis_delete(redis, f"url:{url.short_code}", f"url_id:{url.short_code}")

    await db.flush()
    await db.refresh(url)
    return url


async def delete_url(
    db: AsyncSession,
    redis: aioredis.Redis,
    url: URL,
) -> None:
    """Soft-delete a URL by marking it inactive."""
    url.is_active = False
    await db.flush()

    # Remove from cache
    await _redis_delete(redis, f"url:{url.short_code}", f"url_id:{url.short_code}")


async def get_all_urls_paginated(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    is_active: bool | None = None,
    is_blocked: bool | None = None,
) -> tuple[list[URL], int]:
    """
    Get paginated list of all URLs (admin use).
    Supports filtering by active/blocked status and search by original_url.
    """
    query = select(URL)
    count_query = select(func.count()).select_from(URL)

    if search:
        query = query.where(URL.original_url.ilike(f"%{search}%"))
        count_query = count_query.where(URL.original_url.ilike(f"%{search}%"))

    if is_active is not None:
        query = query.where(URL.is_active == is_active)
        count_query = count_query.where(URL.is_active == is_active)

    if is_blocked is not None:
        query = query.where(URL.is_blocked == is_blocked)
        count_query = count_query.where(URL.is_blocked == is_blocked)

    count_result = await db.execute(count_query)
    total = count_result.scalar_one()

    offset = (page - 1) * page_size
    result = await db.execute(
        query.order_by(URL.created_at.desc()).offset(offset).limit(page_size)
    )
    urls = list(result.scalars().all())

    return urls, total
