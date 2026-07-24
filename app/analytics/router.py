"""
Analytics API endpoints for URL click statistics.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.schemas import (
    DailyClickStat,
    DailyStatsResponse,
    BrowserStat,
    CountryStat,
    DeviceStat,
    URLAnalyticsResponse,
)
from app.analytics.service import (
    get_browser_stats,
    get_country_stats,
    get_daily_stats,
    get_device_stats,
    get_url_analytics,
)
from app.auth.dependencies import get_current_active_user, get_optional_user
from app.auth.models import User
from app.core.database import get_db
from app.urls.models import ClickEvent
from app.urls.service import get_url_by_short_code

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


async def _get_url_with_access_check(
    short_code: str,
    current_user: User | None,
    db,
):
    """Fetch URL and verify ownership."""
    url = await get_url_by_short_code(db, short_code)
    if not url:
        raise HTTPException(status_code=404, detail="URL not found.")
    if url.owner_id is not None:
        if not current_user or (url.owner_id != current_user.id and not current_user.is_admin):
            raise HTTPException(status_code=403, detail="Access denied. You do not own this URL.")
    return url


@router.get(
    "/{short_code}",
    response_model=URLAnalyticsResponse,
    summary="Get full analytics for a URL",
)
async def get_analytics(
    short_code: str,
    from_date: datetime | None = Query(None, alias="from", description="Start date filter (UTC)"),
    to_date: datetime | None = Query(None, alias="to", description="End date filter (UTC)"),
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Get comprehensive analytics for a URL, including:
    - Total clicks and unique visitors
    - Last accessed timestamp
    - Daily click breakdown
    - Browser, device, and country distributions
    """
    url = await _get_url_with_access_check(short_code, current_user, db)
    analytics = await get_url_analytics(db, url, from_date, to_date)

    return URLAnalyticsResponse(
        short_code=analytics["short_code"],
        original_url=analytics["original_url"],
        total_clicks=analytics["total_clicks"],
        unique_visitors=analytics["unique_visitors"],
        last_accessed=analytics["last_accessed"],
        created_at=analytics["created_at"],
        daily_stats=[DailyClickStat(**s) for s in analytics["daily_stats"]],
        top_browsers=[
            BrowserStat(browser=b["name"], clicks=b["clicks"], percentage=b["percentage"])
            for b in analytics["top_browsers"]
        ],
        top_devices=[
            DeviceStat(device_type=d["name"], clicks=d["clicks"], percentage=d["percentage"])
            for d in analytics["top_devices"]
        ],
        top_countries=[
            CountryStat(country=c["name"], clicks=c["clicks"], percentage=c["percentage"])
            for c in analytics["top_countries"]
        ],
    )


@router.get(
    "/{short_code}/daily",
    response_model=DailyStatsResponse,
    summary="Get daily click statistics",
)
async def get_daily_analytics(
    short_code: str,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """Get daily click breakdown for a URL."""
    url = await _get_url_with_access_check(short_code, current_user, db)
    stats = await get_daily_stats(db, url.id)

    total = sum(s["clicks"] for s in stats)
    return DailyStatsResponse(
        short_code=short_code,
        stats=[DailyClickStat(**s) for s in stats],
        total_clicks=total,
    )


@router.get(
    "/{short_code}/browsers",
    summary="Get browser distribution",
)
async def get_browser_analytics(
    short_code: str,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """Get click distribution by browser for a URL."""
    url = await _get_url_with_access_check(short_code, current_user, db)
    stats = await get_browser_stats(db, url.id)
    total = sum(s["clicks"] for s in stats)

    return {
        "short_code": short_code,
        "total_clicks": total,
        "data": [
            {"browser": s["name"], "clicks": s["clicks"], "percentage": s["percentage"]}
            for s in stats
        ],
    }


@router.get(
    "/{short_code}/devices",
    summary="Get device type distribution",
)
async def get_device_analytics(
    short_code: str,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """Get click distribution by device type for a URL."""
    url = await _get_url_with_access_check(short_code, current_user, db)
    stats = await get_device_stats(db, url.id)
    total = sum(s["clicks"] for s in stats)

    return {
        "short_code": short_code,
        "total_clicks": total,
        "data": [
            {"device_type": s["name"], "clicks": s["clicks"], "percentage": s["percentage"]}
            for s in stats
        ],
    }


@router.get(
    "/{short_code}/countries",
    summary="Get country distribution",
)
async def get_country_analytics(
    short_code: str,
    current_user: User | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    """Get click distribution by country for a URL."""
    url = await _get_url_with_access_check(short_code, current_user, db)
    stats = await get_country_stats(db, url.id)
    total = sum(s["clicks"] for s in stats)

    return {
        "short_code": short_code,
        "total_clicks": total,
        "data": [
            {"country": s["name"], "clicks": s["clicks"], "percentage": s["percentage"]}
            for s in stats
        ],
    }
