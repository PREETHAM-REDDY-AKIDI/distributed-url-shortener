"""
Admin API endpoints for system-wide management.
Requires admin privileges for all endpoints.
"""

import uuid
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

import redis.asyncio as aioredis

from app.admin.schemas import AdminUserListResponse, AdminUserResponse, DashboardStats
from app.admin.service import (
    block_url,
    get_all_users_paginated,
    get_dashboard_stats,
    toggle_user_active,
)
from app.auth.dependencies import get_admin_user
from app.auth.models import User
from app.core.database import get_db
from app.core.redis import get_redis
from app.urls.schemas import URLListResponse, URLResponse
from app.urls.service import get_all_urls_paginated
from app.core.config import settings

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.get(
    "/dashboard",
    response_model=DashboardStats,
    summary="Get system dashboard statistics",
)
async def dashboard(
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get system-wide statistics including total users, URLs, clicks,
    and activity in the last 24 hours.
    """
    stats = await get_dashboard_stats(db)
    return DashboardStats(**stats)


@router.get(
    "/users",
    response_model=AdminUserListResponse,
    summary="List all users",
)
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """List all registered users with their URL counts (paginated)."""
    users, total = await get_all_users_paginated(db, page, page_size)
    return AdminUserListResponse(
        users=[AdminUserResponse(**u) for u in users],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=ceil(total / page_size) if total > 0 else 0,
    )


@router.put(
    "/users/{user_id}/toggle",
    summary="Toggle user active status",
)
async def toggle_user(
    user_id: uuid.UUID,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Activate or deactivate a user account."""
    try:
        user = await toggle_user_active(db, user_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return {
        "message": f"User {'activated' if user.is_active else 'deactivated'} successfully.",
        "user_id": str(user.id),
        "is_active": user.is_active,
    }


@router.get(
    "/urls",
    response_model=URLListResponse,
    summary="List all URLs (admin)",
)
async def list_all_urls(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, description="Search by original URL"),
    is_active: bool | None = Query(None),
    is_blocked: bool | None = Query(None),
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """List all URLs in the system with filtering (paginated)."""
    urls, total = await get_all_urls_paginated(
        db, page, page_size, search, is_active, is_blocked
    )
    return URLListResponse(
        urls=[
            URLResponse(
                id=u.id,
                short_code=u.short_code,
                short_url=f"{settings.BASE_URL}/{u.short_code}",
                original_url=u.original_url,
                custom_alias=u.custom_alias,
                is_active=u.is_active,
                is_blocked=u.is_blocked,
                click_count=u.click_count,
                expires_at=u.expires_at,
                created_at=u.created_at,
                updated_at=u.updated_at,
            )
            for u in urls
        ],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=ceil(total / page_size) if total > 0 else 0,
    )


@router.put(
    "/urls/{short_code}/block",
    summary="Block/unblock a URL",
)
async def block_url_endpoint(
    short_code: str,
    admin: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Toggle the blocked status of a URL. Blocked URLs cannot be redirected."""
    try:
        url = await block_url(db, short_code)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    # Remove from cache if blocked
    if url.is_blocked:
        await redis.delete(f"url:{url.short_code}")
        await redis.delete(f"url_id:{url.short_code}")

    return {
        "message": f"URL {'blocked' if url.is_blocked else 'unblocked'} successfully.",
        "short_code": url.short_code,
        "is_blocked": url.is_blocked,
    }
