"""
Admin service: business logic for system-wide management.
"""

import uuid
from datetime import datetime, timedelta, timezone
from math import ceil

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.urls.models import ClickEvent, URL


async def get_dashboard_stats(db: AsyncSession) -> dict:
    """Get system-wide dashboard statistics."""
    now = datetime.now(timezone.utc)
    last_24h = now - timedelta(hours=24)

    # Total users
    total_users_result = await db.execute(
        select(func.count()).select_from(User)
    )
    total_users = total_users_result.scalar_one()

    # Total URLs
    total_urls_result = await db.execute(
        select(func.count()).select_from(URL)
    )
    total_urls = total_urls_result.scalar_one()

    # Total clicks
    total_clicks_result = await db.execute(
        select(func.count()).select_from(ClickEvent)
    )
    total_clicks = total_clicks_result.scalar_one()

    # Active URLs
    active_result = await db.execute(
        select(func.count()).select_from(URL).where(URL.is_active == True)  # noqa: E712
    )
    active_urls = active_result.scalar_one()

    # Blocked URLs
    blocked_result = await db.execute(
        select(func.count()).select_from(URL).where(URL.is_blocked == True)  # noqa: E712
    )
    blocked_urls = blocked_result.scalar_one()

    # URLs created in last 24h
    recent_urls_result = await db.execute(
        select(func.count()).select_from(URL).where(URL.created_at >= last_24h)
    )
    recent_urls = recent_urls_result.scalar_one()

    # Clicks in last 24h
    recent_clicks_result = await db.execute(
        select(func.count()).select_from(ClickEvent).where(ClickEvent.clicked_at >= last_24h)
    )
    recent_clicks = recent_clicks_result.scalar_one()

    return {
        "total_users": total_users,
        "total_urls": total_urls,
        "total_clicks": total_clicks,
        "active_urls": active_urls,
        "blocked_urls": blocked_urls,
        "recent_urls_24h": recent_urls,
        "recent_clicks_24h": recent_clicks,
    }


async def get_all_users_paginated(
    db: AsyncSession,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """Get paginated list of all users with their URL counts."""
    # Count total users
    count_result = await db.execute(
        select(func.count()).select_from(User)
    )
    total = count_result.scalar_one()

    # Fetch users with URL count
    offset = (page - 1) * page_size
    result = await db.execute(
        select(
            User,
            func.count(URL.id).label("url_count"),
        )
        .outerjoin(URL, User.id == URL.owner_id)
        .group_by(User.id)
        .order_by(User.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )

    users = []
    for row in result.all():
        user = row[0]
        url_count = row[1]
        users.append({
            "id": user.id,
            "email": user.email,
            "username": user.username,
            "is_active": user.is_active,
            "is_admin": user.is_admin,
            "url_count": url_count,
            "created_at": user.created_at,
        })

    return users, total


async def toggle_user_active(
    db: AsyncSession,
    user_id: uuid.UUID,
) -> User:
    """Toggle a user's active status."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise ValueError("User not found.")

    user.is_active = not user.is_active
    await db.flush()
    await db.refresh(user)
    return user


async def block_url(
    db: AsyncSession,
    short_code: str,
) -> URL:
    """Block/unblock a URL (toggle is_blocked)."""
    result = await db.execute(select(URL).where(URL.short_code == short_code))
    url = result.scalar_one_or_none()

    if not url:
        raise ValueError("URL not found.")

    url.is_blocked = not url.is_blocked
    await db.flush()
    await db.refresh(url)
    return url
