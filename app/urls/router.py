"""
URL management API endpoints: CRUD operations and redirect handler.
"""

from math import ceil

import redis.asyncio as aioredis
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.utils import get_geo_info, parse_user_agent
from app.auth.dependencies import get_current_active_user, get_optional_user
from app.auth.models import User
from app.core.config import settings
from app.core.database import get_db
from app.core.queue import push_click_event
from app.core.redis import get_redis
from app.urls.models import URL
from app.urls.schemas import URLCreateRequest, URLListResponse, URLResponse, URLUpdateRequest
from app.urls.service import (
    create_short_url,
    delete_url,
    get_url_by_short_code,
    get_user_urls,
    record_click,
    resolve_redirect,
    update_url,
)

# Router for /api/urls endpoints (authenticated CRUD)
api_router = APIRouter(prefix="/api/urls", tags=["URL Management"])

# Router for /{short_code} redirect (no prefix)
redirect_router = APIRouter(tags=["Redirect"])


def _build_url_response(url: URL) -> URLResponse:
    """Helper to construct a URLResponse with the full short URL."""
    return URLResponse(
        id=url.id,
        short_code=url.short_code,
        short_url=f"{settings.BASE_URL}/{url.short_code}",
        original_url=url.original_url,
        custom_alias=url.custom_alias,
        is_active=url.is_active,
        is_blocked=url.is_blocked,
        click_count=url.click_count,
        expires_at=url.expires_at,
        created_at=url.created_at,
        updated_at=url.updated_at,
    )


@api_router.post(
    "",
    response_model=URLResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a shortened URL",
)
async def create_url(
    data: URLCreateRequest,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
    current_user: User | None = Depends(get_optional_user),
):
    """
    Shorten a long URL. Supports optional custom alias and expiration.

    - Anonymous users can create URLs, but cannot manage them later.
    - Authenticated users get duplicate detection and full CRUD.
    """
    try:
        url = await create_short_url(
            db=db,
            redis=redis,
            data=data,
            owner_id=current_user.id if current_user else None,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e),
        )
    return _build_url_response(url)


@api_router.get(
    "",
    response_model=URLListResponse,
    summary="List your URLs",
)
async def list_urls(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """List all URLs owned by the authenticated user (paginated)."""
    urls, total = await get_user_urls(db, current_user.id, page, page_size)
    return URLListResponse(
        urls=[_build_url_response(u) for u in urls],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=ceil(total / page_size) if total > 0 else 0,
    )


@api_router.get(
    "/{short_code}",
    response_model=URLResponse,
    summary="Get URL details",
)
async def get_url_details(
    short_code: str,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """Get details of a specific URL."""
    url = await get_url_by_short_code(db, short_code)
    if not url:
        raise HTTPException(status_code=404, detail="URL not found.")

    if url.owner_id is not None:
        if not current_user or (url.owner_id != current_user.id and not current_user.is_admin):
            raise HTTPException(status_code=403, detail="Access denied.")

    return _build_url_response(url)


@api_router.put(
    "/{short_code}",
    response_model=URLResponse,
    summary="Update URL destination",
)
async def update_url_endpoint(
    short_code: str,
    data: URLUpdateRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Update a URL's destination, expiry, or active state. Must be the owner."""
    url = await get_url_by_short_code(db, short_code)
    if not url:
        raise HTTPException(status_code=404, detail="URL not found.")

    if url.owner_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Access denied.")

    updated = await update_url(db, redis, url, data)
    return _build_url_response(updated)


@api_router.delete(
    "/{short_code}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a URL",
)
async def delete_url_endpoint(
    short_code: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """Soft-delete a URL (marks it inactive). Must be the owner."""
    url = await get_url_by_short_code(db, short_code)
    if not url:
        raise HTTPException(status_code=404, detail="URL not found.")

    if url.owner_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Access denied.")

    await delete_url(db, redis, url)


# ── Redirect Handler (Hot Path) ─────────────────────────────────

@redirect_router.get(
    "/{short_code}",
    summary="Redirect to original URL",
    response_class=RedirectResponse,
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
)
async def redirect_to_url(
    short_code: str,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
):
    """
    Redirect to the original URL. This is the primary hot path.

    - Checks Redis cache first for sub-millisecond latency.
    - Records click event in background (non-blocking).
    - Returns 307 Temporary Redirect.
    """
    result = await resolve_redirect(db, redis, short_code)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Short URL not found, expired, or has been blocked.",
        )

    original_url, url_id = result

    # Extract client info for analytics
    client_ip = request.client.host if request.client else None
    user_agent_str = request.headers.get("user-agent")
    referer = request.headers.get("referer")

    # Parse user agent and geo info
    ua_info = parse_user_agent(user_agent_str)
    geo_info = get_geo_info(client_ip)

    # Stream click event to async queue for batch worker processing
    await push_click_event({
        "url_id": url_id,
        "ip_address": client_ip,
        "user_agent": user_agent_str,
        "browser": ua_info.get("browser"),
        "device_type": ua_info.get("device_type"),
        "os": ua_info.get("os"),
        "country": geo_info.get("country"),
        "city": geo_info.get("city"),
        "referer": referer,
    })

    return RedirectResponse(url=original_url, status_code=307)


async def _record_click_background(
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
    """Background task wrapper for recording clicks with its own DB session."""
    from app.core.database import async_session_factory
    from app.core.redis import redis_pool

    async with async_session_factory() as session:
        try:
            await record_click(
                db=session,
                redis=redis_pool,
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
        except Exception:
            await session.rollback()
